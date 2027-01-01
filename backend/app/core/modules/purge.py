"""
Purge d'un module retiré (specs/archive/plan_modularite.md § 5.4, architecture.md § 28.N).

Retirer un module de la liste `modules` d'`instance.yaml` ne supprime rien : ses écrans
disparaissent, ses données restent, et il revient sans perte. La purge, elle, **efface** d'une base
ce que le module y avait apporté. Elle est explicite, base par base, précédée d'une sauvegarde, et
annulée (base restaurée) au moindre échec :

    python -m backend.app.core.modules purge <module> --db <base>          # affiche ce qui serait supprimé
    python -m backend.app.core.modules purge <module> --db <base> --yes    # supprime

Ce qui est supprimé :

- les tables du module (ses modèles et ses tables d'association) ;
- les colonnes qu'il ajoutait aux tables des autres modules ;
- ses lignes de droits, et les groupes qu'il déclarait (avec leurs membres) ;
- les valeurs des paramètres système qu'il déclarait ;
- sa ligne dans `ir_modules` : s'il revient un jour, c'est une installation neuve.

Ce qui reste : les lignes qu'il avait livrées dans les tables d'autres modules (`data/*.json`,
`post_install`) — elles sont devenues des données comme les autres, que d'autres enregistrements
peuvent désigner.

Conditions : le module n'est plus chargé par l'instance (retiré d'`instance.yaml`), la base l'a
constaté (état `removed`, après une synchronisation), son code est toujours sur le disque (c'est lui
qui dit quelles tables et colonnes lui appartiennent), et aucun autre module encore présent dans la
base n'en dépend.

**Comment savoir ce qui lui appartient ?** Dans le processus de la commande seulement (jamais dans le
serveur), les modules de l'instance sont chargés, le schéma qu'ils décrivent est relevé, puis le
module à purger est importé à son tour : ce qu'il ajoute au schéma, aux ressources et aux paramètres
est exactement ce qui lui appartient.
"""
from __future__ import annotations

import importlib
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from sqlalchemy import inspect, select, text
from sqlalchemy.engine import Connection

from backend.app.core.modules.manifest import ModuleError

logger = logging.getLogger(__name__)


@dataclass
class PurgePlan:
    module: str
    tables: list[str] = field(default_factory=list)                 # dans l'ordre de suppression
    columns: list[tuple[str, str]] = field(default_factory=list)    # (table, colonne) ajoutées ailleurs
    resources: list[str] = field(default_factory=list)              # ressources (droits) du module
    groups: list[str] = field(default_factory=list)
    settings: list[str] = field(default_factory=list)

    def describe(self, connection: Optional[Connection] = None) -> list[str]:
        existing = set(inspect(connection).get_table_names()) if connection is not None else None
        lines = [f"Module « {self.module} » :"]
        for table in self.tables:
            if existing is not None and table not in existing:
                continue
            count = connection.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar() if connection is not None else "?"
            lines.append(f"  - table {table} ({count} ligne(s))")
        for table, column in self.columns:
            lines.append(f"  - colonne {table}.{column}")
        if self.resources:
            lines.append(f"  - droits sur : {', '.join(self.resources)}")
        for group in self.groups:
            lines.append(f"  - groupe « {group} » et ses membres")
        for key in self.settings:
            lines.append(f"  - paramètre système {key}")
        lines.append("  - sa ligne dans ir_modules")
        return lines


# --------------------------------------------------------------------------------------------
# Ce qui appartient au module
# --------------------------------------------------------------------------------------------

