"""
Moteur de droits façon Odoo (voir architecture.md, modèle `IrModelAccess`) : résolution des groupes
effectifs d'un utilisateur (héritage `implied_groups`), compilation du champ `domain` (notation
Odoo, listes de tuples/opérateurs logiques préfixés) en clause SQLAlchemy, et calcul de l'accès
effectif à un modèle pour une opération donnée (read/write/create/unlink).

Compilateur récursif classique (dict/tuple -> clause SQLAlchemy), pas un nouveau sous-système : la
seule partie non triviale est la traversée de chemin pointé (`class_parts.students.user_id`), un
`.any(...)` (collection) ou `.has(...)` (many-to-one) imbriqué par segment.

Une relation se désigne par sa clé (`teachers`) ou par le nom publié de la collection
(`teacher_ids`, celui que voit l'interface). Sur une relation, au sens d'Odoo (architecture.md
§ 15.AO) : `in`/`not in`/`=`/`!=` portent sur les numéros des enregistrements liés (`= false` : aucun
lien), `ilike`/`like` cherchent dans les colonnes de nom du modèle lié (`_rec_names_search`, sinon
`name`), `any` applique un sous-domaine au modèle lié.
"""
import json
from datetime import date, datetime, time
from typing import Optional, Protocol

from sqlalchemy import Boolean, and_, cast, false, inspect, not_, null, or_, true
from sqlalchemy import Enum as SqlEnum

from backend.app.core.i18n import _
from backend.app.core.richtext import RichText, escape_search_term


def system_user(user):
    """
    L'utilisateur vu SANS filtre de lecture (voir core/system_mode.py) : ses groupes et ses lignes
    de droits ne se lisent pas avec les règles qu'ils définissent — un consultant n'a pas le droit
    de lire `res_groups`, ce qui ne doit pas l'empêcher d'avoir des droits. Objet d'une session
    sans utilisateur : renvoyé tel quel.
    """
    from sqlalchemy.orm import object_session

    from backend.app.core.system_mode import current_user_id, system_session

    session = object_session(user) if user is not None else None
    if session is None or current_user_id(session) is None:
        return user
    if user.id == current_user_id(session):
        return current_user(session)
    return system_session(session).get(type(user), user.id)


def current_user(db):
    """L'utilisateur courant de la session (`db.skolastix_user_id`), vu sans filtre ; None en mode système."""
    from backend.app.core.models.user import User
    from backend.app.core.system_mode import current_user_id, system_session

    user_id = current_user_id(db)
    if user_id is None:
        return None
    sdb = system_session(db)
    cached = sdb.info.get("skolastix_current_user")
    if cached is None or cached.id != user_id:
        # Référence gardée sur la seconde session (elle vit le temps de la transaction) : le cache
        # d'identité de SQLAlchemy est faible, et sans elle l'utilisateur et ses groupes seraient
        # relus à chaque contrôle de droits.
        cached = sdb.get(User, user_id)
        sdb.info["skolastix_current_user"] = cached
    return cached


def acting_user(db):
    """
    L'utilisateur pour le compte duquel on agit, même en mode système : celui de la requête, ou celui
    pour qui `sudo` travaille (`skolastix_audit_user_id`, voir core/system_mode.py). Pour la logique
    métier qui dépend de la personne (ex. un domaine `user.id` validé par un @constrains, qui tourne
    en mode système) — jamais pour un contrôle de droits, qui suit `current_user`.
    """
    from backend.app.core.models.user import User

    user = current_user(db)
    if user is not None:
        return user
    user_id = getattr(db, "skolastix_audit_user_id", None)
    return db.get(User, user_id) if user_id is not None else None


def resolve_effective_group_objects(user) -> set:
    """Tous les ResGroup de l'utilisateur, y compris hérités via implied_groups (parcours en largeur)."""
    user = system_user(user)
    if user is None:
        return set()
    visited = {}
    stack = list(user.groups)
    while stack:
        group = stack.pop()
        if group.id in visited:
            continue
        visited[group.id] = group
        stack.extend(group.implied_groups)
    return set(visited.values())


def resolve_effective_groups(user) -> set:
    """IDs de tous les groupes effectifs de l'utilisateur — voir resolve_effective_group_objects()."""
    return {g.id for g in resolve_effective_group_objects(user)}


