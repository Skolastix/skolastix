"""
Unicité déclarative des modèles, l'équivalent des `_sql_constraints` d'Odoo (audit d'architecture
GEN-6 point 2 ; architecture.md § 5.I).

Un modèle déclare ses règles d'unicité une fois, avec leur message :

```python
class MefService(Base):
    _unique = [
        ("uq_mef_services_mef_subject", ("mef_id", "subject_id"),
         N_("Un MefService existe déjà pour ce couple MEF/matière.")),
    ]
```

- **Une contrainte en base nommée** : `Base.__init_subclass__` ajoute `UniqueConstraint(*colonnes,
  name=nom)` au `__table_args__` de la classe, avant que SQLAlchemy ne construise la table. C'est
  la base qui tient la règle : elle vaut pour toute écriture (API, import, assistant, script), et
  aussi contre deux écritures simultanées, qu'une requête de vérification avant l'écriture ne voit
  pas. Plus de requête de vérification avant chaque écriture.
- **Une base existante** reçoit la contrainte manquante à sa mise à niveau, sous la forme d'un index
  unique du même nom (core/modules/schema.py) : SQLite n'ajoute pas de contrainte à une table
  existante sans la recréer. Les deux formes protègent de la même façon et portent le même nom. La
  mise à niveau refuse de la créer si la table a déjà des doublons, et les liste.
- **Le message** : une violation (`IntegrityError`) est reconnue par `unique_violation_error`, qui
  rend une `UniqueViolationError` (code `UNIQUE_VIOLATION`) portant le message traduit de la règle.
  `CRUDMixin.create()`/`update()` la lèvent à la place de l'`IntegrityError` ; le gestionnaire
  d'erreurs de l'API (core/error_handlers.py) et l'import générique font la même traduction pour une
  violation survenue ailleurs.

**Reconnaître la règle violée.** PostgreSQL donne le nom de la contrainte (diagnostic du pilote) ;
SQLite ne le donne pas, seulement la table et les colonnes (`UNIQUE constraint failed: t.a, t.b`).
Chaque règle est donc inscrite deux fois : par son nom, et par sa table et l'ensemble de ses
colonnes, et deux règles d'une même table ne portent jamais sur les mêmes colonnes. Une violation
d'une unicité non déclarée ici (colonne `unique=True`, comme un code) reçoit un message tiré des
libellés de ses champs ; à défaut, la description du code.

**NULL.** SQLite et PostgreSQL tiennent deux `NULL` pour distincts dans une contrainte d'unicité :
une règle ne s'applique qu'aux lignes dont toutes les colonnes sont renseignées (l'enseignant sans
date de naissance n'est pas contrôlé, la ville sans code postal non plus).

**Limites.** Une règle porte sur des colonnes de sa propre table (pas d'unicité calculée, ni
conditionnelle : un `@constrains` reste la réponse). Une unicité « dans les deux sens » se ramène à
une règle si le modèle range la paire avant d'écrire et que la base refuse une paire non rangée :
c'est le cas de la paire de sites (`SiteTravelTime._order_sites`, CHECK `from_site_id < to_site_id`,
règle `uq_site_travel_pair`). Un module ne déclare pas de règle sur le modèle d'un autre
(`ModelExtension`) : une contrainte en base ne suivrait pas l'activation du module base par base.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional, Sequence

from sqlalchemy import UniqueConstraint

from backend.app.core.errors import UNIQUE_VIOLATION, AppError, error_code
from backend.app.core.i18n import _, gettext

# Longueur maximale d'un identifiant sous PostgreSQL (au-delà, il serait tronqué en silence, et le
# nom renvoyé par une violation ne correspondrait plus à la déclaration).
MAX_NAME_LENGTH = 63

UniqueEntry = tuple[str, tuple[str, ...], str]


@dataclass(frozen=True)
class UniqueRule:
    """Une règle d'unicité déclarée : nom de la contrainte, table, colonnes, message (texte `N_`)."""
    name: str
    table: str
    columns: tuple[str, ...]
    message: str


_RULES_BY_NAME: dict[str, UniqueRule] = {}
_RULES_BY_COLUMNS: dict[tuple[str, frozenset[str]], UniqueRule] = {}


def declared_entries(cls: type) -> list[UniqueEntry]:
    """Les règles `_unique` déclarées par la classe elle-même (jamais héritées), vérifiées."""
    raw = cls.__dict__.get("_unique") or ()
    entries: list[UniqueEntry] = []
    for entry in raw:
        if not (isinstance(entry, (tuple, list)) and len(entry) == 3):
            raise TypeError(f"{cls.__name__}._unique : chaque règle est (nom, (colonnes…), N_(message)), reçu {entry!r}.")
        name, columns, message = entry
        if isinstance(columns, str):
            columns = (columns,)
        columns = tuple(columns)
        if not (isinstance(name, str) and name and len(name) <= MAX_NAME_LENGTH):
            raise TypeError(f"{cls.__name__}._unique : nom de contrainte invalide {name!r} (1 à {MAX_NAME_LENGTH} caractères).")
        if not columns or not all(isinstance(column, str) and column for column in columns):
            raise TypeError(f"{cls.__name__}._unique : « {name} » doit nommer au moins une colonne.")
        if not (isinstance(message, str) and message):
            raise TypeError(f"{cls.__name__}._unique : « {name} » doit porter un message (N_(…)).")
        entries.append((name, columns, message))
    return entries


