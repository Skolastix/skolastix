"""
Placement d'une sélection de cours (spec.md, « Placer une sélection de cours ») : périmètre du
calcul (`PlacementScope`, course_placement_common.py).

- seuls les cours sélectionnés peuvent bouger ; les autres sont gelés : épinglés s'ils sont placés,
  laissés hors du problème s'ils ne le sont pas (sinon la contrainte dure des cours non placés
  rendrait toute solution infaisable) ;
- `write_back` ne réécrit jamais un cours hors sélection ;
- une sélection sans cours déplaçable est refusée ;
- une vraie résolution, SolverForge comme Timefold, place la sélection et laisse le reste tel quel.
"""
import pytest
from sqlalchemy import update
from sqlalchemy.orm import sessionmaker

from backend.app.core.models.base import Base
from backend.app.core.models.system_setting import SystemSetting
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.constraint import CourseToCourseConstraint
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.app.modules.timetable_solver.models.course_placement_common import (
    PlacementScope,
    gather_course_placement_data,
    movable_selected_course_ids,
    write_back_course_placement_assignments,
)
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

MON = 1
H08, H09, H10, H11 = 480, 540, 600, 660

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "60"})
        table = Base.metadata.tables["grid_day_settings"]
        for day in range(1, 8):
            opening = {"hour_day_start_minutes_after_midnight": H08, "hour_day_end_minutes_after_midnight": 720} if day <= 5 else {}
            session.execute(table.insert().values(day_of_week=day, **opening))
        School.create(session, {"uai": "1234567A", "name": "Collège Test"})
        discipline = Discipline.create(session, {"code": "GEN", "name": "Général"})
        for code in ("MATH", "FR", "HIST", "ART", "SVT", "EPS"):
            Subject.create(session, {"code": code, "code_nomenclature": f"N_{code}", "short_name": code, "name": code,
                                     "discipline_id": discipline.id})
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


class _Builder:
    """Une classe 6A, un enseignant par cours (aucun conflit de ressource entre cours), des cours
    d'une heure le lundi matin."""

    def __init__(self, db):
        self.db = db
        self.school = db.query(School).first()
        self.subjects = iter(db.query(Subject).order_by(Subject.id).all())
        self.slots = {m: Timeslot.create(db, {"day_of_week": MON, "minutes_from_midnight": m}).id for m in (H08, H09, H10, H11)}
        self.division = Division.create(db, {"code": "6A", "name": "6A", "student_count": 25, "school_id": self.school.id})
        self._teachers = 0
        db.commit()

    def course(self, at=None, pinned=False):
        self._teachers += 1
        teacher = Teacher.create(self.db, {"code": f"T{self._teachers}", "first_name": "Prof", "last_name": f"T{self._teachers}",
                                           "school_id": self.school.id})
        course = Course.create(self.db, {"subject_id": next(self.subjects).id, "school_id": self.school.id, "duration_minutes": 60,
                                         "teacher_ids": [teacher.id], "division_ids": [self.division.id]})
        if at is not None:
            course.update(self.db, {"timeslot_id": self.slots[at]})
        if pinned:
            course.update(self.db, {"is_pinned": True})
        self.db.commit()
        return course


def _courses_by_id(data):
    return {course.id: course for course in data.courses}


def test_sans_selection_tous_les_cours_sont_dans_le_probleme(db):
    b = _Builder(db)
    unplaced, placed = b.course(), b.course(at=H08)
    courses = _courses_by_id(gather_course_placement_data(db))
    assert set(courses) == {unplaced.id, placed.id}
    assert not courses[unplaced.id].is_pinned and not courses[placed.id].is_pinned


def test_selection_gele_le_reste_et_ecarte_les_non_places_hors_selection(db):
    b = _Builder(db)
    selected_unplaced = b.course()
    selected_placed = b.course(at=H09)
    selected_pinned = b.course(at=H10, pinned=True)
    other_unplaced = b.course()
    other_placed = b.course(at=H08)

    courses = _courses_by_id(gather_course_placement_data(
        db, course_ids=[selected_unplaced.id, selected_placed.id, selected_pinned.id],
    ))

    # Le cours non placé hors sélection n'occupe rien : il est laissé hors du problème.
    assert other_unplaced.id not in courses
    # Le cours placé hors sélection occupe son créneau : présent, mais épinglé.
    assert courses[other_placed.id].is_pinned
    # La sélection peut bouger, y compris un cours déjà placé ; un cours épinglé reste épinglé.
    assert not courses[selected_unplaced.id].is_pinned
    assert not courses[selected_placed.id].is_pinned
    assert courses[selected_pinned.id].is_pinned


