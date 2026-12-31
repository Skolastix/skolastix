"""
Demi-pension, lot B2 (spec.md BR-006, architecture.md § 26.D) : collecte des services, des dispenses
et des profils d'élèves, dans les deux modes, et résolution du mode par établissement.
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
from backend.app.modules.base_school.models.ref_regime import RefRegime
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.student import Student, StudentClassPartLink
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.half_board import HalfBoardService
from backend.app.modules.timetable_solver.models.course_placement_common import gather_course_placement_data
from backend.app.modules.timetable_solver.models.half_board_collection import resolve_half_board_mode
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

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
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _scaffold(db, with_students=True):
    """
    Une classe 6A (effectif prévisionnel 30) dédoublée en G1 / G2, un cours en classe entière, un
    cours de G1, un cours de G2 ; deux services. Élèves : deux demi-pensionnaires en G1 (dont un au
    forfait sans le mercredi), un externe en G1, un interne en G2.
    """
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    discipline = Discipline.create(db, {"code": "GEN", "name": "Général"})
    subjects = {code: Subject.create(db, {"code": code, "code_nomenclature": f"N_{code}", "short_name": code,
                                          "name": code, "discipline_id": discipline.id}).id
                for code in ("MATH", "FR", "HIST")}
    grade = RefGrade.create(db, {"name": "6EME"})
    mef = Mef.create(db, {"school_id": school.id, "code_national": "MEF_6", "name": "6e", "ref_grade_id": grade.id,
                          "max_students_per_class": 30, "forecast_student_count": 30})
    division = Division.create(db, {"code": "6A", "name": "6A", "school_id": school.id, "student_count": 28})
    MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 30})
    partition = Partition.create(db, {"code": "6A-DEMI", "name": "Demi-classe", "division_id": division.id})
    g1 = ClassPart.create(db, {"partition_id": partition.id, "name": "G1"})
    g2 = ClassPart.create(db, {"partition_id": partition.id, "name": "G2"})
    teacher = Teacher.create(db, {"code": "T1", "first_name": "Prof", "last_name": "Un", "school_id": school.id})
    whole = Course.create(db, {"subject_id": subjects["HIST"], "school_id": school.id, "duration_minutes": 60,
                               "teacher_ids": [teacher.id], "division_ids": [division.id]})
    course_g1 = Course.create(db, {"subject_id": subjects["MATH"], "school_id": school.id, "duration_minutes": 60,
                                   "teacher_ids": [teacher.id], "class_part_ids": [g1.id]})
    course_g2 = Course.create(db, {"subject_id": subjects["FR"], "school_id": school.id, "duration_minutes": 60,
                                   "teacher_ids": [teacher.id], "class_part_ids": [g2.id]})
    for name, start in (("1er service", 690), ("2e service", 750)):
        HalfBoardService.create(db, {"name": name, "start_minutes_after_midnight": start, "duration_minutes": 60,
                                     "days_of_week": [1, 2, 3, 4, 5], "capacity": 100})
    if with_students:
        regimes = {code: RefRegime.create(db, {"code": code, "name": code}) for code in ("DP", "DI", "EX")}
        people = [("A", "DP", g1, None), ("B", "DP", g1, [1, 2, 4, 5]), ("C", "EX", g1, None), ("D", "DI", g2, None)]
        for first_name, regime, part, days in people:
            student = Student.create(db, {"first_name": first_name, "last_name": "Test", "division_id": division.id,
                                          "mef_id": mef.id, "regime_id": regimes[regime].id, "half_board_days": days})
            StudentClassPartLink.create(db, {"student_id": student.id, "class_part_id": part.id, "begin_date": date(2026, 9, 1)})
    db.commit()
    return {"school": school, "division": division, "mef": mef, "teacher": teacher, "g1": g1, "g2": g2,
            "whole": whole, "course_g1": course_g1, "course_g2": course_g2}


def _profiles(problem):
    courses_by_profile = {}
    for course in problem.courses:
        for profile_id in course.half_board_profile_ids:
            courses_by_profile.setdefault(profile_id, set()).add(course.id)
    return {p.id: (p, courses_by_profile.get(p.id, set())) for p in problem.half_board_profiles}


class TestMode:
    def test_sans_eleve_automatique_vaut_par_classe(self, db):
        ctx = _scaffold(db, with_students=False)
        assert resolve_half_board_mode(db, ctx["school"]) == "division"

    def test_tous_les_eleves_en_classe_automatique_vaut_par_eleves(self, db):
        ctx = _scaffold(db)
        assert resolve_half_board_mode(db, ctx["school"]) == "students"

    def test_un_eleve_sans_classe_ramene_au_mode_par_classe(self, db):
        ctx = _scaffold(db)
        Student.create(db, {"first_name": "N", "last_name": "Nouveau", "mef_id": ctx["mef"].id})
        assert resolve_half_board_mode(db, ctx["school"]) == "division"

    def test_le_reglage_force_le_mode(self, db):
        ctx = _scaffold(db)
        set_half_board_setting(db, "CLASS_EVALUATION_MODE", "division")
        assert resolve_half_board_mode(db, ctx["school"]) == "division"


class TestCollecte:
    def test_sans_service_rien_n_est_collecte(self, db):
        ctx = _scaffold(db)
        for service in db.query(HalfBoardService).all():
            service.delete(db)
        problem = gather_course_placement_data(db)
        assert problem.half_board_services == [] and problem.half_board_profiles == []
        assert all(c.half_board_profile_ids == [] for c in problem.courses)

    def test_services_collectes(self, db):
        _scaffold(db)
        problem = gather_course_placement_data(db)
        assert [(s.start_minutes, s.end_minutes, s.capacity) for s in problem.half_board_services] == [(690, 750, 100), (750, 810, 100)]

    def test_mode_par_classe_un_profil_tous_les_cours_effectif_previsionnel(self, db):
        ctx = _scaffold(db)
        set_half_board_setting(db, "CLASS_EVALUATION_MODE", "division")
        profiles = _profiles(gather_course_placement_data(db))
        assert len(profiles) == 1
        profile, courses = next(iter(profiles.values()))
        assert courses == {ctx["whole"].id, ctx["course_g1"].id, ctx["course_g2"].id}
        assert profile.seats_by_day[1:] == [30] * 7  # effectif prévisionnel, externes compris

    def test_mode_par_eleves_profils_reels_et_places_du_jour(self, db):
        ctx = _scaffold(db)
        profiles = _profiles(gather_course_placement_data(db))
        by_courses = {frozenset(courses): profile for profile, courses in profiles.values()}
        g1 = by_courses[frozenset({ctx["whole"].id, ctx["course_g1"].id})]
        g2 = by_courses[frozenset({ctx["whole"].id, ctx["course_g2"].id})]
        assert len(profiles) == 2
        # G1 : A et B demi-pensionnaires, C externe ; G2 : D interne.
        assert g1.seats_by_day[1] == 2 and g1.seats_by_day[3] == 1  # B ne déjeune pas le mercredi
        assert g2.seats_by_day[1:6] == [1] * 5

    def test_classe_dispensee_ignoree(self, db):
        ctx = _scaffold(db)
        ResourceConstraint.create(db, {"resource_type": "Division", "resource_id": ctx["division"].id, "half_board_exempt": True})
        problem = gather_course_placement_data(db)
        assert problem.half_board_profiles == []

    def test_enseignant_dispense(self, db):
        ctx = _scaffold(db)
        ResourceConstraint.create(db, {"resource_type": "Teacher", "resource_id": ctx["teacher"].id, "half_board_exempt": True})
        assert gather_course_placement_data(db).half_board_exempt_teacher_ids == [ctx["teacher"].id]

    def test_profils_identiques_fusionnes(self, db):
        """Un élève sans demi-groupe et un élève de G2 sans cours de G2 suivent les mêmes cours."""
        ctx = _scaffold(db)
        ctx["course_g2"].delete(db)
        dp = db.query(RefRegime).filter(RefRegime.code == "DP").one()
        Student.create(db, {"first_name": "E", "last_name": "Test", "division_id": ctx["division"].id,
                            "mef_id": ctx["mef"].id, "regime_id": dp.id})
        profiles = _profiles(gather_course_placement_data(db))
        by_courses = {frozenset(courses): profile for profile, courses in profiles.values()}
        assert len(profiles) == 2  # G1, et (G2 + sans demi-groupe) fusionnés : classe entière seule
        merged = by_courses[frozenset({ctx["whole"].id})]
        assert merged.seats_by_day[1] == 2  # D (interne, G2) + E (demi-pensionnaire, sans demi-groupe)


class TestModeParametreSysteme:
    """Le mode est un paramètre système commun à la base ; « Automatique » s'évalue par établissement."""

    def _second_school_with_classless_student(self, db):
        lycee = School.create(db, {"uai": "7654321B", "name": "Lycée Test"})
        grade = RefGrade.create(db, {"name": "2NDE"})
        mef = Mef.create(db, {"school_id": lycee.id, "code_national": "MEF_2", "name": "2de", "ref_grade_id": grade.id,
                              "max_students_per_class": 35, "forecast_student_count": 35})
        Student.create(db, {"first_name": "Z", "last_name": "SansClasse", "mef_id": mef.id})
        return lycee

    def test_automatique_par_etablissement(self, db):
        ctx = _scaffold(db)
        lycee = self._second_school_with_classless_student(db)
        # Collège peuplé : par élèves ; lycée avec un élève sans classe : par classe.
        assert resolve_half_board_mode(db, ctx["school"]) == "students"
        assert resolve_half_board_mode(db, lycee) == "division"

    def test_position_forcee_pour_tous_les_etablissements(self, db):
        ctx = _scaffold(db)
        lycee = self._second_school_with_classless_student(db)
        set_half_board_setting(db, "CLASS_EVALUATION_MODE", "students")
        assert resolve_half_board_mode(db, ctx["school"]) == resolve_half_board_mode(db, lycee) == "students"
        set_half_board_setting(db, "CLASS_EVALUATION_MODE", "division")
        assert resolve_half_board_mode(db, ctx["school"]) == resolve_half_board_mode(db, lycee) == "division"

    def test_equilibrage_transmis_au_calcul(self, db):
        from backend.app.modules.timetable_solver.models.half_board_collection import gather_half_board_data
        _scaffold(db)
        assert gather_half_board_data(db, [], db.query(Division).all()).balance is False
        set_half_board_setting(db, "HALF_BOARD_BALANCE", "true")
        assert gather_half_board_data(db, [], db.query(Division).all()).balance is True


