"""
Ajouts automatiques au schéma d'une base existante (voir specs/archive/plan_modularite.md § 5.4) : tables,
colonnes, clés étrangères et index que décrivent les modèles mais que la base n'a pas encore.

La colonne est déjà décrite dans le modèle : la redécrire dans un script serait une seconde version
à tenir à jour. Comme Odoo, le mécanisme crée seul ce qui manque, et réserve les scripts à ce qu'il
ne peut pas deviner — renommer, supprimer (`drop_column`) ou changer un type reste toujours écrit
à la main. Un
second passage ne fait rien.

Il ajoute aussi les **index** déclarés qui manquent — dont ceux que le socle pose par défaut sur
toute clé étrangère (audit d'architecture BACK-3, `models/base.py::_index_foreign_key`) — et retire
les index devenus redondants avec la clé primaire (`ix_<table>_id`, posés par l'ancien
`primary_key=True, index=True`). Ces deux changements sont détectés comme un ajout du socle
(`missing_schema`) : une base existante les reçoit à sa prochaine mise à niveau.

Il crée aussi les **contraintes d'unicité nommées** déclarées qui manquent (règles `_unique` des
modèles, core/models/unique.py ; audit d'architecture GEN-6 point 2), sous la forme d'un index
unique du même nom : SQLite n'ajoute pas de contrainte à une table existante sans la recréer. Une
contrainte est présente si la base a une contrainte ou un index unique de ce nom, ou sur les mêmes
colonnes. **Avant** d'en créer une seule, toutes les tables concernées sont examinées : si l'une a
déjà des doublons, la mise à niveau est refusée (`DuplicateRowsError`), avec la liste des lignes en
double (table, colonnes, identifiants) — la base est alors restaurée, et l'administrateur corrige
les doublons avant de relancer. Aucune ligne n'est supprimée d'office.

Deux limites de SQLite, gérées ici :

- une colonne ne peut pas être ajoutée avec une contrainte `UNIQUE` : l'unicité passe par un index
  unique, créé juste après ;
- une colonne obligatoire ne peut pas devenir facultative (et plus généralement, une table ne se
  modifie pas en place) : `rebuild_sqlite_table()` recrée la table et recopie son contenu, pour les
  scripts de migration qui en ont besoin. Toujours clés étrangères suspendues
  (`models.base.sqlite_foreign_keys_suspended`, ce que fait la mise à niveau) : sinon le
  `DROP TABLE` de l'ancienne table déclencherait les `ON DELETE CASCADE` des tables qui la
  référencent. Les fonctions qui recréent une table le vérifient et refusent sinon.
"""
from __future__ import annotations

from typing import Any, Optional, Sequence

from sqlalchemy import Index, UniqueConstraint, inspect, text
from sqlalchemy.engine import Connection
from sqlalchemy.schema import CreateColumn, CreateIndex

from backend.app.core.models.base import assert_sqlite_foreign_keys_suspended


def _column_ddl(connection: Connection, column) -> str:
    ddl = str(CreateColumn(column).compile(dialect=connection.dialect)).strip()
    # CreateColumn rend aussi « PRIMARY KEY »/« UNIQUE » quand la colonne les porte : jamais pour
    # une colonne ajoutée après coup (l'unicité passe par un index, voir plus bas).
    ddl = ddl.replace(" UNIQUE", "")
    fks = list(column.foreign_keys)
    if fks:
        fk = fks[0]
        target = fk.column
        ddl += f' REFERENCES "{target.table.name}" ("{target.name}")'
        if fk.ondelete:
            ddl += f" ON DELETE {fk.ondelete}"
    return ddl


def _index_name(connection: Connection, index: Index) -> str:
    """Nom d'un index tel que la base l'enregistre : la convention de nommage de SQLAlchemy est
    tronquée (avec une empreinte) au-delà de la longueur permise, 63 caractères sous PostgreSQL."""
    return connection.dialect.identifier_preparer.format_index(index).strip('"')


def _missing_indexes(connection: Connection, table, present: set[Optional[str]]) -> list[Index]:
    return [index for index in table.indexes if index.name and _index_name(connection, index) not in present]


