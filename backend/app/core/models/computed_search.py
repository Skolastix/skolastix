"""
Champs calculés non stockés **filtrables** : la méthode de recherche, le `search=` d'un champ
calculé d'Odoo (décision n° 20 du suivi de l'audit d'architecture, 2026-12-30 ; architecture.md
§ 5.I point 6).

Un champ calculé en Python se filtre au serveur s'il a une expression SQL (colonne, champ lié,
`hybrid_property`) ou s'il est stocké (`@exposed(store=True)`, core/models/stored.py). Certains ne
peuvent être ni l'un ni l'autre : ils dépendent du **jour**, ou de tant de données qu'aucune liste
de dépendances ne les suivrait (les cours sans accompagnant d'un projet d'accompagnement). Pour
eux, le champ déclare une **méthode de recherche** :

```python
@exposed(batch="_compute_hours", search="_search_unaccompanied_course_count")
@property
def unaccompanied_course_count(self) -> int: ...

@classmethod
def _search_unaccompanied_course_count(cls, db, operator, value):
    return search_by_values(cls, db, "unaccompanied_course_count", operator, value)
```

- **La méthode** : méthode de classe `(cls, db, operator, value)` qui rend les **identifiants** des
  enregistrements qui vérifient `champ operator value` (un itérable d'entiers), ou un **domaine**
  (une liste de termes, `[["start_date", "<", "2027-01-01"]]`). Elle calcule **en Python, par
  lot** — jamais une condition SQL qui recopierait le calcul (décision du 2026-12-30 : pas de
  calcul écrit deux fois). `search_by_values` le fait pour le cas courant : la valeur du champ
  calculée pour tous les enregistrements lisibles par sa méthode `batch=`, puis comparée avec la
  sémantique des domaines (`values_matching`).
- **Le compilateur** (`access_control._field_clause`, recherche d'une liste, `read_group`,
  comptage d'une tuile) remplace le terme par `id in (…)`, ou par le domaine rendu, compilé à son
  tour. Le reste du domaine (`&`, `|`, `!`) s'applique tel quel : `!` d'un terme ainsi remplacé
  retient les enregistrements hors de la liste, dont ceux dont la valeur est vide, comme Odoo.
- **Opérateurs** : ceux que le champ déclare (`search_operators`), à défaut les comparaisons
  (`DEFAULT_SEARCH_OPERATORS`) ; tout autre est refusé (400) **avant** d'appeler la méthode.
- **Capacités publiées** : filtrable, ni triable, ni regroupable, ni agrégeable
  (`generic._publish_capabilities`).
- **Droits** : la méthode est appelée dans la session de l'utilisateur, **avec ses règles de
  lecture** (§ 18.M) — elle ne voit que ce qu'il lit, et la valeur comparée est celle que la colonne
  lui affiche (la propriété est calculée dans la même session). Le terme rendu est de plus combiné au
  filtre de lecture de la requête de la liste : un identifiant illisible ne sort jamais. Le mode
  système n'est pas employé : il calculerait des valeurs différentes de celles qu'affiche la liste
  (un compte restreint verrait un projet filtré « > 0 » afficher 0).
- **Où** : seulement dans un domaine de **recherche** écrit par l'utilisateur (garde
  `search.ListDomainGuard`, qui porte la session). Les domaines des droits (`ir.model.access`), du
  `domain` d'un many2one (`name_search`) et les conditions d'interface compilées sans session le
  refusent comme avant (« calculé : il ne se filtre pas côté serveur »).
- **Coût** : un calcul complet du champ à chaque filtre qui le cite (pas de cache : la valeur
  dépend du jour et de tout ce qu'elle lit). D'où l'exigence du lot.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping, Optional

from sqlalchemy import false, select, true

from backend.app.core.i18n import _

# Opérateurs acceptés par défaut : les comparaisons, comme une colonne numérique ou booléenne.
DEFAULT_SEARCH_OPERATORS: tuple[str, ...] = ("=", "!=", ">", "<", ">=", "<=", "in", "not in")
# Ce que `values_matching` sait évaluer (un champ peut en déclarer une partie).
SUPPORTED_SEARCH_OPERATORS: tuple[str, ...] = DEFAULT_SEARCH_OPERATORS + ("like", "ilike")


def search_method(model: type, name: str) -> Optional[str]:
    """Nom de la méthode de recherche du champ calculé `name` de `model` (`@exposed(search=…)`), ou
    None. Refuse (TypeError, au démarrage : le schéma la lit) une méthode introuvable ou des
    opérateurs que le mécanisme ne sait pas évaluer."""
    from backend.app.core.models.base import field_declaration

    method = field_declaration(model, name, "search")
    if not isinstance(method, str) or not method:
        return None
    if not callable(getattr(model, method, None)):
        raise TypeError(f"{model.__name__}.{name} : méthode de recherche « {method} » introuvable.")
    unknown = set(search_operators(model, name)) - set(SUPPORTED_SEARCH_OPERATORS)
    if unknown:
        raise TypeError(f"{model.__name__}.{name} : opérateurs de recherche inconnus {sorted(unknown)}.")
    return method


def search_operators(model: type, name: str) -> tuple[str, ...]:
    """Opérateurs acceptés par la méthode de recherche du champ (déclarés, à défaut les comparaisons)."""
    from backend.app.core.models.base import field_declaration

    declared = field_declaration(model, name, "search_operators")
    return tuple(declared) if declared is not None else DEFAULT_SEARCH_OPERATORS


def _is_domain(result: Any) -> bool:
    """Une liste de termes (`[["a", "=", 1]]`, `["!", [...]]`) plutôt que des identifiants."""
    return isinstance(result, list) and bool(result) and isinstance(result[0], (list, tuple, str))


def computed_search_clause(db, model: Any, name: str, operator: str, value: Any, guard=None):
    """
    Condition SQL du terme `[name, operator, value]` sur un champ calculé à méthode de recherche :
    `id in (identifiants rendus)`, ou le domaine rendu compilé (même garde : relations traversées
    limitées aux lignes lisibles ; les champs qu'il cite n'ont pas à être publiés, il est écrit par
    le développeur). ValueError (400) pour un opérateur non accepté ou une valeur incomparable.
    """
    method = search_method(model, name)
    if method is None:  # pragma: no cover — l'appelant l'a vérifié
        raise ValueError(_("« {field} » est calculé : il ne se filtre pas côté serveur.", field=name))
    accepted = search_operators(model, name)
    if operator not in accepted:
        raise ValueError(_(
            "L'opérateur « {op} » ne s'applique pas au champ « {field} » (opérateurs acceptés : {operators}).",
            op=operator, field=name, operators=", ".join(accepted),
        ))
    if operator in ("in", "not in") and not isinstance(value, (list, tuple)):
        raise ValueError(_("L'opérateur « {op} » attend une liste de valeurs.", op=operator))
    result = getattr(model, method)(db, operator, value)
    if _is_domain(result):
        from backend.app.core.access_control import compile_search_domain, current_user

        clause = compile_search_domain(model, list(result), current_user(db), _TrustedGuard(guard))
        return true() if clause is None else clause
    ids = sorted({int(record_id) for record_id in (result or ())})
    return model.id.in_(ids) if ids else false()


class _TrustedGuard:
    """Garde du domaine rendu par une méthode de recherche : écrit par le développeur, il peut citer
    des champs non publiés (pas de `check`) ; une relation traversée reste limitée aux lignes que
    l'utilisateur lit (`restrict` de la garde de la recherche)."""

    def __init__(self, guard):
        self.guard = guard

    def check(self, model: type, name: str) -> None:
        return None

    def restrict(self, model: type):
        return self.guard.restrict(model) if self.guard is not None else None

    def computed_clause(self, model: type, name: str, operator: str, value: Any):
        return self.guard.computed_clause(model, name, operator, value)


