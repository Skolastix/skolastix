"""
Sites distants, lots 3 et 4 (spec.md BR-007) : délai de trajet et moment du changement (règle 1),
maximum de changements de site (règle 2), dans les deux moteurs — scénarios d'acceptation 1 à 8, 10,
11, 13 et 14, parité des deux moteurs et une vraie résolution SolverForge qui laisse le temps de
trajet.

Sites « Principal » et « Annexe » ; salles S1 (Principal), S2 (Annexe) ; pas de 30 minutes ;
récréation du matin à 10h00 ; mode « par classe » sauf mention contraire.
"""
from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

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
from backend.app.modules.timetable_base.models.classroom import Classroom
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
from backend.app.modules.timetable_base.models.site import Site, SiteTravelTime
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

ENGINES = ["solverforge", "timefold"]
MON = 1
H08, H09, H09_30, H10, H10_30, H11, H11_30 = 480, 540, 570, 600, 630, 660, 690

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        table = Base.metadata.tables["grid_day_settings"]
        for day in range(1, 8):
            opening = {"hour_day_start_minutes_after_midnight": 480, "hour_day_end_minutes_after_midnight": 1080} if day <= 5 else {}
            session.execute(table.insert().values(day_of_week=day, **opening))
        SystemSetting.create(session, {"key": "HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT", "value": str(H10)})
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


def _explain(engine: str, db: Session) -> dict:
    if engine == "solverforge":
        from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
            SOLVERFORGE_COURSE_PLACEMENT as eng,
        )
    else:
        from backend.app.modules.timetable_solver.models.timefold_engine.course_placement_adapter import (
            TIMEFOLD_COURSE_PLACEMENT as eng,
        )
    return eng.explain(db, db.query(School).first().id)


def _hard(explanation: dict, name: str) -> int:
    return explanation["matches"].get(name, {}).get("hard", 0)


class _Builder:
    def __init__(self, db: Session):
        self.db = db
        self.school = db.query(School).first()
        self.subjects = iter(db.query(Subject).order_by(Subject.id).all())
        self._slots = {}
        self.main = Site.create(db, {"code": "PRINC", "name": "Principal"})
        self.annex = Site.create(db, {"code": "ANNEXE", "name": "Annexe"})
        self.s1 = Classroom.create(db, {"code": "S1", "name": "S1", "school_id": self.school.id, "site_id": self.main.id})
        self.s2 = Classroom.create(db, {"code": "S2", "name": "S2", "school_id": self.school.id, "site_id": self.annex.id})
        db.commit()

    def travel(self, duration=30, **vals):
        SiteTravelTime.create(self.db, {"from_site_id": self.main.id, "to_site_id": self.annex.id, "duration_minutes": duration, **vals})
        self.db.commit()

    def slot(self, day, minutes):
        if (day, minutes) not in self._slots:
            self._slots[(day, minutes)] = Timeslot.create(self.db, {"day_of_week": day, "minutes_from_midnight": minutes}).id
        return self._slots[(day, minutes)]

    def teacher(self, code="T1"):
        return Teacher.create(self.db, {"code": code, "first_name": "Prof", "last_name": code, "school_id": self.school.id})

    def division(self, code="6A"):
        return Division.create(self.db, {"code": code, "name": code, "student_count": 25, "school_id": self.school.id})

    def course(self, start, end, room=None, week_type="W", day=MON, place=True, **audience):
        course = Course.create(self.db, {"subject_id": next(self.subjects).id, "school_id": self.school.id,
                                         "duration_minutes": end - start, "week_type": week_type, **audience})
        if room is not None:
            CourseClassroomRequirement.create(self.db, {"course_id": course.id, "classroom_id": room.id, "quantity": 1})
        if place:
            course.update(self.db, {"timeslot_id": self.slot(day, start)})
        self.db.commit()
        return course


