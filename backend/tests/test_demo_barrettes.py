"""
Barrettes du jeu de démonstration (backend/app/demo/emp_sts_courses.py) : les cours des groupes
d'une même famille et d'un même niveau qui ont lieu en même temps deviennent les enfants d'un
cours composé nommé — placé sur leur créneau au collège, non placé au lycée.
"""
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.models import SystemSetting
from backend.app.core.models.base import Base
from backend.app.demo.emp_sts_courses import _barrette_name, _barrette_occurrences, _group_barrettes
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.group import Group
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.tests.db_test_utils import make_test_engine


@pytest.mark.parametrize("level, family, expected", [
    ("6", "LV1", "Barrette LV1 6e"),
    ("2", "LVB", "Barrette LV2 2nde"),
    ("1", "S2", "Barrette spécialités S2 1re"),
    ("T", "T1", "Barrette spécialités T1 Tle"),
    ("T", "OP", "Barrette options Tle"),
])
def test_nom_de_la_barrette(level, family, expected):
    assert _barrette_name(level, family) == expected


def _fake(course_id, teacher_id, timeslot_id=None, week="W", duration=60):
    return SimpleNamespace(id=course_id, teachers=[SimpleNamespace(id=teacher_id)], timeslot_id=timeslot_id,
                           week_type=week, duration_minutes=duration)


def test_seances_placees_regroupees_par_creneau():
    occurrences = _barrette_occurrences({
        1: [_fake(10, 1, timeslot_id=5), _fake(11, 1, timeslot_id=6)],
        2: [_fake(20, 2, timeslot_id=5), _fake(21, 2, timeslot_id=7)],
    })
    # Seul le créneau 5 réunit les deux groupes.
    assert [[c.id for c in o] for o in occurrences] == [[10, 20]]


def test_seances_non_placees_regroupees_par_rang():
    occurrences = _barrette_occurrences({
        1: [_fake(10, 1), _fake(11, 1), _fake(12, 1)],
        2: [_fake(20, 2), _fake(21, 2)],
    })
    # La troisième séance du groupe 1 n'a pas de pendant : elle reste un cours simple.
    assert [[c.id for c in o] for o in occurrences] == [[10, 20], [11, 21]]


def test_un_enseignant_deja_pris_reste_hors_de_la_barrette():
    occurrences = _barrette_occurrences({
        1: [_fake(10, 1)], 2: [_fake(20, 1)], 3: [_fake(30, 3)],
    })
    assert [[c.id for c in o] for o in occurrences] == [[10, 30]]


# --- En base : le cours composé est créé, nommé et placé ---------------------------------------
pytestmark_db = pytest.mark.requires_modules("base_school_french")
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


@pytestmark_db
def test_barrette_placee_devient_un_cours_compose_place(db):
    school = School.create(db, {"uai": "1234567A", "name": "Collège"})
    discipline = Discipline.create(db, {"code": "LV", "name": "Langues"})
    timeslot = Timeslot.create(db, {"day_of_week": 1, "minutes_from_midnight": 480})
    courses_by_group = {}
    for i, (code, name) in enumerate([("ALL", "Allemand LV1"), ("AGL", "Anglais LV1")]):
        subject = Subject.create(db, {"code": code, "code_nomenclature": f"N{i}", "short_name": code, "name": name, "discipline_id": discipline.id})
        teacher = Teacher.create(db, {"code": f"T{i}", "last_name": f"Prof{i}", "first_name": "A", "school_id": school.id})
        group = Group.create(db, {"name": f"6LV1{code}1"})
        course = Course.create(db, {
            "school_id": school.id, "subject_id": subject.id, "teacher_ids": [teacher.id], "group_ids": [group.id],
            "duration_minutes": 60, "week_type": "W", "timeslot_id": timeslot.id,
        })
        courses_by_group[group.id] = [course]
    counters = {"composed_courses": 0}

    _group_barrettes(db, {("6", "LV1"): courses_by_group}, counters)

    assert counters["composed_courses"] == 1
    parent = db.query(Course).filter(Course.is_composed.is_(True)).one()
    assert parent.name == "Barrette LV1 6e" and parent.has_custom_name
    assert parent.timeslot_id == timeslot.id
    assert parent.decomposition_status.value == "FULLY_VENTILATED"
    children = db.query(Course).filter(Course.parent_id == parent.id).all()
    assert len(children) == 2 and all(child.timeslot_id == timeslot.id for child in children)


@pytestmark_db
def test_la_moitie_des_barrettes_reste_non_decomposee(db):
    """Une séance sur deux de chaque barrette redevient un cours « non décomposé » : un seul cours,
    toutes les ressources de ses séances, sans séance. Barrette LV2 à deux séances : la seconde ;
    barrette de spécialités à trois séances : la deuxième (la dernière le serait pour la barrette
    impaire suivante)."""
    from backend.app.demo.emp_sts_courses import leave_half_undecomposed

    school = School.create(db, {"uai": "1234567B", "name": "Lycée"})
    discipline = Discipline.create(db, {"code": "LV", "name": "Langues"})
    barrettes = {}
    for level, family, sessions in (("2", "LVB", 2), ("1", "S2", 3)):
        courses_by_group = {}
        for i in range(2):
            code = f"{level}{family}{i}"
            subject = Subject.create(db, {"code": code, "code_nomenclature": code, "short_name": code, "name": code, "discipline_id": discipline.id})
            teacher = Teacher.create(db, {"code": f"T{code}", "last_name": f"Prof{code}", "first_name": "A", "school_id": school.id})
            group = Group.create(db, {"name": code})
            courses_by_group[group.id] = [
                Course.create(db, {"school_id": school.id, "subject_id": subject.id, "teacher_ids": [teacher.id],
                                   "group_ids": [group.id], "duration_minutes": 60, "week_type": "W"})
                for _ in range(sessions)
            ]
        barrettes[(level, family)] = courses_by_group
    _group_barrettes(db, barrettes, {"composed_courses": 0})

    assert leave_half_undecomposed(db, school.id) == 2

    tops = db.query(Course).filter(Course.parent_id.is_(None), Course.name.like("Barrette%")).order_by(Course.name, Course.id).all()
    states = [(c.name, c.is_composed, c.decomposition_status.value) for c in tops]
    assert states == [
        ("Barrette LV2 2nde", True, "FULLY_VENTILATED"),
        ("Barrette LV2 2nde", False, "UNVENTILATED"),
        ("Barrette spécialités S2 1re", True, "FULLY_VENTILATED"),
        ("Barrette spécialités S2 1re", False, "UNVENTILATED"),
        ("Barrette spécialités S2 1re", True, "FULLY_VENTILATED"),
    ]
    undecomposed = [c for c in tops if not c.is_composed]
    assert all(len(c.teachers) == 2 and len(c.groups) == 2 and c.has_custom_name for c in undecomposed)
    assert not db.query(Course).filter(Course.parent_id.in_([c.id for c in undecomposed])).count()
