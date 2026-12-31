"""
Champs calculés **stockés**, le `store=True` d'Odoo (décision du 2026-12-30, suivi de l'audit
d'architecture, décision n° 5 ; architecture.md § 5.I).

Un champ calculé en Python n'a pas d'expression SQL : le serveur ne sait ni le trier, ni le filtrer,
ni le regrouper (§ 5.I, point 4). Plutôt que d'écrire le même calcul une seconde fois en SQL, sa
valeur est **stockée** dans une colonne de la table et tenue à jour par l'ORM :

    @exposed(store=True, depends=("mef_links.forecast_student_count",), info={…})
    @property
    def total_forecast_student_count(self) -> int:
        return sum(link.forecast_student_count or 0 for link in self.mef_links)

- **Déclaration** (`declare_stored_field`, appelée par `Base.__init_subclass__` et par
  `apply_extension` pour un champ ajouté par un module) : la propriété devient une colonne du même
  nom, du type de son annotation de retour (`int`, `float`, `bool`), non nulle avec une valeur par
  défaut en base (0 ou faux), en lecture seule, jamais recopiée ni importée, jamais acceptée en
  entrée par l'API. Un **lien** stocké (le `Many2one(compute=…, store=True)` d'Odoo, 2026-12-31) est
  annoté `-> Optional[int]` et publie sa ressource (`info={"resource": "ref_grades"}`, nom de la table
  cible) : sa colonne est une clé étrangère facultative (`ON DELETE SET NULL`), vide par défaut. Le calcul reste celui de la propriété (ou de la méthode `batch=`, qui calcule
  toute une liste en une fois).
- **Dépendances** : `depends`, des chemins pointés de relations terminés au besoin par une colonne
  (`courses.duration_minutes`, `classroom_requirements.classroom.children_classrooms`, ou une
  colonne de la ligne elle-même : `start_minutes_after_midnight`) ; `depends_models`, des noms de
  classes de modèles dont **toute** écriture recalcule tous les enregistrements (une dépendance qui
  n'est pas un chemin : les réglages de la grille, les paramètres système).
- **Recalcul** : trois écouteurs de la session. `before_flush` relève, dans l'état de la base AVANT
  l'écriture, les enregistrements concernés par chaque ligne modifiée ou supprimée (un élève qui
  change de classe concerne son ancienne classe) ; `after_flush` fait de même dans l'état APRÈS
  (sa nouvelle classe, une ligne créée) ; `after_flush_postexec` recalcule ces enregistrements **en
  lot** — une requête par relation lue, `selectinload` —, et écrit les valeurs qui ont changé en une
  seule requête `UPDATE` (plusieurs jeux de paramètres), dans la même transaction. Les valeurs sont
  aussi posées sur les objets déjà chargés (`set_committed_value`) : une lecture qui suit l'écriture,
  dans la même requête, voit la nouvelle valeur.
- **Droits** : comme chez Odoo, une valeur stockée est calculée **sans** les règles de lecture de
  l'utilisateur qui a déclenché l'écriture (mode système) — sans quoi elle dépendrait de qui a écrit
  en dernier. Les relevés passent par la connexion (pas de règle de l'ORM) et le calcul par la
  session elle-même quand l'utilisateur n'a aucune restriction, par la seconde session du mode
  système sinon (`system_mode.system_session`). Un champ stocké ne doit donc rien exposer qu'un
  lecteur du modèle n'ait le droit de voir (un compte, une somme de durées : oui ; un nom lu dans
  une table fermée : non).
- **Écritures qui échappent à l'ORM** (SQL brut des données de démonstration, d'un `hooks.py`, d'une
  migration ; cascade faite par la base seule ; restauration d'un fichier) : rien ne les voit.
  `recompute_stored_fields(db)` recalcule tout (fin de `init_demo.py`, migrations qui créent un champ
  stocké, commande `python -m backend.app.core.modules recompute`).

Limite assumée : un champ stocké ne dépend pas d'un champ stocké d'un AUTRE modèle (refusé à la
résolution des dépendances) ; sur le même modèle, les champs sont recalculés dans l'ordre de leur
déclaration, un champ peut donc lire un champ stocké déclaré avant lui.
"""
from __future__ import annotations

import typing
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional

