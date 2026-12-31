import logging
import sqlite3
import threading
import types
import unicodedata
import weakref
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import TYPE_CHECKING, Any, ClassVar, Iterator, Optional, Sequence, cast

from sqlalchemy import Column, DateTime, ForeignKey, Index, String, Table, UniqueConstraint, event, func, select
from sqlalchemy import Enum as SqlEnum
from sqlalchemy import inspect as _sa_inspect
from sqlalchemy.engine import Connection, CursorResult, Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import DeclarativeBase, Mapped, Mapper, Session, declared_attr, mapped_column
from sqlalchemy.sql import Executable, FromClause

from backend.app.core.errors import ACCESS_DENIED, UNSUPPORTED_OPERATION, AppError, FieldValidationError
from backend.app.core.i18n import N_, _
from backend.app.core.images import binary_field_companions
from backend.app.core.models.bounds import check_field_bounds
from backend.app.core.models.stored import declare_stored_fields, is_stored, stored_fields
from backend.app.core.models.unique import add_unique_table_args, register_unique_rules, unique_violation_error

logger = logging.getLogger(__name__)


# Collation du tri du texte (CRUDMixin.order_clauses) : accents et casse ignorés, comme un
# dictionnaire. Sous PostgreSQL, la collation ICU racine (« und-x-icu »), présente dès que le
# serveur est compilé avec ICU (paquets Debian/Ubuntu, images Docker officielles) — explicite,
# parce qu'une base créée en locale C trierait sinon octet par octet. Sous SQLite, une collation du
# même nom est déclarée à chaque connexion (ci-dessous), pour que la même requête marche partout.
UNACCENTED_COLLATION = "und-x-icu"


def model_mapper(model: type) -> Mapper[Any]:
    """
    Mapper SQLAlchemy d'une classe de modèle : `sqlalchemy.inspect(model)`, typé. Les annotations
    de SQLAlchemy rendent `Optional[Any]` pour une classe qui ne se déclare pas inspectable (un
    `type` quelconque, `type[CRUDMixin]`) ; `raiseerr=True`, la valeur par défaut, écrit
    explicitement, choisit la bonne surcharge — même appel, même exception
    (`NoInspectionAvailable`) pour une classe non mappée.
    """
    return _sa_inspect(model, raiseerr=True)


def sql_table(selectable: Optional[FromClause]) -> Table:
    """
    `Table` derrière une classe mappée (`Model.__table__`) ou une table d'association
    (`relationship.secondary`). SQLAlchemy les annote `FromClause` (une classe peut être mappée sur
    une jointure, une association passer par une requête), qui n'a ni `insert`, ni `update`, ni
    `delete` ; ici, ce sont toujours des tables — vérifié plutôt que supposé.
    """
    assert isinstance(selectable, Table), f"table attendue, reçu {selectable!r}"
    return selectable


def string_length(column: Any) -> int:
    """
    Longueur `n` déclarée par une colonne `String(n)` (`Model.__table__.c.<nom>`). SQLAlchemy annote
    le type d'une colonne `TypeEngine`, qui n'a pas de `length` ; ici, c'est toujours une chaîne de
    longueur bornée — vérifié plutôt que supposé.
    """
    length = getattr(column.type, "length", None)
    assert isinstance(length, int), f"colonne String(n) attendue, reçu {column!r}"
    return length


def execute_dml(db: Session | Connection, statement: Executable) -> CursorResult[Any]:
    """
    `db.execute` d'une instruction INSERT, UPDATE ou DELETE, dont on lit `rowcount` ou
    `inserted_primary_key`. `Session.execute` est annoté `Result`, qui n'a ni l'un ni l'autre ;
    pour une instruction DML, SQLAlchemy rend toujours un `CursorResult` (le `cast` ne fait que le
    dire à mypy, aucun effet à l'exécution).
    """
    return cast(CursorResult[Any], db.execute(statement))


def _unaccented_key(text: str) -> tuple[str, str]:
    """Clé de tri sans accents ni casse ; le texte exact départage (« eswatini » / « Eswatini »)."""
    unaccented = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return unaccented.casefold(), text


def _unaccented_compare(a: str, b: str) -> int:
    key_a, key_b = _unaccented_key(a), _unaccented_key(b)
    return (key_a > key_b) - (key_a < key_b)


# Attente d'un verrou SQLite avant « database is locked » (audit d'architecture, BACK-7) : un import
# ou l'enregistrement d'un résultat de calcul peut tenir le verrou d'écriture plusieurs secondes.
SQLITE_BUSY_TIMEOUT_MS = 10_000


@event.listens_for(Engine, "connect")
def _configure_sqlite_connection(dbapi_connection, _connection_record):
    """
    Réglages de TOUTE connexion SQLite du processus (bases de l'instance, tests, fichiers inspectés
    avant une restauration). Le journal WAL, lui, n'est posé que sur les bases de l'instance
    (`use_sqlite_wal`, appelé par db_registry.engine_for) : c'est un état du fichier, pas de la
    connexion, et un fichier seulement inspecté ne doit pas être modifié.
    """
    if isinstance(dbapi_connection, sqlite3.Connection):
        dbapi_connection.create_collation(UNACCENTED_COLLATION, _unaccented_compare)
        # Les objets du schéma (déclencheurs, vues, index sur expression, valeurs par défaut) ne
        # peuvent appeler que des fonctions SQL « inoffensives » : précaution pour l'avenir, une base
        # restaurée venant de l'utilisateur (audit d'architecture, SEC-3 ; voir core/restore_check.py).
        # L'application n'enregistre aujourd'hui aucune fonction SQL ; une collation n'en est pas une.
        dbapi_connection.execute("PRAGMA trusted_schema = OFF")
        # BACK-7 : attendre un verrou au lieu d'échouer aussitôt (5 s par défaut chez le pilote
        # Python) ; faire respecter les clés étrangères, que SQLite ignore par défaut — les
        # `ON DELETE CASCADE` / `SET NULL` du schéma s'appliquent alors comme sous PostgreSQL, et une
        # référence vers une ligne absente est refusée. Posé hors transaction (à la connexion) : dans
        # une transaction, SQLite ignore `PRAGMA foreign_keys`. Les opérations qui recréent des
        # tables les suspendent (`sqlite_foreign_keys_suspended`).
        dbapi_connection.execute(f"PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}")
        dbapi_connection.execute("PRAGMA foreign_keys = ON")


def use_sqlite_wal(engine: Engine) -> None:
    """
    Journal WAL et `synchronous = NORMAL` sur les connexions d'une base de l'instance (audit
    d'architecture, BACK-7). En WAL, les lecteurs ne sont plus bloqués par une écriture en cours, et
    une écriture n'attend plus la fin des lectures ; `NORMAL` est le réglage recommandé en WAL
    (une transaction validée juste avant une coupure de courant peut être perdue, jamais la base
    corrompue). Le mode WAL est enregistré dans le fichier : le poser à chaque connexion ne coûte
    rien une fois fait. Il crée deux fichiers à côté de la base (`-wal`, `-shm`), effacés à la
    fermeture de la dernière connexion ; il exige un disque local (pas de partage réseau).
    """
    if engine.dialect.name != "sqlite":
        return

    @event.listens_for(engine, "connect")
    def _wal(dbapi_connection, _connection_record):
        dbapi_connection.execute("PRAGMA journal_mode = WAL").fetchone()
        dbapi_connection.execute("PRAGMA synchronous = NORMAL")


@contextmanager
def sqlite_foreign_keys_suspended(engine: Engine) -> Iterator[Connection]:
    """
    Connexion dont les clés étrangères ne sont PAS appliquées, pour les opérations qui recréent ou
    suppriment des tables (mise à niveau des modules et ses scripts de migration, purge d'un
    module). SQLite recrée une table en la copiant, puis en supprimant l'ancienne (`DROP TABLE`) :
    avec les clés étrangères appliquées, ce `DROP TABLE` vide d'abord la table, et les
    `ON DELETE CASCADE` des autres tables effaceraient leurs lignes (vérifié). C'est la procédure
    documentée par SQLite (« Making Other Kinds Of Table Schema Changes ») : clés suspendues hors
    transaction, puis rétablies avant de rendre la connexion au pool.

    Sans effet sous PostgreSQL (la connexion est rendue telle quelle). L'appelant ouvre sa propre
    transaction sur la connexion (ou une session liée : `sessionmaker(bind=connection)`).
    """
    with engine.connect() as connection:
        sqlite = connection.dialect.name == "sqlite"
        if sqlite:
            connection.exec_driver_sql("PRAGMA foreign_keys = OFF")
            connection.commit()
        try:
            yield connection
        finally:
            if sqlite:
                connection.rollback()
                connection.exec_driver_sql("PRAGMA foreign_keys = ON")
                connection.commit()


def assert_sqlite_foreign_keys_suspended(connection: Connection) -> None:
    """Garde-fou des fonctions qui recréent une table SQLite (core/modules/schema.py) : refus net
    plutôt qu'une perte de données silencieuse (voir `sqlite_foreign_keys_suspended`)."""
    if connection.dialect.name == "sqlite" and connection.exec_driver_sql("PRAGMA foreign_keys").scalar():
        raise RuntimeError(
            "Recréer une table SQLite avec les clés étrangères appliquées effacerait les lignes qui la "
            "référencent (ON DELETE CASCADE) : passer par models.base.sqlite_foreign_keys_suspended()."
        )


# Index des clés étrangères (audit d'architecture, BACK-3) : toute colonne `ForeignKey` est indexée
# par défaut. Sans index, chaque lecture « les lignes qui pointent vers X » (relation one2many,
# composition des élèves d'un cours, cascade d'une suppression) parcourt toute la table : 74 ms par
# appel sur `student_class_part_links`, 1 ms avec l'index. Une colonne s'en dispense par un
# `index=False` explicite (ex. les traces d'audit `create_user_id`/`write_user_id`, jamais lues par
# clé) ; `index=True`, `unique=True`, ou une colonne déjà en tête de la clé primaire ou d'un index,
# n'en reçoivent pas d'autre. Nom : la convention de SQLAlchemy (`ix_<table>_<colonne>`, tronqué
# sous PostgreSQL), le même que pour `index=True`. Les bases existantes reçoivent les index manquants
# à leur mise à niveau (core/modules/schema.py, détectés comme un ajout du socle).
_tables_with_fk_indexes: "weakref.WeakSet[Table]" = weakref.WeakSet()


def _leads(column: Column, columns) -> bool:
    columns = list(columns)
    return bool(columns) and columns[0] is column


def _index_foreign_key(table: Table, column: Column) -> None:
    if not column.foreign_keys or column.index is not None or column.unique:
        return
    if _leads(column, table.primary_key.columns):
        return
    if any(_leads(column, index.columns) for index in table.indexes):
        return
    if any(isinstance(constraint, UniqueConstraint) and _leads(column, constraint.columns) for constraint in table.constraints):
        return
    Index(None, column)


@event.listens_for(Table, "after_parent_attach")
def _index_table_foreign_keys(table: Table, _metadata) -> None:
    # Table complète (colonnes, clé primaire, index et contraintes de `__table_args__`).
    for column in table.columns:
        _index_foreign_key(table, column)
    _tables_with_fk_indexes.add(table)


@event.listens_for(Column, "after_parent_attach")
def _index_added_foreign_key(column: Column, table) -> None:
    # Colonne ajoutée à une table déjà complète (extension d'un modèle par un module) ; pendant la
    # construction de la table, c'est l'écouteur ci-dessus qui décide, une fois tout connu.
    if isinstance(table, Table) and table in _tables_with_fk_indexes:
        _index_foreign_key(table, column)


class UnsupportedOperationError(AppError):
    """
    Levée par une opération CRUD volontairement non supportée par un modèle (ex:
    TransientModel.create()/update()/delete() : une ressource virtuelle/calculée ne peut pas être
    créée/modifiée/supprimée directement). Code `UNSUPPORTED_OPERATION` (405, core/errors.py),
    plutôt que le 400 générique réservé aux erreurs de validation métier (ValueError).
    """
    code = UNSUPPORTED_OPERATION


class AccessDeniedError(AppError):
    """
    Levée par le moteur de droits (core/access_control.py) quand l'utilisateur courant
    (db.skolastix_user_id) n'a pas le droit demandé sur un modèle, ou que l'enregistrement visé ne
    satisfait pas le domaine restrictif applicable. Code `ACCESS_DENIED` (403, core/errors.py),
    plutôt que le 400 générique réservé aux erreurs de validation métier (ValueError).
    """
    code = ACCESS_DENIED


def requires_access(operation: str):
    """
    Marque une méthode comme appelable via /api/generic/{resource}/call/{method} ou
    /{resource}/{id}/call/{method} (voir architecture.md, moteur de droits) — `operation` ∈
    {"read", "write", "create", "unlink"}, le droit minimal exigé sur le MODÈLE (pas
    l'enregistrement précis visé) avant d'exécuter la méthode. Nécessaire en plus des contrôles
    déjà dans create()/update()/delete() : certaines méthodes RPC (calcul, export, déclenchement du
    solveur) ne passent par AUCUNE d'elles et échapperaient sinon à tout contrôle. Refus par défaut
    (generic.py) pour toute méthode non décorée.
    """
    def decorator(func):
        func._requires_access = operation
        return func
    return decorator


def constrains(*args):
    """
    Décorateur pour valider des contraintes métier.
    S'exécute lors de la création ou la modification des champs spécifiés.
    """
    def decorator(func):
        func._constrains = set(args)
        return func
    return decorator

def onchange(*args):
    """
    Décorateur pour assister la saisie dynamique dans le frontend.
    S'exécute lorsque l'un des champs spécifiés est modifié dans le formulaire.
    """
    def decorator(func):
        func._onchange = set(args)
        return func
    return decorator

