"""
Moteur d'import générique, façon Odoo (architecture.md § 29.I, spec.md « Import et export de
données »).

1. **Lecture** (formats purs) et **regroupement** des lignes : une ligne dont les colonnes du parent
   sont vides continue l'enregistrement précédent — ses colonnes `relation/champ` décrivent un enfant
   d'une relation one2many possédée.
2. **Correspondance** colonne → champ, proposée d'office (`suggest_mapping` : nom technique, puis
   libellé, sans tenir compte des accents ni de la casse), corrigée par l'utilisateur.
3. **Plan** : pour chaque enregistrement, l'action (créer ou mettre à jour), les valeurs converties,
   les relations résolues, les erreurs — avec le numéro de ligne du fichier.
4. **Écriture** : chaque enregistrement passe par `Model.create()` ou `instance.update()`, donc par
   les droits, les `@constrains`, les cascades et le mode exclusif. Aucune règle métier n'est
   réécrite ici.

**Tout ou rien.** L'import s'exécute dans la transaction de la requête ; chaque enregistrement est
isolé dans un point de sauvegarde (`begin_nested`), pour relever TOUTES les erreurs d'un fichier au
lieu de s'arrêter à la première. À la fin, la moindre erreur annule tout. Le **mode Test** est la même
exécution, terminée par une annulation : c'est la seule façon de faire remonter les erreurs des
contrôles et des cascades avant d'écrire pour de bon, et le test ne peut pas diverger de l'import.

**Identifier et relier.**
- Colonne `id` : identifiant externe. Connu → mise à jour ; inconnu → création avec cet identifiant
  (resynchronisation sans doublon d'un fichier venu d'un autre logiciel) ; désignant une ligne
  illisible → refus, sans dire si elle existe.
- Sans colonne `id` : création, avec un identifiant `__auto__`.
- many2one : `champ/id` par identifiant externe ; `champ` par nom affiché exact (à défaut, sans tenir
  compte de la casse), parmi les enregistrements lisibles ; introuvable ou ambigu → erreur.
- many2many : liste séparée par des virgules, chaque élément résolu de la même façon.
- one2many possédé : par défaut on **ajoute et modifie** (les enfants existants absents du fichier
  sont conservés) ; l'option `replace_children` **remplace** la collection (les absents sont
  supprimés, et comptés dans le rapport).
"""
from __future__ import annotations

import enum
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.app.core.data_exchange.external_ids import find_by_external_id
from backend.app.core.data_exchange.fields import ExchangeField, field_map, model_fields
from backend.app.core.data_exchange.formats import Table
from backend.app.core.errors import FieldValidationError
from backend.app.core.i18n import _
from backend.app.core.models.base import EXTERNAL_ID_COLUMN, AccessDeniedError
from backend.app.core.models.unique import unique_violation_error

LIST_SEPARATOR = ","
TRUE_WORDS = {"1", "oui", "vrai", "true", "yes", "x", "o", "y"}
FALSE_WORDS = {"0", "non", "faux", "false", "no", "n"}


class ImportMappingError(ValueError):
    """Correspondance des colonnes invalide (avant toute lecture des lignes) : message affichable."""


@dataclass
class ImportIssue:
    line: Optional[int]
    message: str
    column: Optional[str] = None

    def as_dict(self) -> dict:
        return {"line": self.line, "column": self.column, "message": self.message}


@dataclass
class ImportReport:
    dry_run: bool
    records: int = 0
    created: int = 0
    updated: int = 0
    removed_children: int = 0
    errors: list[ImportIssue] = field(default_factory=list)
    warnings: list[ImportIssue] = field(default_factory=list)

    @property
    def applied(self) -> bool:
        return not self.dry_run and not self.errors

    def as_dict(self) -> dict:
        return {
            "dry_run": self.dry_run, "applied": self.applied, "records": self.records,
            "created": self.created, "updated": self.updated, "removed_children": self.removed_children,
            "errors": [issue.as_dict() for issue in self.errors],
            "warnings": [issue.as_dict() for issue in self.warnings],
        }


# --------------------------------------------------------------------------------------------------
# Correspondance des colonnes
# --------------------------------------------------------------------------------------------------

def _normalize(text: Any) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9/]+", " ", text.lower()).strip()