from sqlalchemy import Boolean, Float, ForeignKey, Integer, bindparam, event, false, select, update
from sqlalchemy.orm import Session, mapped_column
from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.orm.util import identity_key

# Taille des paquets d'identifiants (relevés, rechargements) : sous la limite de variables de SQLite.
CHUNK = 500

# Clé de `Session.info` : enregistrements à recalculer, {modèle: _Pending}.
_PENDING = "skolastix_stored_pending"


@dataclass
class StoredField:
    """Un champ calculé stocké : son modèle, son nom, son calcul et ses dépendances déclarées."""
    model: type
    name: str
    compute: Callable[[Any], Any]
    batch: Optional[str]
    depends: tuple[str, ...]
    depends_models: tuple[str, ...]
    # Lien stocké (clé étrangère facultative) : une valeur vide reste vide, au lieu de 0.
    nullable: bool = False


# {modèle: {champ: StoredField}}, dans l'ordre de déclaration.
_FIELDS: dict[type, dict[str, StoredField]] = {}


def stored_fields(model: type) -> dict[str, StoredField]:
    """Champs stockés de `model` (et de ses classes parentes mappées), dans l'ordre de déclaration."""
    result: dict[str, StoredField] = {}
    for klass in reversed(getattr(model, "__mro__", ())):
        result.update(_FIELDS.get(klass, {}))
    return result


def is_stored(model: type, name: str) -> bool:
    return name in stored_fields(model)


def models_with_stored_fields() -> list[type]:
    return [model for model, fields in _FIELDS.items() if fields]


def is_stored_declaration(value: Any) -> bool:
    """Une propriété `@exposed(store=True)` (décorateur posé au-dessus ou au-dessous de `@property`)."""
    if not isinstance(value, property):
        return False
    return bool(getattr(value, "store", False) or getattr(value.fget, "store", False))


def _declaration(value: property, key: str):
    found = getattr(value, key, None)
    if found in (None, (), False):
        found = getattr(value.fget, key, found)
    return found


_COLUMN_TYPES: dict[Any, tuple[Any, Any, Any]] = {bool: (Boolean, False, false()), int: (Integer, 0, "0"), float: (Float, 0.0, "0")}


def declare_stored_field(model: type, name: str, value: property):
    """
    Transforme la propriété `@exposed(store=True)` `name` de `model` en colonne (renvoyée, à poser
    sur la classe par l'appelant) et l'inscrit au registre. Le type vient de l'annotation de retour.
    """
    compute = value.fget
    if compute is None:
        raise TypeError(f"{model.__name__}.{name} : un champ stocké est une propriété qui se lit.")
    try:
        hint = typing.get_type_hints(compute).get("return")
    except Exception as error:  # noqa: BLE001 — nom inconnu dans l'annotation
        raise TypeError(f"{model.__name__}.{name} : annotation de retour illisible ({error}).") from error
    link_info = getattr(value, "info", None) or getattr(compute, "info", None) or {}
    if hint == Optional[int] and not link_info.get("resource"):
        raise TypeError(f"{model.__name__}.{name} : un lien stocké (`-> Optional[int]`) publie sa ressource (`info={{\"resource\": …}}`).")
    if hint not in _COLUMN_TYPES and hint != Optional[int]:
        raise TypeError(
            f"{model.__name__}.{name} : un champ stocké est annoté `-> int`, `-> float`, `-> bool` "
            f"ou, pour un lien, `-> Optional[int]` (reçu {hint!r})."
        )
    info = dict(getattr(value, "info", None) or getattr(compute, "info", None) or {})
    info["readOnly"] = True
    info["copy"] = False
    link = hint == Optional[int]
    _FIELDS.setdefault(model, {})[name] = StoredField(
        model=model, name=name, compute=compute,
        batch=_declaration(value, "batch"),
        depends=tuple(_declaration(value, "depends") or ()),
        depends_models=tuple(_declaration(value, "depends_models") or ()),
        nullable=link,
    )
    _RESOLVED.clear()
    if link:
        return mapped_column(Integer, ForeignKey(f"{info['resource']}.id", ondelete="SET NULL"), nullable=True, index=True, info=info)
    column_type, default, server_default = _COLUMN_TYPES[hint]
    return mapped_column(column_type, nullable=False, default=default, server_default=server_default, info=info)