def _active_constraint_methods(cls: type, inactive: frozenset):
    """
    Méthodes `@constrains` de `cls`, chacune prise dans la couche la plus haute de la chaîne des
    classes qui n'appartient pas à un module inactif (voir `CRUDMixin._run_constraints`). Renvoie
    les fonctions elles-mêmes, à lier à l'enregistrement : seules les fonctions sont examinées, et
    jamais les propriétés ni les relations, qu'un `getattr` évaluerait.
    """
    from backend.app.core.modules.activation import class_module

    for name in dir(cls):
        for klass in cls.__mro__:
            if name not in klass.__dict__:
                continue
            if inactive and class_module(klass) in inactive:
                continue
            value = klass.__dict__[name]
            if isinstance(value, types.FunctionType) and hasattr(value, "_constrains"):
                yield name, value
            break


class CRUDMixin:
    # Règles d'unicité du modèle, façon `_sql_constraints` d'Odoo (audit GEN-6 point 2,
    # core/models/unique.py, architecture.md § 5.I) : `[(nom, (colonnes…), N_(message)), …]`. Chacune
    # devient une contrainte en base nommée ; sa violation, une `UniqueViolationError` portant le
    # message traduit. Ne s'hérite pas : lue dans la classe qui a la table.
    _unique: Sequence[tuple[str, tuple[str, ...], str]] = ()

    if TYPE_CHECKING:
        # Ce que les méthodes génériques lisent sur `cls`/`self` sans que le mixin le définisse :
        # posé par SQLAlchemy sur chaque classe mappée (`__table__`, `__tablename__`, `id`, que
        # déclarent `Base` et ses modèles), par `__init_subclass__` ci-dessous (`_fields`,
        # `_extra_fields`) ou à l'exécution (cache, drapeaux des écouteurs before_insert/update/
        # delete). Pour mypy seulement : ce bloc ne s'exécute pas, donc n'ajoute rien aux
        # annotations que lit le déclaratif de SQLAlchemy. Mêmes types que `DeclarativeBase`.
        __table__: ClassVar[FromClause]
        __tablename__: Any
        id: Mapped[int]
        _fields: ClassVar[list[str]]
        _extra_fields: ClassVar[list[str]]
        _required_relation_keys_cache: ClassVar[list[str]]
        _via_crud_mixin_create: bool
        _via_crud_mixin_update: bool
        _via_crud_mixin_delete: bool
        # Actions de l'écran (boutons, impressions, actions groupées), architecture.md § 15.L :
        # des dictionnaires de formes variées, qu'un module complète (`Service.__actions__ + […]`).
        __actions__: ClassVar[list[dict[str, Any]]]

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        # Recherche et assigne automatiquement les champs 'related' du modèle
        cls._fields = [
            name for name, attr in cls.__dict__.items()
            if isinstance(attr, property) and getattr(attr, "_is_related", False)
        ]

        # Découverte automatique des champs calculés exposés à l'API
        exposed_fields = ["display_name"]
        for name, attr in cls.__dict__.items():
            if getattr(attr, "_is_exposed", False):
                exposed_fields.append(name)
            elif isinstance(attr, (property, hybrid_property)):
                if getattr(attr.fget, "_is_exposed", False) or getattr(attr.fset, "_is_exposed", False):
                    exposed_fields.append(name)
        existing = getattr(cls, "_extra_fields", [])
        # Ordre de DÉFINITION, dédoublonné (dict.fromkeys garde la première occurrence) : champs
        # hérités d'abord, puis ceux de la classe dans l'ordre où ils sont écrits. Un `set` rendait
        # cet ordre aléatoire d'un démarrage à l'autre (hachage des chaînes randomisé), donc l'ordre
        # des champs calculés dans le schéma et dans les écrans construits à partir du modèle —
        # voir specs/archive/plan_modularite.md § 7.1.
        cls._extra_fields = list(dict.fromkeys(existing + exposed_fields))

    @property
    def display_name(self) -> str:
        """
        Nom d'usage d'un enregistrement (listes, sélecteurs, messages, confirmations) : son champ
        `name` ; à défaut, les noms des enregistrements auxquels il est **obligatoirement** rattaché,
        dans l'ordre des champs (« Prof Dupont — Mathématiques » pour une discipline d'enseignant,
        « Principal — Annexe » pour un temps de trajet) ; à défaut, son numéro. Un modèle peut le
        redéfinir pour un nom plus juste (voir architecture.md § 15.AN).
        """
        if hasattr(self, "name") and getattr(self, "name") is not None:
            return str(self.name)
        parts = self._required_relation_names()
        if parts:
            return " — ".join(parts)
        return str(getattr(self, "id", "")) if getattr(self, "id", None) is not None else ""

    # Relations que lit `display_name`, en chemins à points (« partition.division ») : le
    # `@api.depends` du `_compute_display_name` d'Odoo. Elles sont préchargées en lot quand on nomme
    # plusieurs enregistrements à la fois (noms des liens d'une liste, core/api/relation_names.py),
    # au lieu d'une requête par enregistrement nommé. À déclarer par un modèle qui redéfinit
    # `display_name` en suivant des relations ; None : déduit par `display_name_depends`.
    _display_name_depends: Optional[tuple] = None

    @classmethod
    def display_name_depends(cls) -> tuple:
        """
        Relations lues par `display_name` (voir `_display_name_depends`). Sans déclaration : aucune
        pour un nom redéfini (il est supposé ne lire que des colonnes) ou pour un modèle qui a un
        champ `name` ; les relations obligatoires sinon, que lit le nom générique.
        """
        declared = getattr(cls, "_display_name_depends", None)
        if declared is not None:
            return tuple(declared)
        if getattr(cls, "display_name", None) is not CRUDMixin.__dict__["display_name"]:
            return ()
        table = getattr(cls, "__table__", None)
        if table is not None and "name" in table.columns:
            return ()
        return tuple(cls._required_relation_keys())

    # Profondeur de calcul des noms d'usage imbriqués (un nom fait de noms d'autres
    # enregistrements, eux-mêmes faits de noms…) : bornée, pour ne jamais tourner en rond.
    _display_name_depth = threading.local()

    @classmethod
    def _required_relation_keys(cls) -> list:
        """Relations many2one obligatoires (clé étrangère non nulle), dans l'ordre des colonnes, hors
        traçabilité (auteur, dernier modificateur). Calculé une fois par modèle."""
        cached = cls.__dict__.get("_required_relation_keys_cache")
        if cached is not None:
            return cached
        keys = []
        try:
            mapper = model_mapper(cls)
            table = cls.__table__
            column_order = list(table.columns.keys())
            found = []
            from sqlalchemy.orm import MANYTOONE
            for rel in mapper.relationships:
                # Un vrai many2one seulement : une relation un-à-un « inverse » (`uselist=False`
                # vers une ligne qui pointe sur nous, ex. `constraint_record`) a pour colonne locale
                # la clé primaire, qui n'est pas un rattachement obligatoire.
                if rel.uselist or rel.direction is not MANYTOONE:
                    continue
                # Une colonne d'une table a toujours une clé ; le filtre ne sert qu'au typage.
                local = [column.key for column in rel.local_columns if column.key is not None]
                if not local or any(name not in table.columns for name in local):
                    continue
                if any(name in ("create_user_id", "write_user_id") for name in local):
                    continue
                if all(not table.columns[name].nullable for name in local):
                    found.append((column_order.index(local[0]), rel.key))
            keys = [key for _, key in sorted(found)]
        except Exception:  # noqa: BLE001 — introspection défensive : aucune relation obligatoire plutôt qu'une erreur
            keys = []
        cls._required_relation_keys_cache = keys
        return keys

    def _required_relation_names(self) -> list:
        depth = getattr(CRUDMixin._display_name_depth, "value", 0)
        if depth >= 2:
            return []
        CRUDMixin._display_name_depth.value = depth + 1
        try:
            parts = []
            for key in type(self)._required_relation_keys():
                related = getattr(self, key, None)
                label = related.display_name if related is not None else ""
                if label and label not in parts:  # « Mathématiques — Mathématiques » : une fois
                    parts.append(label)
            return parts
        finally:
            CRUDMixin._display_name_depth.value = depth

    @requires_access("read")
    def ensure_related_record(self, relation_name: str):
        """
        Garantit que l'objet lié existe et le retourne.
        Surchargeable par les classes enfants (ex: _ensure_constraint_record).

        Appelée à distance via /call/ensure_related_record (voir App.vue::onSelectionChangeGeneric,
        panneaux GenericForm à relationName) — d'où @requires_access("read") : bien qu'un override
        comme _ensure_constraint_record puisse créer la ligne liée si elle n'existe pas encore
        (voir Division._ensure_constraint_record), l'usage réel est uniquement de charger l'onglet
        "Vœux et contraintes" pour AFFICHAGE. Exiger "write" bloquerait à tort tout utilisateur en
        lecture seule (déjà autorisé à voir ce panneau, readOnly étant géré séparément côté
        formulaire) — la sauvegarde effective d'une modification reste, elle, protégée par les
        contrôles d'accès propres à create()/update() sur le modèle lié.
        """
        handler_name = f"_ensure_{relation_name}"
        if hasattr(self, handler_name):
            return getattr(self, handler_name)()
        return getattr(self, relation_name, None)

    @classmethod
    def _coerce_values(cls, vals: dict):
        """Convertit les types basiques (str) en types complexes attendus par l'ORM (Enum Python)."""
        if not hasattr(cls, "__mapper__"):
            return
            
        mapper = model_mapper(cls)
        for key, value in list(vals.items()):
            if key in mapper.columns:
                col = mapper.columns[key]
                if hasattr(col.type, 'enum_class') and col.type.enum_class is not None:
                    if isinstance(value, str):
                        try:
                            vals[key] = col.type.enum_class(value)
                        except ValueError:
                            pass

    @classmethod
    def process_onchange(cls, db: Session, vals: dict, field_name: str) -> dict:
        """
        Traite un événement onchange sur un brouillon (Draft).
        Instancie le modèle en mémoire, applique les valeurs,
        exécute les méthodes @onchange concernées et renvoie les différences.

        L'instance elle-même reste transitoire (jamais `db.add()`-ée : aucune écriture n'est
        possible dessus, cf. les listeners `before_insert`/`before_update`). `db` sert uniquement
        à donner aux méthodes @onchange qui le demandent (paramètre nommé `db`) un accès en
        LECTURE à d'autres enregistrements déjà persistés — nécessaire dès qu'un onchange doit
        résoudre une relation à partir du seul id reçu (ex: lire le `country_id` d'une `RefCity`
        depuis `address_city_id`), impossible sans session : une relation ORM sur une instance
        jamais rattachée à une session ne se charge jamais (elle reste silencieusement vide), tout
        comme dans Odoo un `onchange` a accès à un environnement complet pour la même raison.
        """
        import enum

        local_vals = vals.copy()
        cls._coerce_values(local_vals)

        # Instanciation en mémoire sans base de données
        instance = cls()

        if not hasattr(cls, "__mapper__"):
            return {}

        mapper = model_mapper(cls)

        # Peuplement de l'instance
        for key, value in local_vals.items():
            if key in mapper.columns:
                setattr(instance, key, value)
            else:
                # Injection de relations mock pour les onchange
                for rel in mapper.relationships:
                    possible_keys = [f"{rel.key}_ids", f"{rel.key[:-1]}_ids", f"{rel.key[:-3]}y_ids"]
                    if rel.uselist and key in possible_keys and isinstance(value, list):
                        target_cls = rel.mapper.class_
                        mocks = []
                        for v in value:
                            m = target_cls()
                            m.id = v
                            mocks.append(m)
                        setattr(instance, rel.key, mocks)
                        break

        # Exécuter les méthodes @onchange qui écoutent ce field_name — les paramètres de la
        # méthode sont résolus par NOM (pas juste par position) : un paramètre nommé `db` reçoit
        # la session, tout autre nom (ex: `changed_field`, seul cas historique) reçoit field_name,
        # pour rester compatible avec les méthodes @onchange existantes qui ne demandent pas `db`.
        for attr_name in dir(instance):
            method = getattr(instance, attr_name)
            if callable(method) and hasattr(method, "_onchange"):
                trigger_fields = getattr(method, "_onchange")
                if field_name in trigger_fields:
                    import inspect as py_inspect
                    sig = py_inspect.signature(method)
                    kwargs = {p: (db if p == "db" else field_name) for p in sig.parameters}
                    method(**kwargs)

        # Extraire les différences
        result = {}
        for key in mapper.columns.keys():
            new_val = getattr(instance, key, None)
            if isinstance(new_val, enum.Enum):
                new_val = new_val.value
                
            # Si le champ n'était pas dans vals, ou si sa valeur a changé
            old_val = vals.get(key)
            if key not in vals and new_val is not None:
                result[key] = new_val
            elif key in vals and new_val != old_val:
                result[key] = new_val

        return result

    @staticmethod
    def _apply_owned_collection_commands(db: Session, obj, rel, raw_items: list):
        """
        Traite une collection possédée (relation à `parentField`, voir generic.py — même condition
        `rel.secondary is None`, systématiquement routée ici par create()/update() ci-dessous, y
        compris pour une liste vide ou une liste d'ids "à plat") sous forme de "commandes" à la
        Odoo (widget one2many) : chaque élément est soit un id nu (garder/rattacher tel quel, voir
        plus bas), soit un dict `{id?, **champs}` (id reconnu = mise à jour de cet enfant ; sans id
        = création). Tout enfant actuellement rattaché à `obj` mais absent de la liste soumise est
        supprimé.

        Ce mécanisme remplace l'ancien : une popin dédiée (GenericListModal) qui persistait
        immédiatement chaque création/modification/suppression d'un enfant, indépendamment du
        formulaire parent — deux écrivains distincts sur la même collection, à l'origine d'un bug
        réel (IntegrityError : le formulaire parent, rouvert après une mutation directe de la
        popin, resoumettait un tableau d'ids périmé ; ce module interprétait alors un enfant
        réellement en base mais absent de ce tableau comme "retiré", et tentait de mettre sa FK
        parent à NULL — échec garanti sur une colonne NOT NULL). Avec un seul écrivain (le
        formulaire, via ces commandes), la collection soumise est par construction toujours
        complète et à jour : tout ce qui n'y figure pas a été réellement supprimé par
        l'utilisateur, donc supprimé ici aussi (jamais orphelin avec FK à NULL, qui n'a de toute
        façon aucun sens pour un enfant qui n'existe pas indépendamment de son parent).

        La résolution d'un `id` soumis se fait par une requête GLOBALE (pas restreinte aux enfants
        déjà rattachés à `obj`) — même portée que l'ancien mécanisme "liste d'ids brute" qu'elle
        remplace : un enfant déjà existant mais pas encore rattaché doit pouvoir l'être (ex:
        `Course.rpc_save_composition`, qui crée d'abord chaque enfant isolément — sans `parent_id`
        — puis les rattache tous ici via `update(db, {"children_ids": [c.id for c in children]})`
        ; restreindre au parent courant romprait ce rattachement légitime et créerait à tort un
        doublon vide).
        """
        target_cls = rel.mapper.class_
        fk_attr = CRUDMixin._owned_fk_attr(rel)

        real_ids = list({cmd.get("id") if isinstance(cmd, dict) else cmd for cmd in raw_items
                          if (cmd.get("id") if isinstance(cmd, dict) else cmd) is not None})
        items_by_id = {}
        if real_ids:
            items_by_id = {item.id: item for item in db.execute(select(target_cls).filter(target_cls.id.in_(real_ids))).scalars().all()}

        current_items = getattr(obj, rel.key, None) or []
        kept_ids = set()
        ordered_items = []
        for cmd in raw_items:
            # Un entier nu (compatibilité avec l'ancienne liste d'ids "à plat") vaut "garder/
            # rattacher cette ligne telle quelle" — équivalent à un dict {id: X} sans autre champ.
            if not isinstance(cmd, dict):
                cmd = {"id": cmd}
            cmd_id = cmd.get("id")
            is_existing = isinstance(cmd_id, int) and cmd_id in items_by_id
            # Une ligne renvoyée par la liste intégrée (widget one2many) porte aussi ses champs
            # calculés en lecture seule (ex: MefDivision.computed_student_count, @exposed sans
            # setter : le constructeur planterait). Écartés ici, et eux seuls : les commandes
            # imbriquées de copy_data() (`<relation>_ids` d'un enfant) doivent passer telles quelles.
            # Les champs d'audit (create_date…) aussi : la ligne relue les porte (en texte), le
            # schéma de modification les écarte au premier niveau mais pas dans les lignes d'une
            # liste intégrée — sans quoi « Erreur interne du serveur » (2026-12-31, fenêtre
            # « Détail » d'un service : ses répartitions).
            child_vals = {k: v for k, v in cmd.items()
                          if k != "id" and k not in AUDIT_COLUMNS
                          and not CRUDMixin._is_read_only_computed(target_cls, k)}
            if is_existing:
                child = items_by_id[cmd_id]
                kept_ids.add(cmd_id)
                if fk_attr and getattr(child, fk_attr, None) != obj.id:
                    # Rattachement RÉEL (pas déjà lié à obj) — ex: Course.rpc_save_composition,
                    # qui crée les nouveaux enfants sans FK parent (voir docstring plus haut) puis
                    # les rattache ici par id nu. Sans ceci, cette FK n'était posée que par le
                    # setattr(obj, rel.key, ...) plus bas — une écriture ORM directe sur la
                    # collection qui ne déclenche AUCUNE règle métier de l'enfant (ex: Course ne
                    # synchronisait alors jamais timeslot_id/is_pinned depuis son nouveau parent
                    # tant qu'un solve ne repassait pas dessus — bug constaté). En l'incluant dans
                    # child_vals, le child.update() ci-dessous la traite comme n'importe quel
                    # changement de parent_id, avec toute la synchronisation que ça déclenche déjà
                    # normalement (_sync_vals_from_parent pour Course, ou l'équivalent pour tout
                    # autre modèle utilisant ce même mécanisme générique). Gardé au même niveau
                    # que child_vals plutôt qu'un setattr direct, pour ne jamais dupliquer le
                    # contournement volontaire des before_update (_via_crud_mixin_update).
                    child_vals[fk_attr] = obj.id
                if child_vals:
                    with _owned_row_errors(rel):
                        child.update(db, child_vals)
                ordered_items.append(child)
            else:
                if fk_attr:
                    child_vals[fk_attr] = obj.id
                with _owned_row_errors(rel):
                    ordered_items.append(target_cls.create(db, child_vals))

        for item in current_items:
            if item.id not in kept_ids:
                item.delete(db)

        setattr(obj, rel.key, ordered_items)

    # Duplication (architecture.md § 15.AM, spec FR-023), comme le « Dupliquer » d'Odoo. Un modèle
    # pose `__copyable__ = False` pour qu'on ne puisse jamais le dupliquer SEUL (l'API refuse,
    # l'interface ne propose pas l'action) ; il peut toujours être recopié comme ligne possédée d'un
    # parent qui le déclare (relationship(..., info={"copy": True})).
    __copyable__: bool = True

    @staticmethod
    def _owned_fk_attr(rel) -> Optional[str]:
        """Attribut de l'enfant qui pointe vers le parent, pour une relation possédée (one2many)."""
        target_cls = rel.mapper.class_
        for _local_col, remote_col in rel.local_remote_pairs:
            if remote_col.table is target_cls.__table__:
                return target_cls.__mapper__.get_property_by_column(remote_col).key
        return None

    @staticmethod
    def _is_read_only_computed(cls, key: str) -> bool:
        """Champ calculé exposé (`@exposed`, cls._extra_fields) sans setter, ou champ calculé stocké
        (core/models/stored.py) : jamais écrivable."""
        if is_stored(cls, key):
            return True
        if key not in getattr(cls, "_extra_fields", []):
            return False
        import inspect as py_inspect
        attr = py_inspect.getattr_static(cls, key, None)
        return attr is None or (isinstance(attr, property) and attr.fset is None)

    def copy_data(self, db: Session, default: Optional[dict] = None) -> dict:
        """
        Valeurs de création d'une copie de `self` (pendant de `copy_data()` d'Odoo) — voir
        architecture.md § 15.AM pour les règles. En bref :

        - colonne : recopiée sauf `info={"copy": False}` ; une fonction `info={"copy": f}` reçoit
          `(record, db, field_name)` et rend la valeur (ex. `mark_as_copy`) ; jamais `id`,
          `external_id`, les champs d'audit ni les colonnes `private` ;
        - many2many : mêmes liens, sauf `info={"copy": False}` sur la relation ;
        - one2many possédé : seulement avec `info={"copy": True}`, en commandes de création
          (§ 15.J) issues du `copy_data()` de chaque enfant — donc récursif ;
        - champs calculés et champs liés (`related_field`) : jamais, le modèle les recalcule — et
          un champ lié écrirait dans l'enregistrement cible, c'est-à-dire dans l'original.

        `default` impose des valeurs (clés de colonnes ou `<relation>_ids`) ; la fonction `copy`
        d'un champ fourni ainsi n'est pas appelée.
        """
        import copy as copy_module

        default = dict(default or {})
        cls = type(self)
        mapper = model_mapper(cls)
        vals: dict = {}
        never_copied = {"id", EXTERNAL_ID_COLUMN, *AUDIT_COLUMNS}
        for column in cls.__table__.columns:
            info = column.info or {}
            if column.name in never_copied or info.get("private"):
                continue
            policy = info.get("copy", True)
            if policy is False:
                continue
            key = mapper.get_property_by_column(column).key
            if key in default:
                continue
            if callable(policy):
                vals[key] = policy(self, db, key)
            else:
                vals[key] = copy_module.deepcopy(getattr(self, key))

        for rel in mapper.relationships:
            if not rel.uselist or rel.viewonly:
                continue
            field_name = f"{rel.key}_ids"
            if field_name in default:
                continue
            owned = rel.secondary is None
            if not (rel.info or {}).get("copy", not owned):
                continue
            children = getattr(self, rel.key, None) or []
            if owned:
                fk_attr = self._owned_fk_attr(rel)
                commands = []
                for child in children:
                    child_vals = child.copy_data(db)
                    child_vals.pop(fk_attr, None)
                    commands.append(child_vals)
                vals[field_name] = commands
            else:
                vals[field_name] = [child.id for child in children]

        vals.update(default)
        return vals

    def copy(self, db: Session, default: Optional[dict] = None):
        """
        Crée une copie de `self` et la renvoie (pendant de `copy()` d'Odoo). Passe par `create()` :
        droit de création, `@constrains`, cascades et `create()` surchargés s'appliquent à la copie
        comme à une saisie. Refusée pour un modèle `__copyable__ = False`.
        """
        cls = type(self)
        if not getattr(cls, "__copyable__", True):
            raise UnsupportedOperationError(_("Les éléments de « {tablename} » ne peuvent pas être dupliqués.", tablename=cls.__tablename__))
        return cls.create(db, self.copy_data(db, default))

    @classmethod
    def default_get(cls, db: Session, context: dict) -> dict:
        """
        Point d'extension à surcharger par modèle pour calculer des valeurs par défaut d'un
        NOUVEL enregistrement à partir d'un contexte fourni par l'appelant (ex: la sélection
        courante d'un panneau maître dans un écran maître/détail) — pendant de default_get()
        côté Odoo. Contrairement à @onchange/process_onchange (évaluation en mémoire, sans BDD),
        cette méthode a accès à `db` et peut donc interroger la base. Retourne {} par défaut
        (aucun défaut dynamique) ; le contenu de `context` est un contrat libre entre le frontend
        et le modèle appelé, pas un schéma déclaré.
        """
        return {}

    @classmethod
    def _check_class_access(cls, db: Session, operation: str):
        """
        Vérifie que l'utilisateur courant a le droit `operation` sur ce modèle, SANS enregistrement
        précis à confronter à un domaine (création — voir architecture.md : contrairement à
        Odoo, un domaine restrictif n'est jamais évalué à la création, seul perm_create compte).
        Mode système (db.skolastix_user_id absent) : toujours autorisé.
        """
        user_id = getattr(db, "skolastix_user_id", None)
        if user_id is None:
            return
        from backend.app.core.access_control import access_rows_for, current_user
        user = current_user(db)
        if not access_rows_for(db, cls, user, operation):
            raise AccessDeniedError(_("Droit « {operation} » refusé sur {tablename}.", operation=operation, tablename=cls.__tablename__))

    def _check_instance_access(self, db: Session, operation: str):
        """Pendant instance de _check_class_access, pour update()/delete() : vérifie EN PLUS que
        `self` satisfait le domaine restrictif applicable (voir access_control.access_domain_clause)."""
        user_id = getattr(db, "skolastix_user_id", None)
        if user_id is None:
            return
        from backend.app.core.access_control import access_domain_clause, current_user
        cls = self.__class__
        user = current_user(db)
        has_access, clause = access_domain_clause(db, cls, user, operation)
        if not has_access:
            raise AccessDeniedError(_("Droit « {operation} » refusé sur {tablename}.", operation=operation, tablename=cls.__tablename__))
        if clause is not None:
            exists = db.query(cls.id).filter(cls.id == self.id).filter(clause).first()
            if exists is None:
                raise AccessDeniedError(_("Droit « {operation} » refusé sur cet enregistrement de {tablename}.", operation=operation, tablename=cls.__tablename__))

    @classmethod
    def create(cls, db: Session, vals: dict):
        """
        Méthode de création standard surchargeable avec gestion des related_fields.
        """
        cls._check_class_access(db, "create")
        # Bornes `min`/`max` déclarées des champs écrits, avant toute écriture (core/models/bounds.py).
        check_field_bounds(cls, vals)
        try:
            original_vals_keys = set(vals.keys())
            # 1. Inspecter et extraire les relations de type collection (Many-to-Many / One-to-Many)
            collection_updates = {}
            if hasattr(cls, "__mapper__"):
                mapper = model_mapper(cls)
                for rel in mapper.relationships:
                    if rel.uselist:
                        possible_keys = [f"{rel.key}_ids"]
                        if rel.key.endswith("s"):
                            possible_keys.append(f"{rel.key[:-1]}_ids")
                        if rel.key.endswith("ies"):
                            possible_keys.append(f"{rel.key[:-3]}y_ids")
                        
                        for pk in possible_keys:
                            if pk in vals:
                                ids = vals.pop(pk)
                                if ids is not None:
                                    collection_updates[rel.key] = (rel, ids)
                                break

            # 2. Séparer les champs related des champs locaux
            related_vals: dict[str, dict[str, Any]] = {}
            local_vals = {}
            for k, v in vals.items():
                if k in getattr(cls, "_fields", []):
                    prop = getattr(cls, k)
                    relation_name = prop.relation_name
                    if relation_name not in related_vals:
                        related_vals[relation_name] = {}
                    related_vals[relation_name][k] = v
                elif not is_stored(cls, k):
                    local_vals[k] = v

            # 3. Créer l'enregistrement local principal
            cls._coerce_values(local_vals)
            instance = cls(**local_vals)
            instance._via_crud_mixin_create = True
            db.add(instance)
            db.flush()  # Génère l'ID en base sans commiter (le commit est géré par l'endpoint)

            # 4. Assurer l'existence et mettre à jour les enregistrements liés (voir
            # _write_related_values : droit d'écriture sur la cible contrôlé).
            for relation_name, fields in related_vals.items():
                related_obj = instance.ensure_related_record(relation_name)
                if related_obj:
                    _write_related_values(db, related_obj, {getattr(cls, k).target_field: v for k, v in fields.items()})

            # 5. Mettre à jour les relations collection
            for rel_key, (rel, ids) in collection_updates.items():
                # Une relation possédée (rel.secondary is None, voir generic.py::parentField —
                # même condition, TOUJOURS exposée à l'identique côté schéma) passe systématiquement
                # par les commandes façon Odoo, y compris une liste vide (tout retirer) : le
                # contenu de la liste (dicts, ids nus, ou rien du tout) ne doit pas déterminer le
                # mécanisme utilisé, sans quoi une liste vide retomberait à tort sur le chemin
                # legacy ci-dessous (qui tente de mettre la FK à NULL au lieu de supprimer).
                if rel.secondary is None:
                    cls._apply_owned_collection_commands(db, instance, rel, ids)
                    continue

                target_cls = rel.mapper.class_
                items_by_id = {item.id: item for item in db.execute(select(target_cls).filter(target_cls.id.in_(ids))).scalars().all()}
                ordered_items = [items_by_id[i] for i in ids if i in items_by_id]
                setattr(instance, rel_key, ordered_items)

                # Gestion d'un champ d'ordre sur la table d'association
                order_col_name = rel.info.get("ordered_by") if rel.info else None
                if order_col_name and rel.secondary is not None:
                    db.flush()
                    local_col = next((fk.parent for fk in rel.secondary.foreign_keys if fk.column.table == cls.__table__), None)
                    target_col = next((fk.parent for fk in rel.secondary.foreign_keys if fk.column.table == target_cls.__table__), None)
                    if local_col is not None and target_col is not None and order_col_name in rel.secondary.c:
                        for i, item in enumerate(ordered_items):
                            db.execute(sql_table(rel.secondary).update().where(
                                (local_col == instance.id) &
                                (target_col == item.id)
                            ).values(**{order_col_name: i}))

            db.flush()

            # Autorise les mutations directes faites par les @constrains ci-dessous (ex:
            # compute_name qui fait self.name = ...) — posé AVANT la boucle, pas après : un
            # @constrains qui accède à une relation encore jamais chargée (lazy load) déclenche
            # un autoflush SQLAlchemy qui persisterait alors une mutation antérieure de CETTE
            # même boucle hors de toute protection (voir receive_before_update), symétrique avec
            # update() ci-dessous qui pose ce flag avant sa propre boucle de contraintes.
            instance._via_crud_mixin_update = True

            # 6. Exécuter les contraintes métier (en mode système, voir _run_constraints)
            instance._run_constraints(db, original_vals_keys)

            db.flush()
            instance._reload_after_write(db)
            return instance
        except IntegrityError as e:
            _rollback_unless_nested(db)
            # Règle d'unicité (`_unique`, core/models/unique.py) : son message au lieu de l'erreur brute.
            violation = unique_violation_error(e)
            if violation is None:
                raise
            raise violation from e
        except Exception as e:
            _rollback_unless_nested(db)
            raise e

    @classmethod
    def _apply_domain(cls, query, domain: dict):
        """
        Applique un dict de filtres à une requête SQLAlchemy. Cas particulier : une valeur
        liste/tuple/set sur la clé "id" devient un IN(...) plutôt qu'une égalité — utilisé par
        l'endpoint liste générique pour le filtre ?ids=1,2,3 (voir generic.py, GenericListModal
        et GenericPivot, architecture.md section 15.L), sans quoi ce cas nécessiterait une
        branche dédiée dans generic.py plutôt qu'un simple domain["id"] = [...].
        """
        for key, value in domain.items():
            if not hasattr(cls, key):
                continue
            if key == "id" and isinstance(value, (list, tuple, set)):
                query = query.filter(cls.id.in_(value))
            else:
                query = query.filter(getattr(cls, key) == value)
        return query

    @classmethod
    def _apply_access_read_filter(cls, db: Session, query):
        """
        Filtre de lecture du moteur de droits (voir core/access_control.py, architecture.md) —
        appliqué par read() ET count() pour rester cohérent (une pagination ne doit jamais annoncer
        un total supérieur à ce que read() peut réellement renvoyer). `db.skolastix_user_id`
        absent (drapeau ambiant, posé UNIQUEMENT à la frontière HTTP par current_db_user, voir
        database.py) = mode système, aucun filtrage — tout le code interne (cascades, @constrains,
        seed, solveur) continue de voir l'intégralité des données.
        """
        user_id = getattr(db, "skolastix_user_id", None)
        if user_id is None:
            return query
        from sqlalchemy import false

        from backend.app.core.access_control import access_domain_clause, current_user
        user = current_user(db)
        has_access, clause = access_domain_clause(db, cls, user, "read")
        if not has_access:
            return query.where(false())
        if clause is not None:
            query = query.where(clause)
        return query

    @classmethod
    def parse_order(cls, order: Optional[str]) -> list[tuple[str, bool]]:
        """
        Clés d'un ordre de tri écrit comme le `_order` d'Odoo (`"name, start_date desc"`) :
        liste de couples (champ, décroissant). Chaque clé doit être un champ qui se trie en SQL : une
        colonne du modèle, ou un champ calculé qui a une expression SQL (`field_sql_expression` :
        champ lié, `hybrid_property`, champ stocké, `display_name` d'un modèle nommé par sa colonne `name`). Les
        chemins `relation.champ` ne se trient pas. Un sens autre que `asc`/`desc` ou une clé inconnue
        lève ValueError (400 à travers l'API).
        """
        if not order or not order.strip():
            return []
        columns = set(model_mapper(cls).column_attrs.keys())
        keys: list[tuple[str, bool]] = []
        for part in order.split(","):
            words = part.split()
            if not words:
                raise ValueError(_("Ordre de tri invalide : « {order} ».", order=order))
            key, direction = words[0], (words[1].lower() if len(words) > 1 else "asc")
            if len(words) > 2 or direction not in ("asc", "desc"):
                raise ValueError(_("Ordre de tri invalide : « {order} ».", order=order))
            if key not in columns and field_sql_expression(cls, key) is None:
                raise ValueError(_("Tri impossible sur « {key} » : ce n'est pas une colonne de {tablename}.", key=key, tablename=cls.__tablename__))
            keys.append((key, direction == "desc"))
        return keys

    @classmethod
    def order_clauses(cls, order: Optional[str] = None) -> list:
        """
        Clauses ORDER BY de `order`, ou à défaut de `__default_order__`, l'ordre naturel du modèle
        (le `_order` d'Odoo, ex. `__default_order__ = "name"`), ou à défaut de l'id.

        - Le texte se trie sans tenir compte des accents ni de la casse (collation
          `UNACCENTED_COLLATION`) : « Égypte » avant « Espagne », pas après « Zimbabwe ».
        - Les valeurs vides vont en dernier, dans les deux sens, comme dans les listes de
          l'interface (`utils/fieldExpressions.ts::compareValues`).
        - Un lien (clé étrangère, ou champ lié qui désigne un enregistrement d'une ressource) se trie
          sur le **nom** de l'enregistrement lié, comme le fait la liste du navigateur et comme Odoo
          trie un many2one sur l'ordre de sa cible : voir `name_order_expressions`.
        - L'id départage toujours en dernier : sans lui, deux lignes de même nom pourraient
          changer de place d'une page à l'autre, et un chargement par paquets (`skip`/`limit`)
          sauter ou répéter une ligne.
        """
        keys = cls.parse_order(order) or cls.parse_order(getattr(cls, "__default_order__", None))
        if not any(key == "id" for key, _desc in keys) and "id" in cls.__table__.columns:
            keys.append(("id", False))
        clauses = []
        for key, desc in keys:
            for expression in sort_expressions(cls, key):
                clauses.append((expression.desc() if desc else expression.asc()).nulls_last())
        return clauses

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None, order: Optional[str] = None,
             options: tuple = (), where=None):
        """
        Lit des enregistrements à partir de la base de données.
        Retourne une liste d'instances Python du modèle.

        `order` : ordre demandé (`"name desc, id"`), à la place de l'ordre du modèle — voir
        order_clauses().

        `options` : options de chargement de SQLAlchemy ajoutées à la requête (`selectinload`…),
        ex. les collections que la liste générique va sérialiser.

        `where` : condition SQL en plus de `domain`, ex. un domaine de recherche compilé par
        `access_control.compile_search_domain` (liste générique, `?domain=`).
        """
        query = select(cls)
        if options:
            query = query.options(*options)
        if domain:
            query = cls._apply_domain(query, domain)
        if where is not None:
            query = query.where(where)
        query = cls._apply_access_read_filter(db, query)
        # Tri toujours explicite : sans lui, l'ordre de retour n'est garanti par aucun SGBD (il
        # « semble » suivre l'ordre d'insertion sur SQLite, mais c'est un hasard d'implémentation,
        # pas une garantie — non déterministe sur PostgreSQL).
        order_by = cls.order_clauses(order)
        if order_by:
            query = query.order_by(*order_by)
        if offset is not None:
            query = query.offset(offset)
        if limit is not None:
            query = query.limit(limit)
        return db.execute(query).scalars().all()

    @classmethod
    def browse(cls, db: Session, ids: list):
        """
        Lecture par identifiants explicitement DÉSIGNÉS — pendant de read(), qui répond lui à une
        RECHERCHE. Même moteur de droits, deux comportements, parce que ce sont deux questions
        différentes (même distinction que search()/browse() chez Odoo) :

        - `read()` filtre silencieusement, et c'est correct : sur une recherche, le filtrage EST le
          résultat attendu (« les classes que j'ai le droit de voir ») ;
        - `browse()` refuse dès qu'un seul identifiant demandé manque à l'appel. L'appelant a nommé
          ce qu'il voulait : en recevoir moins sans le savoir produirait un résultat incomplet
          d'apparence complète — un PDF amputé de deux classes, un export tronqué, un traitement
          par lot qui en oublie la moitié. C'est un pire mode de défaillance qu'un refus, parce
          qu'il est indétectable côté appelant.

        Ne dit jamais QUEL identifiant a échoué, ni s'il est inexistant ou hors du domaine de
        l'utilisateur — même politique que le 404 de l'API générique sur un identifiant unique, qui
        refuse déjà de confirmer l'existence d'un enregistrement non lisible.

        Lève `AccessDeniedError` (jamais une exception HTTP : c'est la couche modèle) — la
        traduction en statut HTTP appartient à l'appelant, directement ou via le gestionnaire
        global de `core/error_handlers.py`.

        ⚠️ Repose sur `read()`, donc sur la prise en charge d'un domaine `{"id": [...]}`. Vrai pour
        tout modèle mappé ; pour un `TransientModel`, dépend de son implémentation de `read()`.
        """
        # Dédoublonne en conservant l'ordre : sans ça, browse([1, 1]) échouerait toujours, la
        # comparaison de longueurs ci-dessous portant sur des ensembles de tailles différentes.
        ids = list(dict.fromkeys(ids))
        if not ids:
            return []
        records = cls.read(db, domain={"id": ids})
        if len(records) != len(ids):
            raise AccessDeniedError(
                _("Certains enregistrements demandés de {tablename} sont inaccessibles ou n'existent plus.", tablename=cls.__tablename__)
            )
        # Ordre DEMANDÉ, pas __default_order__ : sur un lot désigné (imprimer les classes dans
        # l'ordre coché), c'est l'ordre de l'appelant qui fait foi. Même comportement qu'Odoo.
        by_id = {record.id: record for record in records}
        return [by_id[identifier] for identifier in ids]

    @classmethod
    def count(cls, db: Session, domain: Optional[dict] = None, where=None) -> int:
        """
        Pendant de read() pour le total non paginé (utilisé par l'endpoint liste générique). Une
        méthode dédiée plutôt qu'un simple len(read(...)) : éviter de charger tous les
        enregistrements juste pour les compter. `where` : comme pour read().
        """
        query = select(func.count()).select_from(cls)
        if domain:
            query = cls._apply_domain(query, domain)
        if where is not None:
            query = query.where(where)
        query = cls._apply_access_read_filter(db, query)
        return db.scalar(query)

    @classmethod
    def _related_accepts_null(cls, key: str) -> bool:
        """
        Un None reçu pour ce champ lié vide-t-il sa cible ? Oui s'il est modifiable (pas
        `readOnly`) et recopie une colonne nullable — exactement la règle d'une colonne ordinaire
        (ex. une contrainte d'enseignant effacée dans sa fiche, Teacher.max_worked_am_per_week).
        Cible inconnue (voir related_field.target_column) : None ignoré, comme avant.
        """
        descriptor = getattr(cls, key, None)
        if not isinstance(descriptor, related_field) or (descriptor.info or {}).get("readOnly") is True:
            return False
        column = descriptor.target_column(cls)
        return column is not None and column.nullable

    @classmethod
    def clean_payload(cls, payload_dict: dict, allow_null: bool = False) -> dict:
        """
        Filtre et type-cast un payload brut (JSON) vers des valeurs Python acceptées par create()/
        update() : ne garde que les clés qui correspondent à une vraie colonne, un champ dérivé
        (_fields) ou une relation collection (_ids), et convertit les dates/datetimes ISO en
        objets Python. Déplacé depuis generic.py (module-level clean_payload()) pour que
        TransientModel puisse fournir sa propre version triviale (aucun typage SQL à faire) sans
        que l'endpoint générique ait besoin de savoir de quel type de modèle il s'agit.

        allow_null : par défaut (create, et tout appel qui ne le précise pas), une valeur None est
        systématiquement ignorée — utile en création pour laisser les defaults SQL s'appliquer.
        make_update_endpoint passe allow_null=True : les éditeurs inline renvoient l'enregistrement
        complet, donc un champ que l'utilisateur vient d'effacer arrive à None dans ce payload — le
        filtrer silencieusement rendait le bouton "×" inopérant (voir architecture.md). On ne
        laisse passer le None que pour une vraie colonne SQL, ou pour un champ lié modifiable qui
        recopie une colonne nullable (voir _related_accepts_null) — jamais pour une relation _ids,
        où « null » ne veut pas dire « vider la liste » ; une colonne NOT NULL
        remontera alors une erreur explicite d'intégrité au lieu d'un silence trompeur — le
        frontend ne doit de toute façon jamais proposer d'effacer un champ non-nullable (voir
        `nullable` exposé par generic.py::make_pydantic_model).
        """
        cleaned: dict[str, Any] = {}
        # `external_id` : jamais accepté d'un payload générique (seuls l'import et le chargeur des
        # données de modules le fixent, voir Base.external_id).
        # Un champ calculé stocké (core/models/stored.py) est une colonne, mais jamais une entrée.
        valid_keys = [c.name for c in cls.__table__.columns if c.name not in ("id", EXTERNAL_ID_COLUMN) and not is_stored(cls, c.name)]
        # Nom trompeur historique (ce n'est PAS cls._extra_fields, où vivent les champs @exposed
        # calculés à la demande comme Course.student_ids) — ce sont uniquement les related_field
        # (property _is_related, ex: Service.division_id). L'exclusion de cls._extra_fields d'un
        # payload d'écriture est VOULUE : un champ @exposed est calculé, jamais éditable, et pour
        # celui qui n'a pas de setter, le laisser passer jusqu'à CRUDMixin.update()/create() ferait
        # planter setattr()/le constructeur avec une erreur brute (bug réel constaté avec
        # Course.student_ids réémis tel quel par un formulaire qui renvoyait l'enregistrement
        # complet). Ne jamais élargir cette liste à cls._extra_fields sans garder ce filtrage.
        related_fields = getattr(cls, "_fields", [])

        relationship_keys = []
        from sqlalchemy.orm import Mapper
        if hasattr(cls, "__mapper__") and isinstance(cls.__mapper__, Mapper):
            for rel in cls.__mapper__.relationships:
                if rel.uselist:
                    field_name = f"{rel.key}_ids"
                    if rel.key.endswith("s"):
                        field_name = f"{rel.key[:-1]}_ids"
                    elif rel.key.endswith("ies"):
                        field_name = f"{rel.key[:-3]}y_ids"
                    relationship_keys.append(field_name)

        all_keys = valid_keys + related_fields + relationship_keys
        for k, v in payload_dict.items():
            if k not in all_keys:
                continue
            if v is None:
                if allow_null and (k in valid_keys or (k in related_fields and cls._related_accepts_null(k))):
                    cleaned[k] = None
                continue
            if k in related_fields or k in relationship_keys:
                cleaned[k] = v
                continue
            column_type = cls.__table__.columns[k].type
            if str(column_type) == "DATE" and v:
                cleaned[k] = date.fromisoformat(v) if isinstance(v, str) else v
            elif str(column_type) == "DATETIME" and v:
                cleaned[k] = datetime.fromisoformat(v) if isinstance(v, str) else v
            else:
                cleaned[k] = v
        return cleaned


    def update(self, db: Session, vals: dict):
        """
        Méthode de mise à jour standard surchargeable avec gestion des related_fields.
        """
        self._check_instance_access(db, "write")
        # Bornes des champs écrits dont la valeur change (core/models/bounds.py) : une valeur
        # ancienne hors bornes n'empêche pas de modifier un autre champ de la ligne.
        check_field_bounds(type(self), vals, self)
        try:
            original_vals_keys = set(vals.keys())
            # 1. Inspecter et extraire les relations de type collection (Many-to-Many / One-to-Many)
            collection_updates = {}
            if hasattr(self, "__mapper__"):
                mapper = model_mapper(self.__class__)
                for rel in mapper.relationships:
                    if rel.uselist:
                        possible_keys = [f"{rel.key}_ids"]
                        if rel.key.endswith("s"):
                            possible_keys.append(f"{rel.key[:-1]}_ids")
                        if rel.key.endswith("ies"):
                            possible_keys.append(f"{rel.key[:-3]}y_ids")
                        
                        for pk in possible_keys:
                            if pk in vals:
                                ids = vals.pop(pk)
                                if ids is not None:
                                    collection_updates[rel.key] = (rel, ids)
                                break

            # 2. Séparer les champs related des champs locaux
            related_vals: dict[str, dict[str, Any]] = {}
            local_vals = {}
            for k, v in vals.items():
                if k in getattr(self, "_fields", []):
                    prop = getattr(self.__class__, k)
                    relation_name = prop.relation_name
                    if relation_name not in related_vals:
                        related_vals[relation_name] = {}
                    related_vals[relation_name][k] = v
                elif not is_stored(type(self), k):
                    local_vals[k] = v

            # 3. Mettre à jour l'enregistrement principal
            self._via_crud_mixin_update = True
            self.__class__._coerce_values(local_vals)
            for key, value in local_vals.items():
                # Un champ @exposed calculé (property sans fset, ex: Course.student_ids) ne doit
                # jamais être appliqué même s'il apparaît dans vals — clean_payload() l'exclut déjà
                # normalement (voir son commentaire), mais cette méthode peut aussi être appelée
                # directement avec un dict qui n'est jamais passé par clean_payload (scripts, code
                # métier interne). Sans ce garde-fou, setattr() plante avec une AttributeError brute
                # ("property 'X' of 'Y' object has no setter") au lieu d'être ignoré proprement —
                # bug réel constaté avec Course.student_ids (voir architecture.md, moteur générique).
                attr = getattr(type(self), key, None)
                if isinstance(attr, property) and attr.fset is None:
                    continue
                if hasattr(self, key):
                    setattr(self, key, value)

            # 4. Assurer l'existence et mettre à jour les enregistrements liés (voir create()).
            for relation_name, fields in related_vals.items():
                related_obj = self.ensure_related_record(relation_name)
                if related_obj:
                    _write_related_values(db, related_obj, {getattr(self.__class__, k).target_field: v for k, v in fields.items()})

            # 5. Mettre à jour les relations collection
            for rel_key, (rel, ids) in collection_updates.items():
                # Une relation possédée (rel.secondary is None, voir generic.py::parentField —
                # même condition, TOUJOURS exposée à l'identique côté schéma) passe systématiquement
                # par les commandes façon Odoo, y compris une liste vide (tout retirer) : le
                # contenu de la liste (dicts, ids nus, ou rien du tout) ne doit pas déterminer le
                # mécanisme utilisé, sans quoi une liste vide retomberait à tort sur le chemin
                # legacy ci-dessous (qui tentait de mettre la FK à NULL au lieu de supprimer — bug
                # d'origine, voir _apply_owned_collection_commands).
                if rel.secondary is None:
                    self._apply_owned_collection_commands(db, self, rel, ids)
                    continue

                # Chemin restant : un vrai many-to-many (rel.secondary is not None, ex:
                # Service.teachers) — ses enregistrements existent indépendamment du parent, une
                # simple liste d'ids à rattacher/détacher, jamais de create/update/delete implicite.
                target_cls = rel.mapper.class_
                items_by_id = {item.id: item for item in db.execute(select(target_cls).filter(target_cls.id.in_(ids))).scalars().all()}
                ordered_items = [items_by_id[i] for i in ids if i in items_by_id]
                setattr(self, rel_key, ordered_items)

                # Gestion d'un champ d'ordre sur la table d'association
                order_col_name = rel.info.get("ordered_by") if rel.info else None
                if order_col_name and rel.secondary is not None:
                    db.flush()
                    local_col = next((fk.parent for fk in rel.secondary.foreign_keys if fk.column.table == self.__class__.__table__), None)
                    target_col = next((fk.parent for fk in rel.secondary.foreign_keys if fk.column.table == target_cls.__table__), None)
                    if local_col is not None and target_col is not None and order_col_name in rel.secondary.c:
                        for i, item in enumerate(ordered_items):
                            db.execute(sql_table(rel.secondary).update().where(
                                (local_col == self.id) &
                                (target_col == item.id)
                            ).values(**{order_col_name: i}))

            db.flush()  # Flush sans commit : le commit est géré par l'endpoint

            # 6. Exécuter les contraintes métier (en mode système, voir _run_constraints)
            self._run_constraints(db, original_vals_keys)

            db.flush()
            self._reload_after_write(db)
            return self
        except IntegrityError as e:
            _rollback_unless_nested(db)
            # Règle d'unicité (`_unique`, core/models/unique.py) : son message au lieu de l'erreur brute.
            violation = unique_violation_error(e)
            if violation is None:
                raise
            raise violation from e
        except Exception as e:
            _rollback_unless_nested(db)
            raise e

    def _run_constraints(self, db: Session, changed_keys: set):
        """
        Exécute les méthodes `@constrains` concernées par `changed_keys`, dans l'ordre alphabétique
        (celui de `dir()`, dont dépendent certaines cascades), **en mode système** (`sudo`, voir
        core/system_mode.py) : un contrôle d'intégrité doit voir les lignes cachées à
        l'utilisateur — sans quoi un chevauchement avec un cours qu'il ne voit pas passerait sans
        un mot — et une cascade écrit ce que la règle métier exige, pas ce que l'utilisateur aurait
        le droit d'écrire lui-même. Pour un utilisateur restreint, les contrôles tournent sur la
        copie de l'enregistrement dans la seconde session ; sinon sur l'enregistrement lui-même,
        utilisateur suspendu le temps de la boucle.

        Les contrôles d'un module **désactivé dans cette base** ne s'exécutent pas (audit
        d'architecture, MOD-1) : une méthode est cherchée couche par couche dans la chaîne des
        classes, et une couche ajoutée par un module inactif est sautée — la définition du dessous,
        s'il y en a une, reprend sa place, comme pour `activation.active_attribute`. Sans cela,
        désactiver `base_school_french` interdisait encore de créer un établissement sans code UAI,
        champ pourtant retiré des écrans.
        """
        from backend.app.core.modules.activation import inactive_modules
        from backend.app.core.system_mode import sudo, system_copy

        inactive = inactive_modules(db)
        with sudo(db) as sdb:  # mode système délibéré : contrôles d'intégrité et cascades
            target = system_copy(sdb, self)
            target._via_crud_mixin_update = True
            for attr_name, function in _active_constraint_methods(type(target), inactive):
                constrained_fields = getattr(function, "_constrains")
                if not constrained_fields or any(f in changed_keys for f in constrained_fields):
                    function.__get__(target, type(target))(sdb)

    def _reload_after_write(self, db: Session):
        """
        Relit l'enregistrement qu'on vient d'écrire (valeurs par défaut du serveur, champs calculés
        par les contraintes). Pour un utilisateur restreint, la relecture est système : celui qui
        vient d'écrire un enregistrement en connaît le contenu, même si son domaine de lecture ne
        le couvre pas — sans quoi `refresh()` échouerait sur un enregistrement créé hors de ce
        domaine.
        """
        from backend.app.core.system_mode import SYSTEM_READ, is_restricted

        if not is_restricted(db):
            db.refresh(self)
            return
        cls = type(self)
        db.expire(self)
        db.execute(
            select(cls).where(cls.id == self.id).execution_options(populate_existing=True, **{SYSTEM_READ: True})
        ).first()

    def _cascade_delete_dependents(self, db: Session):
        """
        Avant la suppression, traite explicitement CHAQUE ligne d'une autre table qui référence
        self via une clé étrangère — en se basant uniquement sur le schéma (ForeignKey.ondelete),
        systématiquement déclaré sur chaque FK de ce projet, et PAS sur une éventuelle
        relationship() ORM déclarée. Une relation qu'on aurait oublié de déclarer côté ORM (c'est
        exactement ce qui manquait pour MefDivision -> Service avant ce correctif) est donc
        protégée exactement comme les autres, sans configuration à ajouter au cas par cas.

        - ondelete="CASCADE"  : l'enfant est supprimé via son propre .delete() — cascade réelle,
          récursive (chaque enfant traite à son tour ses propres dépendants).
        - ondelete="SET NULL" : l'enfant SURVIT, mais sa FK est mise à NULL via un vrai .update(),
          ce qui revalide ses @constrains() — si ça viole un invariant métier (ex: Service exige
          exactement un de mef_division_id/group_id), l'update() lève une erreur et annule toute
          la suppression, plutôt que de corrompre silencieusement les données.
        - "RESTRICT"/"NO ACTION"/None : si au moins une ligne référence encore self, lève une
          ValueError explicite AVANT toute tentative SQL — plutôt que de laisser la BDD renvoyer
          une IntegrityError brute (message technique Postgres/SQLite) remontée telle quelle par
          l'endpoint générique. Prolongement du même principe piloté par le schéma : aucun code à
          écrire par modèle pour qu'une suppression bloquée par une FK RESTRICT (ex: un ref_ara
          encore utilisé par un teacher_ara) produise un message métier clair.
        - Tables sans classe mappée (tables d'association pures type service_teachers) : ignorées
          — aucune logique métier n'est portée par une ligne d'association, le ondelete=CASCADE de
          la table suffit.
        """
        if not hasattr(self, "__mapper__"):
            return
        from sqlalchemy.orm import class_mapper

        table = self.__class__.__table__
        table_to_class = {m.local_table: m.class_ for m in Base.registry.mappers}

        for other_table in Base.metadata.tables.values():
            for fk in other_table.foreign_keys:
                if fk.column.table is not table:
                    continue
                child_cls = table_to_class.get(other_table)
                if child_cls is None:
                    continue  # table d'association pure (secondary=) : pas de logique métier à protéger
                fk_attr = class_mapper(child_cls).get_property_by_column(fk.parent).key
                if fk.ondelete in ("CASCADE", "SET NULL"):
                    children = db.query(child_cls).filter(getattr(child_cls, fk_attr) == self.id).all()
                    for child in children:
                        if fk.ondelete == "CASCADE":
                            if not getattr(child, '_via_crud_mixin_delete', False):
                                child.delete(db)
                        else:
                            child.update(db, {fk_attr: None})
                elif db.query(child_cls).filter(getattr(child_cls, fk_attr) == self.id).first():
                    raise ValueError(_("Impossible de supprimer : au moins un enregistrement dans « {name} » y fait encore référence.", name=other_table.name))

    def delete_confirmations(self, db: Session, **kwargs) -> Optional[dict]:
        """
        Confirmation à la suppression (architecture.md, « Confirmation à l'enregistrement ») : un
        module dont la suppression de cet enregistrement entraîne des effets ailleurs (des cours
        retirés de la grille, par exemple) les annonce ici, au format de `save_confirmations` —
        `{"title", "message", "items": [{"key", "label", "detail", "choices"}], "confirmLabel",
        "danger"}`. L'appel générique de suppression répond alors 409 `confirmation_required`
        tant que l'utilisateur n'a pas confirmé ; l'effet lui-même est appliqué par `delete()`,
        dans la même transaction que la suppression (audit d'architecture, SEP-4). Une surcharge
        complète le résultat de `super()` (`merge_confirmations`). None : rien à confirmer.
        """
        return None

    def delete(self, db: Session):
        """
        Marque l'objet pour suppression. Le commit est géré par l'endpoint.
        """
        self._check_instance_access(db, "unlink")
        self._via_crud_mixin_delete = True
        from backend.app.core.system_mode import sudo, system_copy

        # Dépendants traités en mode système : la cascade suit le schéma (ondelete), pas les
        # droits de l'utilisateur sur chaque table dépendante — ni ce qu'il peut en voir.
        with sudo(db) as sdb:  # mode système délibéré : cascade de suppression pilotée par le schéma
            target = system_copy(sdb, self)
            target._via_crud_mixin_delete = True
            target._cascade_delete_dependents(sdb)
        try:
            db.delete(self)
            db.flush()
            return True
        except Exception as e:
            _rollback_unless_nested(db)
            raise e