# Valeurs magiques utilisables comme `value` dans un domaine (notation Odoo) — résolues contre
# l'utilisateur courant au moment de la compilation, jamais évaluées comme du code Python arbitraire
# (contrairement à Odoo, qui utilise eval() dans un espace de noms contrôlé).
_MAGIC_VALUES = {
    "user.id": lambda user: user.id,
    "user.group_ids": lambda user: list(resolve_effective_groups(user)),
}


def register_magic_value(name: str, resolver) -> None:
    """
    Ajoute une valeur magique utilisable dans un domaine de droits — point d'extension des modules
    (voir architecture.md § 28) : le socle ne connaît que l'utilisateur et ses groupes ; un module
    qui relie les comptes à ses objets déclare les siennes (ex. `user.teacher.id`, voir
    modules/timetable_base/models/user_accounts.py). `resolver(user)` renvoie la valeur, ou None.
    """
    _MAGIC_VALUES[name] = resolver


def _is_magic(value) -> bool:
    return isinstance(value, str) and value in _MAGIC_VALUES


def _unknown_clause():
    """
    Condition « inconnue » (NULL SQL), pour un terme dont la valeur magique est vide — ex:
    `user.teacher.id` pour un utilisateur qui n'est pas enseignant. Surtout pas la valeur None
    elle-même : `tutor_id = None` serait traduit en `tutor_id IS NULL` et ouvrirait l'accès à tous
    les élèves sans tuteur. Un NULL SQL plutôt que `false()` : sa négation reste NULL, donc ni `!` ni
    `!=` ne rouvrent l'accès, tandis que l'autre branche d'un `|` garde tout son effet.
    """
    return cast(null(), Boolean)


_OPERATORS = {
    "=": lambda col, v: col == v,
    "!=": lambda col, v: col != v,
    ">": lambda col, v: col > v,
    "<": lambda col, v: col < v,
    ">=": lambda col, v: col >= v,
    "<=": lambda col, v: col <= v,
    "in": lambda col, v: col.in_(v),
    "not in": lambda col, v: ~col.in_(v),
    "like": lambda col, v: col.like(f"%{v}%"),
    "ilike": lambda col, v: col.ilike(f"%{v}%"),
}


# Opérateurs de comparaison : leur valeur est convertie au type de la colonne (`_coerce_value`).
_COMPARISONS = ("=", "!=", ">", "<", ">=", "<=", "in", "not in")


def _coerce_one(column_type, value):
    if not isinstance(value, str):
        return value
    if isinstance(column_type, SqlEnum) and column_type.enum_class is not None:
        enum_class = column_type.enum_class
        for member in enum_class:
            if value in (member.value, member.name):
                return member
        raise ValueError(_("Valeur « {value} » inconnue pour ce champ.", value=value))
    try:
        python_type = column_type.python_type
    except (NotImplementedError, AttributeError):
        return value
    try:
        if python_type is datetime:
            return datetime.fromisoformat(value)
        if python_type is date:
            return date.fromisoformat(value)
        if python_type is time:
            return time.fromisoformat(value)
    except ValueError:
        raise ValueError(_("Valeur « {value} » invalide pour ce champ (date ou heure attendue).", value=value))
    return value


def _coerce_value(column, op: str, value):
    """
    Valeur d'une comparaison convertie au type de la colonne : un domaine arrive en JSON, où une
    date, une heure ou une valeur d'énumération sont du texte (« 2026-09-01 », « PLACED ») ; la base
    attend l'objet Python (SQLite refuse une date en texte). `like`/`ilike` gardent leur texte.
    """
    column_type = getattr(column, "type", None)
    if column_type is None or op not in _COMPARISONS:
        return value
    if isinstance(value, (list, tuple)):
        return [_coerce_one(column_type, item) for item in value]
    return _coerce_one(column_type, value)


def _scalar_clause(column, op: str, value):
    """
    Condition sur une colonne, avec la sémantique d'Odoo pour les valeurs vides — la même que
    l'évaluateur du navigateur (frontend/src/utils/domain.ts), tenue par un jeu de cas commun
    (backend/tests/domain_parity_cases.json ; audit d'architecture du 2026-12-29, SEP-2) :
    - `= false` (ou `None`) désigne une valeur vide (`IS NULL`), et aussi `false` pour un booléen ;
      `!= false` une valeur renseignée (`true` pour un booléen) ;
    - `!=` et `not in` retiennent aussi les valeurs vides, qu'une comparaison SQL écarterait (une
      ligne sans courriel est bien « différente de a@x.fr »).
    Une valeur magique vide (`user.teacher.id` d'un non-enseignant) n'arrive jamais ici : elle
    devient une condition inconnue (`_unknown_clause`), dont la négation ne rouvre rien.
    """
    is_boolean = isinstance(getattr(column, "type", None), Boolean)
    value = _coerce_value(column, op, value)
    if value is False or value is None:
        if op == "=":
            return or_(column.is_(None), column == false()) if is_boolean else column.is_(None)
        if op == "!=":
            return column == true() if is_boolean else column.is_not(None)
    clause = _OPERATORS[op](column, value)
    if op in ("!=", "not in"):
        return or_(clause, column.is_(None))
    return clause


