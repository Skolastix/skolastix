"""
Calcul par séance, étape 1 (specs/proposition_decomposition_cours.md, lot 3 bis : « trous justes,
réservation inchangée ») : dans un cours composé dont les séances se suivent, une ressource qui n'a
cours que pendant une partie du bloc attend le reste du temps — les règles de trous des deux moteurs
et les statistiques le comptent comme un trou. La réservation, elle, reste le bloc entier : aucun
score strict ne change.

Scénario (mardi, grille de 30 min) : un cours composé de 2 h, placé à 9 h, de deux séances d'une
heure à la suite — séance « maths » (M. Un, classe D1), séance « physique » (Mme Deux, classe D2).
Hors du bloc : M. Un et la classe D2 ont cours à 8 h, Mme Deux et la classe D1 à 11 h.

- maths puis physique : M. Un 8 h-10 h puis libre (fin de matinée), Mme Deux libre de 9 h à 10 h
  puis 10 h-12 h : aucun trou d'enseignant ; D1 attend de 10 h à 11 h, D2 de 9 h à 10 h : 2 h ;
- physique puis maths : M. Un attend de 9 h à 10 h, Mme Deux de 10 h à 11 h : 2 h de trou
  d'enseignants ; D1 a cours de 10 h à 12 h, D2 de 8 h à 10 h : aucun trou.

Avant l'étape 1, le bloc entier comptait pour chacun : aucun trou dans les deux ordres.
"""
import pytest
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

ENGINES = ["solverforge", "timefold"]
TUE, H08, H09, H11 = 2, 480, 540, 660

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        from backend.app.core.models.system_setting import SystemSetting
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _engine(name: str):
    if name == "solverforge":
        from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
            SOLVERFORGE_COURSE_PLACEMENT as engine,
        )
    else:
        from backend.app.modules.timetable_solver.models.timefold_engine.course_placement_adapter import (
            TIMEFOLD_COURSE_PLACEMENT as engine,
        )
    return engine


def _build(db: Session, maths_first: bool) -> Course:
    school = School.create(db, {"uai": "1234567A", "name": "Lycée Test"})
    discipline = Discipline.create(db, {"code": "GEN", "name": "Général"})
    maths, physics = (
        Subject.create(db, {"code": code, "code_nomenclature": f"NOM_{code}", "short_name": code.title(), "name": code,
                            "discipline_id": discipline.id})
        for code in ("MATH", "PHYS")
    )
    one = Teacher.create(db, {"code": "T_UN", "first_name": "A", "last_name": "Un", "school_id": school.id})
    two = Teacher.create(db, {"code": "T_DEUX", "first_name": "B", "last_name": "Deux", "school_id": school.id})
    d1, d2 = (
        Division.create(db, {"code": code, "name": code, "student_count": 25, "color": "#CCCCCC", "school_id": school.id})
        for code in ("D1", "D2")
    )
    slot = {minutes: Timeslot.create(db, {"day_of_week": TUE, "minutes_from_midnight": minutes}).id for minutes in range(H08, 720, 30)}

    def course(subject, teacher, division, duration=60):
        return Course.create(db, {"school_id": school.id, "subject_id": subject.id, "teacher_ids": [teacher.id],
                                  "division_ids": [division.id], "duration_minutes": duration})

    maths_session, physics_session = course(maths, one, d1), course(physics, two, d2)
    parent = Course.group_into_complex_course(db, [maths_session.id, physics_session.id])
    parent.update(db, {"duration_minutes": 120})
    (physics_session if maths_first else maths_session).update(db, {"parent_timeslot_offset": 2})
    parent.update(db, {"timeslot_id": slot[H09]})
    course(maths, one, d2).update(db, {"timeslot_id": slot[H08]})
    course(physics, two, d1).update(db, {"timeslot_id": slot[H11]})
    db.commit()
    return parent


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("maths_first, teacher_gap, division_gap", [(True, 0, 120), (False, 120, 0)])
def test_gaps_count_the_idle_part_of_the_block(engine, maths_first, teacher_gap, division_gap, db):
    _build(db, maths_first)
    explanation = _engine(engine).explain(db, None)
    assert explanation["hard_score"] == 0, explanation
    matches = explanation["matches"]
    teacher = -matches.get("Teacher gap minimization", {}).get("medium", 0)
    division = -matches.get("Division gap minimization", {}).get("medium", 0)
    assert (teacher, division) == (teacher_gap, division_gap), matches


@pytest.mark.parametrize("maths_first", [True, False])
def test_engines_agree(maths_first, db):
    _build(db, maths_first)
    scores = {}
    for name in ENGINES:
        explanation = _engine(name).explain(db, None)
        scores[name] = (explanation["hard_score"], explanation["medium_score"])
    assert scores["solverforge"] == scores["timefold"], scores


def test_collection_only_splits_courses_that_need_it(db):
    from backend.app.modules.timetable_solver.models.occupancy_collection import gather_occupancy_data
    parent = _build(db, maths_first=True)
    data = gather_occupancy_data(db, [parent])
    teachers = sorted((s.teacher_id, s.offset_minutes, s.duration_minutes) for s in data.teacher_segments_by_course[parent.id])
    assert [(offset, duration) for _, offset, duration in teachers] == [(0, 60), (60, 60)]
    assert len(data.audience_segments_by_course[parent.id]) == 2
    # Côte à côte sur tout le bloc : aucune plage, le bloc entier fait foi comme avant.
    for child in db.query(Course).filter(Course.parent_id == parent.id):
        child.update(db, {"parent_timeslot_offset": 0, "duration_minutes": 120})
    db.refresh(parent)
    assert gather_occupancy_data(db, [parent]).teacher_segments_by_course == {}


def test_teacher_statistics_count_the_idle_part(db):
    from backend.app.modules.timetable_solver.models.timetable_quality import TimetableQualityLine
    _build(db, maths_first=False)
    gaps = sorted(line.gap_minutes for line in TimetableQualityLine.read(db) if line.resource_type == "teacher")
    assert gaps == [60, 60], gaps
