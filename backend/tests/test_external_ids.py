"""
Colonne `external_id` de chaque table (Base.external_id, core/data_exchange/external_ids.py) — voir
architecture.md § 29.H.
"""
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.data_exchange.external_ids import backfill_external_ids, find_by_external_id
from backend.app.core.models import SystemSetting
from backend.app.core.models.base import AUTO_EXTERNAL_ID_PREFIX, Base
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.teacher import Teacher
from backend.tests.db_test_utils import make_test_engine

# Données de départ propres au module français (`School.uai`, ajouté par base_school_french) :
# fichier ignoré dans la passe « sans module » (architecture.md § 28.D).
pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def test_every_model_table_has_a_unique_external_id_column():
    for table in Base.metadata.sorted_tables:
        if "id" not in table.c or table.name in ("ir_modules",):
            continue
        mapped = any(m.local_table is table for m in Base.registry.mappers)
        if not mapped:
            continue  # table d'association pure : pas de modèle, pas d'identifiant
        assert "external_id" in table.c, table.name
        assert table.c.external_id.unique, table.name


def test_assigned_at_creation_by_the_orm_and_by_core_inserts(db):
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    assert school.external_id.startswith(f"{AUTO_EXTERNAL_ID_PREFIX}schools_")
    db.execute(School.__table__.insert().values(uai="7654321B", name="Autre"))  # comme core/modules/data.py
    other = db.execute(text("SELECT external_id FROM schools WHERE uai = '7654321B'")).scalar()
    assert other.startswith(f"{AUTO_EXTERNAL_ID_PREFIX}schools_")
    assert other != school.external_id


def test_two_databases_never_hand_out_the_same_identifier():
    identifiers = set()
    for _ in range(2):
        engine = create_engine("sqlite://", poolclass=StaticPool)
        Base.metadata.create_all(engine)
        with sessionmaker(bind=engine)() as session:
            identifiers.add(School.create(session, {"uai": "1234567A", "name": "Même collège"}).external_id)
    assert len(identifiers) == 2


def test_backfill_fills_rows_inserted_in_raw_sql_and_is_idempotent(db):
    db.execute(text("INSERT INTO schools (uai, name) VALUES ('1111111A', 'Brut')"))
    assert db.execute(text("SELECT external_id FROM schools")).scalar() is None
    assert backfill_external_ids(db.connection()) == 1
    filled = db.execute(text("SELECT external_id FROM schools")).scalar()
    assert filled.startswith(f"{AUTO_EXTERNAL_ID_PREFIX}schools_")
    assert backfill_external_ids(db.connection()) == 0
    assert db.execute(text("SELECT external_id FROM schools")).scalar() == filled


def test_column_and_index_are_added_to_an_existing_database():
    from sqlalchemy import Column, MetaData, Table

    from backend.app.core.modules.schema import add_missing_schema

    engine = create_engine("sqlite://", poolclass=StaticPool)
    with engine.begin() as connection:
        # Base d'avant la colonne : la table `schools` telle qu'elle était (SQLite ne sait pas
        # supprimer une colonne UNIQUE, d'où une table recréée sans elle plutôt qu'un DROP COLUMN).
        old = MetaData()
        Table("schools", old, *[Column(c.name, c.type, primary_key=c.primary_key)
                                for c in Base.metadata.tables["schools"].columns if c.name != "external_id"])
        old.create_all(connection)
        Base.metadata.create_all(connection)  # les autres tables ; `schools` existe déjà
        assert "external_id" not in {c["name"] for c in inspect(connection).get_columns("schools")}
        add_missing_schema(connection, Base.metadata)
        assert "external_id" in {c["name"] for c in inspect(connection).get_columns("schools")}
        assert any(index["unique"] and index["column_names"] == ["external_id"]
                   for index in inspect(connection).get_indexes("schools"))


def test_not_writable_through_the_generic_api_and_kept_on_update(db):
    from backend.app.core.api.generic import make_pydantic_model

    assert "external_id" not in make_pydantic_model(Teacher).model_fields
    assert "external_id" not in make_pydantic_model(Teacher, all_optional=True).model_fields
    assert "external_id" in make_pydantic_model(Teacher, include_id=True).model_fields
    assert "external_id" not in Teacher.clean_payload({"external_id": "pirate", "first_name": "A"})
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    before = school.external_id
    school.update(db, {"name": "Nouveau nom"})
    assert school.external_id == before


def test_find_by_external_id(db):
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    assert find_by_external_id(db, School, school.external_id) == school.id
    assert find_by_external_id(db, School, "inconnu.x") is None


def test_an_export_neither_changes_identifiers_nor_write_dates(db):
    from backend.app.core.data_exchange.export import export_table

    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    teacher = Teacher.create(db, {"code": "T1", "first_name": "Ada", "last_name": "Lovelace", "school_id": school.id})
    db.commit()
    before = (teacher.external_id, teacher.write_date)
    export_table(db, Teacher, paths=["first_name", "school_id"], ids=[teacher.id], import_compatible=True)
    db.commit()
    db.refresh(teacher)
    assert (teacher.external_id, teacher.write_date) == before