class DomainGuard(Protocol):
    """
    Garde d'un domaine écrit par l'utilisateur (recherche d'une liste, `?domain=` ; audit SEP-5
    temps 2), absente pour les domaines des droits, écrits par l'administrateur :
    - `check(model, name)` refuse (ValueError) un champ que le modèle ne publie pas filtrable — un
      champ privé (`password_hash`) ou un champ calculé sans expression SQL ;
    - `restrict(model)` : condition de lecture de l'utilisateur sur un modèle traversé par le
      domaine (`subject_id.name`, `any`, recherche par nom d'un lien), pour qu'un filtre ne teste
      jamais des lignes qu'il ne peut pas lire. None : aucune restriction.
    - `computed_clause(model, name, op, value)` (facultatif) : condition d'un terme sur un champ
      calculé à méthode de recherche (`@exposed(search=…)`, core/models/computed_search.py) — la
      garde porte la session dont la méthode a besoin. Sans elle, un tel champ est refusé.
    """
    def check(self, model, name: str) -> None: ...

    def restrict(self, model): ...


def name_searchable(model) -> bool:
    """Le modèle a-t-il des colonnes de nom (`_rec_names_search`, à défaut `name`) pour une recherche
    par nom (`_name_search_clause`) ?"""
    table = getattr(model, "__table__", None)
    return bool(getattr(model, "_rec_names_search", None)) or (table is not None and "name" in table.columns)


def _many2one_of_column(model, name: str):
    """La relation many2one dont `name` est la clé étrangère (`subject_id` → `subject`), comme un
    many2one d'Odoo se désigne par son champ ; None sinon."""
    table = getattr(model, "__table__", None)
    column = table.columns.get(name) if table is not None else None
    if column is None or not column.foreign_keys:
        return None
    for rel in inspect(model).relationships:
        local = list(rel.local_columns)
        if not rel.uselist and rel.secondary is None and len(local) == 1 and local[0] is column:
            return rel
    return None


def _published_name(model, rel) -> str:
    """Nom publié d'une relation (celui du schéma) : `teacher_ids` pour une collection, la clé
    étrangère pour un many2one, la clé de la relation à défaut."""
    from backend.app.core.api.generic import _collection_field_name  # import tardif, comme plus bas

    if rel.uselist:
        return _collection_field_name(rel.key)
    columns = list(rel.local_columns)
    if len(columns) == 1 and columns[0].foreign_keys and columns[0].table is getattr(model, "__table__", None):
        return columns[0].name
    return rel.key


def _restricted(clause, model, guard):
    """`clause` limitée aux lignes de `model` que l'utilisateur peut lire (garde d'un domaine écrit
    par l'utilisateur, voir DomainGuard)."""
    if guard is None:
        return clause
    restriction = guard.restrict(model)
    return clause if restriction is None else and_(clause, restriction)


def _relationship(model, name: str):
    """Relation désignée par sa clé (`teachers`) ou par le nom publié de sa collection
    (`teacher_ids`, même règle que l'API générique) ; None si `name` n'en désigne aucune."""
    mapper = inspect(model)
    if name in mapper.relationships:
        return mapper.relationships[name]
    from backend.app.core.api.generic import _collection_field_name  # import tardif, comme generic.py ici
    for rel in mapper.relationships:
        if rel.uselist and _collection_field_name(rel.key) == name:
            return rel
    return None


def _name_search_clause(model, op: str, value):
    """
    Recherche par nom sur `model`, comme le `_name_search` d'Odoo : les chemins de
    `_rec_names_search` (pointés au besoin, ex. `subject.name`), combinés en OU ; à défaut la colonne
    `name`. Le nom d'usage (`display_name`) est calculé en Python, donc jamais interrogeable en SQL.
    """
    paths = getattr(model, "_rec_names_search", None)
    if not paths:
        if "name" not in model.__table__.columns:
            raise ValueError(_("La recherche par nom n'est pas disponible sur {name}.", name=model.__name__))
        paths = ["name"]
    return or_(*[_compile_path(model, path.split("."), op, value) for path in paths])


