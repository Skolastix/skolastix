"""
Lignes d'un export, lues **avec les droits de l'utilisateur** (architecture.md § 29, § 18.M).

- **Quelles lignes** : des identifiants désignés (la sélection, ou la liste filtrée telle que l'écran
  l'affiche) passent par `browse()`, qui refuse un lot incomplet plutôt que de rendre un fichier
  amputé d'apparence complète ; sans identifiants, un domaine passe par `read()`, qui filtre.
- **Suivi des relations** (`teacher_id/email`) : chaque relation est chargée en une requête pour
  toutes les lignes (`selectinload`), avec les règles de lecture de l'utilisateur. Une cible qu'il ne
  peut pas lire donne une cellule vide — sauf son nom, toujours visible (§ 18.D).
- **Valeurs** : affichées (libellé d'une sélection, nom de la cible d'un many2one, noms séparés par
  des virgules pour une collection), ou, dans un export **compatible import**, celles que l'import
  relira : valeur brute d'une sélection, identifiant externe (`champ/id`) d'une cible.
"""
from __future__ import annotations

import enum
from typing import Any, Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.app.core.data_exchange.fields import ExchangeField, FieldPath, resolve_path
from backend.app.core.data_exchange.formats import Table
from backend.app.core.i18n import _
from backend.app.core.models.base import AccessDeniedError
from backend.app.core.richtext import RichText, html_to_text

LIST_SEPARATOR = ", "


class _Names:
    """Noms affichés lus en mode système, par lot et mis en cache : un nom reste toujours visible."""

    def __init__(self, db):
        self.db = db
        self.cache: dict[tuple, Optional[str]] = {}

    def of(self, model, ids: Iterable[int]) -> dict[int, Optional[str]]:
        from backend.app.core.system_mode import sudo

        ids = [i for i in dict.fromkeys(ids) if i is not None]
        missing = [i for i in ids if (model, i) not in self.cache]
        if missing:
            # Mode système délibéré : seul le nom (display_name) des cibles sort, jamais l'objet.
            with sudo(self.db) as sdb:
                for record in sdb.scalars(select(model).where(model.id.in_(missing))).all():
                    self.cache[(model, record.id)] = record.display_name
            for i in missing:
                self.cache.setdefault((model, i), None)
        return {i: self.cache[(model, i)] for i in ids}


def _external_ids(db, model, ids: Iterable[int]) -> dict[int, Optional[str]]:
    """
    Identifiants externes, lus par une requête sur les colonnes (pas sur les objets : aucun filtre de
    lecture ne s'applique, comme pour un nom affiché). Une ligne qui n'en a pas encore — insérée en
    SQL brut depuis le dernier balayage — en reçoit un ici (filet de sécurité, voir
    external_ids.ensure_external_ids).
    """
    from backend.app.core.data_exchange.external_ids import ensure_external_ids

    ids = [i for i in dict.fromkeys(ids) if i is not None]
    if not ids or not hasattr(model, "external_id"):
        return {}
    table = model.__table__
    rows = db.execute(select(table.c.id, table.c.external_id).where(table.c.id.in_(ids))).all()
    if any(row.external_id is None for row in rows):
        ensure_external_ids(db, model, [row.id for row in rows if row.external_id is None])
        rows = db.execute(select(table.c.id, table.c.external_id).where(table.c.id.in_(ids))).all()
    return {row.id: row.external_id for row in rows}


def load_records(db, model, ids: Optional[list[int]], domain: Optional[dict], paths: list[FieldPath]) -> list:
    """Lignes de l'export, relations des chemins préchargées en une requête par relation."""
    records = model.browse(db, ids) if ids is not None else model.read(db, domain=domain or {})
    options = []
    for field_path in paths:
        if not field_path.steps:
            continue
        loader = None
        current = model
        for step in field_path.steps:
            attribute = getattr(current, step.relation_key)
            loader = selectinload(attribute) if loader is None else loader.selectinload(attribute)
            current = step.target
        if loader is not None:  # toujours : le chemin a au moins une étape (voir plus haut)
            options.append(loader)
    if options and records:
        db.scalars(select(model).where(model.id.in_([r.id for r in records])).options(*options)).all()
    return records


