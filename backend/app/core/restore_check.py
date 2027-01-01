"""
Contrôle du schéma d'une base restaurée, AVANT qu'elle ne remplace la base cible (audit
d'architecture du 2026-12-29, SEC-3 ; architecture.md § 19.F).

**Le problème.** Restaurer, c'est adopter une base fournie par l'utilisateur. En SQLite, le fichier
est pris tel quel, avec ses éventuels déclencheurs, vues et index ; en PostgreSQL, l'archive peut
contenir des fonctions, des déclencheurs, des règles, des extensions… Un déclencheur caché peut
altérer ou recopier des données à chaque écriture ; une valeur par défaut de colonne peut appeler
une fonction du serveur au moment où l'application écrit. Le rôle dédié de la base (PostgreSQL, voir
db_admin_ops.py) empêche l'archive d'agir hors de sa base ; ce contrôle empêche qu'elle y laisse du
code qui s'exécutera ensuite avec les droits de l'application.

**Deux familles d'objets, deux règles.**

1. **Les objets porteurs de code** — déclencheurs, vues, règles, fonctions, extensions (sauf
   `plpgsql`), schémas en plus de `public`, politiques de lignes, domaines, tables virtuelles
   (SQLite), colonnes générées, index sur expression ou partiels, valeurs par défaut et
   contraintes `CHECK` inconnues (PostgreSQL). L'application n'en déclare aucun (sauf les valeurs
   par défaut et contraintes qu'elle crée elle-même, comparées à celles de la base remplacée) :
   **toujours refusés.**
2. **Les objets inertes** — tables, colonnes, index simples. Ils doivent être connus : déclarés par
   les modèles chargés (`Base.metadata`) ou présents dans la base qu'on remplace (celle-ci peut
   garder les tables d'un module retiré de l'instance, dont les données restent). Un objet en trop
   est **refusé** quand la sauvegarde est de la même génération que l'instance. Il n'est **toléré**
   (et journalisé) que si la sauvegarde est plus ancienne ou vient d'une autre liste de modules
   (`ir_modules` : base d'avant les modules, module en version plus ancienne, module que
   l'instance ne charge pas) : ses scripts de migration renomment ou suppriment justement des
   tables et des colonnes que les modèles actuels ne déclarent plus (ex. `ref_levels`,
   `schools.academie_id`), et la mise à niveau qui suit la restauration s'en charge. Tricher sur
   `ir_modules` pour obtenir cette tolérance ne rapporte que des données inertes : le code, lui,
   reste refusé dans tous les cas.

Une sauvegarde plus récente que les modules de l'instance est refusée ici, avant toute écriture,
plutôt que restaurée puis déclarée inutilisable.

Lève `RestoreRefused` (une `ValueError`, donc 400 avec son message, voir core/error_handlers.py).
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

from backend.app.core.i18n import _

logger = logging.getLogger(__name__)

# Au-delà, la liste des objets refusés est tronquée dans le message (elle reste entière au journal).
_MAX_LISTED = 8


class RestoreRefused(ValueError):
    """Sauvegarde refusée avant d'avoir remplacé quoi que ce soit."""


@dataclass
class SchemaInventory:
    """Tables (et leurs colonnes) et index d'une base, ou déclarés par les modèles."""
    tables: dict[str, set[str]] = field(default_factory=dict)
    indexes: set[str] = field(default_factory=set)

    def merge(self, other: "SchemaInventory") -> "SchemaInventory":
        merged = SchemaInventory({name: set(columns) for name, columns in self.tables.items()}, set(self.indexes))
        for name, columns in other.tables.items():
            merged.tables.setdefault(name, set()).update(columns)
        merged.indexes |= other.indexes
        return merged


def _refuse(reason: str, objects: list[str]) -> None:
    listed = ", ".join(objects[:_MAX_LISTED]) + (" …" if len(objects) > _MAX_LISTED else "")
    logger.warning("Restauration refusée (%s) : %s", reason, ", ".join(objects))
    raise RestoreRefused(_(
        "Sauvegarde refusée : {reason} ({objects}). Rien n'a été remplacé. Utilisez un fichier produit par le bouton « Sauvegarder » de cette console.",
        reason=reason, objects=listed,
    ))


# --------------------------------------------------------------------------------------------
# Inventaires
# --------------------------------------------------------------------------------------------

def metadata_inventory(metadata) -> SchemaInventory:
    inventory = SchemaInventory()
    for table in metadata.sorted_tables:
        inventory.tables[table.name] = {column.name for column in table.columns}
        inventory.indexes |= {index.name for index in table.indexes if index.name}
        # Index unique posé par add_missing_schema sur une colonne `unique` ajoutée après coup.
        inventory.indexes |= {f"uq_{table.name}_{column.name}" for column in table.columns if column.unique}
    return inventory