def compute_purge_plan(name: str) -> PurgePlan:
    """
    À appeler dans un processus dédié : importe le module à purger (et ceux dont il dépend, s'ils ne
    sont plus chargés) après les modules de l'instance, et relève ce qu'il ajoute.
    """
    import backend.app.core.models  # noqa: F401  (charge les modules de l'instance)
    from backend.app.core.models.base import Base
    from backend.app.core.models.system_setting import _DECLARATIONS
    from backend.app.core.modules import _search_paths, all_models, discover_modules, loaded_modules, resolve_order
    from backend.app.core.modules import extension as _extension

    loaded = {manifest.name for manifest in loaded_modules()}
    if name in loaded:
        raise ModuleError(
            f"Le module « {name} » est chargé par l'instance : retirez-le d'abord de la liste « modules » "
            "d'instance.yaml (puis redémarrez, ou synchronisez la base)."
        )
    available = discover_modules(_search_paths())
    if name not in available:
        raise ModuleError(
            f"Module « {name} » introuvable sur le disque : son code est nécessaire pour savoir quelles "
            "tables et colonnes lui appartiennent."
        )
    order = [manifest for manifest in resolve_order([name], available) if manifest.name not in loaded]
    _extension.ALLOWED_MODULES = set(_extension.ALLOWED_MODULES or loaded) | {manifest.name for manifest in order}
    for manifest in order:
        if manifest.name == name:
            break
        importlib.import_module(f"backend.app.modules.{manifest.name}")

    tables_before = set(Base.metadata.tables)
    columns_before = {table_name: set(table.columns.keys()) for table_name, table in Base.metadata.tables.items()}
    resources_before = set(all_models())
    settings_before = set(_DECLARATIONS)

    importlib.import_module(f"backend.app.modules.{name}")

    new_tables = [table for table in Base.metadata.sorted_tables if table.name not in tables_before]
    plan = PurgePlan(module=name)
    plan.tables = [table.name for table in reversed(new_tables)]
    for table_name, before in columns_before.items():
        for column in Base.metadata.tables[table_name].columns:
            if column.key not in before:
                plan.columns.append((table_name, column.name))
    plan.resources = sorted(set(all_models()) - resources_before)
    plan.settings = sorted(set(_DECLARATIONS) - settings_before)
    security = available[name].path / "security.json"
    if security.is_file():
        plan.groups = [group["name"] for group in json.loads(security.read_text(encoding="utf-8")).get("groups", [])]
    return plan


# --------------------------------------------------------------------------------------------
# Contrôles sur la base
# --------------------------------------------------------------------------------------------

def check_database(connection: Connection, name: str) -> None:
    from backend.app.core.modules import _search_paths, discover_modules
    from backend.app.core.modules.state import ir_modules

    rows = {row.name: row.state for row in connection.execute(select(ir_modules.c.name, ir_modules.c.state))}
    if name not in rows:
        raise ModuleError(f"Le module « {name} » n'est pas présent dans cette base : rien à purger.")
    if rows[name] != "removed":
        raise ModuleError(
            f"La base n'a pas encore constaté le retrait du module « {name} » : synchronisez-la d'abord "
            "(python -m backend.app.core.modules sync --db <base>)."
        )
    available = discover_modules(_search_paths())
    dependents = sorted(
        other for other in rows
        if other != name and other in available and name in _all_dependencies(other, available)
    )
    if dependents:
        raise ModuleError(
            f"Des modules présents dans cette base dépendent de « {name} » : {', '.join(dependents)}. "
            "Purgez-les d'abord."
        )


def _all_dependencies(name: str, available: dict) -> set:
    seen, stack = set(), list(available[name].depends)
    while stack:
        current = stack.pop()
        if current in seen or current not in available:
            continue
        seen.add(current)
        stack.extend(available[current].depends)
    return seen


# --------------------------------------------------------------------------------------------
# Suppression
# --------------------------------------------------------------------------------------------

def apply_purge(connection: Connection, plan: PurgePlan) -> None:
    """Supprime ce qui appartient au module, dans une transaction (l'appelant valide ou annule)."""
    from backend.app.core.models.access import IrModelAccess, ResGroup
    from backend.app.core.models.base import Base, sql_table
    from backend.app.core.models.system_setting import SystemSetting
    from backend.app.core.modules.state import ir_modules

    existing_tables = set(inspect(connection).get_table_names())

    # 1. droits et groupes
    access = sql_table(IrModelAccess.__table__)
    connection.execute(access.delete().where((access.c.module == plan.module) | access.c.model.in_(plan.resources)))
    groups = sql_table(ResGroup.__table__)
    group_ids = [row.id for row in connection.execute(
        select(groups.c.id).where(groups.c.name.in_(plan.groups), groups.c.module == plan.module)
    )]
    if group_ids:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables or table.name in plan.tables:
                continue
            for column in table.columns:
                if any(fk.column.table is groups for fk in column.foreign_keys):
                    if column.nullable and not column.primary_key:
                        connection.execute(table.update().where(column.in_(group_ids)).values({column.name: None}))
                    else:
                        connection.execute(table.delete().where(column.in_(group_ids)))
        connection.execute(groups.delete().where(groups.c.id.in_(group_ids)))

    # 2. paramètres système
    if plan.settings:
        settings_table = sql_table(SystemSetting.__table__)
        connection.execute(settings_table.delete().where(settings_table.c.key.in_(plan.settings)))

    # 3. colonnes ajoutées aux autres tables, puis tables du module
    by_table: dict[str, list[str]] = {}
    for table_name, column_name in plan.columns:
        by_table.setdefault(table_name, []).append(column_name)
    for table_name, columns in by_table.items():
        present = {c["name"] for c in inspect(connection).get_columns(table_name)} if table_name in existing_tables else set()
        drop_columns(connection, table_name, [c for c in columns if c in present])
    for table_name in plan.tables:
        if table_name in existing_tables:
            connection.execute(text(f'DROP TABLE "{table_name}"'))

    # 4. le module quitte la base
    connection.execute(ir_modules.delete().where(ir_modules.c.name == plan.module))


