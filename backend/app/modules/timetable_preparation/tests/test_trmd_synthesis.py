"""
Tests pour TrmdLine.read() (backend/app/models/trmd_synthesis.py, volet E) : agrégation des
besoins (MefService/Service/ServiceRepartition) et des moyens (Teacher) par Discipline.
"""
import pytest
from sqlalchemy.orm import sessionmaker
from backend.app.core.models.base import Base
from backend.app.core.models import SystemSetting
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.mef import Mef, MefDivision
from backend.app.modules.base_school.models.ref_external_school import RefExternalSchool
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.service import Service
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher, TeacherDiscipline
from backend.app.modules.timetable_preparation.models.ref_ara import RefAra
from backend.app.modules.timetable_preparation.models.ref_particular_mission import RefParticularMission
from backend.app.modules.timetable_preparation.models.ref_weighting_coefficient import RefWeightingCoefficient
from backend.app.modules.timetable_preparation.models.service_planning import ServiceRepartition
from backend.app.modules.timetable_preparation.models.teacher import (
    TeacherAra, TeacherOtherSchool, TeacherParticularMission,
)
from backend.app.modules.base_school.models.mef import MefService
from backend.app.modules.timetable_preparation.models.trmd_synthesis import TrmdLine
from backend.tests.db_test_utils import make_test_engine

# Données de départ qui utilisent des champs du module base_school_french (codes nationaux…) :
# ignoré quand la suite tourne sans lui (voir architecture.md § 28.D).
pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def _weighting_id(db, value):
    """Id de la ligne de référence portant cette valeur, créée au besoin (voir test_service.py,
    même helper — la conformité STS n'entre pas en jeu ici)."""
    existing = db.query(RefWeightingCoefficient).filter(RefWeightingCoefficient.weighting_coefficient == value).first()
    return existing.id if existing else RefWeightingCoefficient.create(db, {"weighting_coefficient": value}).id


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        SystemSetting.create(db, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def _base_setup(db, code="MATH"):
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    discipline = Discipline.create(db, {"code": code, "name": f"Discipline {code}"})
    subject = Subject.create(db, {"code": code, "code_nomenclature": f"N_{code}", "short_name": code, "name": code, "discipline_id": discipline.id})
    ref_grade = RefGrade.create(db, {"name": f"NIVEAU_{code}"})
    mef = Mef.create(db, {"school_id": school.id, "code_national": "10010012110", "name": "6EME", "ref_grade_id": ref_grade.id, "max_students_per_class": 30, "forecast_student_count": 60})
    division = Division.create(db, {"school_id": school.id, "code": "6A", "name": "6ème A"})
    mef_division = MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 28})
    mef_service = MefService.create(db, {"mef_id": mef.id, "subject_id": subject.id, "discipline_id": discipline.id})
    service = db.query(Service).filter(Service.mef_service_id == mef_service.id, Service.mef_division_id == mef_division.id).one()
    return school, discipline, subject, mef, division, mef_division, mef_service, service


def _make_teacher(db, school, code, discipline, discipline_minutes=1020, is_temporary_support=False):
    teacher = Teacher.create(db, {"code": code, "last_name": f"L{code}", "school_id": school.id, "is_temporary_support": is_temporary_support})
    TeacherDiscipline.create(db, {"teacher_id": teacher.id, "discipline_id": discipline.id, "duration_minutes": discipline_minutes})
    return teacher


