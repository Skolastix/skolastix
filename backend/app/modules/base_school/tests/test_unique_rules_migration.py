"""
base_school 1.13.0 — règles d'unicité déclaratives (audit d'architecture GEN-6 point 2,
core/models/unique.py) : une base d'avant reçoit les contraintes manquantes par l'ajout automatique
du schéma, puis le script `post_` retire les index de clé étrangère qu'elles rendent redondants.
SQLite et PostgreSQL.
"""
import uuid

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from backend.app.core.models.base import Base, sqlite_foreign_keys_suspended
from backend.app.core.modules.schema import add_missing_schema, missing_schema
from backend.app.modules.base_school.migrations.v1_13_0 import (
    post_drop_foreign_key_indexes_covered_by_unique as migration,
)
from backend.tests.db_test_utils import drop_sqlite_unique_constraint, postgres_server_available


def _make_old(engine) -> None:
    """État d'avant 1.13.0 : ni les contraintes, mais les index de clé étrangère."""
    for table, (index, unique) in migration.COVERED_INDEXES.items():
        if engine.dialect.name == "sqlite":
            drop_sqlite_unique_constraint(engine, table, unique)
        else:
            with engine.begin() as connection:
                connection.execute(text(f'ALTER TABLE "{table}" DROP CONSTRAINT "{unique}"'))
        column = index.removeprefix(f"ix_{table}_")
        with engine.begin() as connection:
            connection.execute(text(f'CREATE INDEX "{index}" ON "{table}" ("{column}")'))


def _check(engine) -> None:
    Base.metadata.create_all(bind=engine)
    _make_old(engine)
    with sqlite_foreign_keys_suspended(engine) as connection:
        db = sessionmaker()(bind=connection)
        missing = missing_schema(connection, Base.metadata)
        for _table, (_index, unique) in migration.COVERED_INDEXES.items():
            assert f"contrainte d'unicité {unique}" in missing
        add_missing_schema(connection, Base.metadata)
        migration.migrate(db, "1.12.0")
        for table, (index, unique) in migration.COVERED_INDEXES.items():
            indexes = {item["name"]: item for item in inspect(connection).get_indexes(table)}
            assert index not in indexes, index
            assert unique in indexes and indexes[unique]["unique"], unique
        migration.migrate(db, "1.12.0")  # rejeu sans effet
        assert not [item for item in missing_schema(connection, Base.metadata) if "unicité" in item]
        db.commit()


def test_sqlite(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    _check(engine)
    engine.dispose()


def test_postgresql():
    if not postgres_server_available():
        pytest.skip("PostgreSQL local indisponible")
    name = f"skolastix_unique_mig_{uuid.uuid4().hex[:8]}"
    admin = create_engine("postgresql+psycopg://@/postgres?host=/var/run/postgresql", isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        engine = create_engine(f"postgresql+psycopg://@/{name}?host=/var/run/postgresql")
        _check(engine)
        engine.dispose()
    finally:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        admin.dispose()


def test_an_index_is_kept_while_its_constraint_is_missing(tmp_path):
    """Sans la contrainte (mise à niveau refusée pour doublons, ou script rejoué seul), l'index de clé
    étrangère reste : c'est lui qui sert les lectures."""
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    Base.metadata.create_all(bind=engine)
    _make_old(engine)
    with engine.begin() as connection:
        migration.migrate(sessionmaker()(bind=connection), "1.12.0")
        assert "ix_mef_services_mef_id" in {item["name"] for item in inspect(connection).get_indexes("mef_services")}
    engine.dispose()
