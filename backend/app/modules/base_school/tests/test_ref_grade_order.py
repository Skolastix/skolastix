"""
Ordre des niveaux (`RefGrade.sequence`, 2026-12-31) : rang posé à la création, ordre naturel du modèle
suivi par un lien trié ou regroupé (`name_order_keys`, architecture.md § 5), migration 1.18.0 qui range
les niveaux déjà présents dans leur ordre de création, et référentiel livré de 6EME à TERMINALE.
"""
import importlib
import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.models import SystemSetting
from backend.app.core.models.base import Base, name_order_keys
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.base_school.models.teacher import Teacher
from backend.tests.db_test_utils import make_test_engine

MODULES_DIR = Path(__file__).resolve().parents[2]
migration = importlib.import_module("backend.app.modules.base_school.migrations.v1_18_0.post_fill_grade_sequence")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        SystemSetting.create(db, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def test_a_link_to_a_grade_sorts_on_its_declared_order():
    # Ordre déclaré (`__default_order__`) d'abord ; un modèle qui n'en déclare pas garde son nom.
    assert name_order_keys(RefGrade) == ["sequence", "name"]
    assert name_order_keys(Teacher) == ["last_name", "first_name", "code"]


def test_a_grade_created_without_rank_goes_after_the_others(db_session):
    sixth = RefGrade.create(db_session, {"name": "6EME"})
    fifth = RefGrade.create(db_session, {"name": "5EME"})
    ranked = RefGrade.create(db_session, {"name": "CAP", "sequence": 5})
    last = RefGrade.create(db_session, {"name": "4EME"})
    assert (sixth.sequence, fifth.sequence, ranked.sequence, last.sequence) == (10, 20, 5, 30)
    names = [grade.name for grade in db_session.query(RefGrade).order_by(*RefGrade.order_clauses(None))]
    assert names == ["CAP", "6EME", "5EME", "4EME"]


def test_migration_ranks_existing_grades_in_creation_order(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE ref_grades (id INTEGER PRIMARY KEY, name VARCHAR(50) NOT NULL, sequence INTEGER NOT NULL DEFAULT 0)"))
        connection.execute(text("INSERT INTO ref_grades (id, name) VALUES (3, '4EME'), (1, '6EME'), (2, '5EME')"))
    for _ in range(2):  # un second passage ne change rien
        with Session(engine) as db:
            migration.migrate(db, None)
            db.commit()
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT name, sequence FROM ref_grades ORDER BY sequence")).all()
    assert [tuple(row) for row in rows] == [("6EME", 10), ("5EME", 20), ("4EME", 30)]


def test_delivered_grades_are_ranked_in_school_order():
    document = json.loads((MODULES_DIR / "base_school_french" / "data" / "ref_grades.json").read_text(encoding="utf-8"))
    ranks = [(record["name"], record["sequence"]) for record in document["records"]]
    assert ranks == [("6EME", 10), ("5EME", 20), ("4EME", 30), ("3EME", 40), ("2NDE", 50), ("1ERE", 60), ("TERMINALE", 70)]
