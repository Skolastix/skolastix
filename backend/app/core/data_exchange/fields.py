"""
Catalogue des champs exportables et importables d'un modèle, **déduit du modèle lui-même** : colonnes,
relations, champs liés (`related_field`) et champs calculés (`@exposed`), avec les mêmes règles que le
schéma publié par l'API générique (`generic.py::make_pydantic_model`). Aucune déclaration par modèle :
un champ ajouté par un module y apparaît d'office, à la place qu'il déclare.

| Nature        | Export | Import                          |
|---------------|--------|---------------------------------|
| colonne       | oui    | oui (sauf champs d'audit)       |
| colonne privée, binaire | non | non                     |
| many2one      | oui    | oui (par nom, ou `champ/id`)    |
| champ lié     | oui    | oui, sauf s'il est en lecture seule |
| champ calculé | oui    | non                             |
| many2many     | oui    | oui (liste séparée par des virgules) |
| one2many possédé | oui | oui (une ligne par enfant)      |
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any, Optional

from sqlalchemy import LargeBinary
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import RelationshipDirection

from backend.app.core.i18n import gettext
from backend.app.core.images import THUMBNAIL_OF
from backend.app.core.models.stored import is_stored

AUDIT_COLUMNS = ("create_user_id", "write_user_id", "create_date", "write_date")
# Colonnes techniques jamais proposées en tant que telles : `id` et `external_id` forment la colonne
# « id » d'un export compatible import (voir export.py).
TECHNICAL_COLUMNS = ("id", "external_id")
BINARY_UI_TYPES = ("binary", "image")


@dataclass
class ExchangeField:
    name: str                       # clé technique : nom de colonne d'un export compatible import
    label: str                      # libellé traduit
    kind: str                       # column | many2one | related | computed | many2many | one2many
    model: type
    target: Optional[type] = None   # modèle visé (relations)
    relation: Optional[str] = None  # nom de la relation SQLAlchemy (many2one, collections)
    python_type: Any = None
    enum_class: Optional[type[enum.Enum]] = None
    options: list = field(default_factory=list)   # [{value, label}] d'un champ de sélection
    nullable: bool = True
    importable: bool = True
    exportable: bool = True

    @property
    def is_relation(self) -> bool:
        return self.kind in ("many2one", "many2many", "one2many")

    @property
    def relation_key(self) -> str:
        """
        `relation` d'un champ qu'on suit : étape d'un chemin (`resolve_path` refuse une étape sans
        relation), collection (`model_fields` la renseigne toujours). Un many2one sans relation
        SQLAlchemy reste possible ailleurs : là, lire `relation`.
        """
        assert self.relation is not None, f"« {self.name} » n'a pas de relation SQLAlchemy"
        return self.relation

    def as_dict(self) -> dict:
        return {
            "name": self.name, "label": self.label, "kind": self.kind,
            "resource": getattr(self.target, "__tablename__", None),
            "importable": self.importable, "exportable": self.exportable,
            "required": not self.nullable and self.kind == "column",
        }


def _label(info: Optional[dict], name: str) -> str:
    label = (info or {}).get("label")
    return gettext(label) if label else name


def _options(info: Optional[dict]) -> list:
    options = (info or {}).get("options") or []
    if callable(options):
        options = options()
    return [{"value": option["value"], "label": gettext(option["label"])} for option in options
            if isinstance(option, dict) and "value" in option and "label" in option]


def collection_field_name(key: str) -> str:
    """Nom publié d'une relation collection (même règle que generic.py)."""
    if key.endswith("ies"):
        return f"{key[:-3]}y_ids"
    if key.endswith("s"):
        return f"{key[:-1]}_ids"
    return f"{key}_ids"


def _many2one_relation(mapper, column) -> Optional[str]:
    for rel in mapper.relationships:
        if rel.direction is RelationshipDirection.MANYTOONE and column in rel.local_columns:
            return rel.key
    return None


def _related_target(mapper, descriptor) -> Optional[type]:
    """
    Modèle désigné par un champ lié qui recopie une clé étrangère (ex. `ClassPart.division_id`, la
    classe de la partition) : l'export montre alors le nom de cette cible, pas son identifiant.
    """
    column = descriptor.target_column(mapper.class_)
    if column is None or not column.foreign_keys:
        return None
    target_table = next(iter(column.foreign_keys)).column.table
    return next((m.class_ for m in mapper.class_.registry.mappers if m.local_table is target_table), None)