@dataclass
class Target:
    """Ce que désigne une colonne du fichier : un champ du parent, ou d'un enfant one2many."""
    path: str
    field: Optional[ExchangeField]     # None pour la colonne « id » (identifiant externe)
    by_external_id: bool = False       # `champ/id` : référence par identifiant externe
    child: Optional[ExchangeField] = None  # relation one2many traversée (colonne d'enfant)

    @property
    def is_record_id(self) -> bool:
        return self.field is None and self.child is None

    @property
    def is_child_id(self) -> bool:
        return self.field is None and self.child is not None


def importable_targets(model) -> list[dict]:
    """Cibles proposées à la correspondance : champs importables, `champ/id`, champs d'enfants one2many."""
    targets = [{"path": "id", "label": _("Identifiant externe")}]
    for exchange_field in model_fields(model):
        if exchange_field.kind == "one2many":
            child_model = exchange_field.target
            targets.append({"path": f"{exchange_field.name}/id", "label": f"{exchange_field.label} / {_('Identifiant externe')}"})
            for child_field in model_fields(child_model):
                if child_field.importable and child_field.kind not in ("one2many", "computed"):
                    targets.append({"path": f"{exchange_field.name}/{child_field.name}",
                                    "label": f"{exchange_field.label} / {child_field.label}"})
            continue
        if not exchange_field.importable or exchange_field.kind == "computed":
            continue
        targets.append({"path": exchange_field.name, "label": exchange_field.label})
        if exchange_field.kind in ("many2one", "many2many") or (exchange_field.kind == "related" and exchange_field.target):
            targets.append({"path": f"{exchange_field.name}/id", "label": f"{exchange_field.label} / {_('Identifiant externe')}"})
    return targets


def suggest_mapping(model, header: list[str]) -> list[Optional[str]]:
    """Cible proposée pour chaque colonne : chemin technique, puis libellé ; None si rien ne correspond."""
    targets = importable_targets(model)
    by_path = {_normalize(t["path"]): t["path"] for t in targets}
    by_label: dict[str, str] = {}
    for t in targets:
        by_label.setdefault(_normalize(t["label"]), t["path"])
    suggestion, used = [], set()
    for column in header:
        key = _normalize(column)
        path = by_path.get(key) or by_label.get(key)
        if path in used:
            path = None
        if path:
            used.add(path)
        suggestion.append(path)
    return suggestion


def resolve_target(model, path: str) -> Target:
    fields = field_map(model)
    parts = [p for p in path.split("/") if p]
    if parts == ["id"]:
        return Target(path=path, field=None)
    if not parts or parts[0] not in fields:
        raise ImportMappingError(_("Champ inconnu : {path}.", path=path))
    head = fields[parts[0]]
    if head.kind == "one2many":
        if len(parts) == 1:
            raise ImportMappingError(_("« {label} » : choisissez un champ de l'enfant ({path}/…).", label=head.label, path=path))
        child_fields = field_map(head.target)
        if parts[1:] == ["id"]:
            return Target(path=path, field=None, child=head)
        if parts[1] not in child_fields:
            raise ImportMappingError(_("Champ inconnu : {path}.", path=path))
        child_field = child_fields[parts[1]]
        by_external_id = parts[2:] == ["id"]
        if len(parts) > 3 or (len(parts) == 3 and not by_external_id) or not child_field.importable:
            raise ImportMappingError(_("Ce champ ne peut pas être importé : {path}.", path=path))
        return Target(path=path, field=child_field, by_external_id=by_external_id, child=head)
    by_external_id = parts[1:] == ["id"]
    if len(parts) > 2 or (len(parts) == 2 and not by_external_id) or not head.importable or head.kind == "computed":
        raise ImportMappingError(_("Ce champ ne peut pas être importé : {path}.", path=path))
    if by_external_id and not (head.kind in ("many2one", "many2many") or (head.kind == "related" and head.target)):
        raise ImportMappingError(_("« {label} » n'est pas une relation : « /id » n'a pas de sens ici.", label=head.label))
    return Target(path=path, field=head, by_external_id=by_external_id)


# --------------------------------------------------------------------------------------------------
# Conversion des valeurs
# --------------------------------------------------------------------------------------------------

def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    word = _normalize(value)
    if word in TRUE_WORDS:
        return True
    if word in FALSE_WORDS:
        return False
    raise ValueError(_("« {value} » n'est pas une valeur oui/non.", value=value))