def merge_confirmations(*specs: Optional[dict]) -> Optional[dict]:
    """
    Fusionne des demandes de confirmation (`save_confirmations`, `delete_confirmations`) : titre,
    message et bouton de la première qui en a, effets mis bout à bout sans doublon (même `key`).
    None si aucune n'annonce d'effet.
    """
    merged: Optional[dict] = None
    seen: set = set()
    for spec in specs:
        if not spec or not spec.get("items"):
            continue
        if merged is None:
            merged = {key: value for key, value in spec.items() if key != "items"}
            merged["items"] = []
        for item in spec["items"]:
            if item.get("key") not in seen:
                seen.add(item.get("key"))
                merged["items"].append(item)
    return merged


def _rollback_unless_nested(db: Session) -> None:
    """
    Annule la transaction après une erreur d'écriture — sauf à l'intérieur d'un point de sauvegarde
    (`db.begin_nested()`) : l'appelant qui l'a ouvert décide de ce qu'il annule. `Session.rollback()`
    annulerait toute la transaction, savepoints compris ; l'import générique, qui isole chaque
    enregistrement dans un savepoint pour relever toutes les erreurs d'un fichier (architecture.md
    § 29), perdrait sinon les lignes déjà traitées à la première erreur.
    """
    if not db.in_nested_transaction():
        db.rollback()


