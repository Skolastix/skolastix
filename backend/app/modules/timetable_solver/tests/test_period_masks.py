"""
Masques de périodes construits sur les dates (`period_masks.py`).

Avant ce correctif, chaque période recevait son propre bit : le trimestre 1 et le semestre 1, ou
les semestres 1 de deux établissements d'une cité scolaire, ne partageaient aucun bit. Les deux
moteurs les croyaient donc incompatibles dans le temps et pouvaient placer un même enseignant sur
les deux au même créneau, alors que le placement manuel le refuse.
"""
import datetime
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.period import Period
from backend.app.modules.base_school.models.period_type import PeriodType
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.app.modules.timetable_solver.models.period_masks import (
    MAX_CALENDAR_SLICES,
    build_period_masks,
    combined_period_mask,
)
from backend.tests.db_test_utils import make_test_engine

D = datetime.date


def _period(pid, start, end):
    return SimpleNamespace(id=pid, start_date=start, end_date=end)


# Un découpage en trimestres, un en semestres, une période « Année », et le semestre 1 d'un second
# établissement de la cité scolaire (mêmes dates que S1, période distincte).
T1, T2, T3, S1, S2, YEAR, S1_LYC = 1, 2, 3, 4, 5, 6, 7
PERIODS = [
    _period(T1, D(2026, 9, 1), D(2026, 11, 30)),
    _period(T2, D(2026, 12, 1), D(2027, 2, 28)),
    _period(T3, D(2027, 3, 1), D(2027, 6, 30)),
    _period(S1, D(2026, 9, 1), D(2027, 1, 31)),
    _period(S2, D(2027, 2, 1), D(2027, 6, 30)),
    _period(YEAR, D(2026, 9, 1), D(2027, 6, 30)),
    _period(S1_LYC, D(2026, 9, 1), D(2027, 1, 31)),
]


@pytest.mark.parametrize("a, b, expected", [
    (S1, S2, False),      # même découpage, contigus : jamais ensemble
    (T1, T3, False),
    (T1, S1, True),       # septembre–novembre commun
    (T2, S1, True),       # décembre–janvier commun
    (T2, S2, True),       # février commun
    (T1, S2, False),
    (YEAR, S2, True),     # l'année contient chaque semestre
    (YEAR, T3, True),
    (S1, S1_LYC, True),   # cité scolaire : mêmes dates, deux périodes
])
@pytest.mark.parametrize("engine", ["solverforge", "timefold"])
def test_periods_overlap_follows_dates(engine, a, b, expected):
    # Import paresseux du `periods_overlap` de chaque moteur (architecture.md §9.C) : en tête de
    # fichier, celui de Timefold empêchait de charger tout le fichier là où Timefold n'est pas
    # installé (Action « Publier une version »). Sans lui, seule la variante Timefold est ignorée.
    if engine == "timefold":
        from backend.app.modules.timetable_solver.models.timefold_engine.constraints import periods_overlap
    else:
        from klepsydrix_solver_py import periods_overlap
    masks = build_period_masks(PERIODS)
    assert periods_overlap(masks[a], masks[b]) is expected


def test_combined_mask_is_a_union():
    masks = build_period_masks(PERIODS)
    # T1 et S1 se recouvrent : une somme compterait deux fois leurs tranches communes.
    assert combined_period_mask(masks, [T1, S1]) == masks[T1] | masks[S1] == masks[S1]
    assert combined_period_mask(masks, []) == 0


def test_gaps_between_periods_get_no_bit():
    masks = build_period_masks([_period(1, D(2026, 9, 1), D(2026, 10, 15)),
                                _period(2, D(2026, 11, 1), D(2026, 12, 15))])
    assert masks == {1: 0b01, 2: 0b10}


def test_too_many_slices_is_reported():
    weekly = [_period(i, D(2026, 9, 1) + datetime.timedelta(weeks=i), D(2026, 9, 6) + datetime.timedelta(weeks=i))
              for i in range(MAX_CALENDAR_SLICES + 1)]
    with pytest.raises(ValueError, match="tranches de calendrier"):
        build_period_masks(weekly)


# --- Bout en bout, dans les deux moteurs ---

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _hard_score(engine: str, db: Session, school_id: int) -> int:
    if engine == "solverforge":
        from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
            SOLVERFORGE_COURSE_PLACEMENT as eng,
        )
    else:
        from backend.app.modules.timetable_solver.models.timefold_engine.course_placement_adapter import (
            TIMEFOLD_COURSE_PLACEMENT as eng,
        )
    return eng.explain(db, school_id)["hard_score"]


