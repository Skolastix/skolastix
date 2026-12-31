"""
Tests pour les enseignements de spécialité (réforme du lycée) : StudentSpecialtyChoice,
SpecialtyGroupConfig, l'unicité MefService(mef_id, subject_id), et l'assistant « Répartir les élèves
dans les groupes » (wizards/specialty_group_generation.py), second temps des groupes de spécialité
après « Créer les groupes » (wizards/specialty_group_creation.py).
"""
import pytest
from sqlalchemy.orm import sessionmaker
from backend.app.core.models.base import Base
from backend.app.core.models import SystemSetting
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.mef import Mef, MefDivision
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.student import Student
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.base_school.models.mef import MefService
from backend.app.modules.base_school.models.student import StudentSpecialtyChoice
from backend.app.modules.timetable_preparation.models.specialty_group_config import SpecialtyGroupConfig
from backend.app.modules.base_school.models.group import Group
from backend.app.modules.base_school.models.service import Service
from backend.app.modules.timetable_preparation.wizards.course_generation import generate_courses_from_services
from backend.app.modules.base_school.models.group import ClassPart, find_or_create_specialty_partition, ensure_specialty_class_parts
from backend.app.modules.timetable_preparation.wizards.specialty_group_creation import create_specialty_groups
from backend.app.modules.timetable_preparation.wizards.specialty_group_generation import (
    _compute_specialty_plan, _apply_specialty_plan, WizardSpecialtyGroupGeneration,
)
from backend.tests.db_test_utils import make_test_engine

# Données de départ qui utilisent des champs du module base_school_french (codes nationaux…) :
# ignoré quand la suite tourne sans lui (voir architecture.md § 28.D).
pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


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


def _make_1ere_scaffold(db, limit=3):
    """École + niveau 1ère (specialty_choice_limit=limit) + MEF + 2 divisions liées."""
    school = School.create(db, {"uai": "1234567A", "name": "Lycée Test"})
    ref_grade = RefGrade.create(db, {"name": "1ERE", "specialty_choice_limit": limit})
    mef = Mef.create(db, {"school_id": school.id, "code_national": "20010012111", "name": "1ERE GENERALE", "ref_grade_id": ref_grade.id, "max_students_per_class": 35, "forecast_student_count": 64})
    div_a = Division.create(db, {"school_id": school.id, "code": "1A", "name": "1ère A", "student_count": 32})
    div_b = Division.create(db, {"school_id": school.id, "code": "1B", "name": "1ère B", "student_count": 32})
    MefDivision.create(db, {"mef_id": mef.id, "division_id": div_a.id, "forecast_student_count": 32})
    MefDivision.create(db, {"mef_id": mef.id, "division_id": div_b.id, "forecast_student_count": 32})
    return school, ref_grade, mef, div_a, div_b


def _make_specialty_subject(db, discipline, code, is_specialty=True):
    return Subject.create(db, {"code": code, "code_nomenclature": f"N_{code}", "short_name": code, "name": f"Spécialité {code}", "discipline_id": discipline.id, "is_specialty": is_specialty})


def _make_student(db, division, mef, first_name="A", last_name="B"):
    return Student.create(db, {"first_name": first_name, "last_name": last_name, "division_id": division.id, "mef_id": mef.id})