def _new_external_id(context) -> str:
    """
    Identifiant externe attribué à la création (`__auto__.<table>_<12 caractères aléatoires>`) — voir
    Base.external_id. La partie aléatoire évite qu'un même identifiant désigne deux enregistrements
    différents dans deux bases (export d'une base réimporté dans une autre).
    """
    import secrets

    table = context.current_column.table.name if context is not None else "record"
    return f"{AUTO_EXTERNAL_ID_PREFIX}{table}_{secrets.token_hex(6)}"


# Base déclarative commune pour tous les modèles SQLAlchemy
# Champs d'audit portés par TOUS les modèles (voir Base ci-dessous) — même rôle qu'`id` du point de
# vue des vues génériques : présents partout, jamais affichés d'office, affichables si la
# configuration de la vue les nomme explicitement (voir generic.py::TECHNICAL_COLUMNS et
# App.vue::TECHNICAL_FIELD_KEYS, qui doivent rester alignés sur cette liste).
AUDIT_COLUMNS = ("create_user_id", "write_user_id", "create_date", "write_date")
# Identifiant externe (voir Base.external_id) : même statut que les champs d'audit pour l'API générique
# (lisible, jamais accepté en entrée, masqué d'office dans les écrans).
EXTERNAL_ID_COLUMN = "external_id"