def _teacher_with_two_courses(db: Session, first_period_code: str, second_period_code: str):
    """Un enseignant, deux cours de 30 min rattachés aux périodes demandées, posés tous deux le
    lundi à 8h00. Le placement est écrit directement, comme le fait le solveur, sans repasser par
    `validate_placement_conflicts` (qui refuserait le chevauchement T1/S1)."""
    school = School.create(db, {"uai": "1234567A", "name": "Lycée Test"})
    from backend.app.core.models.system_setting import SystemSetting
    SystemSetting.create(db, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
    discipline = Discipline.create(db, {"code": "GEN", "name": "Général"})
    subject = Subject.create(db, {"code": "MATH", "code_nomenclature": "NOM_MATH", "short_name": "Maths", "name": "Mathématiques",
                                  "discipline_id": discipline.id})
    periods = {}
    for type_name, specs in (("Trimestre", [("T1", D(2026, 9, 1), D(2026, 11, 30)),
                                            ("T2", D(2026, 12, 1), D(2027, 2, 28)),
                                            ("T3", D(2027, 3, 1), D(2027, 6, 30))]),
                             ("Semestre", [("S1", D(2026, 9, 1), D(2027, 1, 31)),
                                           ("S2", D(2027, 2, 1), D(2027, 6, 30))])):
        period_type = PeriodType.create(db, {"name": type_name})
        for code, start, end in specs:
            periods[code] = Period.create(db, {"period_type_id": period_type.id, "school_id": school.id, "code": code,
                                               "name": code, "start_date": start, "end_date": end})
    teacher = Teacher.create(db, {"code": "T_PER", "first_name": "Prof", "last_name": "Périodes", "school_id": school.id})
    slot = Timeslot.create(db, {"day_of_week": 1, "minutes_from_midnight": 480})
    courses = []
    for code in (first_period_code, second_period_code):
        period = periods[code]
        course = Course.create(db, {"subject_id": subject.id, "school_id": school.id, "duration_minutes": 30,
                                    "teacher_ids": [teacher.id]})
        course.update(db, {"period_type_id": period.period_type_id, "periods": [period]})
        courses.append(course)
    db.commit()
    for course in courses:
        course._via_crud_mixin_update = True
        course.timeslot_id = slot.id
    db.commit()
    return school, courses


# La matière exige un code nomenclature (module base_school_french), comme dans
# test_rules_enforced_by_both_engines.py.
@pytest.mark.requires_modules("base_school_french")
@pytest.mark.parametrize("engine", ["solverforge", "timefold"])
def test_trimester_and_semester_courses_conflict_on_same_teacher(engine, db):
    school, courses = _teacher_with_two_courses(db, "T1", "S1")
    # Le placement manuel voyait déjà le conflit ; les moteurs doivent le voir aussi.
    assert courses[1].has_conflict
    assert _hard_score(engine, db, school.id) < 0


# La matière exige un code nomenclature (module base_school_french), comme dans
# test_rules_enforced_by_both_engines.py.
@pytest.mark.requires_modules("base_school_french")
@pytest.mark.parametrize("engine", ["solverforge", "timefold"])
def test_disjoint_semesters_share_a_slot_without_conflict(engine, db):
    school, courses = _teacher_with_two_courses(db, "S1", "S2")
    assert not courses[1].has_conflict
    assert _hard_score(engine, db, school.id) == 0


# --- Placement manuel (`Course.validate_placement_conflicts`), même règle sur les dates ---

@pytest.mark.requires_modules("base_school_french")
@pytest.mark.parametrize("first, second, expected_conflict", [
    ("T1", "S1", True),    # types différents, dates communes
    ("T3", "S1", False),   # types différents, jamais ensemble : l'ancienne règle y voyait un conflit
    ("S1", "S2", False),
])
def test_manual_placement_follows_dates(db, first, second, expected_conflict):
    _, courses = _teacher_with_two_courses(db, first, second)
    assert courses[1].has_conflict is expected_conflict


@pytest.mark.requires_modules("base_school_french")
def test_manual_placement_sees_twin_semesters_of_a_cite_scolaire(db):
    """Deux périodes du même type aux mêmes dates (S1 du collège, S1 du lycée) : l'ancienne règle,
    qui comparait les identifiants à type égal, les croyait orthogonales."""
    _, courses = _teacher_with_two_courses(db, "S1", "S2")
    s1 = courses[0].periods[0]
    # Le S1 du lycée appartient au calendrier du second établissement de la cité scolaire : deux
    # périodes d'un même type et d'un même établissement ne se chevauchent jamais (period.py).
    lycee = School.create(db, {"uai": "1234568B", "name": "Lycée de la cité"})
    s1_lyc = Period.create(db, {"period_type_id": s1.period_type_id, "school_id": lycee.id, "code": "S1",
                                "name": "S1 lycée", "start_date": s1.start_date, "end_date": s1.end_date})
    courses[1]._via_crud_mixin_update = True
    courses[1].periods = [s1_lyc]
    db.commit()
    assert courses[1].has_conflict
    assert _hard_score("solverforge", db, courses[0].school_id) < 0
