"""
Coût d'une liste générique : les collections lues par `sqla_to_dict` (listes `*_ids`) sont chargées
en une requête par relation pour toute la page (`selectinload` dans la requête de la liste), au lieu
d'une requête par ligne — voir architecture.md § 18.M (« Coût d'une liste »).

Garde-fou : le coût de la liste ne dépend pas du nombre de lignes, hors champs calculés qui suivent
des relations (ceux-ci coûtent encore une requête par ligne ; les élèves de ce test n'ont ni
responsable ni projet d'accompagnement, que parcourent `criterion_city_id` et
`unaccompanied_courses`).
"""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import current_db_user, get_db
from backend.app.core.models import SystemSetting
from backend.app.core.models.base import Base
from backend.app.main import app
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.group import ClassPart, Partition
from backend.app.modules.base_school.models.mef import Mef, MefDivision
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.student import Student, StudentClassPartLink
from backend.tests.db_test_utils import make_admin_user_override, make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        yield session
    finally:
        session.close()
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_db_user, None)
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def school(db):
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    grade = RefGrade.create(db, {"name": "6EME"})
    mef = Mef.create(db, {
        "school_id": school.id, "code_national": "MEF_6", "name": "6e", "ref_grade_id": grade.id,
        "max_students_per_class": 30, "forecast_student_count": 60,
    })
    division = Division.create(db, {"code": "6A", "name": "6e A", "school_id": school.id})
    MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 30})
    partition = Partition.create(db, {"code": "6A-LV", "name": "Langues", "division_id": division.id})
    part = ClassPart.create(db, {"partition_id": partition.id, "name": "Allemand"})
    return {"mef": mef.id, "division": division.id, "part": part.id}


def _add_students(db, school, count, start=0):
    for index in range(start, start + count):
        student = Student.create(db, {
            "first_name": f"Élève {index}", "last_name": f"Nom {index}",
            "mef_id": school["mef"], "division_id": school["division"],
        })
        StudentClassPartLink.create(db, {"student_id": student.id, "class_part_id": school["part"], "begin_date": date(2026, 9, 1)})
    db.commit()


def _list_students():
    """(nombre de requêtes SQL, réponse) de la première page de la liste des élèves."""
    statements, responses = [], []

    def count(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(test_engine, "before_cursor_execute", count)
    try:
        responses.append(TestClient(app).get("/api/generic/students?skip=0&limit=500"))
    finally:
        event.remove(test_engine, "before_cursor_execute", count)
    assert responses[0].status_code == 200
    return len(statements), responses[0].json()


def test_list_cost_does_not_grow_with_the_number_of_rows(db, school):
    _add_students(db, school, 3)
    _list_students()  # premier passage : droits de l'admin amorcés (make_admin_user_override)
    small, _ = _list_students()
    _add_students(db, school, 27, start=3)
    large, body = _list_students()
    assert large == small
    # Les collections chargées en groupe sont bien celles de chaque ligne.
    assert len(body["items"]) == 30
    assert all(row["class_part_ids"] == [school["part"]] and len(row["class_part_link_ids"]) == 1 for row in body["items"])
