"""
Réglages des connexions et du schéma issus de l'audit d'architecture du 2026-12-29 (vague 1) :

- BACK-7 : toute connexion SQLite applique les clés étrangères et attend un verrou 10 s ; les bases
  de l'instance sont en journal WAL (`synchronous = NORMAL`) ; les opérations qui recréent des
  tables suspendent les clés (`sqlite_foreign_keys_suspended`) ;
- BACK-3 : toute clé étrangère est indexée par défaut, les index `ix_<table>_id` (doublons de la
  clé primaire) ne sont plus déclarés, et une base existante reçoit les uns et perd les autres à sa
  mise à niveau ;
- BACK-8 point 3 : la ligne unique du mode exclusif naît avec sa table, et la lecture du jeton
  d'écriture ne valide pas la transaction de la requête.

Voir architecture.md § 9.N.
"""
from __future__ import annotations

import pytest
from sqlalchemy import Column, ForeignKey, Integer, MetaData, String, Table, create_engine, inspect, select, text
from sqlalchemy.orm import Session

from backend.app.core.models.base import (
    SQLITE_BUSY_TIMEOUT_MS,
    Base,
    sqlite_foreign_keys_suspended,
    use_sqlite_wal,
)


def _pragma(connection, name: str):
    return connection.exec_driver_sql(f"PRAGMA {name}").scalar()


class TestConnectionSettings:
    def test_every_sqlite_connection_enforces_foreign_keys_and_waits_for_locks(self, tmp_path):
        engine = create_engine(f"sqlite:///{tmp_path / 'any.db'}")
        with engine.connect() as connection:
            assert _pragma(connection, "foreign_keys") == 1
            assert _pragma(connection, "busy_timeout") == SQLITE_BUSY_TIMEOUT_MS
            assert _pragma(connection, "journal_mode") == "delete"  # WAL : bases de l'instance seulement

    def test_instance_databases_use_wal(self, tmp_path):
        engine = create_engine(f"sqlite:///{tmp_path / 'base.db'}")
        use_sqlite_wal(engine)
        with engine.connect() as connection:
            assert _pragma(connection, "journal_mode") == "wal"
            assert _pragma(connection, "synchronous") == 1  # NORMAL
            assert _pragma(connection, "foreign_keys") == 1

    def test_engine_for_applies_wal(self, tmp_path, monkeypatch):
        from backend.app.core import db_registry
        from backend.app.core.config import settings

        monkeypatch.setattr(settings.database, "directory", str(tmp_path))
        (tmp_path / "college_wal.db").touch()
        try:
            with db_registry.engine_for("college_wal").connect() as connection:
                assert _pragma(connection, "journal_mode") == "wal"
        finally:
            db_registry.dispose("college_wal")

    def test_database_cascades_now_apply(self, tmp_path):
        """`ON DELETE CASCADE` / `SET NULL` du schéma : appliqués par SQLite comme par PostgreSQL."""
        engine = create_engine(f"sqlite:///{tmp_path / 'cascade.db'}")
        metadata = MetaData()
        Table("parent", metadata, Column("id", Integer, primary_key=True))
        Table("child", metadata, Column("id", Integer, primary_key=True),
              Column("parent_id", ForeignKey("parent.id", ondelete="CASCADE")),
              Column("other_id", ForeignKey("parent.id", ondelete="SET NULL")))
        metadata.create_all(engine)
        with engine.begin() as connection:
            connection.execute(text("INSERT INTO parent (id) VALUES (1), (2)"))
            connection.execute(text("INSERT INTO child (id, parent_id, other_id) VALUES (1, 1, 2), (2, 2, 1)"))
            connection.execute(text("DELETE FROM parent WHERE id = 1"))
            assert connection.execute(text("SELECT id, parent_id, other_id FROM child")).all() == [(2, 2, None)]
            with pytest.raises(Exception, match="FOREIGN KEY"):
                connection.execute(text("INSERT INTO child (id, parent_id) VALUES (3, 99)"))

    def test_suspension_is_scoped_to_the_block(self, tmp_path):
        engine = create_engine(f"sqlite:///{tmp_path / 'suspended.db'}")
        with sqlite_foreign_keys_suspended(engine) as connection:
            assert _pragma(connection, "foreign_keys") == 0
        with engine.connect() as connection:  # la même connexion, rendue au pool
            assert _pragma(connection, "foreign_keys") == 1