class TestResumeDansLesAssistants:
    """B4 : les assistants affichent le mode retenu et sa raison, sans jamais modifier le réglage."""

    def test_sans_service_rien_n_est_affiche(self, db):
        from backend.app.modules.timetable_solver.models.solver_context import solver_context_html
        ctx = _scaffold(db, with_students=False)
        for service in db.query(HalfBoardService).all():
            service.delete(db)
        assert solver_context_html(db) == ""
        assert db.query(SystemSetting).filter(SystemSetting.key == "CLASS_EVALUATION_MODE").first() is None

    def test_mode_et_raison(self, db):
        from backend.app.modules.timetable_solver.models.solver_context import solver_context_html
        ctx = _scaffold(db)
        html = solver_context_html(db)
        assert "Pris en compte par le calcul" in html and 'class="form-callout"' in html
        assert "<b>par élèves</b> pour" in html and "(tous les élèves ont une classe)" in html
        for i in range(2):
            Student.create(db, {"first_name": f"N{i}", "last_name": "Nouveau", "mef_id": ctx["mef"].id})
        html = solver_context_html(db)
        assert "<b>par classe</b> pour" in html
        assert "(2 élèves n&#x27;ont pas encore de classe)" in html  # apostrophe échappée
        assert "system_settings_setting" in html and "Équilibrage des services : désactivé." in html

    def test_les_assistants_affichent_le_resume(self, db):
        from backend.app.modules.timetable_solver.wizards.course_placement import WizardCoursePlacement
        from backend.app.modules.timetable_solver.wizards.optimize_timetable import WizardOptimizeTimetable
        _scaffold(db)
        assert "Demi-pension : classes évaluées" in WizardCoursePlacement.read(db)[0].info_html
        assert "Demi-pension : classes évaluées" in WizardOptimizeTimetable.read(db)[0].half_board_html