def _to_number(value: Any, integer: bool) -> Any:
    if isinstance(value, bool):
        raise ValueError(_("« {value} » n'est pas un nombre.", value=value))
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = str(value).strip().replace(" ", "").replace(" ", "").replace(" ", "").replace(",", ".")
        try:
            number = float(text)
        except ValueError:
            raise ValueError(_("« {value} » n'est pas un nombre.", value=value))
    if integer:
        if not number.is_integer():
            raise ValueError(_("« {value} » n'est pas un nombre entier.", value=value))
        return int(number)
    return number


_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%d.%m.%Y")


def _to_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        raise ValueError(_("« {value} » n'est pas une date (JJ/MM/AAAA ou AAAA-MM-JJ).", value=value))


def _to_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    text = str(value).strip()
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return datetime.combine(_to_date(text), time())


def _to_time(value: Any) -> time:
    if isinstance(value, time):
        return value
    if isinstance(value, datetime):
        return value.time()
    text = str(value).strip().lower().replace("h", ":")
    if text.endswith(":"):
        text += "00"
    try:
        return time.fromisoformat(text if len(text.split(":")[0]) == 2 else "0" + text)
    except ValueError:
        raise ValueError(_("« {value} » n'est pas une heure (HH:MM).", value=value))


def _to_option(exchange_field: ExchangeField, value: Any) -> Any:
    raw = value.value if isinstance(value, enum.Enum) else value
    text = str(raw).strip()
    for option in exchange_field.options:
        if str(option["value"]) == text:
            return option["value"]
    normalized = _normalize(text)
    for option in exchange_field.options:
        if _normalize(option["label"]) == normalized or _normalize(option["value"]) == normalized:
            return option["value"]
    if exchange_field.enum_class is not None:
        for member in exchange_field.enum_class:
            if normalized in (_normalize(member.value), _normalize(member.name)):
                return member.value
    choices = ", ".join(option["label"] for option in exchange_field.options) or \
        ", ".join(str(m.value) for m in exchange_field.enum_class or [])
    raise ValueError(_("« {value} » n'est pas une valeur possible ({choices}).", value=value, choices=choices))


def convert_scalar(exchange_field: ExchangeField, value: Any, python_type: Any = None) -> Any:
    """Valeur d'une cellule convertie pour le champ ; None pour une cellule vide."""
    if _is_empty(value):
        return None
    if exchange_field.options or exchange_field.enum_class is not None:
        return _to_option(exchange_field, value)
    python_type = python_type or exchange_field.python_type
    if python_type is bool:
        return _to_bool(value)
    if python_type is int:
        return _to_number(value, integer=True)
    if python_type is float:
        return _to_number(value, integer=False)
    if python_type is datetime:
        return _to_datetime(value)
    if python_type is date:
        return _to_date(value)
    if python_type is time:
        return _to_time(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))  # code saisi comme nombre dans un tableur : « 12 », pas « 12.0 »
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value).strip()


# --------------------------------------------------------------------------------------------------
# Résolution des relations
# --------------------------------------------------------------------------------------------------

class _Resolver:
    """Cibles de relations, par nom affiché ou par identifiant externe, parmi les lignes lisibles."""

    def __init__(self, db):
        self.db = db
        self.names: dict[type, dict[str, list[int]]] = {}

    def _names_of(self, model) -> dict[str, list[int]]:
        if model not in self.names:
            from backend.app.core.data_exchange.export import _Names

            readable = self.db.scalars(select(model.id)).all()  # filtré par les droits de lecture
            mapping: dict[str, list[int]] = {}
            for record_id, name in _Names(self.db).of(model, readable).items():
                if name is not None:
                    mapping.setdefault(str(name).strip(), []).append(record_id)
            self.names[model] = mapping
        return self.names[model]

    def forget(self, model) -> None:
        self.names.pop(model, None)

    def by_name(self, model, value: Any) -> int:
        text = str(value).strip()
        if isinstance(value, float) and value.is_integer():
            text = str(int(value))
        names = self._names_of(model)
        ids = names.get(text)
        if not ids:
            folded = text.casefold()
            ids = [i for name, found in names.items() if name.casefold() == folded for i in found]
        if not ids:
            raise ValueError(_("« {value} » : aucun enregistrement de ce nom.", value=text))
        if len(set(ids)) > 1:
            raise ValueError(_("« {value} » : plusieurs enregistrements portent ce nom ; utilisez son identifiant externe (colonne « …/id »).", value=text))
        return ids[0]

    def by_external_id(self, model, value: Any) -> int:
        text = str(value).strip()
        record_id = find_by_external_id(self.db, model, text)
        # Un enregistrement que l'utilisateur ne peut pas lire est traité comme introuvable : rien
        # ne doit laisser deviner qu'il existe.
        if record_id is None or self.db.get(model, record_id) is None:
            raise ValueError(_("Identifiant externe introuvable : {value}.", value=text))
        return record_id

    def resolve(self, model, value: Any, by_external_id: bool) -> int:
        return self.by_external_id(model, value) if by_external_id else self.by_name(model, value)


