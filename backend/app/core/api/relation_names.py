"""
Nom des enregistrements liés, renvoyé avec chaque ligne (`relation_names`) — voir architecture.md
§ 18.D et l'audit d'architecture du 2026-12-29 (SEC-4, FRONT-6 point 1, SEP-5 temps 1).

**Le besoin.** Un widget de relation affiche le nom de la valeur choisie. Tant que ce nom venait
des seules options du widget (la collection cible chargée en entier), une valeur absente des
options (source filtrée, droit de lecture restreint, options pas encore chargées) était demandée au
serveur une par une, par une route `/{ressource}/{id}/display_name` qui lisait en mode système
**n'importe quel** enregistrement : un compte sans aucun droit obtenait ainsi le nom de tous les
élèves. Cette route est supprimée.

**Le mécanisme, celui d'Odoo.** Odoo renvoie `[id, display_name]` pour un many2one et lit ce nom
en mode `sudo` : le nom d'un enregistrement lié est donné **parce qu'il figure dans une ligne que
l'utilisateur a le droit de lire**, et seulement pour cela. Ici, la valeur des champs reste
inchangée (`teacher_id: 5`, `teacher_ids: [1, 2]`, contrat inchangé pour tout le front), et chaque
ligne porte en plus une clé `relation_names` :

    {"subject_id": [3, "Mathématiques"], "teacher_ids": [[1, "DUPONT Jean"], [2, "MARTIN Léa"]]}

— une paire `[id, nom]` pour une valeur simple, la liste des paires pour une valeur multiple, comme
Odoo. La paire porte l'identifiant : un formulaire où l'utilisateur a changé la valeur n'affiche
jamais l'ancien nom pour la nouvelle valeur.

**Les champs concernés** (`relation_fields`) : exactement ceux que le schéma publie avec une
`resource` — clé étrangère, champ calculé ou lié déclarant `info["resource"]`, et vrai many2many
(table d'association). Une relation possédée (one2many) n'en fait pas partie : ses lignes sont
lues depuis la ressource enfant (OwnedRelationField), avec leur propre nom.

**Les règles de lecture.**
- Les noms des cibles se lisent en **mode système, en lot** (une requête par ressource cible pour
  toute la page, jamais une par ligne) et **pour le seul nom** : un professeur que l'utilisateur
  ne peut pas lire garde son nom dans la ligne d'un cours qu'il peut lire.
- Seuls les identifiants présents dans les lignes renvoyées sont nommés : ces lignes ont déjà
  passé le filtre de lecture de l'utilisateur. Rien d'autre n'est lisible par ce chemin.
- Un many2many se lit, lui aussi, en mode système **pour ses identifiants** : le lien
  (« ce cours a ce professeur ») appartient à la ligne lisible. Sans cela, le chargement de la
  collection, filtré par les règles de la cible, ferait disparaître le professeur de la relation
  (architecture.md § 18.M). Une relation possédée reste filtrée.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Collection, Dict, Iterable, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

if TYPE_CHECKING:
    from backend.app.core.models.base import CRUDMixin

#: Clé ajoutée à chaque ligne sérialisée.
RELATION_NAMES_FIELD = "relation_names"

# Taille des lots `IN (…)` : bien en deçà de la limite de variables de SQLite.
_CHUNK = 500


@dataclass(frozen=True)
class RelationField:
    """Un champ de relation d'une ligne : son nom, le modèle cible et, pour un many2many, la
    relation SQLAlchemy dont les identifiants se relisent en mode système."""
    name: str
    target: type[CRUDMixin]
    link: Optional[str] = None

    @property
    def link_key(self) -> str:
        """`link` d'un many2many (les seuls champs qu'on relit en mode système l'ont tous)."""
        assert self.link is not None, f"« {self.name} » n'est pas un many2many"
        return self.link


_FIELDS_CACHE: Dict[type, tuple] = {}


def _model_for_resource(resource: Optional[str]) -> Optional[type[CRUDMixin]]:
    """Modèle SQL d'une ressource, ou None (ressource inconnue ou virtuelle : rien à nommer)."""
    if not resource:
        return None
    from backend.app.core.api.generic import MODEL_MAP
    from backend.app.core.models.base import CRUDMixin

    model = MODEL_MAP.get(resource)
    # Un modèle SQL dérive de `Base`, donc de CRUDMixin ; une ressource transitoire, non.
    if not (isinstance(model, type) and issubclass(model, CRUDMixin)):
        return None
    if not hasattr(model, "__mapper__") or not hasattr(model, "id"):
        return None
    return model