def _follow(objects: list, step: ExchangeField) -> list:
    """Objets atteints en suivant `step` depuis `objects` (une cible illisible est ignorée)."""
    reached: list[Any] = []
    for obj in objects:
        try:
            value = getattr(obj, step.relation_key)
        except AccessDeniedError:
            continue
        if value is None:
            continue
        reached.extend(value if isinstance(value, (list, tuple, set)) else [value])
    return reached


def _option_label(exchange_field: ExchangeField, value: Any) -> Any:
    raw = value.value if isinstance(value, enum.Enum) else value
    for option in exchange_field.options:
        if option["value"] == raw:
            return option["label"]
    return raw


def _is_richtext(leaf: ExchangeField) -> bool:
    table = getattr(leaf.model, "__table__", None)
    column = table.columns.get(leaf.name) if table is not None and leaf.kind == "column" else None
    return column is not None and isinstance(column.type, RichText)


def _leaf_values(db, objects: list, field_path: FieldPath, names: _Names, import_compatible: bool) -> list:
    leaf = field_path.leaf
    if field_path.external_id:
        if not objects:
            return []
        model = type(objects[0])
        mapping = _external_ids(db, model, [o.id for o in objects])
        return [mapping.get(o.id) for o in objects]

    assert leaf is not None  # seul « champ/id » (external_id, ci-dessus) n'a pas de feuille
    values: list[Any] = []
    for obj in objects:
        try:
            if leaf.kind == "many2one":
                target_id = getattr(obj, leaf.name)
                if target_id is None:
                    values.append(None)
                elif import_compatible and leaf.target is not None:
                    values.append(_external_ids(db, leaf.target, [target_id]).get(target_id))
                else:
                    values.append(names.of(leaf.target, [target_id]).get(target_id) if leaf.target else target_id)
            elif leaf.kind in ("many2many", "one2many"):
                related = getattr(obj, leaf.relation_key) or []
                if import_compatible:
                    mapping = _external_ids(db, leaf.target, [r.id for r in related])
                    items = [mapping.get(r.id) for r in related]
                else:
                    mapping = names.of(leaf.target, [r.id for r in related])
                    items = [mapping.get(r.id) for r in related]
                values.append(LIST_SEPARATOR.join(item for item in items if item))
            else:
                value = getattr(obj, leaf.name)
                if leaf.kind == "related" and leaf.target is not None and isinstance(value, int) \
                        and not isinstance(value, bool):
                    # Champ lié qui recopie une clé étrangère : le nom de la cible (ou son
                    # identifiant externe dans un export compatible import), pas son identifiant.
                    value = (_external_ids(db, leaf.target, [value]) if import_compatible
                             else names.of(leaf.target, [value])).get(value)
                elif isinstance(value, enum.Enum) or leaf.options:
                    value = (value.value if isinstance(value, enum.Enum) else value) if import_compatible \
                        else _option_label(leaf, value)
                elif not import_compatible and _is_richtext(leaf):
                    # Texte mis en forme : le texte brut, sans balises (core/richtext.py) ; un export
                    # compatible import garde la valeur stockée, pour qu'un réimport ne perde rien.
                    value = html_to_text(value) or None
                values.append(value)
        except AccessDeniedError:
            values.append(None)
    return values


def _cell(values: list) -> Any:
    values = [v for v in values if v is not None and v != ""]
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    return LIST_SEPARATOR.join(str(v) for v in values)