def _related_column(model, exchange_field: ExchangeField):
    """Colonne de la cible d'un champ lié (type de la valeur à convertir)."""
    from sqlalchemy import inspect as sa_inspect

    descriptor = getattr(model, exchange_field.name)
    rel = sa_inspect(model).relationships.get(descriptor.relation_name) if descriptor.relation_name in sa_inspect(model).relationships else None
    if rel is None:
        return None
    return rel.mapper.class_.__table__.columns.get(descriptor.target_field)


def _field_value(db, resolver: _Resolver, model, target: Target, value: Any) -> tuple[str, Any]:
    """(clé à écrire, valeur convertie) pour une cellule. Lève ValueError (message affichable)."""
    exchange_field = target.field
    assert exchange_field is not None  # `_collect` écarte les colonnes « id » (sans champ)
    if exchange_field.kind == "many2one" or (exchange_field.kind == "related" and exchange_field.target):
        if _is_empty(value):
            return exchange_field.name, None
        return exchange_field.name, resolver.resolve(exchange_field.target, value, target.by_external_id)
    if exchange_field.kind == "many2many":
        items = [] if _is_empty(value) else [item for item in str(value).split(LIST_SEPARATOR) if item.strip()]
        return exchange_field.name, [resolver.resolve(exchange_field.target, item, target.by_external_id) for item in items]
    if exchange_field.kind == "related":
        column = _related_column(model, exchange_field)
        try:
            python_type = column.type.python_type if column is not None else None
        except NotImplementedError:
            python_type = None
        return exchange_field.name, convert_scalar(exchange_field, value, python_type)
    return exchange_field.name, convert_scalar(exchange_field, value)


# --------------------------------------------------------------------------------------------------
# Plan et écriture
# --------------------------------------------------------------------------------------------------

@dataclass
class _ChildLine:
    line: int
    cells: dict[int, Any]


@dataclass
class _Record:
    line: int
    lines: list[int]
    cells: dict[int, Any]
    children: list[_ChildLine] = field(default_factory=list)


def _group_records(table: Table, targets: list[Optional[Target]], first_line: int) -> tuple[list[_Record], list[ImportIssue]]:
    parent_columns = [i for i, t in enumerate(targets) if t is not None and t.child is None]
    child_columns = [i for i, t in enumerate(targets) if t is not None and t.child is not None]
    records: list[_Record] = []
    issues: list[ImportIssue] = []
    for offset, row in enumerate(table.rows):
        line = first_line + offset
        parent_cells = {i: row[i] for i in parent_columns if not _is_empty(row[i])}
        child_cells = {i: row[i] for i in child_columns if not _is_empty(row[i])}
        if not parent_cells and not child_cells:
            continue
        if parent_cells or not records:
            if not parent_cells:
                issues.append(ImportIssue(line, _("Ligne d'enfant sans enregistrement parent au-dessus.")))
                continue
            records.append(_Record(line=line, lines=[line], cells={i: row[i] for i in parent_columns}))
        else:
            records[-1].lines.append(line)
        if child_cells:
            records[-1].children.append(_ChildLine(line=line, cells={i: row[i] for i in child_columns}))
    return records, issues


def _error_message(error: Exception) -> str:
    if isinstance(error, IntegrityError):
        # Règle d'unicité (`_unique`, core/models/unique.py) : son message, sans le détail du moteur.
        violation = unique_violation_error(error)
        if violation is not None:
            return violation.message
        detail = str(getattr(error, "orig", error)).split("\n")[0]
        return _("Refusé par la base de données : {detail}", detail=detail)
    if isinstance(error, SQLAlchemyError):
        return _("Erreur de la base de données : {detail}", detail=str(error).split("\n")[0])
    return str(error)


def max_rows(db) -> int:
    from backend.app.core.data_exchange.settings import DATA_IMPORT_MAX_ROWS, DEFAULT_MAX_IMPORT_ROWS
    from backend.app.core.models.system_setting import SystemSetting

    value = SystemSetting.get_system_setting_value(db, DATA_IMPORT_MAX_ROWS)
    try:
        return int(value) if value not in (None, "") else DEFAULT_MAX_IMPORT_ROWS
    except ValueError:
        return DEFAULT_MAX_IMPORT_ROWS