def relation_fields(model: type) -> tuple:
    """
    Champs de relation de `model` dont la ligne porte le nom : ceux que le schéma publie avec une
    `resource` (voir `generic.py::make_pydantic_model`), hors relations possédées. Calculé une fois
    par modèle.
    """
    cached = _FIELDS_CACHE.get(model)
    if cached is not None:
        return cached
    from backend.app.core.api.generic import _collection_field_name
    from backend.app.core.models.base import TransientModel

    found: List[RelationField] = []
    seen: set = set()

    def add(name: str, resource: Optional[str], link: Optional[str] = None) -> None:
        target = _model_for_resource(resource)
        if target is not None and name not in seen:
            seen.add(name)
            found.append(RelationField(name, target, link))

    is_transient = isinstance(model, type) and issubclass(model, TransientModel)
    if is_transient:
        for name in getattr(model, "_fields", []):
            add(name, (getattr(model, "_field_info", {}) or {}).get(name, {}).get("resource"))
    else:
        table = getattr(model, "__table__", None)
        for column in (table.columns if table is not None else []):
            info = column.info or {}
            if info.get("private"):
                continue
            # Même règle que le schéma : la cible de la clé étrangère, sinon `info["resource"]`.
            foreign_keys = list(column.foreign_keys)
            resource = foreign_keys[0].column.table.name if foreign_keys else info.get("resource")
            add(column.name, resource)
        for name in list(getattr(model, "_fields", [])) + list(getattr(model, "_extra_fields", [])):
            info = getattr(getattr(model, name, None), "info", None)
            if isinstance(info, dict):
                add(name, info.get("resource"))
        mapper = getattr(model, "__mapper__", None)
        for rel in (mapper.relationships if mapper is not None else []):
            if rel.uselist and rel.secondary is not None:
                add(_collection_field_name(rel.key), getattr(rel.mapper.class_, "__tablename__", None), rel.key)

    result = tuple(found)
    _FIELDS_CACHE[model] = result
    return result


def _ids_in(value: Any) -> Iterable[int]:
    values = value if isinstance(value, (list, tuple)) else [value]
    return [v for v in values if isinstance(v, int) and not isinstance(v, bool)]


def _chunks(ids: Iterable[int]) -> Iterable[List[int]]:
    ordered = sorted(ids)
    for start in range(0, len(ordered), _CHUNK):
        yield ordered[start:start + _CHUNK]


def _system_link_ids(db: Session, model: type[CRUDMixin], records: list, links: List[RelationField]) -> Dict[int, Dict[str, List[int]]]:
    """Identifiants des many2many de chaque ligne, lus en mode système : une requête pour les
    lignes, puis une par relation (selectinload), pour toute la page."""
    ids = [record.id for record in records if getattr(record, "id", None) is not None]
    if not ids or not links:
        return {}
    result: Dict[int, Dict[str, List[int]]] = {}
    from backend.app.core.system_mode import sudo

    options = [selectinload(getattr(model, field.link_key)) for field in links]
    # Mode système délibéré : seuls les IDENTIFIANTS des liens de lignes que l'utilisateur lit
    # sortent d'ici (le lien appartient à la ligne) ; les cibles restent soumises à ses droits.
    with sudo(db) as sdb:
        for chunk in _chunks(ids):
            for copy in sdb.scalars(select(model).where(model.id.in_(chunk)).options(*options)):
                result[copy.id] = {field.name: [item.id for item in getattr(copy, field.link_key)] for field in links}
    return result


def _translated_name(record: Any) -> str:
    """Nom d'usage, traduit quand il reprend une valeur livrée par un module (« Demi-pensionnaire »)."""
    from backend.app.core.i18n import DELIVERED_TEXT_COLUMNS, translate_delivered_values

    values = {"display_name": record.display_name}
    for column in DELIVERED_TEXT_COLUMNS:
        if column in getattr(type(record), "__table__").columns:
            values[column] = getattr(record, column)
    return translate_delivered_values(record.__tablename__, values)["display_name"]


def _path_loader(model: type, path: str):
    """`(selectinload(…).selectinload(…), modèle au bout du chemin)` pour un chemin de relations
    à points (« partition.division ») ; None si un maillon n'est pas une relation de l'ORM."""
    current, loader = model, None
    for key in path.split("."):
        prop = getattr(getattr(current, key, None), "property", None)
        if prop is None or not hasattr(prop, "mapper"):
            return None
        attribute = getattr(current, key)
        loader = selectinload(attribute) if loader is None else loader.selectinload(attribute)
        current = prop.mapper.class_
    return (loader, current) if loader is not None else None


