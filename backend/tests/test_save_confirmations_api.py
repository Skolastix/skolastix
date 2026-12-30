"""
Mécanisme générique de confirmation à l'enregistrement (architecture.md) : sans réponses, l'appel
générique de modification répond 409 avec les effets à confirmer ; avec `?confirmations=<json>`, il
enregistre en appliquant les choix. Cas d'usage : changement de dates d'un projet d'accompagnement
dont un accompagnant a ses propres dates (spec.md, § « Dates qui suivent le projet »).
"""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.main import app
from backend.app.core.database import get_db, current_db_user
from backend.app.core.models.base import Base
from backend.tests.db_test_utils import make_test_engine, make_admin_user_override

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


@pytest.fixture(autouse=True)
def setup_dependency_overrides():
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
    yield
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(current_db_user, None)


client = TestClient(app)


@pytest.fixture
def project_with_link():
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.mef import Mef, MefDivision
    from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
    from backend.app.modules.base_school.models.ref_grade import RefGrade
    from backend.app.modules.base_school.models.school import School
    from backend.app.modules.base_school.models.student import Student
    from backend.app.modules.base_school.models.ref_accompaniment_project_type import RefAccompanimentProjectType
    from backend.app.modules.base_school.models.student import StudentAccompanimentProject, StudentAccompanimentStaffLink

    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
        grade = RefGrade.create(db, {"name": "4EME"})
        mef = Mef.create(db, {"school_id": school.id, "code_national": "MEF4", "name": "4e", "ref_grade_id": grade.id, "max_students_per_class": 30, "forecast_student_count": 30})
        division = Division.create(db, {"code": "4B", "name": "4e B", "school_id": school.id})
        MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 30})
        student = Student.create(db, {"first_name": "Paul", "last_name": "Martin", "division_id": division.id, "mef_id": mef.id})
        pps = RefAccompanimentProjectType.create(db, {"code": "PPS", "name": "PPS", "has_timetable_adjustment": True})
        staff = NonTeachingStaff.create(db, {"first_name": "Nora", "last_name": "Aesh", "role": "AESH", "school_id": school.id})
        project = StudentAccompanimentProject.create(db, {"student_id": student.id, "project_type_id": pps.id, "start_date": date(2026, 9, 1), "end_date": date(2027, 7, 4)})
        link = StudentAccompanimentStaffLink.create(db, {"project_id": project.id, "non_teaching_staff_id": staff.id, "begin_date": date(2026, 9, 1), "end_date": date(2027, 6, 1)})
        db.commit()
        yield project.id, link.id
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def test_sans_reponses_409_avec_les_effets(project_with_link):
    project_id, link_id = project_with_link
    response = client.patch(f"/api/generic/student_accompaniment_projects/{project_id}", json={"end_date": "2027-03-01"})
    assert response.status_code == 409
    spec = response.json()["details"]["confirmation_required"]
    assert [item["key"] for item in spec["items"]] == [f"staff:{link_id}"]
    assert spec["items"][0]["default"] == "shrink"


def test_avec_reponses_enregistre_et_applique(project_with_link):
    project_id, link_id = project_with_link
    answers = json.dumps({f"staff:{link_id}": "shrink"})
    response = client.patch(f"/api/generic/student_accompaniment_projects/{project_id}", params={"confirmations": answers}, json={"end_date": "2027-03-01"})
    assert response.status_code == 200, response.text
    assert response.json()["end_date"] == "2027-03-01"
    link = client.get(f"/api/generic/student_accompaniment_staff_links/{link_id}").json()
    assert link["end_date"] == "2027-03-01"


def test_sans_effet_pas_de_confirmation(project_with_link):
    project_id, _link_id = project_with_link
    response = client.patch(f"/api/generic/student_accompaniment_projects/{project_id}", json={"notes": "RAS"})
    assert response.status_code == 200