@pytest.mark.parametrize("engine", ENGINES)
class TestRegle1:
    def test_scenario_1_trajet_trop_court(self, db, engine):
        b = _Builder(db)
        b.travel()
        teacher = b.teacher()
        b.course(H09, H10, b.s1, teacher_ids=[teacher.id])
        b.course(H10, H11, b.s2, teacher_ids=[teacher.id])
        assert _hard(_explain(engine, db), "Site travel time") == -1000

    def test_scenario_2_trajet_suffisant(self, db, engine):
        b = _Builder(db)
        b.travel()
        teacher = b.teacher()
        b.course(H09, H10, b.s1, teacher_ids=[teacher.id])
        b.course(H10_30, H11_30, b.s2, teacher_ids=[teacher.id])
        explanation = _explain(engine, db)
        assert _hard(explanation, "Site travel time") == 0 and _hard(explanation, "Site change moment") == 0

    def test_scenario_3_trajet_de_45_minutes(self, db, engine):
        b = _Builder(db)
        b.travel(duration=45)
        teacher = b.teacher()
        b.course(H09, H10, b.s1, teacher_ids=[teacher.id])
        b.course(H10, H11, b.s2, teacher_ids=[teacher.id])
        assert _hard(_explain(engine, db), "Site travel time") == -2000

    def test_scenario_4_changement_aux_pauses(self, db, engine):
        b = _Builder(db)
        b.travel(division_change_moment="breaks")
        division = b.division()
        b.course(H08, H09, b.s1, division_ids=[division.id])
        b.course(H09_30, H10_30, b.s2, division_ids=[division.id])
        explanation = _explain(engine, db)
        assert _hard(explanation, "Site travel time") == 0
        assert _hard(explanation, "Site change moment") == -1000

    def test_scenario_4_bis_la_recreation_tombe_entre_les_deux(self, db, engine):
        b = _Builder(db)
        b.travel(division_change_moment="breaks")
        division = b.division()
        b.course(H09, H10, b.s1, division_ids=[division.id])
        b.course(H10_30, H11_30, b.s2, division_ids=[division.id])
        assert _hard(_explain(engine, db), "Site change moment") == 0

    def test_le_moment_des_classes_ne_vaut_pas_pour_les_enseignants(self, db, engine):
        b = _Builder(db)
        b.travel(division_change_moment="breaks")
        teacher = b.teacher()
        b.course(H08, H09, b.s1, teacher_ids=[teacher.id])
        b.course(H09_30, H10_30, b.s2, teacher_ids=[teacher.id])
        assert _hard(_explain(engine, db), "Site change moment") == 0

    def test_scenario_7_cours_sans_salle_interrompt_l_enchainement(self, db, engine):
        b = _Builder(db)
        b.travel()
        teacher = b.teacher()
        b.course(H08, H09, b.s1, teacher_ids=[teacher.id])
        b.course(H09, H10, None, teacher_ids=[teacher.id])
        b.course(H10, H11, b.s2, teacher_ids=[teacher.id])
        assert _hard(_explain(engine, db), "Site travel time") == 0

    def test_scenario_8_pire_semaine(self, db, engine):
        b = _Builder(db)
        b.travel()
        teacher = b.teacher()
        b.course(H09, H10, b.s1, teacher_ids=[teacher.id])
        b.course(H10, H11, b.s2, week_type="A", teacher_ids=[teacher.id])
        b.course(H10, H11, b.s1, week_type="B", teacher_ids=[teacher.id])
        assert _hard(_explain(engine, db), "Site travel time") == -1000

    def test_scenario_10_groupe_de_salles_d_un_seul_site(self, db, engine):
        b = _Builder(db)
        b.travel()
        labs = Classroom.create(db, {"code": "LABOS", "name": "Labos Annexe", "school_id": b.school.id, "site_id": b.annex.id})
        Classroom.create(db, {"code": "L1", "name": "L1", "school_id": b.school.id, "parent_classroom_id": labs.id})
        teacher = b.teacher()
        b.course(H09, H10, b.s1, teacher_ids=[teacher.id])
        b.course(H10, H11, labs, teacher_ids=[teacher.id])
        assert _hard(_explain(engine, db), "Site travel time") == -1000

    def test_scenario_11_sans_donnee_de_site_aucun_effet(self, db, engine):
        b = _Builder(db)
        teacher = b.teacher()
        b.course(H09, H10, b.s1, teacher_ids=[teacher.id])
        b.course(H10, H11, b.s2, teacher_ids=[teacher.id])
        explanation = _explain(engine, db)
        assert "Site travel time" not in explanation["matches"] or _hard(explanation, "Site travel time") == 0
        assert _hard(explanation, "Site change moment") == 0

    def test_scenario_14_meme_delai_au_retour(self, db, engine):
        b = _Builder(db)
        b.travel()
        teacher = b.teacher()
        b.course(H09, H10, b.s2, teacher_ids=[teacher.id])
        b.course(H10, H11, b.s1, teacher_ids=[teacher.id])
        assert _hard(_explain(engine, db), "Site travel time") == -1000