def relation_path_options(model: type, paths: Iterable[str]) -> list:
    """
    Options de chargement en lot (`selectinload`) des relations désignées par des chemins à points
    — celles que lisent les champs calculés d'une liste (`depends`, champs liés, voir
    `core/models/base.py::field_depends`). Un chemin qui ne désigne pas une relation est ignoré.
    """
    options = []
    for path in paths:
        found = _path_loader(model, path)
        if found is not None:
            options.append(found[0])
    return options


def display_name_loader_options(model: type, depth: int = 2) -> list:
    """
    Options de chargement des relations que lit le `display_name` de `model`
    (`CRUDMixin.display_name_depends`, le `@api.depends` d'Odoo), et, en cascade, de celles que
    lit le nom de chaque cible (profondeur bornée, comme le calcul des noms imbriqués). Un chemin
    qui ne désigne pas une relation est ignoré (voir le test de cohérence des déclarations).
    """
    if depth <= 0 or not hasattr(model, "display_name_depends"):
        return []
    options = []
    for path in model.display_name_depends():
        found = _path_loader(model, path)
        if found is None:
            continue
        loader, current = found
        nested = display_name_loader_options(current, depth - 1)
        options.append(loader.options(*nested) if nested else loader)
    return options


def _read_names(db: Session, wanted: Dict[type[CRUDMixin], set]) -> Dict[type, Dict[int, str]]:
    """Noms des identifiants demandés : une requête par modèle cible (par lot de 500), plus une
    par relation que lit leur nom."""
    names: Dict[type, Dict[int, str]] = defaultdict(dict)
    if not wanted:
        return names
    from backend.app.core.system_mode import sudo

    # Mode système délibéré : seul le NOM des cibles sort, et seulement pour les identifiants
    # présents dans des lignes que l'utilisateur a le droit de lire (audit SEC-4).
    with sudo(db) as sdb:
        for target, ids in wanted.items():
            # Relations lues par le nom (« partition.division ») chargées en lot avec les cibles.
            options = display_name_loader_options(target)
            for chunk in _chunks(ids):
                for record in sdb.scalars(select(target).where(target.id.in_(chunk)).options(*options)):
                    names[target][record.id] = _translated_name(record)
    return names


def attach_relation_names(db: Session, records: list, rows: List[Dict[str, Any]], fields: Optional[Collection[str]] = None) -> None:
    """
    Ajoute `relation_names` à chaque ligne sérialisée (`rows[i]` est celle de `records[i]`, tous du
    même modèle), et, pour un utilisateur restreint, remplace les identifiants des many2many par
    ceux lus en mode système. Coût fixe pour la page : une requête par relation many2many (si
    l'utilisateur est restreint) et une par modèle cible. `fields` : projection de la liste — seuls
    les liens demandés sont nommés (None : tous).
    """
    if not records:
        return
    named_fields = tuple(field for field in relation_fields(type(records[0])) if fields is None or field.name in fields)
    if not named_fields:
        if fields is not None:
            for row in rows:
                row[RELATION_NAMES_FIELD] = {}
        return
    from backend.app.core.system_mode import is_restricted

    links = [field for field in named_fields if field.link]
    system_links = _system_link_ids(db, type(records[0]), records, links) if links and is_restricted(db) else {}

    wanted: Dict[type[CRUDMixin], set] = defaultdict(set)
    for record, row in zip(records, rows):
        record_id = getattr(record, "id", None)
        row_links = system_links.get(record_id) if record_id is not None else None
        for field in named_fields:
            if row_links is not None and field.name in row_links:
                row[field.name] = row_links[field.name]
            wanted[field.target].update(_ids_in(row.get(field.name)))
    wanted = {target: ids for target, ids in wanted.items() if ids}
    names = _read_names(db, wanted)

    for row in rows:
        named: Dict[str, Any] = {}
        for field in named_fields:
            value = row.get(field.name)
            known = names.get(field.target, {})
            if isinstance(value, (list, tuple)):
                pairs = [[v, known[v]] for v in _ids_in(value) if v in known]
                if pairs:
                    named[field.name] = pairs
            elif value in known:
                named[field.name] = [value, known[value]]
        row[RELATION_NAMES_FIELD] = named