def mark_as_copy(record, db: Session, field_name: str):
    """
    Valeur d'un code ou d'un nom unique pour une copie (`info={"copy": mark_as_copy}`, pendant de
    `copy=mark_as_copy(...)` d'Odoo, architecture.md § 15.AM) : « X (copie) », puis « X (copie 2) »,
    « X (copie 3) »… — la première valeur libre. Cherchée en mode système : un doublon avec une
    ligne que l'utilisateur ne voit pas serait refusé quand même par la contrainte d'unicité.
    Raccourcie pour tenir dans la longueur de la colonne (PostgreSQL refuse un dépassement) ; une
    colonne de moins de 16 caractères prend le suffixe compact « -2 », « -3 »…
    """
    from backend.app.core.system_mode import sudo

    value = getattr(record, field_name)
    if value is None or value == "":
        return value
    cls = type(record)
    column = cls.__mapper__.attrs[field_name].columns[0]
    max_length = getattr(column.type, "length", None)
    compact = bool(max_length and max_length < 16)
    base = str(value)
    # Mode système délibéré et étroit : savoir si une valeur est déjà prise, toutes lignes
    # confondues (la contrainte d'unicité, elle, voit tout) ; seul un booléen en sort.
    with sudo(db) as sdb:
        for number in range(1, 1000):
            if compact:
                suffix = f"-{number + 1}"
            elif number == 1:
                # Espace hors du texte traduisible : le relevé des catalogues écarte un texte qui
                # commence ou finit par une espace (core/i18n/extract.py).
                suffix = " " + _("(copie)")
            else:
                suffix = " " + _("(copie {number})", number=number)
            stem = base[: max(0, max_length - len(suffix))] if max_length else base
            candidate = f"{stem}{suffix}"
            if sdb.query(column).filter(column == candidate).first() is None:
                return candidate
    raise ValueError(_("Impossible de trouver une valeur libre pour la copie de « {value} ».", value=base))