def drop_columns(connection: Connection, table_name: str, columns: list[str]) -> None:
    """
    Supprime des colonnes d'une table existante. PostgreSQL : `ALTER TABLE … DROP COLUMN` (index et
    contraintes de la colonne partent avec elle). SQLite ne sait pas supprimer une colonne qui porte
    une clé étrangère ou un index : la table est recréée à partir de SA PROPRE définition
    (`sqlite_master`), privée de ces colonnes et de leurs contraintes — comme `relax_not_null`, pour
    ne jamais perdre les colonnes d'un autre module que l'instance ne charge pas.
    """
    if not columns:
        return
    if connection.dialect.name != "sqlite":
        for column in columns:
            connection.execute(text(f'ALTER TABLE "{table_name}" DROP COLUMN "{column}"'))
        return
    from backend.app.core.models.base import assert_sqlite_foreign_keys_suspended

    assert_sqlite_foreign_keys_suspended(connection)
    create_sql = connection.execute(
        text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = :name"), {"name": table_name}
    ).scalar()
    index_sqls = [row[0] for row in connection.execute(
        text("SELECT sql FROM sqlite_master WHERE type = 'index' AND tbl_name = :name AND sql IS NOT NULL"), {"name": table_name}
    )]
    new_sql = _without_columns(create_sql, table_name, set(columns))
    kept = [c["name"] for c in inspect(connection).get_columns(table_name) if c["name"] not in columns]
    temporary = f"_purge_{table_name}"
    new_sql = re.sub(rf'^CREATE TABLE\s+"?{re.escape(table_name)}"?', f'CREATE TABLE "{temporary}"', new_sql, count=1)
    names = ", ".join(f'"{name}"' for name in kept)
    connection.execute(text(new_sql))
    connection.execute(text(f'INSERT INTO "{temporary}" ({names}) SELECT {names} FROM "{table_name}"'))
    connection.execute(text(f'DROP TABLE "{table_name}"'))
    connection.execute(text(f'ALTER TABLE "{temporary}" RENAME TO "{table_name}"'))
    for sql in index_sqls:
        mentioned = set(_identifiers(sql[sql.index("(") + 1: sql.rindex(")")]))
        if mentioned & set(columns):
            if mentioned - set(columns):
                raise ModuleError(f"Index de {table_name} sur plusieurs colonnes, dont une à supprimer : {sql}")
            continue
        connection.execute(text(sql))


