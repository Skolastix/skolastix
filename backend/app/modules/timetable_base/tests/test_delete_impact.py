"""
Suppression avec impact en une seule transaction — audit d'architecture du 2026-12-29, SEP-4
(architecture.md § 15.AJ, « Suppression avec impact » ; timetable_base/models/placement_impact.py).

Supprimer un professeur, un personnel non enseignant, une salle, une classe ou un groupe retire de
la grille les cours placés qui l'utilisent. La règle est dans le `delete()` du modèle :
- l'appel générique de suppression annonce l'impact par 409 `confirmation_required` tant qu'il
  n'est pas confirmé, sans rien modifier ;
- confirmé, il retire les cours et supprime, dans la même transaction ;
- une suppression refusée ne laisse aucun cours retiré ;
- un appel direct au modèle applique la règle aussi.
"""
import json

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import current_db_user, get_db
from backend.app.core.models import IrModelAccess, ResGroup, SystemSetting, User
from backend.app.core.models.base import Base
from backend.app.main import app
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.teacher import Teacher
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french", "timetable_base")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

_ACTING = {"user_id": None}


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


def override_current_db_user(db=Depends(get_db)):
    db.skolastix_user_id = _ACTING["user_id"]
    return db.get(User, _ACTING["user_id"]) if _ACTING["user_id"] is not None else None


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = override_current_db_user
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        session.commit()
        yield session
    finally:
        session.close()
        _ACTING["user_id"] = None
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_db_user, None)
        Base.metadata.drop_all(bind=test_engine)


client = TestClient(app, raise_server_exceptions=False)


def _user_with(db, grants) -> int:
    user = User.create(db, {"first_name": "Compte", "last_name": "Testé", "email": None})
    group = ResGroup.create(db, {"name": f"Groupe {user.id}"})
    group.update(db, {"user_ids": [user.id]})
    for table, perms, domain in grants:
        IrModelAccess.create(db, {
            "model": table, "group_id": group.id,
            "perm_read": "r" in perms, "perm_write": "w" in perms,
            "perm_create": "c" in perms, "perm_unlink": "u" in perms,
            "domain": json.dumps(domain) if domain is not None else None,
        })
    db.commit()
    return user.id


def _all_tables(**domains):
    return [(table, "rwcu", domains.get(table)) for table in Base.metadata.tables]


@pytest.fixture
def grid(db):
    """Un professeur, une salle, une classe, un groupe et un personnel, chacun utilisé par un cours
    placé ; plus un cours non placé du même professeur."""
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.group import Group
    from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
    from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.timetable_base.models.classroom import Classroom
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_base.models.timeslot import Timeslot

    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    discipline = Discipline.create(db, {"code": "MATH", "name": "Mathématiques"})
    subject = Subject.create(db, {"code": "MATHS", "short_name": "Maths", "name": "Mathématiques", "discipline_id": discipline.id, "code_nomenclature": "061300"})
    teacher = Teacher.create(db, {"code": "T1", "first_name": "Ada", "last_name": "Lovelace", "school_id": school.id})
    other = Teacher.create(db, {"code": "T2", "first_name": "Bob", "last_name": "Autre", "school_id": school.id})
    classroom = Classroom.create(db, {"code": "S101", "name": "Salle 101", "capacity": 30, "school_id": school.id})
    division = Division.create(db, {"code": "6A", "name": "6e A", "school_id": school.id})
    group = Group.create(db, {"name": "G1"})
    staff = NonTeachingStaff.create(db, {"first_name": "Aïda", "last_name": "Aesh", "role": "AESH", "school_id": school.id})
    monday = Timeslot.create(db, {"day_of_week": 1, "minutes_from_midnight": 480})
    tuesday = Timeslot.create(db, {"day_of_week": 2, "minutes_from_midnight": 480})
    placed = Course.create(db, {
        "school_id": school.id, "subject_id": subject.id, "duration_minutes": 30,
        "teacher_ids": [teacher.id], "division_ids": [division.id], "group_ids": [group.id],
        "non_teaching_staff_ids": [staff.id], "timeslot_id": monday.id,
        "classroom_requirement_ids": [{"classroom_id": classroom.id, "quantity": 1}],
    })
    other_placed = Course.create(db, {
        "school_id": school.id, "subject_id": subject.id, "duration_minutes": 30,
        "teacher_ids": [other.id], "timeslot_id": tuesday.id,
    })
    unplaced = Course.create(db, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [teacher.id]})
    db.commit()
    return {
        "teacher": teacher.id, "other": other.id, "classroom": classroom.id, "division": division.id,
        "group": group.id, "staff": staff.id, "placed": placed.id, "other_placed": other_placed.id,
        "unplaced": unplaced.id, "monday": monday.id,
    }


def _course(db, course_id):
    from backend.app.modules.timetable_base.models.course import Course

    db.expire_all()
    return db.get(Course, course_id)


RESOURCES = [
    ("teachers", "teacher"),
    ("classrooms", "classroom"),
    ("divisions", "division"),
    ("groups", "group"),
    ("non_teaching_staffs", "staff"),
]