def database_inventory(connection: Connection) -> SchemaInventory:
    """Tables, colonnes et index « nommés » d'une base (hors objets internes du moteur)."""
    inventory = SchemaInventory()
    inspector = inspect(connection)
    for table in inspector.get_table_names():
        if table.startswith("sqlite_"):
            continue
        inventory.tables[table] = {column["name"] for column in inspector.get_columns(table)}
    if connection.dialect.name == "sqlite":
        rows = connection.execute(text(
            "SELECT name FROM sqlite_master WHERE type = 'index' AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\'"
        ))
    else:
        # Index qui ne portent pas une contrainte (clé primaire, unicité) : ceux-là font partie de
        # la table et suivent ses colonnes, sans nom imposé par les modèles.
        rows = connection.execute(text(
            "SELECT i.relname FROM pg_index x JOIN pg_class i ON i.oid = x.indexrelid "
            "JOIN pg_namespace n ON n.oid = i.relnamespace "
            "WHERE n.nspname = 'public' AND NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid = x.indexrelid)"
        ))
    inventory.indexes = {row[0] for row in rows}
    return inventory


# --------------------------------------------------------------------------------------------
# Objets porteurs de code
# --------------------------------------------------------------------------------------------

def _sqlite_code_objects(connection: Connection) -> list[str]:
    found: list[str] = []
    for kind, name, table, sql in connection.execute(text("SELECT type, name, tbl_name, sql FROM sqlite_master")):
        if kind in ("trigger", "view"):
            found.append(f"{kind} {name}")
        elif kind == "table" and sql and re.match(r"\s*CREATE\s+VIRTUAL\s+TABLE", sql, re.IGNORECASE):
            found.append(f"table virtuelle {name}")
        elif kind == "index" and sql:
            # Index partiel (clause WHERE) ou sur expression (colonne -2 de index_xinfo).
            expression = connection.execute(
                text("SELECT 1 FROM pragma_index_xinfo(:name) WHERE cid = -2"), {"name": name}
            ).first()
            partial = connection.execute(
                text("SELECT partial FROM pragma_index_list(:table) WHERE name = :name"), {"table": table, "name": name}
            ).scalar()
            if expression or partial:
                found.append(f"index sur expression {name}")
    for (table,) in connection.execute(text("SELECT name FROM sqlite_master WHERE type = 'table'")).all():
        generated = connection.execute(
            text("SELECT name FROM pragma_table_xinfo(:table) WHERE hidden IN (2, 3)"), {"table": table}
        ).all()
        found += [f"colonne générée {table}.{row[0]}" for row in generated]
    return found


# Valeurs par défaut que l'application crée elle-même (PostgreSQL) : séquence d'une clé primaire,
# constante, ou horodatage courant. Toute autre expression doit être celle de la base remplacée.
_SAFE_PG_DEFAULT = re.compile(
    r"""\A(?:
        nextval\('[A-Za-z0-9_."]+'::regclass\)
      | '(?:[^']|'')*'(?:::[a-z][a-z0-9_ ]*(?:\[\])?)?
      | \(?-?\d+(?:\.\d+)?\)?(?:::[a-z][a-z0-9_ ]*)?
      | true | false
      | NULL(?:::[a-z][a-z0-9_ ]*)?
      | now\(\) | CURRENT_TIMESTAMP | CURRENT_DATE | LOCALTIMESTAMP
    )\Z""",
    re.VERBOSE,
)


def _pg_defaults(connection: Connection) -> dict[tuple[str, str], str]:
    rows = connection.execute(text(
        "SELECT c.relname, a.attname, pg_get_expr(d.adbin, d.adrelid) FROM pg_attrdef d "
        "JOIN pg_class c ON c.oid = d.adrelid JOIN pg_namespace n ON n.oid = c.relnamespace "
        "JOIN pg_attribute a ON a.attrelid = d.adrelid AND a.attnum = d.adnum WHERE n.nspname = 'public'"
    ))
    return {(row[0], row[1]): row[2] for row in rows}


def _pg_checks(connection: Connection) -> dict[tuple[str, str], str]:
    rows = connection.execute(text(
        "SELECT c.conrelid::regclass::text, c.conname, pg_get_constraintdef(c.oid) FROM pg_constraint c "
        "JOIN pg_namespace n ON n.oid = c.connamespace WHERE n.nspname = 'public' AND c.contype = 'c'"
    ))
    return {(row[0], row[1]): row[2] for row in rows}