def add_unique_table_args(cls: type) -> None:
    """
    Avant la mise en correspondance déclarative : ajoute une `UniqueConstraint` nommée par règle au
    `__table_args__` de la classe. Posées là, et non ajoutées à la table une fois construite, elles
    sont connues de l'indexation automatique des clés étrangères (`models/base.py::
    _index_foreign_key`) : une clé étrangère en tête d'une règle n'a pas besoin d'un index à elle.
    """
    entries = declared_entries(cls)
    if not entries:
        return
    if "__tablename__" not in cls.__dict__:
        raise TypeError(f"{cls.__name__}._unique : seul un modèle qui a sa propre table déclare des règles d'unicité.")
    constraints = tuple(UniqueConstraint(*columns, name=name) for name, columns, _message in entries)
    current = cls.__dict__.get("__table_args__")
    if current is None:
        table_args: Any = constraints
    elif isinstance(current, dict):
        table_args = (*constraints, current)
    elif isinstance(current, tuple):
        named = {name for name in (getattr(item, "name", None) for item in current) if isinstance(name, str)}
        clash = sorted(named & {name for name, _columns, _message in entries})
        if clash:
            raise TypeError(f"{cls.__name__} : contrainte déclarée deux fois ({', '.join(clash)}), dans `__table_args__` et dans `_unique`.")
        if current and isinstance(current[-1], dict):
            table_args = (*current[:-1], *constraints, current[-1])
        else:
            table_args = (*current, *constraints)
    else:
        raise TypeError(f"{cls.__name__} : `_unique` demande un `__table_args__` tuple ou dict, pas {type(current).__name__}.")
    setattr(cls, "__table_args__", table_args)


def register_unique_rules(cls: type) -> None:
    """Après la construction de la table : inscrit les règles de la classe (par nom, et par table et
    colonnes) pour reconnaître leurs violations."""
    entries = declared_entries(cls)
    if not entries:
        return
    table = getattr(cls, "__table__").name
    for name, columns, message in entries:
        rule = UniqueRule(name, table, columns, message)
        known = _RULES_BY_NAME.get(name)
        if known is not None and (known.table, known.columns) != (table, columns):
            raise TypeError(f"Contrainte d'unicité « {name} » déjà déclarée sur {known.table} ({', '.join(known.columns)}).")
        same_columns = _RULES_BY_COLUMNS.get((table, frozenset(columns)))
        if same_columns is not None and same_columns.name != name:
            raise TypeError(
                f"{cls.__name__} : « {name} » porte sur les mêmes colonnes que « {same_columns.name} » ; "
                "une violation ne saurait pas laquelle nommer sous SQLite."
            )
        _RULES_BY_NAME[name] = rule
        _RULES_BY_COLUMNS[(table, frozenset(columns))] = rule


def unique_rules() -> list[UniqueRule]:
    """Toutes les règles déclarées par les modèles chargés, triées par nom."""
    return sorted(_RULES_BY_NAME.values(), key=lambda rule: rule.name)


def unique_rule(name: str) -> Optional[UniqueRule]:
    return _RULES_BY_NAME.get(name)


# --------------------------------------------------------------------------------------------
# Reconnaître une violation
# --------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class UniqueViolation:
    """Ce qu'on sait d'une violation d'unicité : table et colonnes (si le moteur les donne), et la
    règle déclarée qui l'a refusée, s'il y en a une."""
    table: Optional[str]
    columns: tuple[str, ...]
    rule: Optional[UniqueRule]


_SQLITE_COLUMNS = re.compile(r"UNIQUE constraint failed: (?!index ')(.+)$", re.MULTILINE)
_SQLITE_INDEX = re.compile(r"UNIQUE constraint failed: index '([^']+)'")
_POSTGRES_NAME = re.compile(r'unique constraint "([^"]+)"')
_POSTGRES_KEY = re.compile(r"Key \((.+?)\)=\(")
_POSTGRES_UNIQUE_VIOLATION = "23505"


def _rule_for(name: Optional[str], table: Optional[str], columns: Sequence[str]) -> Optional[UniqueRule]:
    if name and name in _RULES_BY_NAME:
        return _RULES_BY_NAME[name]
    if table and columns:
        return _RULES_BY_COLUMNS.get((table, frozenset(columns)))
    return None