@pytest.mark.parametrize("engine", ENGINES)
class TestScenario13DeuxModes:
    """La 2nde A : Espagnol au Principal et Allemand à l'Annexe de 10h à 11h, Latin au Principal à
    11h, aucun germaniste latiniste. Pénalisée par classe, pas par élèves."""

    def _scaffold(self, db):
        b = _Builder(db)
        b.travel()
        division = b.division("2A")
        lv2 = Partition.create(db, {"code": "2A-LV2", "name": "LV2", "division_id": division.id})
        spanish = ClassPart.create(db, {"partition_id": lv2.id, "name": "Espagnol"})
        german = ClassPart.create(db, {"partition_id": lv2.id, "name": "Allemand"})
        latin_partition = Partition.create(db, {"code": "2A-LAT", "name": "Latin", "division_id": division.id})
        latin = ClassPart.create(db, {"partition_id": latin_partition.id, "name": "Latin"})
        b.course(H10, H11, b.s1, class_part_ids=[spanish.id])
        b.course(H10, H11, b.s2, class_part_ids=[german.id])
        b.course(H11, 12 * 60, b.s1, class_part_ids=[latin.id])
        return b, division, spanish, german, latin

    def test_par_classe_penalisee(self, db, engine):
        self._scaffold(db)
        assert _hard(_explain(engine, db), "Site travel time") == -1000

    def test_par_eleves_aucune_penalite(self, db, engine):
        b, division, spanish, german, latin = self._scaffold(db)
        grade = RefGrade.create(db, {"name": "2NDE"})
        mef = Mef.create(db, {"school_id": b.school.id, "code_national": "MEF_2", "name": "2nde", "ref_grade_id": grade.id,
                              "max_students_per_class": 30, "forecast_student_count": 30})
        MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 30})
        for first_name, parts in (("A", [spanish, latin]), ("B", [german]), ("C", [spanish])):
            student = Student.create(db, {"first_name": first_name, "last_name": "Test", "division_id": division.id, "mef_id": mef.id})
            for part in parts:
                StudentClassPartLink.create(db, {"student_id": student.id, "class_part_id": part.id, "begin_date": date(2026, 9, 1)})
        db.commit()
        assert _hard(_explain(engine, db), "Site travel time") == 0


@pytest.mark.parametrize("engine", ENGINES)
class TestRegle2MaximumDeChangements:
    """Scénarios 5 et 6 de BR-007 : maximum de changements de site, saisi par enseignant et par classe."""

    def test_scenario_5_maximum_par_jour_depasse(self, db, engine):
        from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
        b = _Builder(db)
        b.travel()
        teacher = b.teacher()
        ResourceConstraint.create(db, {"resource_type": "Teacher", "resource_id": teacher.id, "max_site_changes_per_day": 1})
        b.course(H08, H09, b.s1, teacher_ids=[teacher.id])
        b.course(H09_30, H10_30, b.s2, teacher_ids=[teacher.id])
        b.course(H11, 12 * 60, b.s1, teacher_ids=[teacher.id])
        explanation = _explain(engine, db)
        assert _hard(explanation, "Site travel time") == 0
        assert _hard(explanation, "Site max changes") == -1000

    def test_scenario_5_bis_maximum_propre_suffisant(self, db, engine):
        from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
        b = _Builder(db)
        b.travel()
        teacher = b.teacher()
        ResourceConstraint.create(db, {"resource_type": "Teacher", "resource_id": teacher.id, "max_site_changes_per_day": 2})
        b.course(H08, H09, b.s1, teacher_ids=[teacher.id])
        b.course(H09_30, H10_30, b.s2, teacher_ids=[teacher.id])
        b.course(H11, 12 * 60, b.s1, teacher_ids=[teacher.id])
        assert _hard(_explain(engine, db), "Site max changes") == 0

    def test_scenario_6_sans_maximum_le_trajet_s_applique_quand_meme(self, db, engine):
        b = _Builder(db)
        b.travel()
        division = b.division()
        b.course(H08, H09, b.s1, division_ids=[division.id])
        b.course(H09, H10, b.s2, division_ids=[division.id])
        b.course(H10, H11, b.s1, division_ids=[division.id])
        explanation = _explain(engine, db)
        assert _hard(explanation, "Site max changes") == 0
        assert _hard(explanation, "Site travel time") == -2000

    def test_maximum_par_semaine_d_une_classe(self, db, engine):
        from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
        b = _Builder(db)
        b.travel()
        division = b.division()
        ResourceConstraint.create(db, {"resource_type": "Division", "resource_id": division.id, "max_site_changes_per_week": 1})
        for day in (1, 2):
            b.course(H08, H09, b.s1, day=day, division_ids=[division.id])
            b.course(H09_30, H10_30, b.s2, day=day, division_ids=[division.id])
        assert _hard(_explain(engine, db), "Site max changes") == -1000

    def test_un_maximum_seul_active_la_regle(self, db, engine):
        from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
        b = _Builder(db)
        teacher = b.teacher()
        ResourceConstraint.create(db, {"resource_type": "Teacher", "resource_id": teacher.id, "max_site_changes_per_day": 0})
        b.course(H08, H09, b.s1, teacher_ids=[teacher.id])
        b.course(H11, 12 * 60, b.s2, teacher_ids=[teacher.id])
        explanation = _explain(engine, db)
        assert _hard(explanation, "Site max changes") == -1000
        assert _hard(explanation, "Site travel time") == 0  # sans ligne de trajet, aucun délai