AUTO_EXTERNAL_ID_PREFIX = "__auto__."


class Base(DeclarativeBase, CRUDMixin):
    """
    Base déclarative de tous les modèles persistants — et, depuis le lot « champs d'audit »,
    porteuse de quatre colonnes communes à TOUTES les tables (façon Odoo : `create_uid`,
    `write_uid`, `create_date`, `write_date`).

    Déclarées ici plutôt que recopiées dans chacun des ~56 modèles : SQLAlchemy applique à chaque
    classe mappée les `declared_attr` portés par sa base déclarative (« augmenting the base »), en
    reconstruisant une colonne distincte par table — indispensable pour une `ForeignKey`, qui ne
    peut pas être partagée entre plusieurs tables.

    Elles ne sont JAMAIS renseignées par l'appelant : `stamp_audit_fields` (plus bas, sur
    l'événement `before_flush`) les écrase à chaque écriture, et l'API générique ne les accepte pas
    en entrée (voir generic.py). C'est ce qui en fait une trace fiable plutôt qu'une valeur
    déclarative de plus.
    """

    def __init_subclass__(cls, **kwargs):
        # Champs binaires (core/images.py, audit FRONT-7) : colonne chargée à la demande, et pour
        # une image, ses colonnes compagnes (vignette, empreinte) — posées AVANT la mise en
        # correspondance déclarative (`DeclarativeBase.__init_subclass__`), qui les mappe comme
        # toute autre colonne du modèle.
        for name, value in list(cls.__dict__.items()):
            for companion_name, companion in binary_field_companions(name, value).items():
                setattr(cls, companion_name, companion)
        # Champs calculés stockés (`@exposed(store=True)`, core/models/stored.py) : la propriété
        # devient une colonne, mappée comme les autres.
        declare_stored_fields(cls)
        # Règles d'unicité (`_unique`, core/models/unique.py) : contraintes ajoutées au
        # `__table_args__` avant la construction de la table, inscrites une fois la table construite.
        add_unique_table_args(cls)
        super().__init_subclass__(**kwargs)
        if "__table__" in cls.__dict__:
            register_unique_rules(cls)

    @declared_attr
    def create_user_id(cls) -> Mapped[Optional[int]]:
        # ondelete="SET NULL" : la suppression d'un compte ne doit ni être bloquée par les traces
        # qu'il a laissées (RESTRICT rendrait indélébile tout utilisateur ayant créé une ligne), ni
        # emporter les données qu'il a créées (CASCADE serait catastrophique). Nullable pour la
        # même raison, et parce qu'une écriture en mode système (import, seed, tâche de fond) n'a
        # légitimement aucun utilisateur à désigner.
        return mapped_column(
            ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
            # Pas d'index (exception à BACK-3, voir `_index_foreign_key`) : deux index de plus sur
            # chaque table, mis à jour à chaque écriture, pour une trace jamais lue par clé ; seule
            # la suppression d'un compte, rare, parcourt les tables pour les remettre à NULL.
            index=False,
            info={"label": N_("Créé par"), "readOnly": True},
        )

    @declared_attr
    def write_user_id(cls) -> Mapped[Optional[int]]:
        return mapped_column(
            ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=False,
            info={"label": N_("Dernière modification par"), "readOnly": True},
        )

    @declared_attr
    def create_date(cls) -> Mapped[Optional[datetime]]:
        return mapped_column(DateTime, nullable=True, info={"label": N_("Créé le"), "readOnly": True})

    @declared_attr
    def write_date(cls) -> Mapped[Optional[datetime]]:
        return mapped_column(
            DateTime, nullable=True, info={"label": N_("Dernière modification le"), "readOnly": True},
        )

    @declared_attr
    def external_id(cls) -> Mapped[Optional[str]]:
        """
        Identifiant externe, façon Odoo (architecture.md § 29.H) : stable d'une base à l'autre,
        c'est ce qui permet de réimporter un fichier sans doublon, et de resynchroniser des données
        venues d'un autre logiciel (`logiciel_x.prof_1234`). Une colonne par table plutôt qu'une table
        de correspondances : la suppression est automatique, la recherche se fait sur la table du
        modèle ; on renonce à plusieurs identifiants par enregistrement.

        Attribué dès la création (`_new_external_id`) : l'export ne fait que lire. Nullable en base
        pour pouvoir être ajouté aux tables existantes (`core/modules/schema.py`) ; les lignes créées
        sans passer par l'ORM (insertions SQL brutes) sont complétées par
        `data_exchange.external_ids.backfill_external_ids`. Unique dans la table.
        """
        return mapped_column(
            String(255), nullable=True, unique=True, default=_new_external_id,
            info={"label": N_("Identifiant externe"), "readOnly": True},
        )

def exposed(attr=None, *, info=None, depends=None, batch=None, store=False, depends_models=None,
            search=None, search_operators=None):
    """
    Décorateur pour exposer un champ virtuel (@property ou @hybrid_property) dans la
    sérialisation automatique du CRUDMixin / API générique. Utilisable nu (@exposed) ou avec
    métadonnées explicites (@exposed(info={"type": "duration", ...})) — même convention que
    Column(info=...)/related_field(info=...), lue par generic.py via le même mécanisme de
    passthrough générique déjà en place pour les champs virtuels (descriptor.info, voir
    make_pydantic_model, branche _extra_fields) : aucun changement requis côté generic.py.

    Règle (audit d'architecture BACK-2, architecture.md § 5.H) : **une propriété exposée ne fait
    pas de requête**. Elle lit des relations, que SQLAlchemy garde en mémoire et charge en lot, ou
    elle passe par une méthode « par lot ». Deux déclarations le permettent :

    - `depends=("courses.children", "courses.periods")` : chemins des relations que la propriété
      lit (le `@api.depends` d'Odoo). Une liste les charge en lot pour toute la page
      (`selectinload`), avant de sérialiser ; la propriété ne déclenche plus aucun chargement.
    - `batch="_compute_rosters"` : nom d'une méthode de CLASSE `(cls, db, records, fields)` qui
      calcule le champ pour TOUTES les lignes d'une page et renvoie `{champ: {id: valeur}}` (une
      même méthode peut servir plusieurs champs, calculés à partir du même résultat : `fields` dit
      lesquels sont demandés). La sérialisation l'appelle une fois par page ; la propriété, elle,
      l'appelle pour son seul enregistrement (`batch_value`).

    Recherche au serveur (audit SEP-5 temps 2, architecture.md § 5.I) : un champ calculé ne se
    trie, ne se filtre et ne se regroupe au serveur que s'il a une expression SQL. Deux façons d'en
    avoir une, **sans jamais écrire le calcul deux fois** (décision du 2026-12-30) :

    - une `hybrid_property` dont le corps vaut en Python comme en SQL (arithmétique sur les colonnes
      de la ligne ; `zero_if_null` pour une valeur vide) ;
    - `store=True` : un champ calculé **stocké**, le `store=True` d'Odoo (core/models/stored.py).
      La propriété devient une colonne de la table, du type de son annotation de retour ; sa
      valeur, calculée par la propriété (ou par la méthode `batch`), est réécrite chaque fois
      qu'une écriture de l'ORM touche une de ses dépendances : `depends` (chemins pointés de
      relations, terminés au besoin par une colonne : `courses.duration_minutes`) et
      `depends_models` (noms de classes de modèles dont toute écriture recalcule tous les
      enregistrements, pour une dépendance qui n'est pas un chemin : réglages de la grille…).

    Un champ qui ne peut être ni l'un ni l'autre (il dépend du jour, de tout l'emploi du temps…)
    peut encore être **filtrable** : `search="_search_x"`, le `search=` d'Odoo
    (core/models/computed_search.py, architecture.md § 5.I point 6). Méthode de CLASSE
    `(cls, db, operator, value)` qui calcule en Python, par lot, les enregistrements qui vérifient
    la condition et rend leurs identifiants (ou un domaine) ; le domaine de recherche la remplace
    par `id in (…)`. Ni triable, ni regroupable, ni agrégeable. `search_operators` : les opérateurs
    acceptés (par défaut les comparaisons, `computed_search.DEFAULT_SEARCH_OPERATORS`) ; tout
    autre est refusé (400).
    """
    meta = {
        "depends": tuple(depends or ()), "batch": batch, "store": bool(store),
        "depends_models": tuple(depends_models or ()), "search": search,
        "search_operators": tuple(search_operators) if search_operators is not None else None,
    }
    if store and depends is None and depends_models is None:
        raise TypeError("@exposed(store=True) : déclarer `depends` (ou `depends_models`) — sans eux, rien ne recalculerait le champ.")
    if search is not None and store:
        raise TypeError("@exposed(search=…) : un champ stocké se filtre déjà comme une colonne.")
    if search_operators is not None and search is None:
        raise TypeError("@exposed(search_operators=…) sans `search` : aucune méthode de recherche à qui les appliquer.")
    if attr is not None:
        return _exposed_impl(attr, info, meta)

    def decorator(inner_attr):
        return _exposed_impl(inner_attr, info, meta)
    return decorator