class TestTrmdLineNeeds:
    def test_need_raw_and_weighted_sum_service_repartitions_of_the_discipline(self, db_session):
        school, discipline, subject, mef, division, mef_division, mef_service, service = _base_setup(db_session)
        service.update(db_session, {"weighting_coefficient_id": _weighting_id(db_session, 1.5), "weekly_duration_full_class_minutes": 120})

        lines = TrmdLine.read(db_session)
        line = next(l for l in lines if l.discipline_id == discipline.id)

        # FULL_CLASS 120min -> 1 ligne (60min x occurrence_count=2 x group_count=1) = raw 120
        assert line.need_raw_duration_minutes == 120
        assert line.need_weighted_duration_minutes == 180  # 120 x 1.5
        assert set(line.need_ids) == {r.id for r in service.repartitions}

    def test_shared_reduced_repartition_counted_once_across_two_services(self, db_session):
        school, discipline, subject, mef, division, mef_division, mef_service, s1 = _base_setup(db_session)
        division_b = Division.create(db_session, {"school_id": school.id, "code": "6B", "name": "6ème B"})
        mef_division_b = MefDivision.create(db_session, {"mef_id": mef.id, "division_id": division_b.id})
        s2 = db_session.query(Service).filter(Service.mef_service_id == mef_service.id, Service.mef_division_id == mef_division_b.id).one()
        mef_service.update(db_session, {"reduced_group_student_count": 10})
        from backend.app.modules.timetable_preparation.models.service_planning import Alignment
        alignment = Alignment.create(db_session, {"code": "AL_TRMD", "name": "Alignement TRMD"})
        s1.update(db_session, {"alignment_id": alignment.id, "student_count": 12})
        s2.update(db_session, {"alignment_id": alignment.id, "student_count": 13})
        s1.update(db_session, {"weekly_duration_reduced_minutes": 60})
        s2.update(db_session, {"weekly_duration_reduced_minutes": 60})

        lines = TrmdLine.read(db_session)
        line = next(l for l in lines if l.discipline_id == discipline.id)

        r1 = next(r for r in s1.repartitions if r.group_type.value == "REDUCED")
        r2 = next(r for r in s2.repartitions if r.group_type.value == "REDUCED")
        # dédupliqué : une seule des deux lignes REDUCED partagées compte dans need_ids/need_raw
        assert (r1.id in line.need_ids) != (r2.id in line.need_ids)
        assert line.need_raw_duration_minutes == min(r1.raw_need_weekly_duration_minutes, r2.raw_need_weekly_duration_minutes)


class TestTrmdLineResources:
    def test_def_and_temp_teachers_split_and_summed_separately(self, db_session):
        school, discipline, subject, mef, division, mef_division, mef_service, service = _base_setup(db_session)
        def_teacher = _make_teacher(db_session, school, "DEF1", discipline, discipline_minutes=1080)
        temp_teacher = _make_teacher(db_session, school, "TMP1", discipline, discipline_minutes=600, is_temporary_support=True)

        lines = TrmdLine.read(db_session)
        line = next(l for l in lines if l.discipline_id == discipline.id)

        assert line.def_teacher_ids == [def_teacher.id]
        assert line.temp_teacher_ids == [temp_teacher.id]
        assert line.def_teacher_count == 1
        assert line.temp_teacher_count == 1
        assert line.def_teached_duration_minutes == 1080
        assert line.temp_teached_duration_minutes == 600

    def test_ara_is_subtracted_from_teached_duration(self, db_session):
        school, discipline, subject, mef, division, mef_division, mef_service, service = _base_setup(db_session)
        teacher = _make_teacher(db_session, school, "T1", discipline, discipline_minutes=1080)
        ref_ara = RefAra.create(db_session, {"code": "ARA1", "name": "ARA Test"})
        TeacherAra.create(db_session, {"teacher_id": teacher.id, "ref_ara_id": ref_ara.id, "duration_minutes": 120})

        lines = TrmdLine.read(db_session)
        line = next(l for l in lines if l.discipline_id == discipline.id)

        assert line.def_teached_duration_minutes == 1080 - 120

    def test_other_school_counted_for_def_and_temp_teachers_alike(self, db_session):
        school, discipline, subject, mef, division, mef_division, mef_service, service = _base_setup(db_session)
        def_teacher = _make_teacher(db_session, school, "DEF2", discipline)
        temp_teacher = _make_teacher(db_session, school, "TMP2", discipline, is_temporary_support=True)
        ref_school = RefExternalSchool.create(db_session, {"name": "Collège Voisin"})
        TeacherOtherSchool.create(db_session, {"teacher_id": def_teacher.id, "ref_external_school_id": ref_school.id, "duration_minutes": 60})
        TeacherOtherSchool.create(db_session, {"teacher_id": temp_teacher.id, "ref_external_school_id": ref_school.id, "duration_minutes": 30})

        lines = TrmdLine.read(db_session)
        line = next(l for l in lines if l.discipline_id == discipline.id)

        assert line.def_given_duration_minutes == 60
        assert line.temp_given_duration_minutes == 30

    def test_imp_reads_particular_mission_lines(self, db_session):
        school, discipline, subject, mef, division, mef_division, mef_service, service = _base_setup(db_session)
        teacher = _make_teacher(db_session, school, "T2", discipline)
        ref_mission = RefParticularMission.create(db_session, {"name": "Mission Test"})
        TeacherParticularMission.create(db_session, {"teacher_id": teacher.id, "ref_particular_mission_id": ref_mission.id, "duration_minutes": 60})

        lines = TrmdLine.read(db_session)
        line = next(l for l in lines if l.discipline_id == discipline.id)

        assert line.imp_duration_minutes == 60


