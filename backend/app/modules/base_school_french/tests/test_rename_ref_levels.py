"""
Migration 1.1.0 de base_school_french : `RefLevel` devient `RefTeacherRank` (specs/archive/plan_modularite.md § 6.3),
sur une base à l'ancien schéma — SQLite et PostgreSQL.
"""
import importlib
import uuid

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

migration = importlib.import_module(
    "backend.app.modules.base_school_french.migrations.v1_1_0.pre_rename_ref_levels"
)

OLD_SCHEMA = [
    'CREATE TABLE ref_levels (id INTEGER PRIMARY KEY, code VARCHAR(20) NOT NULL, name VARCHAR(100) NOT NULL UNIQUE)',
    'CREATE UNIQUE INDEX ix_ref_levels_code ON ref_levels (code)',
    'CREATE INDEX ix_ref_levels_id ON ref_levels (id)',
    'CREATE TABLE teachers (id INTEGER PRIMARY KEY, last_name VARCHAR(50), level_id INTEGER REFERENCES ref_levels (id) ON DELETE SET NULL, level_entry_date DATE)',
    'CREATE TABLE ir_model_access (id INTEGER PRIMARY KEY, model VARCHAR(100))',
    'CREATE TABLE custom_filters (id INTEGER PRIMARY KEY, resource VARCHAR(100), domain TEXT)',
    "INSERT INTO ref_levels (id, code, name) VALUES (1, 'HC', 'Hors Classe')",
    "INSERT INTO teachers (id, last_name, level_id, level_entry_date) VALUES (1, 'Martin', 1, '2020-09-01')",
    "INSERT INTO ir_model_access (id, model) VALUES (7, 'ref_levels')",
    "INSERT INTO custom_filters (id, resource, domain) VALUES (1, 'teachers', '[[\"level_id\", \"=\", 1]]')",
]


def _run(engine):
    with engine.begin() as connection:
        for statement in OLD_SCHEMA:
            connection.execute(text(statement))
    with Session(engine) as db:
        migration.migrate(db, None)
        db.commit()
    with engine.connect() as connection:
        tables = set(inspect(connection).get_table_names())
        assert "ref_teacher_ranks" in tables and "ref_levels" not in tables
        columns = {c["name"] for c in inspect(connection).get_columns("teachers")}
        assert {"rank_id", "rank_entry_date"} <= columns and not {"level_id", "level_entry_date"} & columns
        fks = inspect(connection).get_foreign_keys("teachers")
        assert [fk["referred_table"] for fk in fks] == ["ref_teacher_ranks"]
        assert connection.execute(text("SELECT rank_id FROM teachers")).scalar() == 1
        assert connection.execute(text("SELECT model FROM ir_model_access WHERE id = 7")).scalar() == "ref_teacher_ranks"
        assert "rank_id" in connection.execute(text("SELECT domain FROM custom_filters")).scalar()
        indexes = {i["name"] for i in inspect(connection).get_indexes("ref_teacher_ranks")}
        assert not {"ix_ref_levels_id", "ix_ref_levels_code"} & indexes
    # Un second passage ne fait rien.
    with Session(engine) as db:
        migration.migrate(db, None)
        db.commit()


def test_sqlite(tmp_path):
    _run(create_engine(f"sqlite:///{tmp_path / 'old.db'}"))


def test_postgresql():
    try:
        import psycopg
        psycopg.connect("dbname=postgres host=/var/run/postgresql", connect_timeout=3).close()
    except Exception:  # noqa: BLE001 — pilote absent ou serveur arrêté : test sauté
        pytest.skip("PostgreSQL local indisponible")
    name = f"klepsydrix_rename_{uuid.uuid4().hex[:8]}"
    admin = create_engine("postgresql+psycopg://@/postgres?host=/var/run/postgresql", isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        engine = create_engine(f"postgresql+psycopg://@/{name}?host=/var/run/postgresql")
        _run(engine)
        engine.dispose()
    finally:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        admin.dispose()