class TestStudentSpecialtyChoice:
    def test_allows_non_specialty_subject_without_counting_toward_limit(self, db_session):
        """
        Depuis l'import SIECLE des options élève (OPTIONS_ELEVE), StudentSpecialtyChoice porte
        aussi bien une LV2 de collège ou une option facultative qu'une spécialité de lycée — voir
        student.py. Seules les matières is_specialty=True sont plafonnées par
        RefGrade.specialty_choice_limit ; une matière ordinaire ne consomme pas ce quota et ne
        doit jamais être rejetée pour cette raison.
        """
        discipline = Discipline.create(db_session, {"code": "GEN", "name": "Général"})
        subject = Subject.create(db_session, {"code": "EPS", "code_nomenclature": "N_EPS", "short_name": "EPS", "name": "EPS", "discipline_id": discipline.id, "is_specialty": False})
        _, _, mef, div_a, _ = _make_1ere_scaffold(db_session)
        student = _make_student(db_session, div_a, mef)

        choice = StudentSpecialtyChoice.create(db_session, {"student_id": student.id, "subject_id": subject.id, "rank": 1})
        assert choice.subject_id == subject.id

    def test_rejects_specialty_choice_beyond_grade_limit(self, db_session):
        """Le plafond compte les matières is_specialty=True déjà rattachées à l'élève, pas le rang
        de la ligne en cours de création (voir _check_specialty_count_within_grade_limit)."""
        discipline = Discipline.create(db_session, {"code": "GEN", "name": "Général"})
        _, _, mef, div_a, _ = _make_1ere_scaffold(db_session, limit=3)
        student = _make_student(db_session, div_a, mef)
        for i in range(3):
            subject = _make_specialty_subject(db_session, discipline, f"MATH{i}")
            StudentSpecialtyChoice.create(db_session, {"student_id": student.id, "subject_id": subject.id, "rank": i + 1})

        matiere_en_trop = _make_specialty_subject(db_session, discipline, "MATH3")
        with pytest.raises(ValueError, match="plafond"):
            StudentSpecialtyChoice.create(db_session, {"student_id": student.id, "subject_id": matiere_en_trop.id, "rank": 4})

    def test_rejects_when_grade_has_no_limit_configured(self, db_session):
        discipline = Discipline.create(db_session, {"code": "GEN", "name": "Général"})
        subject = _make_specialty_subject(db_session, discipline, "MATH")
        school, ref_grade, mef, div_a, _ = _make_1ere_scaffold(db_session, limit=None)
        student = _make_student(db_session, div_a, mef)

        with pytest.raises(ValueError, match="non défini"):
            StudentSpecialtyChoice.create(db_session, {"student_id": student.id, "subject_id": subject.id, "rank": 1})

    def test_rejects_duplicate_subject_for_same_student(self, db_session):
        discipline = Discipline.create(db_session, {"code": "GEN", "name": "Général"})
        subject = _make_specialty_subject(db_session, discipline, "MATH")
        _, _, mef, div_a, _ = _make_1ere_scaffold(db_session)
        student = _make_student(db_session, div_a, mef)
        StudentSpecialtyChoice.create(db_session, {"student_id": student.id, "subject_id": subject.id, "rank": 1})

        with pytest.raises(ValueError, match="déjà un vœu"):
            StudentSpecialtyChoice.create(db_session, {"student_id": student.id, "subject_id": subject.id, "rank": 2})


class TestSpecialtyGroupConfig:
    def test_rejects_non_specialty_subject(self, db_session):
        discipline = Discipline.create(db_session, {"code": "GEN", "name": "Général"})
        subject = Subject.create(db_session, {"code": "EPS", "code_nomenclature": "N_EPS", "short_name": "EPS", "name": "EPS", "discipline_id": discipline.id, "is_specialty": False})
        _, ref_grade, _, _, _ = _make_1ere_scaffold(db_session)

        with pytest.raises(ValueError, match="Matière de Spécialité"):
            SpecialtyGroupConfig.create(db_session, {"subject_id": subject.id, "ref_grade_id": ref_grade.id, "max_students_per_group": 12})

    def test_rejects_non_positive_threshold(self, db_session):
        discipline = Discipline.create(db_session, {"code": "GEN", "name": "Général"})
        subject = _make_specialty_subject(db_session, discipline, "MATH")
        _, ref_grade, _, _, _ = _make_1ere_scaffold(db_session)

        # Borne déclarée (`min: 1`), vérifiée par l'ORM avant le contrôle du modèle.
        with pytest.raises(ValueError, match="doit valoir au moins 1"):
            SpecialtyGroupConfig.create(db_session, {"subject_id": subject.id, "ref_grade_id": ref_grade.id, "max_students_per_group": 0})

    def test_rejects_duplicate_subject_ref_grade_pair(self, db_session):
        discipline = Discipline.create(db_session, {"code": "GEN", "name": "Général"})
        subject = _make_specialty_subject(db_session, discipline, "MATH")
        _, ref_grade, _, _, _ = _make_1ere_scaffold(db_session)
        SpecialtyGroupConfig.create(db_session, {"subject_id": subject.id, "ref_grade_id": ref_grade.id, "max_students_per_group": 12})

        with pytest.raises(ValueError, match="existe déjà"):
            SpecialtyGroupConfig.create(db_session, {"subject_id": subject.id, "ref_grade_id": ref_grade.id, "max_students_per_group": 15})