def import_table(db, model, table: Table, mapping: list[Optional[str]], *, dry_run: bool,
                 replace_children: bool = False, first_line: int = 2) -> ImportReport:
    """
    Importe `table` dans `model` selon `mapping` (une cible par colonne, None pour l'ignorer). Mode
    Test (`dry_run`) ou erreur : tout est annulé avant de rendre le rapport. `first_line` : numéro,
    dans le fichier, de la première ligne de données (l'en-tête est la ligne 1).
    """
    report = ImportReport(dry_run=dry_run)
    if getattr(model, "__importable__", True) is False or not hasattr(model, "__table__"):
        raise ImportMappingError(_("Cette liste ne peut pas être importée."))
    if len(mapping) != len(table.header):
        raise ImportMappingError(_("La correspondance ne couvre pas toutes les colonnes du fichier."))
    limit = max_rows(db)
    if len(table.rows) > limit:
        raise ImportMappingError(_("Fichier trop long : {count} lignes, au plus {limit} par import (paramètre système DATA_IMPORT_MAX_ROWS).",
                                   count=len(table.rows), limit=limit))

    targets: list[Optional[Target]] = [resolve_target(model, path) if path else None for path in mapping]
    paths = [t.path for t in targets if t is not None]
    duplicates = {p for p in paths if paths.count(p) > 1}
    if duplicates:
        raise ImportMappingError(_("Plusieurs colonnes visent le même champ : {fields}.", fields=", ".join(sorted(duplicates))))
    if not paths:
        raise ImportMappingError(_("Aucune colonne n'est associée à un champ."))
    child_relations = {t.child.name for t in targets if t is not None and t.child is not None}
    if len(child_relations) > 1:
        raise ImportMappingError(_("Un import ne peut remplir qu'une seule relation à plusieurs lignes à la fois ({fields}).",
                                   fields=", ".join(sorted(child_relations))))
    for index, target in enumerate(targets):
        if target is None and not _is_empty(table.header[index]):
            report.warnings.append(ImportIssue(None, _("Colonne ignorée : « {column} ».", column=table.header[index]), table.header[index]))

    records, issues = _group_records(table, targets, first_line)
    report.errors.extend(issues)
    report.records = len(records)
    resolver = _Resolver(db)
    record_id_column = next((i for i, t in enumerate(targets) if t is not None and t.is_record_id), None)

    seen_ids: dict[str, int] = {}
    if record_id_column is not None:
        for record in records:
            value = record.cells.get(record_id_column)
            if _is_empty(value):
                continue
            key = str(value).strip()
            if key in seen_ids:
                for line in (seen_ids[key], record.line):
                    report.errors.append(ImportIssue(line, _("Identifiant externe présent deux fois dans le fichier : {value}.", value=key), "id"))
            else:
                seen_ids[key] = record.line

    from backend.app.core.database import ensure_transaction_begun

    ensure_transaction_begun(db)
    for record in records:
        try:
            with db.begin_nested():
                created = _apply_record(db, model, record, targets, record_id_column, resolver, replace_children, report)
            if created:
                report.created += 1
            else:
                report.updated += 1
        except _RecordError as error:
            report.errors.extend(error.issues)
        except FieldValidationError as error:
            # Refus champ par champ de l'ORM (bornes déclarées, core/models/bounds.py) : un message
            # par champ, sur la ligne du fichier.
            report.errors.extend(ImportIssue(record.line, entry["message"], entry["field"]) for entry in error.fields)
        except (ValueError, AccessDeniedError, RuntimeError, SQLAlchemyError) as error:
            report.errors.append(ImportIssue(record.line, _error_message(error)))
        resolver.forget(model)

    report.errors.sort(key=lambda issue: (issue.line or 0))
    if dry_run or report.errors:
        db.rollback()
    return report


class _RecordError(Exception):
    def __init__(self, issues: list[ImportIssue]):
        super().__init__("; ".join(issue.message for issue in issues))
        self.issues = issues


