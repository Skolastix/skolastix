"""
Demi-pension, lot B3 (spec.md BR-006, scénarios d'acceptation 1 à 11) : la règle 1 « un service
libre » et la déduction du repas dans le trou, évaluées par les DEUX moteurs (SolverForge et
Timefold), qui doivent donner exactement le même score.

Services : 1er de 11h30 à 12h30, 2e de 12h30 à 13h30, du lundi au vendredi, pour les classes et les
enseignants, pas de 30 minutes.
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
from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.half_board import HalfBoardService
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

ENGINES = ["solverforge", "timefold"]
MON, WED = 1, 3
H08, H11_30, H12, H12_30, H13, H13_30, H14, H14_30 = 480, 690, 720, 750, 780, 810, 840, 870

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def set_half_board_setting(db, key, value):
    """Paramètre système de la demi-pension (CLASS_EVALUATION_MODE, HALF_BOARD_BALANCE)."""
    setting = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if setting:
        setting.update(db, {"value": value})
    else:
        SystemSetting.create(db, {"key": key, "value": value})


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        # Équilibrage désactivé par défaut dans ces tests (activé dans une base réelle) : il ne
        # change pas les scénarios des règles 1 et 2 ; ses propres tests l'activent.
        SystemSetting.create(session, {"key": "HALF_BOARD_BALANCE", "value": "false"})
        table = Base.metadata.tables["grid_day_settings"]
        for day in range(1, 8):
            opening = {"hour_day_start_minutes_after_midnight": 480, "hour_day_end_minutes_after_midnight": 1080} if day <= 5 else {}
            session.execute(table.insert().values(day_of_week=day, **opening))
        School.create(session, {"uai": "1234567A", "name": "Collège Test"})
        discipline = Discipline.create(session, {"code": "GEN", "name": "Général"})
        for code in ("MATH", "FR", "HIST", "ART", "SVT"):
            Subject.create(session, {"code": code, "code_nomenclature": f"N_{code}", "short_name": code, "name": code,
                                     "discipline_id": discipline.id})
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _services(db, days=(1, 2, 3, 4, 5), teachers_only_third=False):
    for name, start in (("1er service", H11_30), ("2e service", H12_30)):
        HalfBoardService.create(db, {"name": name, "start_minutes_after_midnight": start, "duration_minutes": 60,
                                     "days_of_week": list(days)})
    if teachers_only_third:
        HalfBoardService.create(db, {"name": "Enseignants", "start_minutes_after_midnight": H13_30, "duration_minutes": 60,
                                     "days_of_week": list(days), "for_divisions": False})
    db.commit()


def _explain(engine: str, db: Session) -> dict:
    if engine == "solverforge":
        from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
            SOLVERFORGE_COURSE_PLACEMENT as eng,
        )
    else:
        from backend.app.modules.timetable_solver.models.timefold_engine.course_placement_adapter import (
            TIMEFOLD_COURSE_PLACEMENT as eng,
        )
    school = db.query(School).first()
    return eng.explain(db, school.id)


def _hard(explanation: dict, name: str) -> int:
    return explanation["matches"].get(name, {}).get("hard", 0)


def _medium(explanation: dict, name: str) -> int:
    return explanation["matches"].get(name, {}).get("medium", 0)


class _Builder:
    def __init__(self, db: Session):
        self.db = db
        self.school = db.query(School).first()
        self.subjects = iter(db.query(Subject).order_by(Subject.id).all())
        self._slots = {}

    def slot(self, day, minutes):
        if (day, minutes) not in self._slots:
            self._slots[(day, minutes)] = Timeslot.create(self.db, {"day_of_week": day, "minutes_from_midnight": minutes}).id
        return self._slots[(day, minutes)]

    def teacher(self, code="T1"):
        return Teacher.create(self.db, {"code": code, "first_name": "Prof", "last_name": code, "school_id": self.school.id})

    def division(self, code="6A"):
        return Division.create(self.db, {"code": code, "name": code, "student_count": 25, "school_id": self.school.id})

    def course(self, day, start, end, week_type="W", **audience):
        course = Course.create(self.db, {"subject_id": next(self.subjects).id, "school_id": self.school.id,
                                         "duration_minutes": end - start, "week_type": week_type, **audience})
        course.update(self.db, {"timeslot_id": self.slot(day, start)})
        self.db.commit()
        return course


@pytest.mark.parametrize("engine", ENGINES)
class TestRegle1:
    def test_scenario_1_service_libre_et_repas_deduit_du_trou(self, db, engine):
        _services(db)
        b = _Builder(db)
        division = b.division()
        b.course(MON, H08, H12_30, division_ids=[division.id])
        b.course(MON, H13_30, 17 * 60, division_ids=[division.id])
        explanation = _explain(engine, db)
        assert _hard(explanation, "Division half board") == 0
        assert _medium(explanation, "Division gap minimization") == 0  # l'heure libre est le repas

    def test_scenario_2_heure_libre_a_cheval_sur_deux_services(self, db, engine):
        _services(db)
        b = _Builder(db)
        division = b.division()
        b.course(MON, H08, H12, division_ids=[division.id])
        b.course(MON, H13, 17 * 60, division_ids=[division.id])
        assert _hard(_explain(engine, db), "Division half board") == -1000

    def test_scenario_3_enseignant_dispense(self, db, engine):
        _services(db)
        b = _Builder(db)
        teacher = b.teacher()
        ResourceConstraint.create(db, {"resource_type": "Teacher", "resource_id": teacher.id, "half_board_exempt": True})
        b.course(MON, H08, H14, teacher_ids=[teacher.id])
        assert _hard(_explain(engine, db), "Teacher half board") == 0

    def test_enseignant_sans_pause_penalise(self, db, engine):
        _services(db)
        b = _Builder(db)
        teacher = b.teacher()
        b.course(MON, H08, H14, teacher_ids=[teacher.id])
        assert _hard(_explain(engine, db), "Teacher half board") == -2000

    def test_scenario_4_sans_service_aucun_effet(self, db, engine):
        b = _Builder(db)
        division = b.division()
        teacher = b.teacher()
        b.course(MON, H08, H14, division_ids=[division.id], teacher_ids=[teacher.id])
        explanation = _explain(engine, db)
        assert _hard(explanation, "Division half board") == 0 and _hard(explanation, "Teacher half board") == 0

    def test_scenario_5_jour_sans_service(self, db, engine):
        _services(db, days=(1, 2, 4, 5))
        b = _Builder(db)
        division = b.division()
        b.course(WED, H08, H14, division_ids=[division.id])
        assert _hard(_explain(engine, db), "Division half board") == 0

    def test_scenario_6_service_reserve_aux_enseignants(self, db, engine):
        _services(db, teachers_only_third=True)
        b = _Builder(db)
        division = b.division()
        b.course(MON, H08, H13_30, division_ids=[division.id])
        b.course(MON, H14_30, 17 * 60, division_ids=[division.id])
        assert _hard(_explain(engine, db), "Division half board") == -2000

    def test_scenario_7_semaines_a_et_b(self, db, engine):
        _services(db)
        b = _Builder(db)
        division = b.division()
        b.course(MON, H08, H11_30, division_ids=[division.id])
        b.course(MON, H11_30, H12_30, week_type="A", division_ids=[division.id])
        b.course(MON, H12_30, H13_30, week_type="B", division_ids=[division.id])
        b.course(MON, H13_30, 17 * 60, division_ids=[division.id])
        assert _hard(_explain(engine, db), "Division half board") == 0


@pytest.mark.parametrize("engine", ENGINES)
class TestScenario8DeuxModes:
    """Classe dédoublée au midi : pénalisée en mode « par classe », pas en mode « par élèves »."""

    def _setup(self, db, mode):
        _services(db)
        b = _Builder(db)
        school = b.school
        set_half_board_setting(db, "CLASS_EVALUATION_MODE", mode)
        grade = RefGrade.create(db, {"name": "6EME"})
        mef = Mef.create(db, {"school_id": school.id, "code_national": "MEF_6", "name": "6e", "ref_grade_id": grade.id,
                              "max_students_per_class": 30, "forecast_student_count": 30})
        division = b.division()
        MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 25})
        partition = Partition.create(db, {"code": "6A-DEMI", "name": "Demi-classe", "division_id": division.id})
        g1 = ClassPart.create(db, {"partition_id": partition.id, "name": "G1"})
        g2 = ClassPart.create(db, {"partition_id": partition.id, "name": "G2"})
        for i, part in enumerate((g1, g2)):
            student = Student.create(db, {"first_name": f"E{i}", "last_name": "Test", "division_id": division.id, "mef_id": mef.id})
            StudentClassPartLink.create(db, {"student_id": student.id, "class_part_id": part.id, "begin_date": date(2026, 9, 1)})
        b.course(MON, H08, H11_30, division_ids=[division.id])
        b.course(MON, H11_30, H12_30, class_part_ids=[g1.id])
        b.course(MON, H12_30, H13_30, class_part_ids=[g2.id])
        b.course(MON, H13_30, 17 * 60, division_ids=[division.id])

    def test_mode_par_classe(self, db, engine):
        self._setup(db, "division")
        assert _hard(_explain(engine, db), "Division half board") == -2000

    def test_mode_par_eleves(self, db, engine):
        self._setup(db, "students")
        assert _hard(_explain(engine, db), "Division half board") == 0


def _build_parity_case(db):
    """Un emploi du temps qui déclenche les deux règles et les trous, pour comparer les moteurs."""
    _services(db, teachers_only_third=True)
    b = _Builder(db)
    division = b.division()
    teacher = b.teacher()
    b.course(MON, H08, H12, division_ids=[division.id], teacher_ids=[teacher.id])
    b.course(MON, H13, H14, division_ids=[division.id])
    b.course(MON, H14_30, 17 * 60, teacher_ids=[teacher.id])
    b.course(WED, H08, H12_30, division_ids=[division.id])
    b.course(WED, H13_30, H14_30, division_ids=[division.id], week_type="A")


def test_les_deux_moteurs_donnent_le_meme_score(db):
    _build_parity_case(db)
    solverforge, timefold = _explain("solverforge", db), _explain("timefold", db)
    assert (solverforge["hard_score"], solverforge["medium_score"]) == (timefold["hard_score"], timefold["medium_score"])
    for name in ("Division half board", "Teacher half board", "Division gap minimization", "Teacher gap minimization"):
        assert _hard(solverforge, name) == _hard(timefold, name), name
        assert _medium(solverforge, name) == _medium(timefold, name), name
    assert _hard(solverforge, "Division half board") < 0


def test_une_vraie_resolution_laisse_un_service_libre(db):
    """Résolution SolverForge réelle : six heures de cours d'une classe à placer un lundi de 8h à
    17h. Sans la règle, rien n'empêche de tout enchaîner de 8h à 14h ; avec elle, un service reste
    libre (et la pause n'est pas comptée comme un trou)."""
    from backend.app.modules.timetable_solver.models.config import solver_config
    from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy
    from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
        SOLVERFORGE_COURSE_PLACEMENT,
    )
    _services(db)
    b = _Builder(db)
    division = b.division()
    for minutes in range(H08, 17 * 60, 30):
        b.slot(MON, minutes)
    # Une matière par cours : deux cours de la même matière le même jour enfreindraient une autre
    # règle stricte (« Subject Default Incompatible Same Day »). Six heures en cinq cours.
    subjects = db.query(Subject).order_by(Subject.id).all()
    for subject, duration in zip(subjects, (60, 60, 60, 60, 120)):
        Course.create(db, {"subject_id": subject.id, "school_id": b.school.id,
                           "duration_minutes": duration, "division_ids": [division.id]})
    db.commit()
    problem = SOLVERFORGE_COURSE_PLACEMENT.build_problem(db, b.school.id)
    policy = TerminationPolicy(spent_limit_seconds=max(solver_config.time_limit_seconds, 5), unimproved_spent_limit_seconds=2)
    solution = SOLVERFORGE_COURSE_PLACEMENT.run_solve(problem, policy, on_progress=lambda *a: None, on_started=lambda h: None)
    SOLVERFORGE_COURSE_PLACEMENT.write_back(db, b.school.id, solution)
    db.commit()
    assert db.query(Course).filter(Course.timeslot_id.is_(None)).count() == 0
    explanation = _explain("solverforge", db)
    assert _hard(explanation, "Division half board") == 0
    assert explanation["hard_score"] == 0