# --- Comparaison en Python, avec la sémantique des domaines ------------------------------------

def _matches(current: Any, operator: str, value: Any) -> bool:
    """`current operator value`, avec la sémantique d'Odoo du compilateur SQL
    (`access_control._scalar_clause`) et de l'évaluateur du navigateur (`utils/domain.ts`) :
    `= false` désigne une valeur vide (et `False` d'un booléen), `!= false` une valeur renseignée ;
    `!=` et `not in` retiennent aussi les valeurs vides ; toute autre comparaison écarte une valeur
    vide (comme `NULL` en SQL)."""
    if value is False or value is None:
        if operator == "=":
            return current is None or current is False
        if operator == "!=":
            return current is not None and current is not False
    if current is None:
        return operator in ("!=", "not in")
    if value is None:  # `> null` : comparaison SQL à NULL, jamais vraie
        return False
    if operator == "=":
        return bool(current == value)
    if operator == "!=":
        return bool(current != value)
    if operator == ">":
        return bool(current > value)
    if operator == "<":
        return bool(current < value)
    if operator == ">=":
        return bool(current >= value)
    if operator == "<=":
        return bool(current <= value)
    if operator == "in":
        return current in value
    if operator == "not in":
        return current not in value
    if operator == "like":
        return str(value) in str(current)
    if operator == "ilike":
        return str(value).casefold() in str(current).casefold()
    raise ValueError(_("Opérateur de domaine non supporté : {op}", op=operator))


def values_matching(values: Mapping[int, Any], operator: str, value: Any) -> list[int]:
    """Identifiants de `values` (`{id: valeur du champ}`) dont la valeur vérifie `operator value`.
    ValueError (400) pour une valeur incomparable (`"abc"` contre un nombre)."""
    try:
        return [record_id for record_id, current in values.items() if _matches(current, operator, value)]
    except TypeError:
        raise ValueError(_("Valeur « {value} » invalide pour ce champ.", value=value))


def computed_values(model: type, db, records: Iterable[Any], field: str) -> dict[int, Any]:
    """
    `{id: valeur}` du champ calculé `field` pour `records` : sa méthode par lot (`@exposed(batch=…)`,
    une exécution pour tous), à défaut sa propriété, enregistrement par enregistrement. Comme une
    page de liste (generic._batch_values), une règle de lecture qui refuse pendant le calcul fait
    retomber chaque enregistrement sur sa propriété, et une valeur illisible vaut vide.
    """
    from backend.app.core.models.base import AccessDeniedError, batch_fields, compute_batch

    records = [record for record in records if getattr(record, "id", None) is not None]
    if any(field in names for names in batch_fields(model).values()):
        try:
            return dict(compute_batch(model, db, records, {field}).get(field, {}))
        except AccessDeniedError:
            pass
    values: dict[int, Any] = {}
    for record in records:
        try:
            values[record.id] = getattr(record, field)
        except AccessDeniedError:
            values[record.id] = None
    return values


def search_by_values(model: Any, db, field: str, operator: str, value: Any) -> list[int]:
    """
    Corps courant d'une méthode de recherche : la valeur de `field` calculée pour **tous** les
    enregistrements de `model` que l'utilisateur lit (filtre de lecture, une requête), en lot
    (`computed_values`), puis comparée (`values_matching`). Le calcul est celui de la colonne :
    jamais recopié en SQL.
    """
    records = db.execute(model._apply_access_read_filter(db, select(model).order_by(model.id))).scalars().all()
    return values_matching(computed_values(model, db, records, field), operator, value)