def model_fields(model) -> list[ExchangeField]:
    """Champs d'échange d'un modèle mappé, dans l'ordre des écrans (colonnes, dérivés, relations)."""
    from backend.app.core.modules import field_order, ordered_names

    if not hasattr(model, "__mapper__"):
        return []
    mapper = sa_inspect(model)
    places = field_order(model)
    result: list[ExchangeField] = []

    columns = {column.name: column for column in model.__table__.columns}
    for name in ordered_names(list(columns), places):
        column = columns[name]
        info = column.info or {}
        # Colonnes compagnes d'une image (vignette, empreinte : core/images.py) : calculées d'après
        # la photo, qui n'est elle-même ni exportée ni importée.
        if name in TECHNICAL_COLUMNS or info.get("private") or isinstance(column.type, LargeBinary) \
                or info.get("type") in BINARY_UI_TYPES or info.get(THUMBNAIL_OF):
            continue
        try:
            python_type = column.type.python_type
        except NotImplementedError:
            python_type = None
        enum_class = getattr(column.type, "enum_class", None)
        if column.foreign_keys:
            target_table = next(iter(column.foreign_keys)).column.table
            target = next((m.class_ for m in model.registry.mappers if m.local_table is target_table), None)
            result.append(ExchangeField(
                name=name, label=_label(info, name), kind="many2one", model=model, target=target,
                relation=_many2one_relation(mapper, column), python_type=python_type,
                nullable=column.nullable and not info.get("required"),
                importable=name not in AUDIT_COLUMNS,
            ))
            continue
        result.append(ExchangeField(
            name=name, label=_label(info, name), kind="column", model=model, python_type=python_type,
            enum_class=enum_class if isinstance(enum_class, type) and issubclass(enum_class, enum.Enum) else None,
            options=_options(info), nullable=column.nullable and not info.get("required"),
            # Champ calculé stocké (core/models/stored.py) : exporté, jamais importé.
            importable=name not in AUDIT_COLUMNS and not is_stored(model, name),
        ))

    related = list(getattr(model, "_fields", []))
    computed = [name for name in getattr(model, "_extra_fields", []) if name not in related]
    for name in ordered_names(related + computed, places):
        descriptor = getattr(model, name, None)
        info = getattr(descriptor, "info", None) or {}
        if info.get("type") in BINARY_UI_TYPES:
            continue
        if name in related:
            # Nom pris dans `model._fields` : un `related_field` de la classe, jamais absent.
            assert descriptor is not None
            result.append(ExchangeField(
                name=name, label=_label(info, name), kind="related", model=model,
                relation=descriptor.relation_name, options=_options(info),
                target=_related_target(mapper, descriptor), importable=not info.get("readOnly"),
            ))
        else:
            result.append(ExchangeField(
                name=name, label=_label(info, name if name != "display_name" else gettext("Nom")),
                kind="computed", model=model, options=_options(info), importable=False,
            ))

    for rel in mapper.relationships:
        if not rel.uselist:
            continue
        name = collection_field_name(rel.key)
        result.append(ExchangeField(
            name=name, label=_label(rel.info, name), kind="many2many" if rel.secondary is not None else "one2many",
            model=model, target=rel.mapper.class_, relation=rel.key,
        ))
    return result


def field_map(model) -> dict[str, ExchangeField]:
    return {f.name: f for f in model_fields(model)}


@dataclass
class FieldPath:
    """Chemin d'export `a/b/c` résolu : les relations traversées, puis le champ final."""
    path: str
    steps: list[ExchangeField]      # relations traversées (many2one ou collections)
    leaf: Optional[ExchangeField]   # None pour « champ/id » (identifiant externe de la cible)
    external_id: bool = False

    @property
    def label(self) -> str:
        parts = [step.label for step in self.steps]
        if self.external_id:
            parts.append("ID")
        else:
            assert self.leaf is not None  # seul « champ/id » (external_id) n'a pas de feuille
            parts.append(self.leaf.label)
        return " / ".join(parts)


def resolve_path(model, path: str) -> FieldPath:
    """
    Résout `teacher_id/email`, `division_ids/name`, `teacher_id/id`… Lève ValueError (message
    affichable) pour un chemin inconnu ou un segment qui n'est pas une relation.
    """
    from backend.app.core.i18n import _

    parts = [part for part in path.split("/") if part]
    if not parts:
        raise ValueError(_("Chemin de champ vide."))
    current = model
    steps: list[ExchangeField] = []
    for index, part in enumerate(parts):
        last = index == len(parts) - 1
        if part == "id":
            if not last:
                raise ValueError(_("« id » ne peut être que le dernier segment d'un chemin : {path}", path=path))
            return FieldPath(path=path, steps=steps, leaf=None, external_id=True)
        fields = field_map(current)
        if part not in fields:
            raise ValueError(_("Champ inconnu « {part} » dans le chemin {path}.", part=part, path=path))
        exchange_field = fields[part]
        if last:
            return FieldPath(path=path, steps=steps, leaf=exchange_field)
        if not exchange_field.is_relation or exchange_field.target is None or exchange_field.relation is None:
            raise ValueError(_("« {part} » n'est pas une relation : le chemin {path} ne peut pas la traverser.", part=part, path=path))
        steps.append(exchange_field)
        current = exchange_field.target
    raise ValueError(_("Chemin de champ invalide : {path}", path=path))