_META_KEYS = ("depends", "batch", "store", "depends_models", "search", "search_operators")


def _exposed_impl(attr, info, meta=None):
    from sqlalchemy.ext.hybrid import hybrid_property

    meta = meta or {"depends": (), "batch": None, "store": False, "depends_models": (), "search": None, "search_operators": None}

    def put_meta(target):
        for key in _META_KEYS:
            setattr(target, key, meta[key])

    # 1. Si c'est un property natif (qui n'autorise pas les attributs dynamiques en C)
    if isinstance(attr, property) and not type(attr).__name__.endswith("exposed_property"):
        class custom_exposed_property(property):
            _is_exposed = True
        result = custom_exposed_property(attr.fget, attr.fset, attr.fdel, attr.__doc__)
        result.info = info or {}
        put_meta(result)
        return result

    # 2. Si c'est une hybrid_property (jamais stockée : elle a déjà son expression SQL)
    if isinstance(attr, hybrid_property):
        if meta["store"]:
            raise TypeError("@exposed(store=True) s'applique à une propriété, pas à une hybrid_property.")
        if meta["search"]:
            raise TypeError("@exposed(search=…) s'applique à une propriété, pas à une hybrid_property (elle se filtre déjà en SQL).")
        try:
            attr._is_exposed = True
            attr.info = info or {}
            return attr
        except AttributeError:
            class custom_exposed_hybrid(hybrid_property):
                _is_exposed = True
            expr = getattr(attr, "custom_expression", None)
            result = custom_exposed_hybrid(attr.fget, attr.fset, attr.fdel, expr=expr)
            result.info = info or {}
            return result

    # 3. Si c'est une fonction (décorateur placé sous @property)
    if callable(attr):
        attr._is_exposed = True
        attr.info = info or {}
        put_meta(attr)
        return attr

    # 4. Par défaut, on tente de poser l'attribut
    try:
        attr._is_exposed = True
        attr.info = info or {}
    except AttributeError:
        pass
    return attr


def zero_if_null(value):
    """
    0 pour une valeur vide, dans le corps d'une `hybrid_property` qui doit valoir en Python comme
    en SQL (architecture.md § 5.I) : `coalesce(x, 0)` sur une expression SQL (la propriété lue sur
    la classe), `x or 0` sur une valeur Python (lue sur un enregistrement).
    """
    from sqlalchemy.sql.operators import ColumnOperators

    if isinstance(value, ColumnOperators):
        return func.coalesce(value, 0)
    return value or 0


def field_declaration(model: type, name: str, key: str):
    """
    Déclaration `key` (`depends`, `batch`, `store`, `depends_models`, `search`, `search_operators`) d'un champ dérivé de `model` : portée par le descripteur
    (`@exposed` au-dessus de `@property`) ou par sa fonction de lecture (`@exposed` en dessous).
    Lue sur la classe, sans jamais exécuter le champ.
    """
    descriptor = getattr(model, name, None)
    if isinstance(descriptor, property) or hasattr(descriptor, "fget"):
        value = getattr(descriptor, key, None)
        if value is None:
            value = getattr(getattr(descriptor, "fget", None), key, None)
        return value
    return None


def field_depends(model: type, name: str) -> tuple:
    """
    Relations lues par le champ `name` de `model`, en chemins à points : `depends` d'un champ
    exposé, la relation d'un champ lié (`related_field`), `display_name_depends` pour le nom.
    Une liste les précharge en lot (generic.py) ; un chemin qui ne désigne pas une relation est
    ignoré au chargement.
    """
    if name == "display_name":
        return tuple(model.display_name_depends()) if hasattr(model, "display_name_depends") else ()
    descriptor = getattr(model, name, None)
    if isinstance(descriptor, related_field):
        return (descriptor.relation_name,)
    return tuple(field_declaration(model, name, "depends") or ())


_BATCH_METHODS: "weakref.WeakKeyDictionary[type, dict]" = weakref.WeakKeyDictionary()


def batch_fields(model: type) -> dict:
    """
    `{méthode: (champs…)}` : les champs calculés « par lot » de `model` (`@exposed(batch=…)`),
    regroupés par méthode — calculé une fois par modèle, une fois tous les modules chargés.
    """
    cached = _BATCH_METHODS.get(model)
    if cached is not None:
        return cached
    found: dict = {}
    for name in getattr(model, "_extra_fields", []) or []:
        method = field_declaration(model, name, "batch")
        if method:
            if not callable(getattr(model, method, None)):
                raise TypeError(f"{model.__name__}.{name} : méthode par lot « {method} » introuvable.")
            found.setdefault(method, []).append(name)
    result = {method: tuple(names) for method, names in found.items()}
    _BATCH_METHODS[model] = result
    return result


def compute_batch(model: type, db: Session, records: list, fields) -> dict:
    """
    Valeurs des champs « par lot » de `fields` pour `records` (tous de `model`, enregistrés) :
    `{champ: {id: valeur}}`, une seule exécution de chaque méthode concernée pour toute la liste.
    """
    wanted = set(fields)
    values: dict = {}
    for method, names in batch_fields(model).items():
        asked = wanted.intersection(names)
        if asked:
            values.update(getattr(model, method)(db, records, asked))
    return values


def batch_value(record, field: str, default=None):
    """
    Valeur d'un champ « par lot » pour UN enregistrement (la propriété d'un enregistrement isolé :
    une fiche, un appel interne) : la même méthode, appelée pour ce seul enregistrement — une
    seule implémentation du calcul. Sans session ou sans identifiant : `default`.
    """
    from sqlalchemy.orm import object_session

    session = object_session(record)
    if session is None or getattr(record, "id", None) is None:
        return default
    stored = stored_fields(type(record)).get(field)
    if stored is not None and stored.batch:
        # Champ stocké calculé par lot (core/models/stored.py) : la même méthode, hors du
        # registre des champs calculés à la lecture.
        return getattr(type(record), stored.batch)(session, [record], {field}).get(field, {}).get(record.id, default)
    values = compute_batch(type(record), session, [record], (field,))
    return values.get(field, {}).get(record.id, default)


def _static_descriptor(model: type, name: str):
    """Ce que la classe déclare sous `name` (sans exécuter de propriété ni de descripteur)."""
    import inspect as py_inspect

    return py_inspect.getattr_static(model, name, None)


def field_sql_expression(model: Any, name: str):
    """
    Expression SQL qui vaut le champ `name` de `model`, ou None s'il n'en a pas — la question que
    se pose la recherche au serveur (audit SEP-5 temps 2, architecture.md § 5.I) : seul un champ qui
    en a une se trie, se filtre et se regroupe dans une requête.

    - une colonne : elle-même ;
    - un champ lié (`related_field`) : la valeur de sa cible, en sous-requête corrélée
      (`related_field.sql_expression`), lue sans les droits comme le champ lui-même (D11, § 18.M) ;
    - un champ calculé stocké (`@exposed(store=True)`, core/models/stored.py) : c'est une colonne ;
    - une `hybrid_property` : son expression (`@x.expression`), ou à défaut son corps évalué sur la
      classe — le même calcul en Python et en SQL (arithmétique sur les colonnes de la ligne) ; un
      corps qui ne donne pas d'expression SQL sur la classe n'en a pas ;
    - `display_name` d'un modèle qui garde le nom générique et a une colonne `name` : `name` ;
    - tout autre champ calculé : None (calculé en Python, comme un champ non stocké d'Odoo).
    """
    from sqlalchemy import inspect as sa_inspect

    mapper: Any = sa_inspect(model, raiseerr=False)
    if mapper is None or not hasattr(mapper, "column_attrs"):
        return None
    if name in mapper.column_attrs:
        return getattr(model, name)
    descriptor = _static_descriptor(model, name)
    if isinstance(descriptor, related_field):
        return descriptor.sql_expression(model)
    if name == "display_name":
        if descriptor is CRUDMixin.__dict__["display_name"] and "name" in mapper.column_attrs:
            return getattr(model, "name")
        return None
    if isinstance(descriptor, hybrid_property):
        return _hybrid_sql_expression(model, name)
    return None


def _hybrid_sql_expression(model: Any, name: str):
    """L'expression SQL d'une `hybrid_property` lue sur la classe, ou None si son corps n'en
    produit pas (il lit une session, une relation…) : jamais d'erreur, le champ reste alors
    calculé en Python, sans capacité au serveur."""
    from sqlalchemy.sql.elements import ColumnElement

    try:
        expression = getattr(model, name)
    except Exception:  # noqa: BLE001 — un corps écrit pour Python seul échoue sur la classe
        return None
    clause = getattr(expression, "__clause_element__", None)
    try:
        element = clause() if callable(clause) else expression
    except Exception:  # noqa: BLE001 — même cas : l'expression ne se construit pas sur la classe
        return None
    return expression if isinstance(element, ColumnElement) else None


def name_order_keys(model: Any) -> list[str]:
    """
    Colonnes sur lesquelles se trie un enregistrement de `model` désigné par un lien : son ordre
    naturel déclaré (`__default_order__`, le `_order` d'Odoo, ex. « sequence, name » d'un niveau),
    sinon son **nom** (son `display_name`, calculé en Python) — `name` pour un modèle qui garde le
    nom générique, sinon les colonnes directes de `_rec_names_search` (« last_name, first_name »
    d'un professeur) —, sinon rien (l'appelant départage par l'id).
    """
    from sqlalchemy import inspect as sa_inspect

    columns: set[str] = set(sa_inspect(model).column_attrs.keys())
    declared = [key for key, _desc in model.parse_order(getattr(model, "__default_order__", None))]
    if declared and all(key in columns for key in declared):
        return declared
    if getattr(model, "display_name", None) is CRUDMixin.__dict__["display_name"] and "name" in columns:
        return ["name"]
    searched = list(getattr(model, "_rec_names_search", None) or [])
    if searched and all(path in columns for path in searched):
        return searched
    return [key for key, _desc in model.parse_order(getattr(model, "__default_order__", None))]


def _collated(expression):
    """Le texte se trie sans accents ni casse (`UNACCENTED_COLLATION`, voir order_clauses). Pas une
    énumération : sous PostgreSQL, un type énuméré natif n'accepte pas de collation (et se trie dans
    l'ordre de ses valeurs)."""
    column_type = getattr(expression, "type", None)
    if isinstance(column_type, String) and not isinstance(column_type, SqlEnum):
        return expression.collate(UNACCENTED_COLLATION)
    return expression


def name_order_expressions(target: Any, id_expression) -> list:
    """
    Expressions de tri d'un lien vers `target` dont la valeur (l'identifiant lié) est
    `id_expression` : le nom de l'enregistrement lié (`name_order_keys`), lu en sous-requête
    corrélée, puis l'identifiant (deux cibles de même nom restent groupées). Le tri d'un many2one
    d'Odoo sur l'ordre de sa cible, appliqué à son nom : l'ordre que montre la liste.

    La cible est lue sur un alias de sa TABLE, pas de son modèle : les règles de lecture de l'ORM
    (`system_mode`) ne s'y appliquent pas, comme le nom d'un enregistrement lié reste visible dans
    une ligne (§ 18.D) — sans quoi un utilisateur qui ne lit pas la cible verrait les noms, mais
    triés dans l'ordre des identifiants.
    """
    from sqlalchemy import inspect as sa_inspect

    alias = target.__table__.alias()
    attributes: Any = sa_inspect(target).column_attrs
    expressions = [
        _collated(
            select(alias.corresponding_column(attributes[key].columns[0]))
            .where(alias.c.id == id_expression).correlate_except(alias).scalar_subquery()
        )
        for key in name_order_keys(target)
    ]
    return expressions + [id_expression]


def link_target(model: Any, name: str) -> Optional[type]:
    """
    Modèle désigné par le champ `name` de `model` quand sa valeur est l'identifiant d'un
    enregistrement (clé étrangère, ou champ lié qui recopie une clé étrangère et publie sa
    `resource`) ; None sinon. Sert au tri sur le nom et au regroupement « avec nom ».
    """
    from sqlalchemy import inspect as sa_inspect

    mapper: Any = sa_inspect(model, raiseerr=False)
    if mapper is None or not hasattr(mapper, "column_attrs"):
        return None
    table = getattr(model, "__table__", None)
    column = table.columns.get(name) if table is not None else None
    target_table = None
    if column is not None:
        foreign_keys = list(column.foreign_keys)
        target_table = foreign_keys[0].column.table if foreign_keys else None
    else:
        descriptor = _static_descriptor(model, name)
        if isinstance(descriptor, related_field):
            target_column = descriptor.target_column(model)
            foreign_keys = list(target_column.foreign_keys) if target_column is not None else []
            target_table = foreign_keys[0].column.table if foreign_keys else None
    if target_table is None:
        return None
    for candidate in mapper.registry.mappers:
        if getattr(candidate.class_, "__table__", None) is target_table:
            return candidate.class_
    return None