class TestTrmdLineTotals:
    def test_gap_and_hsa_are_mutually_exclusive_and_never_negative(self, db_session):
        school, discipline, subject, mef, division, mef_division, mef_service, service = _base_setup(db_session)
        service.update(db_session, {"weekly_duration_full_class_minutes": 60})  # besoin = 60
        _make_teacher(db_session, school, "T3", discipline, discipline_minutes=600)  # ressource = 600

        lines = TrmdLine.read(db_session)
        line = next(l for l in lines if l.discipline_id == discipline.id)

        assert line.total_needs == 60
        assert line.total_ressource_duration_minutes == 600
        assert line.total_gap_duration_minutes == 540
        assert line.total_hsa_duration_minutes == 0

    def test_hsa_when_needs_exceed_resources(self, db_session):
        school, discipline, subject, mef, division, mef_division, mef_service, service = _base_setup(db_session)
        service.update(db_session, {"weekly_duration_full_class_minutes": 600})
        _make_teacher(db_session, school, "T4", discipline, discipline_minutes=60)

        lines = TrmdLine.read(db_session)
        line = next(l for l in lines if l.discipline_id == discipline.id)

        assert line.total_gap_duration_minutes == 0
        assert line.total_hsa_duration_minutes > 0


def test_every_duration_of_the_trmd_is_published_as_a_duration():
    """Toute grandeur en minutes du TRMD est typée "duration" : l'écran l'affiche en heures, et les
    outils de l'assistant la convertissent en heures (ui_type du schéma publié)."""
    from backend.app.modules.timetable_preparation.models.trmd_synthesis import TrmdLine
    minutes = [name for name in TrmdLine._fields if name.endswith("_minutes") or name == "total_needs"]
    assert minutes and all(TrmdLine._field_info[name]["type"] == "duration" for name in minutes), [
        name for name in minutes if TrmdLine._field_info[name]["type"] != "duration"
    ]


class TestTrmdLineDashboardFields:
    """Champs de support du tableau de bord (architecture.md § 28.Q) : anneau de dotation et point
    à traiter « HSA nécessaires au-delà de la dotation »."""

    def test_covered_hsa_and_budget_comparison(self, db_session):
        from backend.app.modules.timetable_preparation.models.trmd_budget import TrmdBudget

        school, discipline, subject, mef, division, mef_division, mef_service, service = _base_setup(db_session)
        service.update(db_session, {"weighting_coefficient_id": _weighting_id(db_session, 1.0), "weekly_duration_full_class_minutes": 120})
        _make_teacher(db_session, school, "T1", discipline, discipline_minutes=60)

        line = next(l for l in TrmdLine.read(db_session) if l.discipline_id == discipline.id)
        assert line.total_needs == 120
        assert line.covered_duration_minutes == 60  # les moyens en postes couvrent 1h
        assert line.total_hsa_duration_minutes == 60
        assert line.allocated_hsa_duration_minutes == 0
        assert line.hsa_over_budget is True  # aucune dotation saisie : toute HSA la dépasse

        TrmdBudget.create(db_session, {"school_id": school.id, "discipline_id": discipline.id, "allocated_hsa": 0.5})
        line = next(l for l in TrmdLine.read(db_session) if l.discipline_id == discipline.id)
        assert line.allocated_hsa_duration_minutes == 30
        assert line.hsa_over_budget is True

        budget = db_session.query(TrmdBudget).one()
        budget.update(db_session, {"allocated_hsa": 2.0})
        line = next(l for l in TrmdLine.read(db_session) if l.discipline_id == discipline.id)
        assert line.hsa_over_budget is False