def test_contrainte_entre_cours_reduite_aux_cours_du_probleme(db):
    b = _Builder(db)
    selected = b.course()
    other_unplaced = b.course()
    other_placed = b.course(at=H08)
    CourseToCourseConstraint.create(db, {"type": "FORBID_SAME_SCOPE", "scope": "DAY", "is_optional": False, "label": "Avec absent",
                                         "course_ids": [selected.id, other_unplaced.id]})
    kept = CourseToCourseConstraint.create(db, {"type": "FORBID_SAME_SCOPE", "scope": "DAY", "is_optional": False, "label": "Avec gelé",
                                                "course_ids": [selected.id, other_placed.id, other_unplaced.id]})
    db.commit()

    constraints = gather_course_placement_data(db, course_ids=[selected.id]).course_to_course_constraints

    # Réduite à un seul cours, la première ne relie plus rien ; la seconde garde le cours gelé.
    assert [(c.id, sorted(c.course_ids)) for c in constraints] == [(kept.id, sorted([selected.id, other_placed.id]))]


def test_cours_enfant_ramene_a_son_parent(db):
    b = _Builder(db)
    parent, child = b.course(), b.course()
    db.execute(update(Course).where(Course.id == child.id).values(parent_id=parent.id))
    db.commit()
    assert PlacementScope.build(db, course_ids=[child.id]).course_ids == frozenset({parent.id})


def test_write_back_ne_reecrit_jamais_un_cours_hors_selection(db):
    b = _Builder(db)
    selected = b.course()
    other = b.course(at=H08)
    write_back_course_placement_assignments(
        db, None, {selected.id: (b.slots[H10], "W"), other.id: (b.slots[H11], "W")}, course_ids=[selected.id],
    )
    db.commit()
    db.refresh(selected)
    db.refresh(other)
    assert selected.timeslot_id == b.slots[H10]
    assert other.timeslot_id == b.slots[H08]


def test_selection_sans_cours_deplacable_refusee(db):
    b = _Builder(db)
    pinned = b.course(at=H08, pinned=True)
    free = b.course()
    with pytest.raises(ValueError, match="épinglés"):
        movable_selected_course_ids(db, [pinned.id])
    assert movable_selected_course_ids(db, [pinned.id, free.id]) == [free.id]


def _engine(name):
    if name == "solverforge":
        from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import SOLVERFORGE_COURSE_PLACEMENT
        return SOLVERFORGE_COURSE_PLACEMENT, lambda solution: solution.hard_score
    from backend.app.modules.timetable_solver.models.timefold_engine.course_placement_adapter import TIMEFOLD_COURSE_PLACEMENT
    return TIMEFOLD_COURSE_PLACEMENT, lambda solution: solution.score.hard_score


@pytest.mark.parametrize("engine_name", ["solverforge", "timefold"])
def test_vraie_resolution_place_la_selection_et_laisse_le_reste(db, engine_name):
    """Vraie résolution, dans les deux moteurs, arrêt à la première solution faisable (politique du
    placement automatique). Avant le périmètre, le cours non placé hors sélection, épinglé « à
    vide », comptait comme non placé : score dur négatif, aucune solution faisable."""
    from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy

    engine, hard_score = _engine(engine_name)
    b = _Builder(db)
    selected = b.course()
    other_unplaced = b.course()
    other_placed = b.course(at=H08)

    problem = engine.build_problem(db, None, course_ids=[selected.id])
    policy = TerminationPolicy(spent_limit_seconds=20, best_score_feasible=True)
    solution = engine.run_solve(problem, policy, lambda *scores: None, lambda handle: None)
    engine.write_back(db, None, solution, course_ids=[selected.id])
    db.commit()

    assert hard_score(solution) == 0
    for course in (selected, other_unplaced, other_placed):
        db.refresh(course)
    assert selected.timeslot_id is not None
    assert selected.timeslot_id != other_placed.timeslot_id  # même classe : pas de chevauchement
    assert other_unplaced.timeslot_id is None
    assert other_placed.timeslot_id == b.slots[H08]


def test_assistant_calcul_serveur_transmet_la_selection(db, monkeypatch):
    """Chemin serveur : la méthode de l'assistant ne garde que les cours déplaçables de la
    sélection, les met dans la demande de calcul, et la phase rebâtie par l'exécuteur les porte
    dans son périmètre."""
    from backend.app.core import db_registry
    from backend.app.modules.timetable_solver.models import executor
    from backend.app.modules.timetable_solver.models.course_placement_solver import build_course_placement_phases
    from backend.app.modules.timetable_solver.wizards.course_placement import WizardCoursePlacement

    requests = []
    monkeypatch.setattr(executor, "request_solve", lambda slug, kind, params, db=None: requests.append((kind, params)) or True)
    monkeypatch.setattr(db_registry, "slug_for_session", lambda session: "timetable")
    b = _Builder(db)
    pinned, free = b.course(at=H08, pinned=True), b.course()

    WizardCoursePlacement.rpc_start_course_placement(None, db, course_ids=[pinned.id, free.id])
    WizardCoursePlacement.rpc_start_course_placement(None, db)

    assert requests == [
        ("COURSE_PLACEMENT", {"school_id": None, "course_ids": [free.id]}),
        ("COURSE_PLACEMENT", {"school_id": None}),
    ]
    assert build_course_placement_phases(requests[0][1])[0]["scope"] == {"course_ids": [free.id]}
    assert "scope" not in build_course_placement_phases(requests[1][1])[0]