def _redundant_primary_key_indexes(connection: Connection, table, indexes: Sequence[Any]) -> list[str]:
    """
    Index `ix_<table>_id` sur la seule colonne `id`, clé primaire de la table : un doublon de
    l'index de la clé primaire (ou du `rowid` de SQLite), qui ne sert à aucune lecture et ralentit
    chaque écriture. Laissés par l'ancien `primary_key=True, index=True` (audit BACK-3) ; seuls ceux
    que les modèles ne déclarent plus sont retirés.
    """
    if [column.name for column in table.primary_key.columns] != ["id"]:
        return []
    declared = {_index_name(connection, index) for index in table.indexes}
    legacy = f"ix_{table.name}_id"  # nom tronqué sous PostgreSQL au-delà de 63 caractères : laissé
    return [
        index["name"] for index in indexes
        if index["name"] == legacy and index["name"] not in declared
        and index.get("column_names") == ["id"] and not index.get("unique")
    ]


class DuplicateRowsError(RuntimeError):
    """Une contrainte d'unicité à créer ne peut pas l'être : la table a déjà des lignes en double. Le
    message liste les doublons (table, colonnes, identifiants des lignes — jamais leurs valeurs, qui
    peuvent être personnelles et finissent dans le message d'indisponibilité de la base)."""


def _present_unique_keys(inspector, table_name: str) -> tuple[set[str], set[tuple[str, ...]]]:
    """Noms et colonnes des contraintes et index uniques que la base a déjà sur une table."""
    names: set[str] = set()
    column_sets: set[tuple[str, ...]] = set()
    for constraint in inspector.get_unique_constraints(table_name):
        if constraint.get("name"):
            names.add(constraint["name"])
        column_sets.add(tuple(constraint.get("column_names") or ()))
    for index in inspector.get_indexes(table_name):
        if index.get("name"):
            names.add(index["name"])
        if index.get("unique"):
            column_sets.add(tuple(index.get("column_names") or ()))
    return names, column_sets


def _missing_unique_constraints(connection: Connection, table, inspector=None) -> list[UniqueConstraint]:
    """Contraintes d'unicité NOMMÉES que décrit le modèle et que la base n'a pas encore, ni sous ce
    nom, ni sur les mêmes colonnes (contrainte de table d'une base neuve, ou index unique créé ici)."""
    declared = [
        constraint for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint) and isinstance(constraint.name, str) and constraint.name
    ]
    if not declared:
        return []
    names, column_sets = _present_unique_keys(inspector or inspect(connection), table.name)
    return [
        constraint for constraint in declared
        if constraint.name not in names and tuple(column.name for column in constraint.columns) not in column_sets
    ]


def find_duplicate_rows(connection: Connection, table_name: str, columns: Sequence[str], limit: int = 10) -> list[tuple[int, list]]:
    """
    Groupes de lignes qui violeraient une contrainte d'unicité sur `columns` : `(nombre, identifiants)`
    pour au plus `limit` groupes. Les lignes dont une colonne est vide (NULL) ne comptent pas : SQLite
    et PostgreSQL tiennent deux NULL pour distincts.
    """
    quoted = ", ".join(f'"{name}"' for name in columns)
    filled = " AND ".join(f'"{name}" IS NOT NULL' for name in columns)
    groups = connection.execute(text(
        f'SELECT {quoted}, COUNT(*) FROM "{table_name}" WHERE {filled} '
        f"GROUP BY {quoted} HAVING COUNT(*) > 1 ORDER BY COUNT(*) DESC LIMIT {int(limit)}"
    )).fetchall()
    found = []
    for row in groups:
        values = {f"v{position}": value for position, value in enumerate(row[:-1])}
        condition = " AND ".join(f'"{name}" = :v{position}' for position, name in enumerate(columns))
        ids = [value for (value,) in connection.execute(
            text(f'SELECT id FROM "{table_name}" WHERE {condition} ORDER BY id'), values
        )]
        found.append((row[-1], ids))
    return found


def check_no_duplicates(connection: Connection, constraints: Sequence[UniqueConstraint]) -> None:
    """Refuse (`DuplicateRowsError`) si l'une des contraintes à créer a déjà des doublons, en les
    listant tous, table par table, avant toute écriture."""
    problems: list[str] = []
    for constraint in constraints:
        columns = [column.name for column in constraint.columns]
        for count, ids in find_duplicate_rows(connection, constraint.table.name, columns):
            problems.append(
                f"- {constraint.table.name} ({', '.join(columns)}), contrainte {constraint.name} : "
                f"{count} lignes identiques, id {', '.join(str(value) for value in ids)}"
            )
    if problems:
        raise DuplicateRowsError(
            "Contrainte d'unicité impossible à créer : des lignes en double existent déjà. "
            "Corriger ou supprimer les doublons, puis relancer la mise à niveau "
            "(python -m backend.app.core.modules sync).\n" + "\n".join(problems)
        )