def declare_stored_fields(cls: type) -> None:
    """`Base.__init_subclass__` : chaque propriété stockée de la classe devient une colonne, avant la
    mise en correspondance déclarative (qui la mappe comme toute autre colonne)."""
    for name, value in list(cls.__dict__.items()):
        if is_stored_declaration(value):
            setattr(cls, name, declare_stored_field(cls, name, value))


# --------------------------------------------------------------------------------------------------
# Dépendances : qui recalculer quand une ligne change
# --------------------------------------------------------------------------------------------------

@dataclass
class _Trigger:
    """Une ligne de `level_model` qui change (un de `attrs`, ou n'importe quoi si None) concerne les
    enregistrements de `root` qu'on retrouve en remontant `rels` ; `everything` : tous."""
    root: type
    fields: set[str]
    rels: tuple = ()
    attrs: Optional[set[str]] = field(default_factory=set)
    everything: bool = False
    # Attributs de la ligne qui la font entrer dans le dernier maillon de `rels` ou en sortir : sans
    # eux, l'état d'avant l'écriture désigne les mêmes enregistrements que l'état d'après.
    membership: set[str] = field(default_factory=set)


# {classe d'une ligne modifiée: [_Trigger]}, calculé à la première écriture.
_RESOLVED: dict[type, list[_Trigger]] = {}


def _mapper(model: type):
    from sqlalchemy import inspect as sa_inspect

    return sa_inspect(model)


def _relation_keys_on_target(rel) -> set[str]:
    """Attributs d'une ligne de la cible de `rel` dont le changement la fait entrer dans la relation
    ou en sortir : sa clé étrangère vers la source (one2many), la relation inverse (many2many)."""
    target = rel.mapper
    keys: set[str] = set()
    for _local, remote in rel.local_remote_pairs:
        if remote.table is target.local_table and not remote.primary_key:
            keys.add(target.get_property_by_column(remote).key)
    for reverse in getattr(rel, "_reverse_property", ()) or ():
        keys.add(reverse.key)
    return keys


def _relation_keys_on_source(rel) -> set[str]:
    """Attributs de la source de `rel` dont le changement change ses lignes liées : la relation
    elle-même et sa clé étrangère (many2one)."""
    source = rel.parent
    keys = {rel.key}
    for local, _remote in rel.local_remote_pairs:
        if local.table is source.local_table and not local.primary_key:
            keys.add(source.get_property_by_column(local).key)
    return keys


def _parse_path(model: type, path: str) -> tuple[list, Optional[str]]:
    """(relations, colonne finale) d'un chemin pointé ; refuse ce qui n'est ni relation ni colonne."""
    from sqlalchemy.orm import ColumnProperty, RelationshipProperty

    rels: list = []
    current = model
    parts = path.split(".")
    for index, key in enumerate(parts):
        prop = _mapper(current).attrs.get(key)
        if isinstance(prop, RelationshipProperty):
            rels.append(prop)
            current = prop.mapper.class_
            continue
        if isinstance(prop, ColumnProperty) and index == len(parts) - 1:
            if current is not model and is_stored(current, key):
                raise TypeError(
                    f"{model.__name__} : la dépendance « {path} » désigne un champ stocké d'un autre "
                    "modèle, ce que le recalcul ne suit pas (core/models/stored.py)."
                )
            return rels, key
        raise TypeError(
            f"{model.__name__} : la dépendance « {path} » ne désigne pas une suite de relations "
            f"terminée au besoin par une colonne (« {key} »)."
        )
    return rels, None


def _model_by_name(name: str) -> type:
    from backend.app.core.models.base import Base

    for mapper in Base.registry.mappers:
        if mapper.class_.__name__ == name or getattr(mapper.class_, "__tablename__", None) == name:
            return mapper.class_
    raise TypeError(f"depends_models : modèle « {name} » inconnu.")