class TestForeignKeyIndexes:
    def test_every_foreign_key_of_the_models_is_indexed(self):
        """Toute colonne clé étrangère est en tête d'un index (ou de la clé primaire, ou d'une
        contrainte d'unicité), sauf dispense explicite (`index=False`)."""
        from sqlalchemy import UniqueConstraint

        missing = []
        for table in Base.metadata.sorted_tables:
            for column in table.columns:
                if not column.foreign_keys or column.index is False or column.unique:
                    continue
                leads = [list(index.columns)[0] for index in table.indexes]
                leads += [list(c.columns)[0] for c in table.constraints if isinstance(c, UniqueConstraint) and c.columns]
                leads += list(table.primary_key.columns)[:1]
                if column not in leads:
                    missing.append(f"{table.name}.{column.name}")
        assert not missing, f"clés étrangères sans index : {missing}"

    def test_no_index_duplicates_the_primary_key(self):
        redundant = [
            index.name for table in Base.metadata.sorted_tables for index in table.indexes
            if [c.name for c in index.columns] == ["id"] and list(table.primary_key.columns) == [table.c.id]
        ]
        assert not redundant

    def test_audit_columns_are_not_indexed(self):
        from backend.app.core.models.user import User

        table = User.__table__
        names = {column.name for index in table.indexes for column in index.columns}
        assert "create_user_id" not in names and "write_user_id" not in names

    def test_existing_database_gets_missing_indexes_and_loses_redundant_ones(self, tmp_path):
        """Une base d'avant BACK-3 : index des clés absents, `ix_<table>_id` présents. Détecté comme
        un ajout du socle (mise à niveau automatique), puis corrigé par `add_missing_schema`."""
        from backend.app.core.models.user import UserIdentityProvider
        from backend.app.core.modules.schema import add_missing_schema, missing_schema

        engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
        Base.metadata.create_all(engine)
        table = UserIdentityProvider.__table__
        fk_index = next(index.name for index in table.indexes if [c.name for c in index.columns] == ["user_id"])
        with engine.begin() as connection:
            connection.execute(text(f'DROP INDEX "{fk_index}"'))
            connection.execute(text(f'CREATE INDEX "ix_{table.name}_id" ON "{table.name}" (id)'))
        with engine.begin() as connection:
            changes = missing_schema(connection, Base.metadata)
            assert f"index {fk_index}" in changes
            assert f"index redondant ix_{table.name}_id" in changes
            add_missing_schema(connection, Base.metadata)
        with engine.connect() as connection:
            names = {index["name"] for index in inspect(connection).get_indexes(table.name)}
            assert fk_index in names and f"ix_{table.name}_id" not in names
            assert missing_schema(connection, Base.metadata) == []

    def test_extension_column_added_later_is_indexed(self):
        metadata = MetaData()
        Table("target", metadata, Column("id", Integer, primary_key=True))
        table = Table("host", metadata, Column("id", Integer, primary_key=True), Column("name", String(10)))
        table.append_column(Column("target_id", ForeignKey("target.id")))
        assert [[c.name for c in index.columns] for index in table.indexes] == [["target_id"]]


class TestExclusiveModeRow:
    def test_row_is_created_with_the_table(self, tmp_path):
        from backend.app.core.exclusive_mode import exclusive_mode_state, row_missing

        engine = create_engine(f"sqlite:///{tmp_path / 'new.db'}")
        Base.metadata.create_all(engine, tables=[exclusive_mode_state])
        with engine.connect() as connection:
            assert not row_missing(connection)
            assert connection.execute(select(exclusive_mode_state.c.write_token)).scalar()

    def test_write_token_read_does_not_commit_the_request(self, tmp_path):
        """Plus de commit au milieu d'une requête : les objets déjà chargés ne sont pas expirés (ils
        étaient relus à l'identique juste après), et rien n'est validé avant la fin de la requête."""
        from backend.app.core.exclusive_mode import get_write_token
        from backend.app.core.models.system_setting import SystemSetting

        engine = create_engine(f"sqlite:///{tmp_path / 'token.db'}")
        Base.metadata.create_all(engine)
        with Session(engine) as db:  # mode système (aucun utilisateur) : création directe permise
            setting = SystemSetting.create(db, {"key": "STANDARD_TIMESLOT_DURATION", "value": "60"})
            assert get_write_token(db)
            assert "value" in setting.__dict__, "objet expiré : la lecture a validé la transaction"
            db.rollback()
        with Session(engine) as db:
            assert db.query(SystemSetting).count() == 0