class TestEncartDesAssistants:
    """Encart « Pris en compte par le calcul » (solver_context.py) : demi-pension et sites distants
    évaluent les classes avec le même mode, une seule ligne les dit ensemble."""

    def _sites(self, db):
        from backend.app.modules.timetable_base.models.site import Site, SiteTravelTime
        main = Site.create(db, {"code": "PRINC", "name": "Principal"})
        annex = Site.create(db, {"code": "ANNEXE", "name": "Annexe"})
        SiteTravelTime.create(db, {"from_site_id": main.id, "to_site_id": annex.id, "duration_minutes": 10})
        db.commit()

    def test_rien_sans_demi_pension_ni_site(self, db):
        from backend.app.modules.timetable_solver.models.solver_context import solver_context_html
        _scaffold(db, with_students=False)
        for service in db.query(HalfBoardService).all():
            service.delete(db)
        assert solver_context_html(db) == ""

    def test_demi_pension_et_sites_une_seule_ligne_de_mode(self, db):
        from backend.app.modules.timetable_solver.models.solver_context import solver_context_html
        _scaffold(db)
        self._sites(db)
        html = solver_context_html(db)
        assert "Demi-pension et trajets entre sites : classes évaluées" in html
        assert html.count("Collège Test") == 1  # la liste des établissements n'est plus répétée
        assert "Équilibrage des services" in html
        # Aucun des trois cours n'a de site : avertissement, en ligne d'alerte, avec son lien.
        assert '<p class="is-warning" data-icon="alert-triangle">3 cours n&#x27;ont pas de site connu' in html
        # Une icône par ligne, nommée seulement : le dessin vient de l'interface (icons.ts).
        assert '<p data-icon="utensils">Demi-pension et trajets' in html and '<p data-icon="scale">' in html
        assert "<svg" not in html
        # Le lien ouvre la liste des cours filtrée sur ces trois cours (domaine dans l'URL).
        import json
        import re
        from urllib.parse import unquote
        href = re.search(r'href="(/timetable_root/courses_setting/courses_list_tab\?domain=[^"]+)"', html).group(1)
        domain = json.loads(unquote(href.split("domain=", 1)[1]))
        ctx_ids = sorted(c.id for c in db.query(Course).filter(Course.parent_id.is_(None)).all())
        assert domain == [["id", "in", ctx_ids]]

    def test_sites_seuls(self, db):
        from backend.app.modules.timetable_solver.models.solver_context import solver_context_html
        _scaffold(db)
        for service in db.query(HalfBoardService).all():
            service.delete(db)
        self._sites(db)
        html = solver_context_html(db)
        assert '<p data-icon="map-pin">Trajets entre sites : classes évaluées' in html
        assert "Équilibrage des services" not in html

    def test_etablissements_de_meme_mode_regroupes(self, db):
        from backend.app.modules.timetable_solver.models.solver_context import solver_context_html
        _scaffold(db, with_students=False)
        School.create(db, {"uai": "7654321B", "name": "Lycée Test"})
        db.commit()
        html = solver_context_html(db)
        # Sans élève : même mode et même raison pour les deux établissements, une seule mention.
        assert "Collège Test, Lycée Test (" in html
        assert html.count(" pour ") == 1