def compatible_paths(model, paths: list[str]) -> list[str]:
    """
    Chemins d'un export compatible import : la colonne `id` en tête, et chaque relation désignée par
    l'identifiant externe de sa cible (`champ/id`) — ce que l'import relira sans ambiguïté, là où un
    nom peut être porté par deux enregistrements. Un chemin qui traverse déjà une relation reste tel
    quel.
    """
    from backend.app.core.data_exchange.fields import field_map

    fields = field_map(model)
    result = [] if "id" in paths else ["id"]
    for path in paths:
        parts = path.split("/")
        exchange_field = fields.get(parts[0])
        if len(parts) == 1 and exchange_field is not None and exchange_field.kind in ("many2one", "many2many"):
            path = f"{path}/id"
        if exchange_field is not None and exchange_field.kind == "one2many" and f"{parts[0]}/id" not in result:
            # Identifiant de chaque enfant : un réimport met à jour les enfants au lieu d'en créer
            # de nouveaux.
            result.append(f"{parts[0]}/id")
        if path not in result:
            result.append(path)
    return result


def _is_child_path(field_path: FieldPath) -> bool:
    return bool(field_path.steps) and field_path.steps[0].kind == "one2many"


def export_table(db, model, *, paths: list[str], ids: Optional[list[int]] = None, domain: Optional[dict] = None,
                 import_compatible: bool = False, labels: Optional[dict] = None) -> Table:
    """
    En-tête et lignes de l'export de `model`. `paths` : chemins des colonnes, dans l'ordre. Un export
    compatible import commence par la colonne `id` (identifiant externe), désigne les relations par
    `champ/id`, titre ses colonnes par leur chemin technique, que l'import reconnaîtra, et écrit une
    relation one2many sur une ligne par enfant (colonnes du parent remplies sur la première seulement).
    """
    if import_compatible:
        paths = compatible_paths(model, paths)
    resolved = [resolve_path(model, path) for path in paths]
    for field_path in resolved:
        if field_path.leaf is not None and not field_path.leaf.exportable:
            raise ValueError(_("Le champ « {label} » ne peut pas être exporté.", label=field_path.label))
    records = load_records(db, model, ids, domain, resolved)
    names = _Names(db)

    if import_compatible:
        header = [field_path.path for field_path in resolved]
    else:
        labels = labels or {}
        header = [labels.get(field_path.path) or field_path.label for field_path in resolved]

    child_relations = {fp.steps[0].relation for fp in resolved if _is_child_path(fp)}
    expand = import_compatible and len(child_relations) == 1
    rows = []
    for record in records:
        if expand:
            rows.extend(_child_rows(db, record, resolved, names))
            continue
        row = []
        for field_path in resolved:
            objects = [record]
            for step in field_path.steps:
                objects = _follow(objects, step)
            row.append(_cell(_leaf_values(db, objects, field_path, names, import_compatible)))
        rows.append(row)
    return Table(header=header, rows=rows)


def _child_rows(db, record, resolved: list[FieldPath], names: _Names) -> list[list]:
    """Un enregistrement et ses enfants one2many : une ligne par enfant (format relu par l'import)."""
    child_step = next(fp.steps[0] for fp in resolved if _is_child_path(fp))
    try:
        children = list(getattr(record, child_step.relation_key) or [])
    except AccessDeniedError:
        children = []
    rows = []
    for index in range(max(1, len(children))):
        row: list[Any] = []
        for field_path in resolved:
            if _is_child_path(field_path):
                if index >= len(children):
                    row.append(None)
                    continue
                objects = [children[index]]
                for step in field_path.steps[1:]:
                    objects = _follow(objects, step)
                child_path = FieldPath(path=field_path.path, steps=field_path.steps[1:], leaf=field_path.leaf,
                                       external_id=field_path.external_id)
                row.append(_cell(_leaf_values(db, objects, child_path, names, True)))
            elif index == 0:
                objects = [record]
                for step in field_path.steps:
                    objects = _follow(objects, step)
                row.append(_cell(_leaf_values(db, objects, field_path, names, True)))
            else:
                row.append(None)
        rows.append(row)
    return rows