def test_parite_des_deux_moteurs(db):
    """Une journée chargée : mêmes pénalités de site dans les deux moteurs."""
    b = _Builder(db)
    b.travel(duration=45, division_change_moment="breaks")
    teacher = b.teacher()
    division = b.division()
    from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
    ResourceConstraint.create(db, {"resource_type": "Teacher", "resource_id": teacher.id, "max_site_changes_per_day": 1})
    b.course(H08, H09, b.s1, teacher_ids=[teacher.id], division_ids=[division.id])
    b.course(H09, H10, b.s2, teacher_ids=[teacher.id], division_ids=[division.id])
    b.course(H10, H11, b.s1, teacher_ids=[teacher.id])
    b.course(H11, 12 * 60, b.s2, division_ids=[division.id])
    solverforge, timefold = _explain("solverforge", db), _explain("timefold", db)
    for name in ("Site travel time", "Site change moment", "Site max changes"):
        assert _hard(solverforge, name) == _hard(timefold, name), name
    assert _hard(solverforge, "Site travel time") < 0 and _hard(solverforge, "Site change moment") < 0


def test_une_vraie_resolution_laisse_le_temps_de_trajet(db):
    """Résolution SolverForge réelle : un enseignant, deux cours d'une heure, l'un au Principal,
    l'autre à l'Annexe, le lundi de 8h à 10h30 seulement. Les enchaîner sans délai coûterait le
    trajet ; le moteur laisse la demi-heure."""
    from backend.app.modules.timetable_solver.models.config import solver_config
    from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy
    from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
        SOLVERFORGE_COURSE_PLACEMENT,
    )
    b = _Builder(db)
    b.travel()
    teacher = b.teacher()
    for minutes in (H08, 510, H09, H09_30):
        b.slot(MON, minutes)
    first = b.course(H08, H09, b.s1, place=False, teacher_ids=[teacher.id])
    second = b.course(H08, H09, b.s2, place=False, teacher_ids=[teacher.id])
    problem = SOLVERFORGE_COURSE_PLACEMENT.build_problem(db, b.school.id)
    policy = TerminationPolicy(spent_limit_seconds=max(solver_config.time_limit_seconds, 5), unimproved_spent_limit_seconds=2)
    solution = SOLVERFORGE_COURSE_PLACEMENT.run_solve(problem, policy, on_progress=lambda *a: None, on_started=lambda h: None)
    SOLVERFORGE_COURSE_PLACEMENT.write_back(db, b.school.id, solution)
    db.commit()
    db.refresh(first)
    db.refresh(second)
    assert first.timeslot_id is not None and second.timeslot_id is not None
    explanation = _explain("solverforge", db)
    assert _hard(explanation, "Site travel time") == 0
    assert explanation["hard_score"] == 0
