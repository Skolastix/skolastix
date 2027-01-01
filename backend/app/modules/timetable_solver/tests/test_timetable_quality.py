"""
Mesures de l'emploi du temps pour le tableau de bord (models/timetable_quality.py, architecture.md
§ 28.Q) : trous hebdomadaires par enseignant et par profil d'élèves, calculés par le cœur Rust du
solveur avec la définition même des contraintes de trous, et cours placés en violation d'une règle
stricte.
"""
from datetime import date

import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.models.base import Base
from backend.app.core.models.system_setting import SystemSetting
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.group import ClassPart, Partition
from backend.app.modules.base_school.models.mef import Mef, MefDivision
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.student import Student, StudentClassPartLink
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.app.modules.timetable_solver.models.timetable_quality import (
    PlacementIssueLine,
    TimetableQualityLine,
    student_profiles,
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
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _scaffold(db):
    """
    Une classe dédoublée (demi-groupes A et B), quatre élèves : deux en A, un en B, un dans aucun
    demi-groupe. Un enseignant fait le cours de A (8h), celui de B (10h) et le cours en classe
    entière (11h) ; ces trois cours du lundi sont tous placés.
    """
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    discipline = Discipline.create(db, {"code": "GEN", "name": "Général"})
    # Une matière par cours : deux cours de la même matière le même jour pour le même public
    # enfreindraient une règle stricte par défaut (« Subject Default Incompatible Same Day »).
    subjects = {code: Subject.create(db, {"code": code, "code_nomenclature": f"N_{code}", "short_name": code,
                                          "name": code, "discipline_id": discipline.id}).id
                for code in ("MATH", "FR", "HIST", "PHYS", "SVT", "ART")}
    grade = RefGrade.create(db, {"name": "6EME"})
    mef = Mef.create(db, {"school_id": school.id, "code_national": "MEF_TEST", "name": "MEF", "ref_grade_id": grade.id,
                          "max_students_per_class": 30, "forecast_student_count": 30})
    division = Division.create(db, {"code": "6A", "name": "6A", "school_id": school.id, "student_count": 4, "color": "#CCCCCC"})
    MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 4})
    partition = Partition.create(db, {"code": "6A-DEMI", "name": "Demi-groupes", "division_id": division.id})
    half_a = ClassPart.create(db, {"partition_id": partition.id, "name": "A"})
    half_b = ClassPart.create(db, {"partition_id": partition.id, "name": "B"})
    students = [Student.create(db, {"first_name": f"E{i}", "last_name": "Test", "division_id": division.id, "mef_id": mef.id})
                for i in range(4)]
    for student, part in zip(students, (half_a, half_a, half_b)):
        StudentClassPartLink.create(db, {"student_id": student.id, "class_part_id": part.id, "begin_date": date(2026, 9, 1)})
    teacher = Teacher.create(db, {"code": "T1", "first_name": "Prof", "last_name": "Un", "school_id": school.id})
    slots = {m: Timeslot.create(db, {"day_of_week": MON, "minutes_from_midnight": m}).id for m in (H08, H09, H10, H11)}

    def course(timeslot, subject, teacher_id=None, **audience):
        return Course.create(db, {"subject_id": subjects[subject], "school_id": school.id, "duration_minutes": 60,
                                  "teacher_ids": [teacher_id or teacher.id], "timeslot_id": slots[timeslot], **audience})

    course(H08, "MATH", class_part_ids=[half_a.id])
    course(H10, "FR", class_part_ids=[half_b.id])
    course(H11, "HIST", division_ids=[division.id])
    db.commit()
    return {"division": division, "half_a": half_a, "half_b": half_b, "teacher": teacher, "slots": slots,
            "course": course}


def test_profiles_group_students_sharing_a_timetable(db):
    _scaffold(db)
    profiles = {tuple(p["class_part_ids"]): p["student_count"] for p in student_profiles(db)}
    assert sorted(profiles.values()) == [1, 1, 2]
    assert sum(profiles.values()) == 4  # tous les élèves, y compris celui sans demi-groupe


def test_gaps_per_student_profile_and_teacher(db):
    ctx = _scaffold(db)
    lines = TimetableQualityLine.read(db)
    profiles = {line.name: line for line in lines if line.resource_type == "student_profile"}
    # Demi-groupe A : 8h-9h puis 11h-12h → 2h de trou ; B : 10h-12h sans trou ; sans demi-groupe :
    # seulement le cours en classe entière → aucun trou. La classe elle-même (cours en classe
    # entière seulement, pour la contrainte de trous de classe) n'en a aucun.
    assert profiles["6A — A"].gap_minutes == 120 and profiles["6A — A"].student_count == 2
    assert profiles["6A — B"].gap_minutes == 0 and profiles["6A — B"].student_count == 1
    assert profiles["6A"].gap_minutes == 0 and profiles["6A"].student_count == 1
    # Les lignes à zéro sont présentes : le dénominateur de la moyenne est toute la population.
    assert sum(line.student_count for line in lines if line.resource_type == "student_profile") == 4
    teacher_line = next(line for line in lines if line.resource_type == "teacher")
    assert teacher_line.teacher_id == ctx["teacher"].id
    assert teacher_line.gap_minutes == 60  # 8h-9h, puis 10h-12h
    # Tolérance par défaut : 2 h → le demi-groupe A est à la limite, pas au-delà.
    assert profiles["6A — A"].tolerance_minutes == 120 and profiles["6A — A"].over_tolerance is False


