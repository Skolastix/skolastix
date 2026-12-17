"""
Ajouts automatiques au schéma d'une base existante (voir plan_modularite.md § 5.4) : tables,
colonnes, clés étrangères et index que décrivent les modèles mais que la base n'a pas encore.

La colonne est déjà décrite dans le modèle : la redécrire dans un script serait une seconde version
à tenir à jour. Comme Odoo, le mécanisme crée seul ce qui manque, et réserve les scripts à ce qu'il
ne peut pas deviner — renommer, supprimer ou changer un type reste toujours écrit à la main. Un
second passage ne fait rien.

Deux limites de SQLite, gérées ici :

- une colonne ne peut pas être ajoutée avec une contrainte `UNIQUE` : l'unicité passe par un index
  unique, créé juste après ;
- une colonne obligatoire ne peut pas devenir facultative (et plus généralement, une table ne se
  modifie pas en place) : `rebuild_sqlite_table()` recrée la table et recopie son contenu, pour les
  scripts de migration qui en ont besoin.
"""
from __future__ import annotations

from sqlalchemy import Index, inspect, text
from sqlalchemy.engine import Connection
from sqlalchemy.schema import CreateColumn, CreateIndex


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


def add_missing_schema(connection: Connection, metadata) -> list[str]:
    """Crée ce qui manque ; retourne la liste des ajouts (pour le journal)."""
    done: list[str] = []
    inspector = inspect(connection)
    existing_tables = set(inspector.get_table_names())

    missing_tables = [table for table in metadata.sorted_tables if table.name not in existing_tables]
    if missing_tables:
        metadata.create_all(connection, tables=missing_tables, checkfirst=True)
        done += [f"table {table.name}" for table in missing_tables]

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

        indexes = {index["name"] for index in inspect(connection).get_indexes(table.name)}
        for index in table.indexes:
            if index.name and index.name not in indexes:
                connection.execute(CreateIndex(index))
                done.append(f"index {index.name}")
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
    old_columns = {column["name"] for column in inspect(connection).get_columns(table.name)}
    common = [column.name for column in table.columns if column.name in old_columns]
    temporary = f"_rebuild_{table.name}"
    connection.execute(text("PRAGMA foreign_keys=OFF"))
    connection.execute(text(f'ALTER TABLE "{table.name}" RENAME TO "{temporary}"'))
    for index in inspect(connection).get_indexes(temporary):
        if index["name"] and not index["name"].startswith("sqlite_"):
            connection.execute(text(f'DROP INDEX IF EXISTS "{index["name"]}"'))
    table.create(connection)
    columns = ", ".join(f'"{name}"' for name in common)
    connection.execute(text(f'INSERT INTO "{table.name}" ({columns}) SELECT {columns} FROM "{temporary}"'))
    connection.execute(text(f'DROP TABLE "{temporary}"'))
    connection.execute(text("PRAGMA foreign_keys=ON"))


__all__ = ["add_missing_schema", "rebuild_sqlite_table", "Index"]