def _relation_clause(model, rel, op: str, value, user, guard=None):
    attr = getattr(model, rel.key)
    target = rel.mapper.class_
    wrap = attr.any if rel.uselist else attr.has
    if op == "any":
        if not isinstance(value, list):
            raise ValueError(_("L'opérateur « any » attend un domaine (une liste)."))
        return wrap(_restricted(_compile_domain_list(target, value, user, guard) if value else true(), target, guard))
    if op in ("like", "ilike"):
        return wrap(_restricted(_name_search_clause(target, op, value), target, guard))
    if not rel.uselist:
        raise ValueError(_("Opérateur « {op} » non supporté sur la relation « {field} » : utiliser sa colonne.", op=op, field=rel.key))
    if op in ("=", "!="):
        if value is False or value is None:
            return ~attr.any() if op == "=" else attr.any()
        linked = attr.any(target.id == value)
        return linked if op == "=" else ~linked
    if op == "in":
        return attr.any(target.id.in_(value))
    if op == "not in":
        return ~attr.any(target.id.in_(value))
    raise ValueError(_("Opérateur « {op} » non supporté sur la liste « {field} ».", op=op, field=rel.key))


def _field_clause(model, name: str, op: str, value, guard=None):
    """Condition sur un champ non relationnel : une colonne, ou un champ calculé qui a une
    expression SQL (`models/base.py::field_sql_expression` : champ lié, `hybrid_property`, champ stocké…)."""
    from backend.app.core.models.base import field_sql_expression

    if name == "display_name" and op in ("like", "ilike") and field_sql_expression(model, name) is None and name_searchable(model):
        # Nom d'usage calculé en Python : cherché dans les colonnes de nom, comme le `name_search`
        # d'Odoo (seuls `like` et `ilike` ont un sens).
        return _name_search_clause(model, op, value)
    column = field_sql_expression(model, name)
    if column is None:
        from backend.app.core.models.computed_search import search_method

        computed_clause = getattr(guard, "computed_clause", None)
        if computed_clause is not None and search_method(model, name) is not None:
            # Champ calculé à méthode de recherche, le `search=` d'Odoo : `id in (…)` calculé en Python.
            return computed_clause(model, name, op, value)
        attribute = getattr(model, name, None)
        if attribute is None:
            raise ValueError(_("« {value} » n'existe pas sur {name} (chemin de domaine invalide).", value=name, name=model.__name__))
        if not hasattr(attribute, "__clause_element__"):
            raise ValueError(_("« {field} » est calculé : il ne se filtre pas côté serveur.", field=name))
        column = attribute
    if op == "any":
        raise ValueError(_("L'opérateur « any » s'applique à une relation, pas à « {field} ».", field=name))
    if op in ("like", "ilike") and isinstance(value, str) and isinstance(getattr(column, "type", None), RichText):
        # Texte mis en forme : le terme est échappé comme le texte stocké (« A & B » → « A &amp; B »).
        value = escape_search_term(value)
    return _scalar_clause(column, op, value)


def _compile_path(model, parts: list, op: str, value, user=None, guard=None):
    head, *rest = parts
    rel = _relationship(model, head)
    if rel is None and (rest or op == "any" or (op in ("like", "ilike") and isinstance(value, str))):
        # Un many2one désigné par sa clé étrangère, comme chez Odoo : `subject_id.name`,
        # `subject_id any [...]`, `subject_id ilike "math"` (recherche par nom).
        rel = _many2one_of_column(model, head)
    if guard is not None:
        guard.check(model, _published_name(model, rel) if rel is not None else head)
    if not rest:
        if rel is not None:
            return _relation_clause(model, rel, op, value, user, guard)
        return _field_clause(model, head, op, value, guard)

    if rel is None:
        raise ValueError(_("« {head} » n'est pas une relation de {name} (chemin de domaine invalide).", head=head, name=model.__name__))
    target_cls = rel.mapper.class_
    sub_clause = _restricted(_compile_path(target_cls, rest, op, value, user, guard), target_cls, guard)
    attr = getattr(model, rel.key)
    return attr.any(sub_clause) if rel.uselist else attr.has(sub_clause)