def test_alternating_weeks_take_the_worst_week(db):
    ctx = _scaffold(db)
    # Demi-groupe A : un cours à 9h en semaine A, un autre à 10h en semaine B. Chaque semaine réelle
    # garde 1h de trou (A : 10h-11h ; B : 9h-10h) ; mêlées, elles n'en montreraient aucun. Même règle
    # que la contrainte : calcul par semaine, puis la pire des deux.
    other = Teacher.create(db, {"code": "T2", "first_name": "Prof", "last_name": "Deux", "school_id": ctx["division"].school_id})
    ctx["course"](H09, "PHYS", teacher_id=other.id, class_part_ids=[ctx["half_a"].id]).update(db, {"week_type": "A"})
    ctx["course"](H10, "SVT", teacher_id=other.id, class_part_ids=[ctx["half_a"].id]).update(db, {"week_type": "B"})
    db.commit()
    profiles = {line.name: line for line in TimetableQualityLine.read(db) if line.resource_type == "student_profile"}
    assert profiles["6A — A"].gap_minutes == 60


def test_teacher_gap_matches_the_solver_constraint(db):
    """La mesure du tableau de bord et la pénalité `Teacher gap minimization` du score sont le même
    nombre de minutes (une seule définition du trou)."""
    from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
        SOLVERFORGE_COURSE_PLACEMENT,
    )
    _scaffold(db)
    teacher_line = next(line for line in TimetableQualityLine.read(db) if line.resource_type == "teacher")
    explanation = SOLVERFORGE_COURSE_PLACEMENT.explain(db, None)
    assert explanation["matches"]["Teacher gap minimization"]["medium"] == -teacher_line.gap_minutes


def test_placement_issues_list_courses_breaking_a_strict_rule(db):
    from backend.app.modules.timetable_base.models.preference import ResourcePreference

    ctx = _scaffold(db)
    assert PlacementIssueLine.read(db) == []
    # Indisponibilité stricte de l'enseignant à 11h, saisie après le placement : seul le cours de
    # 11h est en cause, les deux autres restent conformes.
    ResourcePreference.create(db, {"resource_type": "Teacher", "resource_id": ctx["teacher"].id,
                                   "timeslot_id": ctx["slots"][H11], "preference_level": "Unsuited"})
    db.commit()
    issues = PlacementIssueLine.read(db)
    eleven = next(c.id for c in db.query(Course).all() if c.timeslot_id == ctx["slots"][H11])
    assert [issue.course_id for issue in issues] == [eleven]
    assert issues[0].constraint_names.split("|") == ["Resource unavailability (strict)"]
    assert issues[0].rules == "Indisponibilité stricte"
    assert issues[0].description.startswith("HIST — 6A — ")  # matière, public, puis créneau


def _adjust(db, student, course, mode):
    from backend.app.modules.timetable_base.models.student_course_adjustment import StudentCourseAdjustment
    return StudentCourseAdjustment.create(db, {"student_id": student.id, "course_id": course.id, "mode": mode, "begin_date": date(2000, 1, 1)})


def test_detached_student_gets_his_own_profile_and_gaps(db):
    """Élève détaché (spec.md, « Élèves détachés ») : un profil à part, dont le cours ajouté compte
    dans ses trous. L'élève sans demi-groupe (11h seulement) est détaché dans un cours à 8h, sans
    classe : 8h-9h puis 11h-12h → 2h de trou ; ses camarades de profil n'en ont toujours aucun."""
    ctx = _scaffold(db)
    other = Teacher.create(db, {"code": "T2", "first_name": "Prof", "last_name": "Deux", "school_id": ctx["division"].school_id})
    ulis = Course.create(db, {"school_id": ctx["division"].school_id, "duration_minutes": 60, "teacher_ids": [other.id], "timeslot_id": ctx["slots"][H08]})
    alone = db.query(Student).filter(Student.first_name == "E3").one()
    _adjust(db, alone, ulis, "DETACHED")
    db.commit()
    profiles = {p["name"]: p for p in student_profiles(db)}
    adjusted = profiles["6A — aménagé : E3 Test"]
    assert adjusted["added_course_ids"] == [ulis.id] and adjusted["student_count"] == 1
    lines = {line.name: line for line in TimetableQualityLine.read(db) if line.resource_type == "student_profile"}
    assert lines["6A — aménagé : E3 Test"].gap_minutes == 120
    assert lines["6A — A"].gap_minutes == 120 and lines["6A — A"].student_count == 2