def _second_school(db, discipline, code="LYC"):
    """Un second établissement avec son MEF, sa classe et un service de 2 h de la même discipline."""
    other = School.create(db, {"uai": "7654321B", "name": "Lycée Test"})
    subject = db.query(Subject).filter(Subject.discipline_id == discipline.id).first()
    ref_grade = RefGrade.create(db, {"name": f"NIVEAU_{code}"})
    mef = Mef.create(db, {"school_id": other.id, "code_national": "20010012110", "name": "2NDE", "ref_grade_id": ref_grade.id, "max_students_per_class": 30, "forecast_student_count": 30})
    division = Division.create(db, {"school_id": other.id, "code": "2A", "name": "2nde A"})
    mef_division = MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 30})
    mef_service = MefService.create(db, {"mef_id": mef.id, "subject_id": subject.id, "discipline_id": discipline.id})
    service = db.query(Service).filter(Service.mef_service_id == mef_service.id, Service.mef_division_id == mef_division.id).one()
    service.update(db, {"weighting_coefficient_id": _weighting_id(db, 1.0), "weekly_duration_full_class_minutes": 120})
    return other


class TestTrmdBySchool:
    """Lot 6 de proposition_pre_rentree.md (C11) : le TRMD se calcule établissement par établissement."""

    def test_one_line_per_school_and_discipline(self, db_session):
        school, discipline, subject, mef, division, mef_division, mef_service, service = _base_setup(db_session)
        service.update(db_session, {"weighting_coefficient_id": _weighting_id(db_session, 1.0), "weekly_duration_full_class_minutes": 60})
        _make_teacher(db_session, school, "T1", discipline, discipline_minutes=60)
        other = _second_school(db_session, discipline)

        lines = {line.school_id: line for line in TrmdLine.read(db_session) if line.discipline_id == discipline.id}
        assert set(lines) == {school.id, other.id}
        assert lines[school.id].total_needs == 60 and lines[school.id].def_teacher_count == 1
        assert lines[other.id].total_needs == 120 and lines[other.id].def_teacher_count == 0
        assert lines[other.id].total_hsa_duration_minutes == 120

    def test_filters_and_stable_ids(self, db_session):
        school, discipline, *_rest = _base_setup(db_session)
        other = _second_school(db_session, discipline)
        assert {line.school_id for line in TrmdLine.read(db_session, {"school_id": str(other.id)})} == {other.id}
        line = TrmdLine.read(db_session, {"school_id": other.id})[0]
        assert [l.id for l in TrmdLine.read(db_session, {"id": line.id})] == [line.id]

    def test_discipline_without_need_teacher_or_ventilation_is_left_out(self, db_session):
        school, discipline, *_rest = _base_setup(db_session)
        empty = Discipline.create(db_session, {"code": "VIDE", "name": "Vide"})
        assert empty.id not in {line.discipline_id for line in TrmdLine.read(db_session)}

    def test_ventilation_read_from_the_same_school(self, db_session):
        from backend.app.modules.timetable_preparation.models.trmd_budget import TrmdBudget
        school, discipline, *_rest = _base_setup(db_session)
        other = _second_school(db_session, discipline)
        TrmdBudget.create(db_session, {"school_id": other.id, "discipline_id": discipline.id, "allocated_hsa": 2.0})
        lines = {line.school_id: line for line in TrmdLine.read(db_session)}
        assert lines[other.id].allocated_hsa_duration_minutes == 120
        # Le premier établissement (aucun besoin chiffré, aucun enseignant) n'a pas de ligne : la
        # ventilation du second ne le fait pas apparaître.
        assert school.id not in lines