class TestMefServiceUniqueness:
    def test_rejects_duplicate_mef_subject_pair(self, db_session):
        discipline = Discipline.create(db_session, {"code": "GEN", "name": "Général"})
        subject = _make_specialty_subject(db_session, discipline, "MATH")
        _, _, mef, _, _ = _make_1ere_scaffold(db_session)
        MefService.create(db_session, {"mef_id": mef.id, "subject_id": subject.id})

        with pytest.raises(ValueError, match="existe déjà"):
            MefService.create(db_session, {"mef_id": mef.id, "subject_id": subject.id})


def _seed_two_specialties_four_students(db, limit=3, threshold=1):
    """
    2 matières de spécialité (MATH/SVT), 2 divisions (A/B), 4 élèves — 2 par division — répartis
    en 2 parcours différents (MATH+SVT pour tous, dans cet ordre de rang). threshold=1 force 4
    groupes par matière (1 élève par groupe) pour tester le bin-packing sur un cas simple.
    """
    discipline = Discipline.create(db, {"code": "GEN", "name": "Général"})
    subject_math = _make_specialty_subject(db, discipline, "MATH")
    subject_svt = _make_specialty_subject(db, discipline, "SVT")
    school, ref_grade, mef, div_a, div_b = _make_1ere_scaffold(db, limit=limit)

    SpecialtyGroupConfig.create(db, {"subject_id": subject_math.id, "ref_grade_id": ref_grade.id, "max_students_per_group": threshold})
    SpecialtyGroupConfig.create(db, {"subject_id": subject_svt.id, "ref_grade_id": ref_grade.id, "max_students_per_group": threshold})

    students = []
    for i, division in enumerate([div_a, div_a, div_b, div_b]):
        student = _make_student(db, division, mef, first_name=f"E{i}", last_name="X")
        StudentSpecialtyChoice.create(db, {"student_id": student.id, "subject_id": subject_math.id, "rank": 1})
        StudentSpecialtyChoice.create(db, {"student_id": student.id, "subject_id": subject_svt.id, "rank": 2})
        students.append(student)

    return {
        "school": school, "ref_grade": ref_grade, "mef": mef, "divisions": (div_a, div_b),
        "subjects": (subject_math, subject_svt), "students": students,
    }


def _create_groups(db, ctx):
    """Premier temps : « Créer les groupes » sur toutes les lignes de seuils du niveau."""
    configs = db.query(SpecialtyGroupConfig).filter(SpecialtyGroupConfig.ref_grade_id == ctx["ref_grade"].id).all()
    create_specialty_groups(db, configs)
    return {subject.id: db.query(Group).filter(Group.id.in_(next(c for c in configs if c.subject_id == subject.id).group_ids)).order_by(Group.id).all()
            for subject in ctx["subjects"]}