def test_not_followed_course_leaves_the_profile_gaps(db):
    """Cours non suivi : retiré des heures de l'élève. Un élève du demi-groupe A (8h, puis 11h : 2h
    de trou) qui ne suit pas le cours de 11h n'a plus de trou ; l'autre élève de A garde les siens."""
    ctx = _scaffold(db)
    history = db.query(Course).filter(Course.timeslot_id == ctx["slots"][H11]).one()
    student = db.query(Student).filter(Student.first_name == "E0").one()
    _adjust(db, student, history, "NOT_FOLLOWED")
    db.commit()
    lines = {line.name: line for line in TimetableQualityLine.read(db) if line.resource_type == "student_profile"}
    assert lines["6A — A — aménagé : E0 Test"].gap_minutes == 0
    assert lines["6A — A"].gap_minutes == 120 and lines["6A — A"].student_count == 1


def test_solve_reports_progress_metrics_with_dashboard_gaps(db):
    """Suivi d'un calcul (architecture.md § 26.N) : le moteur remet, dès l'état de départ, les
    chiffres de l'écran de calcul — mêmes trous que le tableau de bord, moyenne par élève pondérée
    par l'effectif des profils (2 élèves à 2 h, 2 élèves à 0 → 1 h)."""
    from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy
    from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
        SOLVERFORGE_COURSE_PLACEMENT,
        course_placement_problem_to_json,
    )
    _scaffold(db)
    problem = SOLVERFORGE_COURSE_PLACEMENT.build_problem(db, None)
    assert sorted(p[-1] for p in problem.quality_profiles) == [1, 1, 2]
    # Le navigateur reçoit les mêmes profils, dans le JSON du problème.
    assert len(course_placement_problem_to_json(problem, 5, True, None)["quality_profiles"]) == 3

    received = []
    SOLVERFORGE_COURSE_PLACEMENT.run_solve(
        problem, TerminationPolicy(spent_limit_seconds=5, best_score_feasible=True),
        lambda *scores: None, lambda handle: None, on_metrics=received.append,
    )
    initial = received[0]
    assert (initial["to_place"], initial["placed"], initial["conflicting"], initial["pinned"]) == (3, 3, 0, 0)
    assert initial["teacher_gap_minutes"] == 60
    assert initial["student_gap_minutes"] == 60
    assert len(received) >= 2, "une mesure de départ, puis au moins la mesure finale"


def test_solver_state_keeps_metrics_and_a_report_after_the_job():
    """Suivi d'un calcul : `/status` porte les mesures de la phase, la règle d'arrêt, puis, revenu
    au repos, le bilan du calcul (mesures de départ et de fin de chaque phase)."""
    from backend.app.modules.timetable_solver.models.solver_orchestration import SolverState

    slug = "test_slug_tracking"
    first = {"to_place": 4, "placed": 1}
    last = {"to_place": 4, "placed": 4}
    SolverState.set_solving(slug, object(), time_limit_seconds=300, kind="OPTIMIZE_COURSE_PLACEMENT",
                            pipeline_step=1, pipeline_total_steps=2,
                            stop_rule={"unimproved_seconds": 60, "until_feasible": False})
    SolverState.set_metrics(slug, first)
    SolverState.set_progress(slug, -1, -10, 0)
    SolverState.set_metrics(slug, last)
    snapshot = SolverState.get_snapshot(slug)
    assert snapshot["initial_metrics"] == first and snapshot["metrics"] == last
    assert snapshot["stop_rule"] == {"unimproved_seconds": 60, "until_feasible": False}
    assert snapshot["time_limit_seconds"] == 300
    assert snapshot["seconds_since_improvement"] is not None and snapshot["seconds_since_improvement"] < 5
    assert snapshot["report"] is None

    SolverState.set_solving(slug, object(), kind="OPTIMIZE_CLASSROOM_ASSIGNMENT", pipeline_step=2, pipeline_total_steps=2)
    assert SolverState.get_snapshot(slug)["metrics"] is None  # nouvelle phase, nouvelles mesures
    SolverState.set_not_solving(slug)

    report = SolverState.get_snapshot(slug)["report"]
    assert report["kind"] == "OPTIMIZE_COURSE_PLACEMENT" and report["outcome"] == "done"
    assert [p["kind"] for p in report["phases"]] == ["OPTIMIZE_COURSE_PLACEMENT", "OPTIMIZE_CLASSROOM_ASSIGNMENT"]
    assert report["phases"][0]["initial_metrics"] == first and report["phases"][0]["metrics"] == last

    # Un calcul arrêté puis un calcul en échec le disent dans leur bilan.
    SolverState.set_solving(slug, object(), kind="COURSE_PLACEMENT")
    SolverState.stop_solving(slug)
    SolverState.set_not_solving(slug)
    assert SolverState.get_snapshot(slug)["report"]["outcome"] == "stopped"
    SolverState.set_solving(slug, object(), kind="COURSE_PLACEMENT")
    SolverState.mark_failed(slug)
    SolverState.set_not_solving(slug)
    assert SolverState.get_snapshot(slug)["report"]["outcome"] == "failed"