def _resolve() -> dict[type, list[_Trigger]]:
    if _RESOLVED or not _FIELDS:
        return _RESOLVED
    from sqlalchemy.orm import configure_mappers

    configure_mappers()
    merged: dict[tuple, _Trigger] = {}

    def add(level_model: type, root: type, name: str, rels: tuple, attrs: Optional[set], everything=False):
        key = (level_model, root, tuple(id(rel) for rel in rels), everything)
        membership = _relation_keys_on_target(rels[-1]) if rels else set()
        trigger = merged.get(key)
        if trigger is None:
            merged[key] = _Trigger(root=root, fields={name}, rels=rels, membership=membership,
                                   attrs=None if attrs is None else set(attrs), everything=everything)
            return
        trigger.fields.add(name)
        if trigger.attrs is not None:
            trigger.attrs = None if attrs is None else trigger.attrs | attrs

    for root, fields in _FIELDS.items():
        for name, stored in fields.items():
            for path in stored.depends:
                rels, final = _parse_path(root, path)
                add(root, root, name, (), _relation_keys_on_source(rels[0]) if rels else {final})
                for level in range(1, len(rels) + 1):
                    attrs = _relation_keys_on_target(rels[level - 1])
                    if level < len(rels):
                        attrs |= _relation_keys_on_source(rels[level])
                    elif final is not None:
                        attrs.add(final)
                    add(rels[level - 1].mapper.class_, root, name, tuple(rels[:level]), attrs)
            for model_name in stored.depends_models:
                add(_model_by_name(model_name), root, name, (), None, everything=True)

    resolved: dict[type, list[_Trigger]] = {}
    for (level_model, *_rest), trigger in merged.items():
        resolved.setdefault(level_model, []).append(trigger)
    _RESOLVED.update(resolved)
    return _RESOLVED


def check_declarations() -> None:
    """Résout toutes les dépendances déclarées (une erreur de chemin se voit au démarrage, et par le
    test du mécanisme, plutôt qu'à la première écriture)."""
    _RESOLVED.clear()
    _resolve()


def _triggers_for(obj: Any) -> list[_Trigger]:
    found: list[_Trigger] = []
    for klass in type(obj).__mro__:
        found.extend(_RESOLVED.get(klass, ()))
    return found


def _changed_keys(obj: Any) -> set[str]:
    from sqlalchemy import inspect as sa_inspect

    return set(sa_inspect(obj).committed_state)


def _parent_ids_in_memory(obj: Any, rel, before: bool) -> Optional[set]:
    """Identifiants des sources de `rel` (one2many) auxquelles la ligne `obj` est rattachée, lus sur
    sa clé étrangère sans requête — l'ancienne valeur avant l'écriture, la nouvelle après. None si
    `rel` n'est pas un one2many simple (table d'association, clé composée) : requête alors."""
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy.orm.interfaces import ONETOMANY

    if rel.direction is not ONETOMANY or rel.secondary is not None or len(rel.local_remote_pairs) != 1:
        return None
    local, remote = rel.local_remote_pairs[0]
    if not local.primary_key or remote.table is not rel.mapper.local_table:
        return None
    attribute = sa_inspect(obj).attrs[rel.mapper.get_property_by_column(remote).key]
    if before:
        history = attribute.history
        values = list(history.deleted) or list(history.unchanged)
    else:
        values = [attribute.value]
    return {value for value in values if value is not None}


def _walk_back(connection, rels: tuple, ids: set) -> set:
    """Identifiants des enregistrements de la racine reliés, par `rels`, aux lignes `ids` du bout du
    chemin : une requête par maillon (par paquets), sur la connexion — sans règle de lecture."""
    for rel in reversed(rels):
        if not ids:
            return set()
        source, target = rel.parent.class_, rel.mapper.class_
        attribute = getattr(source, rel.key)
        found: set = set()
        ordered = sorted(ids)
        for start in range(0, len(ordered), CHUNK):
            chunk = ordered[start:start + CHUNK]
            condition = attribute.any(target.id.in_(chunk)) if rel.uselist else attribute.has(target.id.in_(chunk))
            found.update(row[0] for row in connection.execute(select(source.id).where(condition)))
        ids = found
    return ids


class _Pending:
    """Enregistrements à recalculer d'un modèle : champs, identifiants (ou tous)."""

    def __init__(self):
        self.fields: set[str] = set()
        self.ids: set = set()
        self.everything = False


def _pending(session: Session) -> dict:
    return session.info.setdefault(_PENDING, {})


def _mark(session: Session, root: type, fields: Iterable[str], ids: Iterable = (), everything=False) -> None:
    entry = _pending(session).setdefault(root, _Pending())
    entry.fields.update(fields)
    entry.ids.update(i for i in ids if i is not None)
    entry.everything = entry.everything or everything