@pytest.mark.parametrize("engine", ENGINES)
class TestRegle2Capacite:
    """Scénarios 12 à 17 de BR-006 : capacité des services, comptée en élèves."""

    def _services_with_capacity(self, db, capacity=100):
        for name, start in (("1er service", H11_30), ("2e service", H12_30)):
            HalfBoardService.create(db, {"name": name, "start_minutes_after_midnight": start, "duration_minutes": 60,
                                         "days_of_week": [1, 2, 3, 4, 5], "capacity": capacity})
        db.commit()

    def _class(self, b, code, forecast, mef=None):
        division = b.division(code)
        if mef is not None:
            MefDivision.create(b.db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": forecast})
        else:
            division.update(b.db, {"student_count": forecast})
        return division

    def test_scenario_12_et_17_capacite_par_classe(self, db, engine):
        self._services_with_capacity(db)
        b = _Builder(db)
        set_half_board_setting(db, "CLASS_EVALUATION_MODE", "division")
        sixth = [self._class(b, f"6{c}", 40) for c in "ABCD"]
        # Les quatre classes en cours pendant le 1er service : 160 élèves pour le 2e (100 places).
        for division in sixth:
            b.course(MON, H11_30, H12_30, division_ids=[division.id])
        explanation = _explain(engine, db)
        assert _hard(explanation, "Division half board") == 0
        assert _hard(explanation, "Half board capacity") == -60_000

    def test_scenario_12_une_classe_libre_aux_deux_services(self, db, engine):
        # Effectif d'une classe : 50 au plus (borne déclarée de `Division.student_count`) ; 2 × 40
        # élèves dépassent les 60 places d'un service, 40 y tiennent.
        self._services_with_capacity(db, capacity=60)
        b = _Builder(db)
        set_half_board_setting(db, "CLASS_EVALUATION_MODE", "division")
        first, second = self._class(b, "6A", 40), self._class(b, "6B", 40)
        b.course(MON, H12_30, H13_30, division_ids=[first.id])  # 6A : seulement le 1er service
        b.course(MON, H08, H11_30, division_ids=[second.id])     # 6B : libre aux deux
        assert _hard(_explain(engine, db), "Half board capacity") == 0

    def test_sans_capacite_la_regle_2_est_sans_effet(self, db, engine):
        _services(db)
        b = _Builder(db)
        for code in "ABCD":
            division = self._class(b, f"6{code}", 40)
            b.course(MON, H11_30, H12_30, division_ids=[division.id])
        assert _hard(_explain(engine, db), "Half board capacity") == 0

    def test_scenarios_13_15_16_par_eleves(self, db, engine):
        """Mode « par élèves » : seuls les demi-pensionnaires et internes du jour occupent une place."""
        from backend.app.modules.base_school.models.ref_regime import RefRegime
        self._services_with_capacity(db, capacity=1)
        b = _Builder(db)
        set_half_board_setting(db, "CLASS_EVALUATION_MODE", "students")
        grade = RefGrade.create(db, {"name": "6EME"})
        mef = Mef.create(db, {"school_id": b.school.id, "code_national": "MEF_6", "name": "6e", "ref_grade_id": grade.id,
                              "max_students_per_class": 30, "forecast_student_count": 30})
        division = self._class(b, "6A", 30, mef=mef)
        dp = RefRegime.create(db, {"code": "DP", "name": "Demi-pensionnaire"})
        ex = RefRegime.create(db, {"code": "EX", "name": "Externe"})
        people = [("A", dp.id, None), ("B", dp.id, [1, 2, 4, 5]), ("C", dp.id, [3]), ("D", ex.id, None), ("E", None, None)]
        for first_name, regime_id, days in people:
            Student.create(db, {"first_name": first_name, "last_name": "Test", "division_id": division.id,
                                "mef_id": mef.id, "regime_id": regime_id, "half_board_days": days})
        # La classe ne peut déjeuner qu'au 2e service (1 place) le lundi et le mercredi.
        b.course(MON, H11_30, H12_30, division_ids=[division.id])
        b.course(WED, H11_30, H12_30, division_ids=[division.id])
        explanation = _explain(engine, db)
        # Lundi : A et B (C ne mange que le mercredi, D externe, E sans régime) → 1 de trop ;
        # mercredi : A et C → 1 de trop.
        assert _hard(explanation, "Half board capacity") == -2000


@pytest.mark.parametrize("engine", ENGINES)
class TestEquilibrage:
    """Paramètre HALF_BOARD_BALANCE : préférence souple, 2 points medium par élève au-delà de
    l'équilibre atteignable si tous les élèves étaient libres à tous les services."""

    def _class(self, b, code, count):
        division = b.division(code)
        division.update(b.db, {"student_count": count})
        return division

    def _two_classes_busy_at_second_service(self, db):
        b = _Builder(db)
        for code in ("6A", "6B"):
            b.course(MON, H12_30, H13_30, division_ids=[self._class(b, code, 50).id])
        return b

    def test_desactive_aucune_penalite(self, db, engine):
        _services(db)
        self._two_classes_busy_at_second_service(db)
        assert _medium(_explain(engine, db), "Half board balance") == 0

    def test_toutes_les_classes_au_meme_service(self, db, engine):
        set_half_board_setting(db, "HALF_BOARD_BALANCE", "true")
        _services(db)
        self._two_classes_busy_at_second_service(db)
        # 100 élèves au 1er service, 0 au 2e : 50 élèves au-delà de l'équilibre (50 / 50).
        assert _medium(_explain(engine, db), "Half board balance") == -100

    def test_une_classe_par_service(self, db, engine):
        set_half_board_setting(db, "HALF_BOARD_BALANCE", "true")
        _services(db)
        b = _Builder(db)
        b.course(MON, H12_30, H13_30, division_ids=[self._class(b, "6A", 50).id])
        b.course(MON, H11_30, H12_30, division_ids=[self._class(b, "6B", 50).id])
        assert _medium(_explain(engine, db), "Half board balance") == 0

    def test_classes_entieres_25_26_27(self, db, engine):
        set_half_board_setting(db, "HALF_BOARD_BALANCE", "true")
        _services(db)
        b = _Builder(db)
        b.course(MON, H12_30, H13_30, division_ids=[self._class(b, "6A", 25).id])
        b.course(MON, H12_30, H13_30, division_ids=[self._class(b, "6B", 26).id])
        b.course(MON, H11_30, H12_30, division_ids=[self._class(b, "6C", 27).id])
        # 51 / 27 au lieu de 39 / 39 : 12 élèves d'écart, une préférence et non 12 000 points stricts.
        explanation = _explain(engine, db)
        assert _medium(explanation, "Half board balance") == -24
        assert _hard(explanation, "Half board capacity") == 0

    def test_combine_avec_la_capacite(self, db, engine):
        set_half_board_setting(db, "HALF_BOARD_BALANCE", "true")
        for name, start in (("1er service", H11_30), ("2e service", H12_30)):
            HalfBoardService.create(db, {"name": name, "start_minutes_after_midnight": start, "duration_minutes": 60,
                                         "days_of_week": [1, 2, 3, 4, 5], "capacity": 80})
        db.commit()
        self._two_classes_busy_at_second_service(db)
        # 100 élèves libres au seul 1er service (80 places) : 20 sans place (règle 2) ; le 1er
        # service plein à 80 contre 50 à l'équilibre : 30 élèves d'écart.
        explanation = _explain(engine, db)
        assert _hard(explanation, "Half board capacity") == -20_000
        assert _medium(explanation, "Half board balance") == -60