def drop_index_covered_by_unique(connection: Connection, table_name: str, index_name: str, unique_name: str) -> bool:
    """
    Supprime un index ordinaire devenu redondant parce qu'une contrainte d'unicité commence par la
    même colonne (l'index de la contrainte sert aux mêmes lectures) ; retourne True s'il l'a fait.
    Rien n'est fait si l'index est absent ou unique, ni si la contrainte n'existe pas (encore) dans la
    base. Pour les scripts de migration : une base neuve ne crée jamais ces index
    (`models/base.py::_index_foreign_key`).
    """
    inspector = inspect(connection)
    if table_name not in inspector.get_table_names():
        return False
    names, _column_sets = _present_unique_keys(inspector, table_name)
    index = next((item for item in inspector.get_indexes(table_name) if item.get("name") == index_name), None)
    if unique_name not in names or index is None or index.get("unique"):
        return False
    connection.execute(text(f'DROP INDEX "{index_name}"'))
    return True


def missing_schema(connection: Connection, metadata) -> list[str]:
    """
    Ce qu'`add_missing_schema` ferait (tables, colonnes, index), sans rien écrire. Sert à détecter
    qu'une base doit être mise à niveau parce que le SOCLE a changé (une colonne déclarée sur `Base`,
    une nouvelle table du socle, les index des clés étrangères), alors qu'aucun module n'a changé de
    version — voir upgrade.py::detect_core_changes.
    """
    inspector = inspect(connection)
    existing_tables = set(inspector.get_table_names())
    missing: list[str] = []
    for table in metadata.sorted_tables:
        if table.name not in existing_tables:
            missing.append(f"table {table.name}")
            continue
        present = {column["name"] for column in inspector.get_columns(table.name)}
        missing += [f"colonne {table.name}.{column.name}" for column in table.columns if column.name not in present]
        indexes = inspector.get_indexes(table.name)
        missing += [f"index {index.name}" for index in _missing_indexes(connection, table, {i["name"] for i in indexes})]
        missing += [f"index redondant {name}" for name in _redundant_primary_key_indexes(connection, table, indexes)]
        missing += [f"contrainte d'unicité {constraint.name}" for constraint in _missing_unique_constraints(connection, table, inspector)]
    return missing