class TestTrmdDotation:
    """Synthèse de la dotation (décisions 9 et 10) : 3 valeurs saisies sur l'établissement, 9 calculées."""

    def test_dotation_needs_and_gap(self, db_session):
        from backend.app.modules.timetable_preparation.models.trmd_dotation import TrmdDotation
        school, discipline, subject, mef, division, mef_division, mef_service, service = _base_setup(db_session)
        service.update(db_session, {"weighting_coefficient_id": _weighting_id(db_session, 1.0), "weekly_duration_full_class_minutes": 180})
        _make_teacher(db_session, school, "T1", discipline, discipline_minutes=60)
        school.update(db_session, {"dhg_total_minutes": 300, "dhg_hsa_minutes": 60, "dhg_imp_minutes": 30})

        dotation = TrmdDotation.read(db_session, {"id": school.id})[0]
        # La grille parle en heures décimales, comme EDT ; le tableau de bord lit les minutes.
        assert (dotation.dotation_total, dotation.dotation_hp, dotation.dotation_hsa, dotation.dotation_imp) == (5, 4, 1, 0.5)
        assert (dotation.need_total, dotation.need_hp, dotation.need_hsa, dotation.need_imp) == (3, 1, 2, 0)
        assert (dotation.gap_total, dotation.gap_hp, dotation.gap_hsa, dotation.gap_imp) == (2, 3, -1, 0.5)
        assert (dotation.need_hsa_minutes, dotation.dotation_hsa_minutes) == (120, 60)
        assert dotation.hsa_over_dhg is True
        assert dotation.covered_duration_minutes == 60 and dotation.display_name == "Collège Test"

    def test_one_line_per_school_with_its_own_needs(self, db_session):
        from backend.app.modules.timetable_preparation.models.trmd_dotation import TrmdDotation
        school, discipline, *_rest = _base_setup(db_session)
        other = _second_school(db_session, discipline)
        dotations = {d.school_id: d for d in TrmdDotation.read(db_session)}
        assert set(dotations) == {school.id, other.id}
        assert dotations[other.id].need_total == 2
        assert [d.id for d in TrmdDotation.read(db_session, {"school_id": str(other.id)})] == [other.id]

    def test_update_writes_the_three_values_on_the_school(self, db_session):
        from backend.app.modules.timetable_preparation.models.trmd_dotation import TrmdDotation
        school, *_rest = _base_setup(db_session)
        dotation = TrmdDotation.read(db_session, {"id": school.id})[0]

        updated = dotation.update(db_session, {"dotation_total": 10, "dotation_hsa": 2, "dotation_imp": 1.5, "need_total": 999})

        db_session.refresh(school)
        assert (school.dhg_total_minutes, school.dhg_hsa_minutes, school.dhg_imp_minutes) == (600, 120, 90)
        assert updated.dotation_hp == 8
        with pytest.raises(ValueError, match="ne peuvent pas la dépasser"):
            updated.update(db_session, {"dotation_hsa": 12})
        with pytest.raises(ValueError, match="négative"):
            updated.update(db_session, {"dotation_imp": -1})


class TestTrmdOpenings:
    """Actions par ligne du TRMD (décision 5) : chaque méthode renvoie une ouverture que l'interface
    exécute (architecture.md § 33.E)."""

    def test_open_teachers_and_services_of_the_line(self, db_session):
        school, discipline, subject, mef, division, mef_division, mef_service, service = _base_setup(db_session)
        service.update(db_session, {"weighting_coefficient_id": _weighting_id(db_session, 1.0), "weekly_duration_full_class_minutes": 120})
        teacher = _make_teacher(db_session, school, "T1", discipline)
        temp = _make_teacher(db_session, school, "T2", discipline, is_temporary_support=True)
        line = next(l for l in TrmdLine.read(db_session) if l.discipline_id == discipline.id)

        assert line.open_teachers(db_session) == {"open": {"resource": "teachers", "ids": [teacher.id, temp.id]}}
        assert line.open_services(db_session) == {"open": {"resource": "services", "ids": [service.id]}}