def _split_top_level(body: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    quote: Optional[str] = None
    current: list[str] = []
    for char in body:
        if quote:
            current.append(char)
            if char == quote:
                quote = None
            continue
        if char in "\"'`":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append("".join(current))
            current = []
            continue
        current.append(char)
    parts.append("".join(current))
    return parts


def _identifiers(text_: str) -> list[str]:
    return [match.group(1) or match.group(2) for match in re.finditer(r'"([^"]+)"|\b([A-Za-z_][A-Za-z0-9_]*)\b', text_)]


_CONSTRAINT_START = re.compile(r"^\s*(CONSTRAINT|FOREIGN\s+KEY|UNIQUE|CHECK|PRIMARY\s+KEY)\b", re.IGNORECASE)


def _without_columns(create_sql: str, table_name: str, columns: set) -> str:
    """Définition `CREATE TABLE` privée de colonnes, et des contraintes de table qui les citent."""
    start, end = create_sql.index("("), create_sql.rindex(")")
    kept = []
    for part in _split_top_level(create_sql[start + 1:end]):
        if _CONSTRAINT_START.match(part):
            head = part.split("REFERENCES")[0] if "REFERENCES" in part.upper() else part
            mentioned = set(_identifiers(head))
            if mentioned & columns:
                if re.match(r"^\s*(CONSTRAINT\s+\S+\s+)?(FOREIGN\s+KEY|UNIQUE|PRIMARY\s+KEY)\s*\(([^)]*)\)", part, re.IGNORECASE):
                    columns_list = re.search(r"\(([^)]*)\)", part)
                    assert columns_list is not None  # le motif juste au-dessus exige « (…) »
                    listed = set(_identifiers(columns_list.group(1)))
                    if listed - columns:
                        raise ModuleError(f"Contrainte de {table_name} sur plusieurs colonnes, dont une à supprimer : {part.strip()}")
                continue
            kept.append(part)
            continue
        first = _identifiers(part)[:1]
        if first and first[0] in columns:
            continue
        kept.append(part)
    return create_sql[: start + 1] + ",".join(kept) + create_sql[end:]


# --------------------------------------------------------------------------------------------
# Commande
# --------------------------------------------------------------------------------------------

def purge(name: str, slug: str, *, apply: bool) -> list[str]:
    """Calcule et, si `apply`, exécute la purge de `name` dans la base `slug`. Retourne le compte rendu."""
    from backend.app.core import db_admin_ops, db_registry

    if not db_registry.is_known_slug(slug):
        raise ModuleError(f"Base inconnue : {slug}.")
    plan = compute_purge_plan(name)
    engine = db_registry.engine_for(slug)
    with engine.connect() as connection:
        check_database(connection, name)
        report = plan.describe(connection)
    if not apply:
        return report + ["Rien n'a été supprimé : relancez avec --yes pour purger (une sauvegarde est faite avant)."]

    backup_path = _keep_backup(db_admin_ops.backup_database(slug), slug, name)
    try:
        # Clés étrangères suspendues (SQLite) : `DROP TABLE` et les tables recréées par
        # `drop_columns` déclencheraient sinon les `ON DELETE CASCADE` des autres tables. Le contrôle
        # des références orphelines, avant et après, reste le garde-fou de la purge.
        from backend.app.core.models.base import sqlite_foreign_keys_suspended

        with sqlite_foreign_keys_suspended(engine) as connection, connection.begin():
            violations_before = _foreign_key_violations(connection)
            apply_purge(connection, plan)
            new_violations = _foreign_key_violations(connection) - violations_before
            if new_violations:
                raise ModuleError(f"Clés étrangères incohérentes après la purge : {sorted(new_violations)[:5]}")
    except Exception:
        logger.exception("Base %s : échec de la purge du module %s, restauration de la sauvegarde", slug, name)
        db_admin_ops.restore_database(slug, backup_path.read_bytes(), trusted=True)
        raise
    logger.info("Base %s : module %s purgé (sauvegarde : %s)", slug, name, backup_path)
    return report + [f"Purge faite. Sauvegarde préalable : {backup_path}"]


def _foreign_key_violations(connection: Connection) -> set:
    """Références orphelines (SQLite : `PRAGMA foreign_key_check`), pour n'en créer aucune nouvelle."""
    if connection.dialect.name != "sqlite":
        return set()  # PostgreSQL vérifie lui-même ses clés étrangères
    return {tuple(row) for row in connection.execute(text("PRAGMA foreign_key_check")).all()}


def _keep_backup(path, slug: str, name: str):
    """La sauvegarde préalable est gardée (dossier `backups/` à côté des bases SQLite), jamais effacée."""
    from datetime import datetime
    from pathlib import Path

    from backend.app.core import db_registry
    from backend.app.core.config import DatabaseBackend, settings

    if settings.database.backend != DatabaseBackend.SQLITE:
        return Path(path)
    directory = db_registry._sqlite_directory() / "backups"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{slug}-avant-purge-{name}-{datetime.now():%Y%m%d-%H%M%S}{Path(path).suffix}"
    import shutil

    shutil.move(str(path), target)  # le fichier temporaire peut être sur un autre disque
    return target