def _collect(session: Session, objects: Iterable[tuple[Any, Optional[set]]], *, before: bool) -> None:
    """Relève les enregistrements concernés par `objects` ((objet, attributs changés ou None pour
    une ligne créée ou supprimée)) dans l'état de la base — avant l'écriture (`before`) ou après :
    le premier maillon d'un one2many se lit sur la clé étrangère de la ligne, les suivants en une
    requête par maillon et par déclencheur."""
    walks: dict[tuple, tuple[_Trigger, tuple, set]] = {}
    for obj, keys in objects:
        for trigger in _triggers_for(obj):
            if trigger.attrs is not None and keys is not None and not (keys & trigger.attrs):
                continue
            if trigger.everything:
                _mark(session, trigger.root, trigger.fields, everything=True)
            elif not trigger.rels:
                if not before:
                    _mark(session, trigger.root, trigger.fields, (obj.id,))
            elif before and keys is not None and not (keys & trigger.membership):
                continue  # la ligne garde ses liens : l'état d'après désignera les mêmes enregistrements
            else:
                parents = _parent_ids_in_memory(obj, trigger.rels[-1], before)
                rels, ids = (trigger.rels[:-1], parents) if parents is not None else (trigger.rels, {obj.id})
                walks.setdefault((id(trigger), len(rels)), (trigger, rels, set()))[2].update(ids)
    if not walks:
        return
    connection = session.connection()
    for trigger, rels, ids in walks.values():
        ids = {i for i in ids if i is not None}
        _mark(session, trigger.root, trigger.fields, _walk_back(connection, rels, ids) if rels else ids)


@event.listens_for(Session, "before_flush")
def _before_flush(session, _flush_context, _instances):
    if not _FIELDS or not _resolve():
        return
    dirty = [(obj, _changed_keys(obj)) for obj in session.dirty if _triggers_for(obj)]
    deleted = [(obj, None) for obj in session.deleted if _triggers_for(obj)]
    # Un enregistrement supprimé n'est pas recalculé ; une ligne supprimée concerne ses anciens liens.
    _collect(session, [item for item in dirty if item[1]] + deleted, before=True)


@event.listens_for(Session, "after_flush")
def _after_flush(session, _flush_context):
    if not _FIELDS or not _resolve():
        return
    for obj in session.new:
        fields = stored_fields(type(obj))
        if fields:
            _mark(session, type(obj), fields, (obj.id,))
    objects = [(obj, None) for obj in session.new if _triggers_for(obj)]
    objects += [(obj, keys) for obj in session.dirty if _triggers_for(obj) and (keys := _changed_keys(obj))]
    _collect(session, objects, before=False)


@event.listens_for(Session, "after_flush_postexec")
def _after_flush_postexec(session, _flush_context):
    pending = session.info.pop(_PENDING, None)
    if pending:
        _recompute(session, pending)


# --------------------------------------------------------------------------------------------------
# Recalcul
# --------------------------------------------------------------------------------------------------

def _loader_paths(model: type, names: Iterable[str]) -> list[str]:
    """Chemins de relations que lisent les champs `names` (la colonne finale d'un chemin retirée),
    chargés en lot avant le calcul. Pas ceux d'un champ calculé par une méthode `batch` : elle lit
    elle-même ce dont elle a besoin, en une requête pour tous les enregistrements."""
    paths: list[str] = []
    fields = stored_fields(model)
    for name in names:
        if fields[name].batch:
            continue
        for path in fields[name].depends:
            rels, _final = _parse_path(model, path)
            if rels:
                relation_path = ".".join(rel.key for rel in rels)
                if relation_path not in paths:
                    paths.append(relation_path)
    return paths


class _ComputeSession:
    """Session du calcul, sans règle de lecture : la session elle-même pour un utilisateur sans
    restriction (suspendu le temps du calcul) ou sans utilisateur, la seconde session du mode
    système sinon."""

    def __init__(self, session: Session):
        from backend.app.core.system_mode import current_user_id, is_restricted, system_session

        self.session = session
        self.user_id = current_user_id(session)
        self.db = session
        if self.user_id is not None:
            if is_restricted(session):
                self.db = system_session(session)
                self.db.expire_all()
            else:
                setattr(session, "skolastix_user_id", None)

    def close(self):
        if self.user_id is not None and self.db is self.session:
            setattr(self.session, "skolastix_user_id", self.user_id)