def _compile_term(model, domain: list, pos: int, user, guard=None):
    if pos >= len(domain):
        raise ValueError(_("Domaine incomplet : un opérateur « & », « | » ou « ! » attend une condition."))
    token = domain[pos]
    if token == "&":
        left, pos = _compile_term(model, domain, pos + 1, user, guard)
        right, pos = _compile_term(model, domain, pos, user, guard)
        return and_(left, right), pos
    if token == "|":
        left, pos = _compile_term(model, domain, pos + 1, user, guard)
        right, pos = _compile_term(model, domain, pos, user, guard)
        return or_(left, right), pos
    if token == "!":
        operand, pos = _compile_term(model, domain, pos + 1, user, guard)
        return not_(operand), pos
    if not (isinstance(token, (list, tuple)) and len(token) == 3 and isinstance(token[0], str) and isinstance(token[1], str)):
        raise ValueError(_("Terme de domaine invalide : {term}", term=json.dumps(token, ensure_ascii=False, default=str)))
    field_path, op, value = token
    path = field_path.split(".")
    if op not in _OPERATORS and op != "any":
        raise ValueError(_("Opérateur de domaine non supporté : {op}", op=op))
    if _is_magic(value):
        value = _MAGIC_VALUES[value](user)
        if value is None:
            # Compilé pour rien d'autre que sa validation : un chemin invalide doit être signalé
            # quel que soit l'utilisateur (voir CustomFilter, qui valide ainsi un domaine saisi).
            _compile_path(model, path, "=", None, user, guard)
            return _unknown_clause(), pos + 1
    return _compile_path(model, path, op, value, user, guard), pos + 1


def compile_domain(model, domain_json: str, user):
    """`domain_json` : colonne `IrModelAccess.domain` (JSON texte) — None/vide = aucune restriction."""
    if not domain_json:
        return None
    domain = json.loads(domain_json)
    if not domain:
        return None
    return _compile_domain_list(model, domain, user)


def compile_search_domain(model, domain, user, guard: Optional[DomainGuard] = None):
    """
    Domaine de RECHERCHE écrit par l'utilisateur (liste générique `?domain=`, `read_group` ; audit
    SEP-5 temps 2, architecture.md § 5.I), en JSON ou déjà décodé : même langage et même compilateur
    que les droits, avec la garde `guard` (champs publiés filtrables seulement, lignes traversées
    limitées à celles que l'utilisateur lit). Un domaine mal formé lève ValueError (400 à travers
    l'API), jamais une erreur interne. None : aucune condition.
    """
    if isinstance(domain, str):
        try:
            domain = json.loads(domain) if domain.strip() else []
        except ValueError:
            raise ValueError(_("Le paramètre « domain » doit être un domaine JSON (une liste)."))
    if domain is None:
        return None
    if not isinstance(domain, list):
        raise ValueError(_("Le paramètre « domain » doit être un domaine JSON (une liste)."))
    if not domain:
        return None
    return _compile_domain_list(model, domain, user, guard)


def _compile_domain_list(model, domain: list, user, guard=None):
    """Domaine déjà décodé (liste de termes préfixés), non vide — aussi le sous-domaine d'un `any`."""
    clauses = []
    pos = 0
    while pos < len(domain):
        clause, pos = _compile_term(model, domain, pos, user, guard)
        clauses.append(clause)
    result = clauses[0]
    for extra in clauses[1:]:
        result = and_(result, extra)
    return result


_PERM_COLUMNS = {"read": "perm_read", "write": "perm_write", "create": "perm_create", "unlink": "perm_unlink"}


def access_rows_for(db, model, user, operation: str) -> list:
    """
    Lignes `ir_model_access` qui accordent `operation` à l'utilisateur pour ce modèle, tous
    groupes confondus (héritage `implied_groups` compris). Liste vide = aucun droit — c'est la
    garde-fou par défaut : sans aucune ligne pour un modèle, personne n'y accède (voir
    architecture.md).
    """
    from backend.app.core.models.access import IrModelAccess
    from backend.app.core.system_mode import current_user_id, system_session

    group_ids = resolve_effective_groups(user)
    if not group_ids:
        return []
    perm_attr = getattr(IrModelAccess, _PERM_COLUMNS[operation])
    # Lignes de droits lues sans filtre (voir system_user) : par la seconde session quand la
    # session porte un utilisateur.
    reader = system_session(db) if current_user_id(db) is not None else db
    return reader.query(IrModelAccess).filter(
        IrModelAccess.model == model.__tablename__,
        IrModelAccess.group_id.in_(group_ids),
        perm_attr == True,  # noqa: E712 (comparaison SQLAlchemy, pas Python)
    ).all()