class TestComputeSpecialtyPlan:
    def test_raises_when_grade_has_no_limit(self, db_session):
        _, ref_grade, _, _, _ = _make_1ere_scaffold(db_session, limit=None)
        with pytest.raises(ValueError, match="n'est pas configuré"):
            _compute_specialty_plan(db_session, ref_grade.id)

    def test_specialty_without_groups_is_reported_and_skipped(self, db_session):
        ctx = _seed_two_specialties_four_students(db_session, threshold=2)

        plan = _compute_specialty_plan(db_session, ctx["ref_grade"].id)

        assert plan["specialties"] == []
        assert sum("aucun groupe" in w for w in plan["warnings"]) == 2

    def test_student_without_class_is_left_aside_and_reported(self, db_session):
        """Élève sans classe (spec.md §6ter) : il ne peut entrer dans aucune partie de classe."""
        ctx = _seed_two_specialties_four_students(db_session, threshold=2)
        subject_math, _ = ctx["subjects"]
        newcomer = Student.create(db_session, {"first_name": "N", "last_name": "Nouveau", "mef_id": ctx["mef"].id})
        StudentSpecialtyChoice.create(db_session, {"student_id": newcomer.id, "subject_id": subject_math.id, "rank": 1})
        _create_groups(db_session, ctx)

        plan = _compute_specialty_plan(db_session, ctx["ref_grade"].id)

        assert all(newcomer not in bucket for specialty in plan["specialties"] for bucket in specialty["bins"])
        assert any("1 élève(s) de ce niveau n'ont pas encore de classe" in w for w in plan["warnings"])

    def test_never_exceeds_planned_size_and_reports_students_without_room(self, db_session):
        ctx = _seed_two_specialties_four_students(db_session, threshold=2)
        groups = _create_groups(db_session, ctx)
        subject_math, _ = ctx["subjects"]
        groups[subject_math.id][0].update(db_session, {"student_count": 1})

        plan = _compute_specialty_plan(db_session, ctx["ref_grade"].id)

        math = next(s for s in plan["specialties"] if s["subject"].id == subject_math.id)
        assert [len(bucket) for bucket in math["bins"]] == [1, 2]
        assert len(math["unplaced"]) == 1
        assert any("1 élève sans place" in w for w in plan["warnings"])

    def test_keeps_students_of_a_class_together(self, db_session):
        """2 élèves par classe, 2 groupes de 2 : chaque groupe reçoit une classe entière, donc une
        seule partie de classe (moins de liens entre parties)."""
        ctx = _seed_two_specialties_four_students(db_session, threshold=2)
        _create_groups(db_session, ctx)

        plan = _compute_specialty_plan(db_session, ctx["ref_grade"].id)

        for specialty in plan["specialties"]:
            assert [len({s.division_id for s in bucket}) for bucket in specialty["bins"]] == [1, 1]


    def test_ignores_wishes_for_non_specialty_subjects(self, db_session):
        """Un vœu de langue ou d'option (import SIECLE) n'est pas une spécialité : ni groupe attendu,
        ni avertissement."""
        ctx = _seed_two_specialties_four_students(db_session, threshold=2)
        _create_groups(db_session, ctx)
        discipline = Discipline.create(db_session, {"code": "LV", "name": "Langues"})
        english = _make_specialty_subject(db_session, discipline, "ANG", is_specialty=False)
        StudentSpecialtyChoice.create(db_session, {"student_id": ctx["students"][0].id, "subject_id": english.id, "rank": 3})

        plan = _compute_specialty_plan(db_session, ctx["ref_grade"].id)

        assert {s["subject"].id for s in plan["specialties"]} == {subject.id for subject in ctx["subjects"]}
        assert plan["warnings"] == []