def _collect(db, resolver, model, targets, cells: dict[int, Any], line: int, header_of) -> tuple[dict, list[ImportIssue]]:
    vals, issues = {}, []
    for index, value in cells.items():
        target = targets[index]
        if target is None or target.field is None:
            continue
        try:
            key, converted = _field_value(db, resolver, model, target, value)
            vals[key if target.field.kind != "many2many" else target.field.name] = converted
        except (ValueError, AccessDeniedError) as error:
            issues.append(ImportIssue(line, f"{header_of(index)} : {error}", header_of(index)))
    return vals, issues


def _apply_record(db, model, record: _Record, targets, record_id_column, resolver, replace_children, report) -> bool:
    header_of = lambda index: targets[index].path  # noqa: E731
    issues: list[ImportIssue] = []
    vals, value_issues = _collect(db, resolver, model, targets, record.cells, record.line, header_of)
    issues.extend(value_issues)

    existing = None
    external_id = None
    if record_id_column is not None and not _is_empty(record.cells.get(record_id_column)):
        external_id = str(record.cells[record_id_column]).strip()
        record_pk = find_by_external_id(db, model, external_id)
        if record_pk is not None:
            existing = db.get(model, record_pk)
            if existing is None:
                issues.append(ImportIssue(record.line, _("Identifiant externe introuvable : {value}.", value=external_id), "id"))

    child_relation = next((t.child for t in targets if t is not None and t.child is not None), None)
    if child_relation is not None and (record.children or replace_children):
        commands, child_issues, removed = _child_commands(db, resolver, targets, record, child_relation, existing, replace_children)
        issues.extend(child_issues)
        vals[child_relation.name] = commands
        report.removed_children += removed

    if existing is None:
        # Pas de second message pour une colonne déjà en erreur (valeur introuvable ou illisible).
        reported = {targets[i].field.name for i in record.cells if targets[i] is not None and targets[i].field is not None
                    and any(issue.column == targets[i].path for issue in value_issues)}
        issues.extend(issue for issue in _missing_required(model, vals, record.line) if issue.column not in reported)
    if issues:
        raise _RecordError(issues)
    if existing is not None:
        existing.update(db, vals)
        return False
    if external_id is not None:
        vals[EXTERNAL_ID_COLUMN] = external_id
    model.create(db, vals)
    return True


def _missing_required(model, vals: dict, line: int) -> list[ImportIssue]:
    """
    Champs obligatoires absents d'une création, nommés par leur libellé — plutôt que le message brut
    de la base (« NOT NULL constraint failed: teachers.school_id »). Obligatoire : colonne non nulle
    sans valeur par défaut, ou déclarée obligatoire par un module (`info["required"]`).
    """
    issues = []
    fields = field_map(model)
    for column in model.__table__.columns:
        if column.primary_key or column.name not in fields:
            continue
        required = (not column.nullable and column.default is None and column.server_default is None) \
            or (column.info or {}).get("required")
        if required and vals.get(column.name) in (None, ""):
            issues.append(ImportIssue(line, _("Champ obligatoire manquant : {label}.", label=fields[column.name].label), column.name))
    return issues


def _child_commands(db, resolver, targets, record: _Record, relation: ExchangeField, parent, replace_children):
    child_model = relation.target
    header_of = lambda index: targets[index].path  # noqa: E731
    id_column = next((i for i, t in enumerate(targets) if t is not None and t.is_child_id), None)
    commands, issues, mentioned = [], [], set()
    for child in record.children:
        vals, child_issues = _collect(db, resolver, child_model, targets, child.cells, child.line, header_of)
        issues.extend(child_issues)
        command = dict(vals)
        if id_column is not None and not _is_empty(child.cells.get(id_column)):
            child_external_id = str(child.cells[id_column]).strip()
            child_pk = find_by_external_id(db, child_model, child_external_id)
            if child_pk is not None:
                if db.get(child_model, child_pk) is None:
                    issues.append(ImportIssue(child.line, _("Identifiant externe introuvable : {value}.", value=child_external_id), header_of(id_column)))
                    continue
                command["id"] = child_pk
                mentioned.add(child_pk)
            else:
                command[EXTERNAL_ID_COLUMN] = child_external_id
        commands.append(command)

    current = [child.id for child in (getattr(parent, relation.relation_key) or [])] if parent is not None else []
    kept = [child_id for child_id in current if child_id not in mentioned]
    if replace_children:
        return commands, issues, len(kept)
    # Ajouter et modifier : les enfants existants absents du fichier sont gardés tels quels (un id
    # nu, pour _apply_owned_collection_commands, veut dire « garder »).
    return kept + commands, issues, 0