def add_missing_schema(connection: Connection, metadata) -> list[str]:
    """Crée ce qui manque ; retourne la liste des ajouts (pour le journal)."""
    done: list[str] = []
    inspector = inspect(connection)
    existing_tables = set(inspector.get_table_names())

    missing_tables = [table for table in metadata.sorted_tables if table.name not in existing_tables]
    if missing_tables:
        metadata.create_all(connection, tables=missing_tables, checkfirst=True)
        done += [f"table {table.name}" for table in missing_tables]

    # Contraintes d'unicité manquantes : toutes examinées AVANT la moindre écriture, pour lister
    # d'un coup tous les doublons qui empêchent de les créer.
    missing_uniques = [
        constraint for table in metadata.sorted_tables if table.name in existing_tables
        for constraint in _missing_unique_constraints(connection, table, inspector)
    ]
    columns_present = {table: {column["name"] for column in inspector.get_columns(table)} for table in existing_tables}
    ready = [c for c in missing_uniques if all(column.name in columns_present[c.table.name] for column in c.columns)]
    check_no_duplicates(connection, ready)

    for table in metadata.sorted_tables:
        if table.name not in existing_tables:
            continue
        present = {column["name"] for column in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in present:
                continue
            if not column.nullable and column.server_default is None:
                raise RuntimeError(
                    f"Colonne {table.name}.{column.name} obligatoire sans valeur par défaut en base : "
                    "impossible de l'ajouter à une table existante."
                )
            connection.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN {_column_ddl(connection, column)}'))
            done.append(f"colonne {table.name}.{column.name}")
            if column.unique:
                index_name = f"uq_{table.name}_{column.name}"
                connection.execute(text(f'CREATE UNIQUE INDEX "{index_name}" ON "{table.name}" ("{column.name}")'))
                done.append(f"index unique {index_name}")

        indexes = inspect(connection).get_indexes(table.name)
        for index in _missing_indexes(connection, table, {i["name"] for i in indexes}):
            connection.execute(CreateIndex(index))
            done.append(f"index {index.name}")
        for name in _redundant_primary_key_indexes(connection, table, indexes):
            connection.execute(text(f'DROP INDEX "{name}"'))
            done.append(f"index redondant retiré {name}")
    # Contrainte sur une colonne ajoutée ci-dessus : examinée maintenant (valeur par défaut commune).
    check_no_duplicates(connection, [constraint for constraint in missing_uniques if not any(constraint is c for c in ready)])
    for constraint in missing_uniques:
        columns = ", ".join(f'"{column.name}"' for column in constraint.columns)
        connection.execute(text(f'CREATE UNIQUE INDEX "{constraint.name}" ON "{constraint.table.name}" ({columns})'))
        done.append(f"contrainte d'unicité {constraint.name}")
    return done


def rebuild_sqlite_table(connection: Connection, table) -> None:
    """
    Recrée une table SQLite selon sa définition actuelle et recopie son contenu (colonnes communes).
    À utiliser depuis un script de migration, quand SQLite ne sait pas modifier la table en place
    (colonne obligatoire devenue facultative, contrainte modifiée…). Sans effet sur PostgreSQL, où
    le script utilise `ALTER TABLE` directement.
    """
    if connection.dialect.name != "sqlite":
        return
    assert_sqlite_foreign_keys_suspended(connection)
    old_columns = {column["name"] for column in inspect(connection).get_columns(table.name)}
    common = [column.name for column in table.columns if column.name in old_columns]
    # Ordre sûr : nouvelle table sous un nom temporaire, copie, suppression de l'ancienne, puis
    # renommage de la nouvelle. Renommer d'abord l'ancienne ferait réécrire par SQLite (≥ 3.26) les
    # clés étrangères des autres tables vers le nom temporaire, ensuite supprimé.
    import re

    from sqlalchemy.schema import CreateTable
    temporary = f"_rebuild_{table.name}"
    create_sql = str(CreateTable(table).compile(dialect=connection.dialect))
    create_sql = re.sub(rf'^\s*CREATE TABLE\s+"?{re.escape(table.name)}"?', f'CREATE TABLE "{temporary}"', create_sql, count=1)
    connection.execute(text(create_sql))
    columns = ", ".join(f'"{name}"' for name in common)
    connection.execute(text(f'INSERT INTO "{temporary}" ({columns}) SELECT {columns} FROM "{table.name}"'))
    connection.execute(text(f'DROP TABLE "{table.name}"'))
    connection.execute(text(f'ALTER TABLE "{temporary}" RENAME TO "{table.name}"'))
    for index in table.indexes:
        connection.execute(CreateIndex(index))


def relax_not_null(connection: Connection, table_name: str, column_name: str) -> bool:
    """
    Rend une colonne facultative dans une base existante ; retourne True si elle ne l'était pas.

    PostgreSQL : `ALTER COLUMN … DROP NOT NULL`. SQLite ne sait pas le faire : la table est recréée
    à partir de SA PROPRE définition (`sqlite_master`), dont seule la clause `NOT NULL` de la
    colonne est retirée, puis son contenu recopié et ses index recréés. Partir de la définition de
    la base, et non des modèles chargés, garantit qu'aucune colonne n'est perdue — y compris celles
    d'un module que l'instance ne charge pas.
    """
    columns = {column["name"]: column for column in inspect(connection).get_columns(table_name)}
    if column_name not in columns or columns[column_name]["nullable"]:
        return False
    if connection.dialect.name != "sqlite":
        connection.execute(text(f'ALTER TABLE "{table_name}" ALTER COLUMN "{column_name}" DROP NOT NULL'))
        return True
    assert_sqlite_foreign_keys_suspended(connection)
    create_sql = connection.execute(
        text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = :name"), {"name": table_name}
    ).scalar()
    index_sqls = [row[0] for row in connection.execute(
        text("SELECT sql FROM sqlite_master WHERE type = 'index' AND tbl_name = :name AND sql IS NOT NULL"), {"name": table_name}
    )]
    import re
    pattern = re.compile(rf'([(,]\s*"?{re.escape(column_name)}"?\s+[^,]*?)\s+NOT NULL', re.IGNORECASE)
    new_sql, count = pattern.subn(r"\1", create_sql, count=1)
    if count != 1:
        raise RuntimeError(f"Définition de {table_name}.{column_name} introuvable dans le schéma SQLite.")
    temporary = f"_relax_{table_name}"
    new_sql = re.sub(rf'^CREATE TABLE\s+"?{re.escape(table_name)}"?', f'CREATE TABLE "{temporary}"', new_sql, count=1)
    names = ", ".join(f'"{name}"' for name in columns)
    connection.execute(text(new_sql))
    connection.execute(text(f'INSERT INTO "{temporary}" ({names}) SELECT {names} FROM "{table_name}"'))
    connection.execute(text(f'DROP TABLE "{table_name}"'))
    connection.execute(text(f'ALTER TABLE "{temporary}" RENAME TO "{table_name}"'))
    for sql in index_sqls:
        connection.execute(text(sql))
    return True


def set_server_default(connection: Connection, table_name: str, column_name: str, default_sql: str) -> bool:
    """
    Donne une valeur par défaut en base à une colonne existante (ex. une colonne obligatoire passée
    dans un module, qui doit rester remplissable si ce module est retiré) ; retourne True si elle
    n'en avait pas. Même principe que relax_not_null : `ALTER COLUMN … SET DEFAULT` sur PostgreSQL,
    table recréée à partir de sa propre définition sur SQLite.
    """
    columns = {column["name"]: column for column in inspect(connection).get_columns(table_name)}
    if column_name not in columns or columns[column_name].get("default") is not None:
        return False
    if connection.dialect.name != "sqlite":
        connection.execute(text(f'ALTER TABLE "{table_name}" ALTER COLUMN "{column_name}" SET DEFAULT {default_sql}'))
        return True
    import re
    pattern = re.compile(rf'([(,]\s*"?{re.escape(column_name)}"?\s+[A-Za-z]+(\([^)]*\))?)', re.IGNORECASE)
    _rebuild_sqlite_from_master(connection, table_name, lambda sql: pattern.subn(rf"\1 DEFAULT {default_sql}", sql, count=1))
    return True


def _rebuild_sqlite_from_master(connection: Connection, table_name: str, edit, dropped: Optional[str] = None) -> None:
    """Recrée une table SQLite à partir de sa définition (sqlite_master) modifiée par `edit` ; la
    colonne `dropped`, retirée par `edit`, n'est pas recopiée, ni ses index recréés."""
    import re
    assert_sqlite_foreign_keys_suspended(connection)
    create_sql = connection.execute(
        text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = :name"), {"name": table_name}
    ).scalar()
    index_sqls = [row[0] for row in connection.execute(
        text("SELECT sql FROM sqlite_master WHERE type = 'index' AND tbl_name = :name AND sql IS NOT NULL"), {"name": table_name}
    )]
    new_sql, count = edit(create_sql)
    if count != 1:
        raise RuntimeError(f"Définition de colonne introuvable dans le schéma SQLite de {table_name}.")
    columns = [column["name"] for column in inspect(connection).get_columns(table_name) if column["name"] != dropped]
    if dropped:
        index_sqls = [sql for sql in index_sqls if not re.search(rf'\(\s*[^)]*\b"?{re.escape(dropped)}"?\b', sql)]
    temporary = f"_rebuild_{table_name}"
    new_sql = re.sub(rf'^CREATE TABLE\s+"?{re.escape(table_name)}"?', f'CREATE TABLE "{temporary}"', new_sql, count=1)
    names = ", ".join(f'"{name}"' for name in columns)
    connection.execute(text(new_sql))
    connection.execute(text(f'INSERT INTO "{temporary}" ({names}) SELECT {names} FROM "{table_name}"'))
    connection.execute(text(f'DROP TABLE "{table_name}"'))
    connection.execute(text(f'ALTER TABLE "{temporary}" RENAME TO "{table_name}"'))
    for sql in index_sqls:
        connection.execute(text(sql))


def set_foreign_key_ondelete(connection: Connection, table_name: str, column_name: str, ondelete: str) -> bool:
    """
    Change la règle `ON DELETE` de la clé étrangère portée par une colonne (ex. `CASCADE` devenu
    `SET NULL`) ; retourne True si elle a changé. Même principe que relax_not_null : sur PostgreSQL,
    la contrainte est supprimée puis recréée sous le même nom ; sur SQLite, la table est recréée à
    partir de sa propre définition, dont seule la clause `ON DELETE` de cette clé est modifiée.
    """
    foreign_keys = [fk for fk in inspect(connection).get_foreign_keys(table_name) if fk["constrained_columns"] == [column_name]]
    if len(foreign_keys) != 1:
        raise RuntimeError(f"Clé étrangère de {table_name}.{column_name} introuvable.")
    foreign_key = foreign_keys[0]
    current = (foreign_key.get("options") or {}).get("ondelete")
    if (current or "").upper() == ondelete.upper():
        return False
    referred = foreign_key["referred_table"]
    referred_columns = ", ".join(f'"{name}"' for name in foreign_key["referred_columns"])
    if connection.dialect.name != "sqlite":
        name = foreign_key["name"]
        connection.execute(text(f'ALTER TABLE "{table_name}" DROP CONSTRAINT "{name}"'))
        connection.execute(text(
            f'ALTER TABLE "{table_name}" ADD CONSTRAINT "{name}" FOREIGN KEY ("{column_name}") '
            f'REFERENCES "{referred}" ({referred_columns}) ON DELETE {ondelete}'
        ))
        return True
    import re
    pattern = re.compile(
        rf'(FOREIGN KEY\s*\(\s*"?{re.escape(column_name)}"?\s*\)\s*REFERENCES\s*"?{re.escape(referred)}"?\s*\([^)]*\))(\s+ON DELETE\s+(?:SET NULL|SET DEFAULT|CASCADE|RESTRICT|NO ACTION))?',
        re.IGNORECASE,
    )
    _rebuild_sqlite_from_master(connection, table_name, lambda sql: pattern.subn(rf"\1 ON DELETE {ondelete}", sql, count=1))
    return True


def drop_column(connection: Connection, table_name: str, column_name: str) -> bool:
    """
    Supprime une colonne devenue inutile (ex. un réglage passé en paramètre système) ; retourne True
    si elle existait. `ALTER TABLE … DROP COLUMN` sur PostgreSQL (qui retire avec elle sa clé
    étrangère et ses index) et sur SQLite (≥ 3.35) pour une colonne simple. SQLite refuse de
    supprimer une colonne clé étrangère (ex. `schools.academie_id`, devenue un champ lié) : la table
    est alors recréée d'après sa propre définition, sans la colonne ni sa clause `FOREIGN KEY`.
    """
    import re
    columns = {column["name"] for column in inspect(connection).get_columns(table_name)}
    if column_name not in columns:
        return False
    foreign = [fk for fk in inspect(connection).get_foreign_keys(table_name) if column_name in fk["constrained_columns"]]
    if connection.dialect.name != "sqlite" or not foreign:
        connection.execute(text(f'ALTER TABLE "{table_name}" DROP COLUMN "{column_name}"'))
        return True
    name = re.escape(column_name)
    definition = re.compile(rf'\n\s*"?{name}"?\s+[A-Za-z][^,\n]*,[ \t]*')
    constraint = re.compile(
        rf',\s*FOREIGN KEY\s*\(\s*"?{name}"?\s*\)\s*REFERENCES\s*"?\w+"?\s*\([^)]*\)'
        rf'(?:\s+ON\s+(?:DELETE|UPDATE)\s+(?:SET NULL|SET DEFAULT|CASCADE|RESTRICT|NO ACTION))*',
        re.IGNORECASE,
    )

    def edit(sql):
        sql, found = definition.subn("", sql, count=1)
        sql, removed = constraint.subn("", sql, count=1)
        return sql, found if removed == 1 else 0

    _rebuild_sqlite_from_master(connection, table_name, edit, dropped=column_name)
    return True


__all__ = ["add_missing_schema", "check_no_duplicates", "DuplicateRowsError", "drop_column", "drop_index_covered_by_unique", "find_duplicate_rows", "rebuild_sqlite_table", "relax_not_null", "set_foreign_key_ondelete", "set_server_default", "Index"]


def widen_to_text(connection: Connection, table_name: str, column_name: str) -> bool:
    """
    Passe une colonne de texte court (`VARCHAR(n)`) en texte long (`TEXT`) dans une base existante ;
    retourne True si son type a changé. PostgreSQL : `ALTER COLUMN … TYPE TEXT`, sans perte (tout
    texte court tient dans un texte long). SQLite ne fait pas respecter la longueur d'un `VARCHAR` :
    la colonne accepte déjà un texte long, rien à faire.
    """
    if connection.dialect.name == "sqlite":
        return False
    columns = {column["name"]: column for column in inspect(connection).get_columns(table_name)}
    if column_name not in columns or str(columns[column_name]["type"]).upper().startswith("TEXT"):
        return False
    connection.execute(text(f'ALTER TABLE "{table_name}" ALTER COLUMN "{column_name}" TYPE TEXT'))
    return True