def _pg_code_objects(connection: Connection, reference: Optional[Connection]) -> list[str]:
    queries = {
        "extension": "SELECT extname FROM pg_extension WHERE extname <> 'plpgsql'",
        "schéma": "SELECT nspname FROM pg_namespace WHERE nspname NOT IN ('public', 'information_schema') "
                  "AND nspname NOT LIKE 'pg\\_%' ESCAPE '\\'",
        "fonction": "SELECT p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public'",
        "déclencheur": "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal",
        "déclencheur d'événement": "SELECT evtname FROM pg_event_trigger",
        "règle": "SELECT rulename FROM pg_rules WHERE schemaname = 'public'",
        "vue": "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
               "WHERE n.nspname = 'public' AND c.relkind IN ('v', 'm', 'f', 'c')",
        "politique de lignes": "SELECT polname FROM pg_policy",
        "sécurité de lignes": "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                              "WHERE n.nspname = 'public' AND (c.relrowsecurity OR c.relforcerowsecurity)",
        "type": "SELECT t.typname FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace "
                "WHERE n.nspname = 'public' AND t.typtype IN ('b', 'd', 'r', 'm', 'p') AND t.typcategory <> 'A'",
        "index sur expression": "SELECT i.relname FROM pg_index x JOIN pg_class i ON i.oid = x.indexrelid "
                                "JOIN pg_namespace n ON n.oid = i.relnamespace "
                                "WHERE n.nspname = 'public' AND (x.indexprs IS NOT NULL OR x.indpred IS NOT NULL)",
        "contrainte d'exclusion": "SELECT conname FROM pg_constraint c JOIN pg_namespace n ON n.oid = c.connamespace "
                                  "WHERE n.nspname = 'public' AND c.contype = 'x'",
        "publication": "SELECT pubname FROM pg_publication",
    }
    found: list[str] = []
    for label, sql in queries.items():
        found += [f"{label} {row[0]}" for row in connection.execute(text(sql))]

    known_defaults = _pg_defaults(reference) if reference is not None else {}
    for (table, column), expression in _pg_defaults(connection).items():
        if known_defaults.get((table, column)) == expression or _SAFE_PG_DEFAULT.match(expression):
            continue
        found.append(f"valeur par défaut {table}.{column}")
    known_checks = _pg_checks(reference) if reference is not None else {}
    for key, definition in _pg_checks(connection).items():
        if known_checks.get(key) != definition:
            found.append(f"contrainte CHECK {key[0]}.{key[1]}")
    return found


# --------------------------------------------------------------------------------------------
# Contrôle complet
# --------------------------------------------------------------------------------------------

def _generation_differs(connection: Connection) -> bool:
    """
    Vrai si la sauvegarde n'est pas de la même génération que l'instance : base d'avant les modules,
    module en version plus ancienne ou absent, module que l'instance ne charge pas. Une sauvegarde
    plus RÉCENTE que les modules est refusée.
    """
    from backend.app.core.modules import ModuleError, loaded_modules
    from backend.app.core.modules.upgrade import compute_plan, read_installed

    try:
        plan = compute_plan(read_installed(connection), loaded_modules())
    except ModuleError as error:
        raise RestoreRefused(_("Sauvegarde refusée : {error} Rien n'a été remplacé.", error=str(error)))
    return bool(plan.legacy or plan.new or plan.upgraded or plan.removed or plan.registered_only)


def verify_restored_schema(candidate: Connection, reference: Optional[Connection], metadata=None) -> None:
    """
    Refuse (RestoreRefused) une base restaurée qui contient du code ou des objets inconnus — voir la
    docstring du module. `candidate` : la base restaurée, pas encore adoptée ; `reference` : la base
    qu'elle va remplacer (None si elle n'existe plus).
    """
    if metadata is None:
        from backend.app.core.models.base import Base
        metadata = Base.metadata

    code = _sqlite_code_objects(candidate) if candidate.dialect.name == "sqlite" else _pg_code_objects(candidate, reference)
    if code:
        _refuse(_("elle contient du code ou des objets que l'application ne crée jamais"), code)

    # Lu dans tous les cas : une sauvegarde plus récente que les modules est refusée ici.
    other_generation = _generation_differs(candidate)
    known = metadata_inventory(metadata)
    if reference is not None:
        known = known.merge(database_inventory(reference))
    found = database_inventory(candidate)
    extras: list[str] = []
    for table, columns in sorted(found.tables.items()):
        if table not in known.tables:
            extras.append(f"table {table}")
            continue
        extras += [f"colonne {table}.{column}" for column in sorted(columns - known.tables[table])]
    extras += [f"index {name}" for name in sorted(found.indexes - known.indexes)]
    if not extras:
        return
    if other_generation:
        logger.warning(
            "Restauration : objets inconnus tolérés, la sauvegarde est d'une autre génération de modules "
            "(la mise à niveau qui suit s'en charge) : %s", ", ".join(extras),
        )
        return
    _refuse(_("elle contient des tables, colonnes ou index inconnus de cette instance"), extras)


__all__ = ["RestoreRefused", "SchemaInventory", "database_inventory", "metadata_inventory", "verify_restored_schema"]