@pytest.mark.parametrize("resource,key", RESOURCES)
def test_delete_announces_the_impact_without_changing_anything(db, grid, resource, key):
    _ACTING["user_id"] = _user_with(db, _all_tables())

    response = client.delete(f"/api/generic/{resource}/{grid[key]}")

    assert response.status_code == 409, response.text
    spec = response.json()["details"]["confirmation_required"]
    assert [item["key"] for item in spec["items"]] == [f"course:{grid['placed']}"]
    assert spec["items"][0]["choices"] == []
    assert spec["danger"] is True
    # Rien n'a bougé : ni la ressource, ni le cours.
    assert _course(db, grid["placed"]).timeslot_id == grid["monday"]


@pytest.mark.parametrize("resource,key", RESOURCES)
def test_confirmed_delete_unplaces_and_deletes_in_one_request(db, grid, resource, key):
    _ACTING["user_id"] = _user_with(db, _all_tables())

    response = client.delete(f"/api/generic/{resource}/{grid[key]}?confirmations={{}}")

    assert response.status_code == 200, response.text
    course = _course(db, grid["placed"])
    assert course.timeslot_id is None
    assert course.classroom_requirements == []
    # Un cours qui n'utilise pas la ressource reste placé.
    assert _course(db, grid["other_placed"]).timeslot_id is not None


def test_a_delete_without_impact_needs_no_confirmation(db, grid):
    _ACTING["user_id"] = _user_with(db, _all_tables())
    assert client.delete(f"/api/generic/teachers/{grid['other']}?confirmations={{}}").status_code == 200
    # Plus de cours placé pour un nouveau professeur : suppression directe.
    school_id = db.get(Teacher, grid["teacher"]).school_id
    fresh = Teacher.create(db, {"code": "T9", "first_name": "Sans", "last_name": "Cours", "school_id": school_id})
    db.commit()
    assert client.delete(f"/api/generic/teachers/{fresh.id}").status_code == 200


def test_bulk_delete_merges_the_impacts(db, grid):
    _ACTING["user_id"] = _user_with(db, _all_tables())

    response = client.post("/api/generic/teachers/bulk_delete", json={"ids": [grid["teacher"], grid["other"]]})
    assert response.status_code == 409
    keys = [item["key"] for item in response.json()["details"]["confirmation_required"]["items"]]
    assert sorted(keys) == sorted([f"course:{grid['placed']}", f"course:{grid['other_placed']}"])

    response = client.post("/api/generic/teachers/bulk_delete?confirmations={}", json={"ids": [grid["teacher"], grid["other"]]})
    assert response.status_code == 200, response.text
    assert _course(db, grid["placed"]).timeslot_id is None
    assert _course(db, grid["other_placed"]).timeslot_id is None


def test_a_refused_delete_leaves_the_grid_untouched(db, grid):
    """Une seule transaction : la classe ne se supprime pas (une de ses parties de classe sert à un
    cours), et son cours reste placé — avant, la grille était déjà modifiée par `apply-change`."""
    from backend.app.modules.base_school.models.group import ClassPart, Partition
    from backend.app.modules.timetable_base.models.course import Course

    partition = Partition.create(db, {"code": "6A-LV", "name": "Langues", "division_id": grid["division"]})
    part = ClassPart.create(db, {"partition_id": partition.id, "name": "Allemand"})
    db.get(Course, grid["placed"]).update(db, {"class_part_ids": [part.id]})
    db.commit()
    _ACTING["user_id"] = _user_with(db, _all_tables())

    response = client.delete(f"/api/generic/divisions/{grid['division']}?confirmations={{}}")

    assert response.status_code == 400, response.text
    assert _course(db, grid["placed"]).timeslot_id == grid["monday"]
    assert db.get(Division, grid["division"]) is not None


def test_the_rule_applies_to_any_delete_not_only_the_api(db, grid):
    db.get(Teacher, grid["teacher"]).delete(db)
    db.commit()
    assert _course(db, grid["placed"]).timeslot_id is None


def test_hidden_courses_are_counted_not_named(db, grid):
    """Un utilisateur qui ne lit que les cours d'un autre professeur : le cours qu'il ne voit pas est
    annoncé sans être nommé, et retiré quand même (conséquence de la suppression qu'il a le droit de
    faire)."""
    from backend.app.modules.timetable_base.models.course import Course

    domains = {"courses": [["teacher_ids", "in", [grid["other"]]]]}
    _ACTING["user_id"] = _user_with(db, _all_tables(**domains))

    response = client.delete(f"/api/generic/teachers/{grid['teacher']}")
    assert response.status_code == 409, response.text
    items = response.json()["details"]["confirmation_required"]["items"]
    assert [item["key"] for item in items] == [f"hidden_courses:teachers:{grid['teacher']}"]
    assert db.get(Course, grid["placed"]).display_name not in items[0]["label"]

    assert client.delete(f"/api/generic/teachers/{grid['teacher']}?confirmations={{}}").status_code == 200
    assert _course(db, grid["placed"]).timeslot_id is None


def test_the_old_orchestration_routes_are_gone(db):
    for route in ("simulate-change", "apply-change"):
        assert client.post(f"/api/timetable/structures/{route}", json={}).status_code in (404, 405)