def parse_unique_violation(error: BaseException) -> Optional[UniqueViolation]:
    """
    La violation d'unicité que décrit `error` (une `IntegrityError` de SQLAlchemy, ou l'exception du
    pilote), ou None si c'en est une autre (clé étrangère, NOT NULL, CHECK…).

    - PostgreSQL (psycopg) : état `23505` ; nom de la contrainte, table et clé (`Key (a, b)=(…)`) dans
      le diagnostic de l'erreur.
    - SQLite : `UNIQUE constraint failed: table.a, table.b` (une contrainte ou un index sur des
      colonnes), ou `… index 'nom'` (index sur une expression).
    """
    original = getattr(error, "orig", None) or error
    sqlstate = getattr(original, "sqlstate", None)
    diagnostic = getattr(original, "diag", None)
    if sqlstate is not None or diagnostic is not None:
        if sqlstate != _POSTGRES_UNIQUE_VIOLATION:
            return None
        text = str(original)
        name = getattr(diagnostic, "constraint_name", None)
        if not name:
            match = _POSTGRES_NAME.search(text)
            name = match.group(1) if match else None
        table = getattr(diagnostic, "table_name", None)
        detail = getattr(diagnostic, "message_detail", None) or text
        key = _POSTGRES_KEY.search(detail)
        columns = tuple(part.strip().strip('"') for part in key.group(1).split(",")) if key else ()
        rule = _rule_for(name, table, columns)
        if rule is not None:
            return UniqueViolation(rule.table, rule.columns, rule)
        return UniqueViolation(table, columns, None)

    text = str(original)
    errorname = getattr(original, "sqlite_errorname", None)
    if errorname is not None and errorname not in ("SQLITE_CONSTRAINT_UNIQUE", "SQLITE_CONSTRAINT_PRIMARYKEY"):
        return None
    match = _SQLITE_INDEX.search(text)
    if match:
        rule = _rule_for(match.group(1), None, ())
        return UniqueViolation(rule.table if rule else None, rule.columns if rule else (), rule)
    match = _SQLITE_COLUMNS.search(text)
    if not match:
        return None
    qualified = [part.strip() for part in match.group(1).split(",")]
    tables = {part.split(".", 1)[0] for part in qualified if "." in part}
    table = tables.pop() if len(tables) == 1 else None
    columns = tuple(part.split(".", 1)[1] for part in qualified if "." in part)
    return UniqueViolation(table, columns, _rule_for(None, table, columns))


def _model_for_table(table: Optional[str]):
    if not table:
        return None
    from backend.app.core.models.base import Base

    for mapper in Base.registry.mappers:
        local = getattr(mapper, "local_table", None)
        if local is not None and getattr(local, "name", None) == table:
            return mapper.class_
    return None


def _column_labels(table: Optional[str], columns: Sequence[str]) -> list[str]:
    model = _model_for_table(table)
    if model is None or not columns:
        return []
    labels = []
    for name in columns:
        column = model.__table__.columns.get(name)
        label = (column.info or {}).get("label") if column is not None else None
        labels.append(gettext(label) if isinstance(label, str) and label else name)
    return labels


def unique_violation_message(violation: UniqueViolation) -> str:
    """Message traduit d'une violation : celui de la règle déclarée ; à défaut, un message tiré des
    libellés des champs ; à défaut, la description du code `UNIQUE_VIOLATION`."""
    if violation.rule is not None:
        return _(violation.rule.message)
    labels = _column_labels(violation.table, violation.columns)
    if len(labels) == 1:
        return _("La valeur du champ « {label} » est déjà utilisée par un autre enregistrement.", label=labels[0])
    if labels:
        return _(
            "Cette combinaison de valeurs ({labels}) est déjà utilisée par un autre enregistrement.",
            labels=", ".join(f"« {label} »" for label in labels),
        )
    declared = error_code(UNIQUE_VIOLATION)
    return gettext(declared.description) if declared else UNIQUE_VIOLATION


class UniqueViolationError(AppError, ValueError):
    """
    Écriture refusée par une règle d'unicité (code `UNIQUE_VIOLATION`, 400 comme les autres refus
    de validation). Hérite aussi de `ValueError`, l'erreur de validation métier du projet : un
    assistant ou un import qui relève les `ValueError` d'une écriture la relève aussi, avec son
    message. `details` : `constraint` (nom de la règle, si elle est déclarée) et `columns`.
    """
    code = UNIQUE_VIOLATION

    def __init__(self, violation: UniqueViolation):
        self.violation = violation
        super().__init__(
            unique_violation_message(violation),
            details={"constraint": violation.rule.name if violation.rule else None, "columns": list(violation.columns)},
        )


def unique_violation_error(error: BaseException) -> Optional[UniqueViolationError]:
    """L'erreur à lever à la place d'`error` s'il s'agit d'une violation d'unicité, sinon None."""
    if isinstance(error, UniqueViolationError):
        return error
    violation = parse_unique_violation(error)
    return UniqueViolationError(violation) if violation is not None else None