class TestApplySpecialtyPlan:
    def test_puts_students_in_class_parts_that_compose_the_groups(self, db_session):
        ctx = _seed_two_specialties_four_students(db_session, threshold=2)
        groups = _create_groups(db_session, ctx)
        services_before = db_session.query(Service).count()

        result = _apply_specialty_plan(db_session, _compute_specialty_plan(db_session, ctx["ref_grade"].id))

        assert result["placed"] == 8  # 4 élèves x 2 spécialités
        for subject_groups in groups.values():
            for group in subject_groups:
                db_session.refresh(group)
                students = [s for part in group.class_parts for s in part.students]
                assert len(group.class_parts) == 1
                assert len(students) == 2 <= group.student_count
                assert all(part.division_id == students[0].division_id for part in group.class_parts)
        # Ni groupe ni service créé au second temps.
        assert db_session.query(Group).count() == 4
        assert db_session.query(Service).count() == services_before

    def test_relaunch_replaces_previous_distribution(self, db_session):
        ctx = _seed_two_specialties_four_students(db_session, threshold=2)
        _create_groups(db_session, ctx)
        _apply_specialty_plan(db_session, _compute_specialty_plan(db_session, ctx["ref_grade"].id))
        parts_before = db_session.query(ClassPart).count()

        result = _apply_specialty_plan(db_session, _compute_specialty_plan(db_session, ctx["ref_grade"].id))

        assert result["placed"] == 8
        assert db_session.query(ClassPart).count() == parts_before
        for student in ctx["students"]:
            db_session.refresh(student)
            assert len(student.class_parts) == 2  # une partie par spécialité, jamais deux

    def test_option_removes_class_parts_left_empty(self, db_session):
        ctx = _seed_two_specialties_four_students(db_session, threshold=2)
        _create_groups(db_session, ctx)
        div_a, _ = ctx["divisions"]
        subject_math, _ = ctx["subjects"]
        partition = find_or_create_specialty_partition(db_session, div_a.id, subject_math)
        ensure_specialty_class_parts(db_session, partition, subject_math, 3)  # une partie de trop
        plan = _compute_specialty_plan(db_session, ctx["ref_grade"].id)

        kept = _apply_specialty_plan(db_session, plan, remove_empty_parts=False)
        assert kept["parts_removed"] == 0
        assert len(db_session.query(ClassPart).filter(ClassPart.partition_id == partition.id).all()) == 3

        removed = _apply_specialty_plan(db_session, _compute_specialty_plan(db_session, ctx["ref_grade"].id))
        assert removed["parts_removed"] > 0
        remaining = db_session.query(ClassPart).filter(ClassPart.partition_id == partition.id).all()
        assert remaining and all(part.students for part in remaining)

    def test_course_generation_counts_each_specialty_hour_once(self, db_session):
        """Constat P1 de la proposition : après les deux temps, chaque heure de spécialité donne un
        cours de groupe et un seul — aucun service ni cours de classe en double pour la spécialité."""
        ctx = _seed_two_specialties_four_students(db_session, threshold=2)
        _create_groups(db_session, ctx)
        _apply_specialty_plan(db_session, _compute_specialty_plan(db_session, ctx["ref_grade"].id))
        services = db_session.query(Service).all()
        assert len(services) == 4 and all(service.group_id for service in services)

        generate_courses_from_services(db_session)

        courses = db_session.query(Course).filter(Course.is_composed.is_(False)).all()
        assert courses and all(len(course.groups) == 1 and not course.divisions for course in courses)
        minutes_by_group: dict[int, int] = {}
        for course in courses:
            minutes_by_group[course.groups[0].id] = minutes_by_group.get(course.groups[0].id, 0) + course.duration_minutes
        assert minutes_by_group == {service.group_id: service.weekly_duration_full_class_minutes for service in services}


class TestWizardSpecialtyGroupGeneration:
    def test_rpc_preview_is_read_only(self, db_session):
        ctx = _seed_two_specialties_four_students(db_session, threshold=2)
        _create_groups(db_session, ctx)
        wizard = WizardSpecialtyGroupGeneration(id=1)

        result = wizard.rpc_preview(db_session, ctx["ref_grade"].id)

        assert db_session.query(ClassPart).count() == 0
        assert [(row["group_count"], row["capacity"], row["placed"], row["unplaced"]) for row in result["groups_rows"]] == [(2, 4, 4, 0)] * 2

    def test_rpc_generate_reports_counts(self, db_session):
        ctx = _seed_two_specialties_four_students(db_session, threshold=2)
        _create_groups(db_session, ctx)
        wizard = WizardSpecialtyGroupGeneration(id=1)

        result = wizard.rpc_generate(db_session, ctx["ref_grade"].id)

        assert "8 vœux servis" in result["result_html"]
        assert "class_parts" in result["mutated_resources"]

    def test_option_removes_optional_links_of_the_grade(self, db_session):
        """Lot 5 : « Supprimer ensuite les liens facultatifs des classes du niveau » ôte les liens
        automatiques sans élève commun ; ceux qui ont des élèves en commun restent."""
        from backend.app.modules.base_school.models.group import ClassPartLink
        ctx = _seed_two_specialties_four_students(db_session, threshold=2)
        _create_groups(db_session, ctx)
        wizard = WizardSpecialtyGroupGeneration(id=1)

        result = wizard.rpc_generate(db_session, ctx["ref_grade"].id, remove_optional_links=True)

        assert "lien" in result["result_html"]
        links = db_session.query(ClassPartLink).all()
        assert links and all(link.common_student_count > 0 or not link.is_system_generated for link in links)