def _values_for(model: type, db: Session, records: list, names: list[str]) -> None:
    """Calcule `names` sur `records` (dans l'ordre de déclaration) et pose chaque valeur sur
    l'enregistrement au fur et à mesure : un champ peut lire un champ stocké déclaré avant lui."""
    fields = stored_fields(model)
    done_batches: dict[str, dict] = {}
    for name in names:
        stored = fields[name]
        if stored.batch:
            if stored.batch not in done_batches:
                batch_names = {n for n in names if fields[n].batch == stored.batch}
                done_batches[stored.batch] = getattr(model, stored.batch)(db, records, batch_names)
            values = done_batches[stored.batch].get(name, {})
            for record in records:
                set_committed_value(record, name, _coerce(values.get(record.id), stored))
        else:
            for record in records:
                set_committed_value(record, name, _coerce(stored.compute(record), stored))


def _coerce(value, stored: StoredField):
    return 0 if value is None and not stored.nullable else value


def _recompute_records(session: Session, model: Any, names: list[str], ids: Optional[Iterable]) -> int:
    """Recalcule `names` pour les enregistrements `ids` de `model` (tous si None) ; écrit ceux qui
    changent. Renvoie le nombre de lignes réécrites."""
    from backend.app.core.api.relation_names import relation_path_options

    fields = stored_fields(model)
    names = [name for name in fields if name in set(names)]
    if not names:
        return 0
    connection = session.connection()
    if ids is None:
        ids = [row[0] for row in connection.execute(select(model.id))]
    ordered = sorted(set(ids))
    if not ordered:
        return 0
    compute = _ComputeSession(session)
    written = 0
    try:
        options = relation_path_options(model, _loader_paths(model, names))
        table = model.__table__
        for start in range(0, len(ordered), CHUNK):
            chunk = ordered[start:start + CHUNK]
            records: list = list(compute.db.execute(
                select(model).where(model.id.in_(chunk)).options(*options)
                .execution_options(populate_existing=True)
            ).scalars().all())
            before = {record.id: tuple(getattr(record, name) for name in names) for record in records}
            _values_for(model, compute.db, records, names)
            rows = []
            for record in records:
                after = tuple(getattr(record, name) for name in names)
                if after != before[record.id]:
                    rows.append({"_id": record.id, **{f"_{name}": value for name, value in zip(names, after)}})
                if compute.db is not session:
                    mirrored = session.identity_map.get(identity_key(model, record.id))
                    if mirrored is not None:
                        for name, value in zip(names, after):
                            set_committed_value(mirrored, name, value)
            if rows:
                statement = update(table).where(table.c.id == bindparam("_id")).values(
                    {table.c[name]: bindparam(f"_{name}") for name in names}
                )
                connection.execute(statement, rows)
                written += len(rows)
    finally:
        compute.close()
    return written


def _recompute(session: Session, pending: dict) -> None:
    for model, entry in pending.items():
        _recompute_records(session, model, list(entry.fields), None if entry.everything else entry.ids)


def recompute_stored_fields(db: Session, models: Optional[Iterable[Any]] = None) -> dict[str, int]:
    """
    Recalcul COMPLET des champs stockés (de `models`, à défaut de tous) : après des écritures qui ont
    contourné l'ORM (SQL brut des données de démonstration, import SQL, restauration), et dans les
    migrations qui créent un champ stocké. En mode système ; ne valide pas la transaction. Renvoie
    `{table: lignes réécrites}`.
    """
    _resolve()
    result: dict[str, int] = {}
    chosen: list[Any] = list(models) if models is not None else models_with_stored_fields()
    for model in chosen:
        fields = stored_fields(model)
        if fields:
            result[model.__tablename__] = _recompute_records(db, model, list(fields), None)
    return result


def fresh_value(record: Any, name: str):
    """Valeur calculée maintenant, sans lire la colonne (tests, contrôle d'une base)."""
    model = type(record)
    stored = stored_fields(model)[name]
    if stored.batch:
        from sqlalchemy.orm import object_session

        return _coerce(getattr(model, stored.batch)(object_session(record), [record], {name}).get(name, {}).get(record.id), stored)
    return _coerce(stored.compute(record), stored)