def access_domain_clause(db, model, user, operation: str):
    """
    (has_access, clause) :
    - has_access=False : aucun droit du tout — l'appelant doit refuser l'opération.
    - clause=None : droit total, aucune restriction par enregistrement.
    - clause=<expression SQLAlchemy> : restreint aux lignes qui la satisfont — OR de toutes les
      lignes qualifiantes (une seule ligne SANS domaine suffit à lever toute restriction, cohérent
      avec la combinaison OR entre lignes ir_model_access).
    """
    rows = access_rows_for(db, model, user, operation)
    if not rows:
        return False, None
    user = system_user(user)
    domain_clauses = []
    for row in rows:
        clause = compile_domain(model, row.domain, user)
        if clause is None:
            return True, None
        domain_clauses.append(clause)
    return True, or_(*domain_clauses)


def require_model_access(db, model, operation: str) -> None:
    """
    Contrôle de droit public du socle, pour une opération qui porte sur **tous** les
    enregistrements d'un modèle à la fois et ne passe pas par le CRUD générique : score, aide au
    placement, calcul, remise à zéro de la grille, emploi du temps d'un élève (pour `Course`).
    `require_model_access(db, Course, "write")`. Lève `AccessDeniedError` (403 `ACCESS_DENIED`,
    core/errors.py), jamais une `HTTPException`. Venu de `timetable_base` (`require_course_access`,
    audit d'architecture MOD-4) ; voir architecture.md § 18.F.

    Traitement dissymétrique entre lecture et écriture :
    - **lecture** (`"read"`) : le droit suffit. Un domaine restrictif n'est pas appliqué — ces
      opérations renvoient des agrégats calculés sur l'ensemble des enregistrements, limite
      assumée et documentée ;
    - **écriture et autres** : le droit ne suffit PAS s'il est assorti d'un domaine. Un domaine
      signifie « vous pouvez écrire sur CE sous-ensemble » ; or ces opérations ne savent pas se
      restreindre à un sous-ensemble. Les laisser passer reviendrait à écrire hors du domaine —
      exactement ce que le domaine interdit. Refus, plutôt qu'une écriture qui déborde.

    **Fail-closed sur le drapeau absent**, contrairement au reste du moteur de droits (base.py,
    generic.py::_check_rpc_access) qui traite son absence comme un mode système légitime. La
    différence tient au point d'appel : cette fonction n'est appelée QUE depuis des routes HTTP ou
    des méthodes appelées à distance (`/call/…`), où `current_db_user` a nécessairement déjà posé le
    drapeau (dépendance de routeur, garantie au démarrage par `core/route_guard.py`). Un drapeau
    absent ici ne peut donc signaler qu'un câblage cassé — cas où laisser passer une opération sur
    l'intégralité des enregistrements serait le pire des comportements.
    """
    from backend.app.core.models.base import AccessDeniedError

    if getattr(db, "skolastix_user_id", None) is None:
        raise RuntimeError(
            "require_model_access appelée sans db.skolastix_user_id : cette fonction n'est "
            "appelée que depuis des routes HTTP, où current_db_user pose toujours le drapeau. "
            "Son absence signale un câblage de routage cassé, pas un mode système légitime."
        )
    tablename = model.__tablename__
    has_access, clause = access_domain_clause(db, model, current_user(db), operation)
    if not has_access:
        raise AccessDeniedError(_("Droit « {operation} » refusé sur {tablename}.", operation=operation, tablename=tablename))
    # clause None = droit total (au moins une ligne ir_model_access sans domaine) ; non-None =
    # restreint à un sous-ensemble, incompatible avec une action globale.
    if operation != "read" and clause is not None:
        raise AccessDeniedError(_(
            "Cette action porte sur tous les enregistrements de {tablename}, or votre droit « {operation} » "
            "y est restreint à une partie d'entre eux.", operation=operation, tablename=tablename))


def user_has_group(db, name: str) -> bool:
    """
    Vrai si l'utilisateur courant appartient au groupe `name`, héritage compris (ex. Admin implique
    « Export de données »). Mode système (aucun utilisateur) : toujours vrai, comme le reste du
    moteur de droits.
    """
    from backend.app.core.system_mode import current_user_id

    if current_user_id(db) is None:
        return True
    return any(group.name == name for group in resolve_effective_group_objects(current_user(db)))