def test_le_calcul_serveur_refuse_de_demarrer_avec_un_service_non_conforme(db, monkeypatch):
    """Point de passage unique des lancements (executor.request_solve) : un service rendu non
    conforme par un changement de grille bloque le placement et l'optimisation."""
    from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings
    from backend.app.modules.timetable_solver.models.config import solver_config
    from backend.app.modules.timetable_solver.models.executor import request_solve
    _scaffold(db)
    monkeypatch.setattr(solver_config, "execution_mode", "server")
    monday = db.query(GridDaySettings).filter(GridDaySettings.day_of_week == 1).first()
    monday.update(db, {"hour_day_end_minutes_after_midnight": 12 * 60})
    for kind in ("COURSE_PLACEMENT", "OPTIMIZE_COURSE_PLACEMENT"):
        with pytest.raises(ValueError, match="Le calcul ne peut pas démarrer"):
            request_solve("base_test", kind, {"school_id": None}, db=db)


def test_avertissement_des_eleves_sans_regime(db):
    """Scénario 16 : en mode « par élèves », avec une capacité, les élèves sans régime sont signalés."""
    from backend.app.modules.timetable_solver.models.solver_context import solver_context_html
    ctx = _scaffold(db)
    assert "sans régime" not in solver_context_html(db)
    Student.create(db, {"first_name": "Z", "last_name": "SansRegime", "division_id": ctx["division"].id, "mef_id": ctx["mef"].id})
    html = solver_context_html(db)
    assert '<p class="is-warning" data-icon="alert-triangle">' in html and "1 élève sans régime renseigné" in html