def sort_expressions(model: Any, key: str) -> list:
    """Expressions ORDER BY du champ `key` (déjà validé par parse_order) : voir order_clauses."""
    expression = field_sql_expression(model, key)
    target = link_target(model, key)
    if target is not None:
        return name_order_expressions(target, expression)
    return [_collated(expression)]


@contextmanager
def _owned_row_errors(rel) -> Iterator[None]:
    """
    Une ligne d'une liste intégrée (one2many possédé) refusée champ par champ (bornes déclarées,
    core/models/bounds.py) : le refus est rapporté au champ de la liste dans le parent, comme le
    premier segment du `loc` de Pydantic, et non à un champ du parent qui porterait le même nom
    que celui de la ligne.
    """
    try:
        yield
    except FieldValidationError as error:
        from backend.app.core.api.generic import _collection_field_name
        raise error.within(_collection_field_name(rel.key)) from error


def _write_related_values(db: Session, related_obj, values: dict) -> None:
    """
    Écrit sur la cible d'un champ lié (D11, architecture.md § 18.M). Écriture directe, comme
    toujours : passer par `update()` rejouerait les contrôles et cascades de la cible, qui peuvent
    se répercuter en retour sur l'enregistrement d'origine (un MEF propage ses champs à ses
    services, qui le réécrivent). Ce qui manquait est ajouté : seules les valeurs qui changent sont
    écrites, et le droit d'écriture sur la cible est contrôlé — on n'écrit pas, par un champ lié,
    ce qu'on n'aurait pas le droit d'écrire directement.
    """
    changed = {key: value for key, value in values.items() if getattr(related_obj, key, None) != value}
    if not changed:
        return
    related_obj._check_instance_access(db, "write")
    related_obj._via_crud_mixin_update = True
    for key, value in changed.items():
        setattr(related_obj, key, value)


class related_field(property):
    """
    Subclass de property qui simule un champ 'related' à la Odoo dans SQLAlchemy.
    Permet la découverte dynamique des propriétés virtuelles.
    """
    def __init__(self, relation_name: str, target_field: str, default=None, info=None):
        self.relation_name = relation_name
        self.target_field = target_field
        self.default = default
        self.info = info or {}
        self._is_related = True

        def read(obj):
            related_obj = getattr(obj, relation_name)
            if not related_obj:
                return default
            return getattr(related_obj, target_field, default)

        def getter(instance):
            # Lu en mode système, comme les champs liés d'Odoo (D11, architecture.md § 18.M) :
            # déclarer un champ lié vaut décision d'exposer cette valeur à qui peut lire le modèle,
            # même s'il ne peut pas lire la cible. Une erreur, comme pour un many2one, ferait
            # échouer toute une liste pour une seule ligne.
            from backend.app.core.system_mode import is_restricted, sudo, system_copy

            session = object_session(instance)
            if session is None or getattr(instance, "id", None) is None or not is_restricted(session):
                return read(instance)
            with sudo(session) as sdb:  # mode système délibéré : champ lié (D11)
                return read(system_copy(sdb, instance))

        def setter(instance, value):
            related_obj = getattr(instance, relation_name)
            if related_obj:
                session = object_session(related_obj)
                if session is not None:
                    _write_related_values(session, related_obj, {target_field: value})
                else:
                    setattr(related_obj, target_field, value)

        super().__init__(getter, setter)

    def target_model(self, owner) -> Optional[type]:
        """
        Modèle désigné par la relation de ce champ, sur le modèle `owner` qui le porte — l'étape de
        résolution des champs `related` d'Odoo, faite à froid sur les classes, sans requête :

        - une vraie relation SQLAlchemy : son modèle cible, lu dans le mapper ;
        - une propriété Python : l'annotation de son type de retour, `Optional["Cible"]` compris.
          Sans annotation, la cible reste inconnue — on n'exécute jamais la propriété pour la
          deviner. (`Teacher.constraint_record`, lien sans clé étrangère, était une telle propriété ;
          c'est devenu une relation filtrée par `HasResourceConstraint`, audit GEN-6.)
        """
        from sqlalchemy import inspect as sa_inspect
        from sqlalchemy.exc import NoInspectionAvailable

        try:
            mapper = sa_inspect(owner)
        except NoInspectionAvailable:
            return None
        if self.relation_name in mapper.relationships:
            return mapper.relationships[self.relation_name].mapper.class_

        descriptor = getattr(owner, self.relation_name, None)
        fget = getattr(descriptor, "fget", None)
        if fget is None:
            return None
        import typing
        mapped = {m.class_.__name__: m.class_ for m in mapper.registry.mappers}
        try:
            returned = typing.get_type_hints(fget, localns=mapped).get("return")
        except Exception:  # noqa: BLE001 — annotation illisible : cible inconnue plutôt qu'un schéma cassé
            return None
        candidates = typing.get_args(returned) or (returned,)
        return next((c for c in candidates if isinstance(c, type) and c in mapped.values()), None)

    def sql_expression(self, owner):
        """
        Expression SQL de ce champ sur le modèle `owner` (voir `field_sql_expression`) : la valeur
        de la cible, en sous-requête scalaire corrélée sur la relation (`SELECT cible.champ FROM
        cible WHERE <jointure de la relation>`), sa valeur par défaut quand il n'y a pas de cible.
        La jointure est celle de la relation, critères compris (la ligne de contraintes d'une
        ressource se rejoint sur son type ET son identifiant). La cible est lue sous un alias de sa
        TABLE : jamais corrélée par erreur à la même table d'une requête englobante, et lue sans les
        règles de lecture de l'ORM, comme le champ lié lui-même (D11). None : relation multiple,
        propriété Python, relation sur le modèle lui-même, ou cible sans expression SQL.
        """
        from sqlalchemy import inspect as sa_inspect
        from sqlalchemy.sql.util import ClauseAdapter

        mapper = sa_inspect(owner, raiseerr=False)
        relationships = getattr(mapper, "relationships", None)
        rel = relationships.get(self.relation_name) if relationships is not None else None
        if rel is None or rel.uselist:
            return None
        target = rel.mapper.class_
        if target is owner or rel.mapper.local_table is mapper.local_table:
            return None
        inner = field_sql_expression(target, self.target_field)
        if inner is None:
            return None
        if hasattr(inner, "__clause_element__"):
            inner = inner.__clause_element__()
        alias = rel.mapper.local_table.alias()
        adapter = ClauseAdapter(alias)
        expression = (
            select(adapter.traverse(inner))
            .where(adapter.traverse(rel.primaryjoin))
            .correlate_except(alias)
            .scalar_subquery()
        )
        if self.default is not None:
            expression = func.coalesce(expression, self.default)
        return expression

    def target_column(self, owner):
        """Colonne SQL recopiée par ce champ (voir target_model), ou None si elle n'en est pas une.
        Un champ lié qui recopie lui-même un champ lié (`School.academie_id` → `RefCity.academie_id`
        → `RefDepartement.academie_id`) remonte la chaîne jusqu'à la colonne."""
        model = self.target_model(owner)
        table = getattr(model, "__table__", None)
        if table is None:
            return None
        column = table.columns.get(self.target_field)
        target = getattr(model, self.target_field, None)
        if column is None and isinstance(target, related_field) and target is not self:
            return target.target_column(model)
        return column

class TransientModel:
    """
    Classe de base pour les objets métiers virtuels/transitoires.
    Ces objets ne sont pas stockés en base de données physique
    mais exposent l'interface standard CRUDMixin pour l'API générique.
    """
    __tablename__: Optional[str] = None
    _fields: list[str] = []
    # Une ressource transitoire n'a rien à recopier (architecture.md § 15.AM).
    __copyable__ = False
    # Métadonnées par champ (label/type/readOnly/...), pendant de column.info pour un modèle SQL
    # réel — lu par make_pydantic_model (generic.py) pour exposer ui_type/title au frontend, ex:
    # {"info_html": {"type": "html", "label": "", "readOnly": True}}. Vide par défaut : aucun
    # changement de comportement pour un TransientModel qui ne le déclare pas.
    _field_info: dict = {}

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        raise NotImplementedError("Les modèles transitoires doivent implémenter la méthode read().")

    @classmethod
    def count(cls, db: Session, domain: Optional[dict] = None) -> int:
        """
        Pas de requête dédiée possible (pas de table) : read() porte déjà tout le calcul, donc
        count() se contente d'en mesurer le résultat non paginé. Les sous-classes coûteuses à
        calculer peuvent surcharger count() si nécessaire.
        """
        return len(cls.read(db, domain=domain))

    @classmethod
    def clean_payload(cls, payload_dict: dict, allow_null: bool = False) -> dict:
        """Aucune colonne SQL à typer/filtrer pour une ressource virtuelle : payload accepté tel quel."""
        return payload_dict

    @classmethod
    def create(cls, db: Session, vals: dict):
        raise UnsupportedOperationError(_("La création n'est pas supportée pour la ressource transitoire {value}.", value=cls.__tablename__ or cls.__name__))

    def update(self, db: Session, vals: dict):
        raise UnsupportedOperationError(_("La mise à jour n'est pas supportée pour la ressource transitoire {value}.", value=self.__class__.__tablename__ or self.__class__.__name__))

    def delete(self, db: Session):
        raise UnsupportedOperationError(_("La suppression n'est pas supportée pour la ressource transitoire {value}.", value=self.__class__.__tablename__ or self.__class__.__name__))

from sqlalchemy import event
from sqlalchemy.orm import object_session


@event.listens_for(Base, 'before_insert', propagate=True)
def receive_before_insert(mapper, connection, target):
    if not getattr(target, '_via_crud_mixin_create', False):
        raise RuntimeError(f"Création directe interdite pour {target.__class__.__name__}. Utilisez la méthode create() de CRUDMixin.")

@event.listens_for(Base, 'before_update', propagate=True)
def receive_before_update(mapper, connection, target):
    session = object_session(target)
    if session and not session.is_modified(target, include_collections=False):
        return
    if not getattr(target, '_via_crud_mixin_update', False):
        obj_id = getattr(target, 'id', 'Unknown')
        from sqlalchemy import inspect
        from sqlalchemy.orm.attributes import get_history
        insp = inspect(target)
        modified = [c.key for c in insp.mapper.column_attrs if get_history(target, c.key).has_changes()]
        logger.warning("Mise à jour directe interdite pour %s (ID: %s), attributs modifiés : %s", target.__class__.__name__, obj_id, modified)
        raise RuntimeError(f"Mise à jour directe interdite pour {target.__class__.__name__} (ID: {obj_id}). Utilisez la méthode update() de CRUDMixin.")

@event.listens_for(Base, 'before_delete', propagate=True)
def receive_before_delete(mapper, connection, target):
    if not getattr(target, '_via_crud_mixin_delete', False):
        raise RuntimeError(f"Suppression directe interdite pour {target.__class__.__name__}. Utilisez la méthode delete() de CRUDMixin.")


@event.listens_for(Session, 'before_flush')
def stamp_audit_fields(session, flush_context, instances):
    """
    Renseigne les quatre champs d'audit (voir Base) à chaque écriture — création comme mise à jour.

    **Pourquoi `before_flush` (événement de SESSION) et non `before_insert`/`before_update`
    (événements de MAPPER, juste au-dessus)** : ces derniers se déclenchent une fois le plan de
    flush déjà calculé, où modifier une colonne n'est pas garanti d'être repris dans l'ordre SQL
    émis. `before_flush` s'exécute AVANT ce calcul : une valeur posée ici fait partie de l'INSERT ou
    de l'UPDATE comme n'importe quelle autre. C'est aussi le seul endroit qui donne accès à la
    `Session`, donc à `skolastix_user_id` — l'utilisateur courant, posé par
    `database.py::current_db_user` (même drapeau ambiant que celui lu par le moteur de droits).

    **Pourquoi un événement plutôt que `CRUDMixin.create()`/`update()`** : ces méthodes ne sont pas
    le seul chemin d'écriture. Une modification faite par `setattr` sur un objet déjà chargé (ce
    que font plusieurs méthodes métier, cf. `_sync_parent_week_type`) passe directement par le
    flush ; l'événement les couvre toutes, sans dépendre de la discipline de chaque appelant.

    Écriture en mode système (aucun utilisateur courant : seed, import, tâche de fond, solveur) :
    les dates sont posées, les colonnes utilisateur restent nulles. C'est une information, pas un
    trou — « écrit par le système » se distingue ainsi de « écrit par quelqu'un ».

    Horodatage en **UTC**, dans une colonne `DateTime` naïve — même convention que le reste du
    projet (voir password_reset_token.py::_as_utc, qui documente le piège : une valeur écrite avec
    `tzinfo=utc` revient naïve à la lecture, il faut donc réattacher le fuseau avant toute
    comparaison à un datetime « aware »).
    """
    now = datetime.now(timezone.utc)
    # En mode système pour le compte d'un utilisateur (`sudo`, core/system_mode.py), l'auteur reste
    # cet utilisateur — comme `sudo()` chez Odoo, qui conserve `env.uid`.
    user_id = getattr(session, "skolastix_user_id", None) or getattr(session, "skolastix_audit_user_id", None)

    for obj in session.new:
        if not isinstance(obj, Base):
            continue
        obj.create_date = now
        obj.write_date = now
        obj.create_user_id = user_id
        obj.write_user_id = user_id

    for obj in session.dirty:
        # `is_modified(include_collections=False)` : même condition que le garde-fou
        # `receive_before_update` ci-dessus — un objet marqué « sale » sans changement net de
        # colonne (fréquent après un simple parcours de relation) ne doit pas voir sa date de
        # modification avancer, sans quoi `write_date` ne voudrait plus rien dire.
        if not isinstance(obj, Base) or not session.is_modified(obj, include_collections=False):
            continue
        obj.write_date = now
        obj.write_user_id = user_id


# Droits appliqués à toute lecture de l'ORM et mode système (voir core/system_mode.py) : ses
# écouteurs de session s'enregistrent à l'import.
from backend.app.core import system_mode as _system_mode  # noqa: E402,F401