class TestRepartitionAuRefectoire:
    """B7 : restitution de la répartition des élèves entre les services, chaque jour."""

    def test_affectation_maximale(self):
        from backend.app.modules.timetable_solver.models.half_board_distribution import assign_seats
        # Scénario 14 : G1 (12) libre au 2e service, G2 (13) au 1er, 15 places chacun.
        assignment, unplaced = assign_seats([(12, {1}), (13, {0})], [15, 15])
        assert assignment == [{1: 12}, {0: 13}] and unplaced == 0
        # Scénario 12 : deux classes de 60 libres seulement au 1er service (100 places).
        assignment, unplaced = assign_seats([(60, {0}), (60, {0})], [100, 100])
        assert unplaced == 20
        # Une classe libre aux deux services : tout le monde est placé.
        assignment, unplaced = assign_seats([(60, {0}), (60, {0, 1})], [100, 100])
        assert unplaced == 0
        # Capacité illimitée.
        assert assign_seats([(500, {0})], [None])[1] == 0

    def test_lignes_de_repartition(self, db):
        from backend.app.modules.timetable_base.models.timeslot import Timeslot
        from backend.app.modules.timetable_solver.models.half_board_distribution import HalfBoardDistributionLine
        ctx = _scaffold(db)
        # G1 en cours pendant le 1er service le lundi : il déjeune au 2e.
        slot = Timeslot.create(db, {"day_of_week": 1, "minutes_from_midnight": 690}).id
        ctx["course_g1"].update(db, {"timeslot_id": slot})
        db.commit()
        monday = [line for line in HalfBoardDistributionLine.read(db) if line.day == "Lundi"]
        g1_lines = [line for line in monday if "G1" in line.name]
        assert [(line.service, line.student_count) for line in g1_lines] == [("2e service (12h30–13h30)", 2)]
        assert sum(line.student_count for line in monday) == 3  # A, B (G1), D (G2) ; C est externe
        assert not any(line.unplaced for line in monday)

    def test_sans_place_quand_la_capacite_est_depassee(self, db):
        from backend.app.modules.timetable_solver.models.half_board_distribution import HalfBoardDistributionLine
        _scaffold(db)
        for service in db.query(HalfBoardService).all():
            service.update(db, {"capacity": 1})
        db.commit()
        monday = [line for line in HalfBoardDistributionLine.read(db) if line.day == "Lundi"]
        assert sum(line.student_count for line in monday if line.unplaced) == 1  # 3 élèves, 2 places

    def test_capacites_equilibrees(self):
        from backend.app.modules.timetable_solver.models.half_board_distribution import (
            assign_seats,
            balanced_capacities,
        )
        # Deux classes de 60 libres aux deux services, sans limite : 60 / 60, et non 120 / 0.
        units = [(60, {0, 1}), (60, {0, 1})]
        capacities = balanced_capacities(units, [None, None])
        assert capacities == [60, 60]
        assignment, unplaced = assign_seats(units, capacities)
        assert unplaced == 0 and sorted(sum(a.get(s, 0) for a in assignment) for s in (0, 1)) == [60, 60]
        # Classes entières de 25, 26 (1er service seulement) et 27 (2e seulement) : 51 / 27.
        assert balanced_capacities([(25, {0}), (26, {0}), (27, {1})], [None, None]) == [51, 51]
        # Capacités 100 et 300 pour 400 élèves : on ne laisse personne sans place pour équilibrer.
        assert assign_seats([(200, {0, 1}), (200, {0, 1})], balanced_capacities([(200, {0, 1}), (200, {0, 1})], [100, 300]))[1] == 0

    def test_lignes_equilibrees_avec_le_parametre(self, db):
        from backend.app.modules.timetable_solver.models.half_board_distribution import HalfBoardDistributionLine
        _scaffold(db)
        set_half_board_setting(db, "HALF_BOARD_BALANCE", "true")
        # Aucun cours placé : A, B (G1) et D (G2) libres aux deux services, répartis 2 / 1 au plus.
        monday = [line for line in HalfBoardDistributionLine.read(db) if line.day == "Lundi"]
        by_service = {}
        for line in monday:
            by_service[line.service] = by_service.get(line.service, 0) + line.student_count
        assert sorted(by_service.values()) == [1, 2]
