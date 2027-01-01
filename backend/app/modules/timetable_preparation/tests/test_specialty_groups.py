"""
Groupes de spécialité en deux temps (spec.md § 4octies, écran « 1. Besoins › Groupes de
spécialité » ; proposition_pre_rentree.md, décision 4, lot 4).

Scénario : un niveau 1ERE (trois vœux), un MEF, deux classes (1A, 1B) ; deux spécialités, MATH et
SVT ; cinq élèves (trois en 1A, deux en 1B) qui demandent tous MATH, trois qui demandent aussi SVT.
"""
import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.models import SystemSetting
from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.group import Group
from backend.app.modules.base_school.models.mef import Mef, MefDivision, MefService
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.service import Service
from backend.app.modules.base_school.models.student import Student, StudentSpecialtyChoice
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.timetable_preparation.models.specialty_group_config import SpecialtyGroupConfig
from backend.tests.db_test_utils import make_test_engine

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


@pytest.fixture
def ctx(db_session):
    db = db_session
    discipline = Discipline.create(db, {"code": "GEN", "name": "Général"})
    math = Subject.create(db, {"code": "MATH", "code_nomenclature": "N_MATH", "short_name": "MATH", "name": "Mathématiques", "discipline_id": discipline.id, "is_specialty": True})
    svt = Subject.create(db, {"code": "SVT", "code_nomenclature": "N_SVT", "short_name": "SVT", "name": "SVT", "discipline_id": discipline.id, "is_specialty": True})
    school = School.create(db, {"uai": "1234567A", "name": "Lycée Test"})
    grade = RefGrade.create(db, {"name": "1ERE", "specialty_choice_limit": 3})
    mef = Mef.create(db, {"school_id": school.id, "code_national": "20010012111", "name": "1ERE GENERALE", "ref_grade_id": grade.id, "max_students_per_class": 35, "forecast_student_count": 64})
    divisions = []
    for code in ("1A", "1B"):
        division = Division.create(db, {"school_id": school.id, "code": code, "name": f"Classe {code}", "student_count": 30})
        MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 30})
        divisions.append(division)
    students = []
    for i, division in enumerate([divisions[0]] * 3 + [divisions[1]] * 2):
        student = Student.create(db, {"first_name": f"E{i}", "last_name": "X", "division_id": division.id, "mef_id": mef.id})
        StudentSpecialtyChoice.create(db, {"student_id": student.id, "subject_id": math.id, "rank": 1})
        if i < 3:
            StudentSpecialtyChoice.create(db, {"student_id": student.id, "subject_id": svt.id, "rank": 2})
        students.append(student)
    return {"db": db, "math": math, "svt": svt, "grade": grade, "mef": mef, "divisions": divisions, "students": students}


def _config(ctx, subject, **vals):
    return SpecialtyGroupConfig.create(ctx["db"], {"subject_id": subject.id, "ref_grade_id": ctx["grade"].id, **vals})


class TestComputedFields:
    def test_wishes_groups_and_need(self, ctx):
        config = _config(ctx, ctx["math"], max_students_per_group=2)
        assert config.wish_count == 5
        assert config.groups_needed == 3
        assert config.unserved_wish_count == 0
        # Pas de ligne de MEF : 4h en Première (trois vœux).
        assert config.group_weekly_duration_minutes == 240
        assert config.need_minutes == 3 * 240

    def test_cap_on_groups_leaves_wishes_unserved(self, ctx):
        config = _config(ctx, ctx["math"], max_students_per_group=2, max_groups_count=2)
        assert config.groups_needed == 2
        assert config.unserved_wish_count == 1

    def test_duration_comes_from_the_mef_line(self, ctx):
        MefService.create(ctx["db"], {"mef_id": ctx["mef"].id, "subject_id": ctx["math"].id, "generates_class_services": False, "weekly_duration_full_class_minutes": 300})
        config = _config(ctx, ctx["math"], max_students_per_group=5)
        assert config.group_weekly_duration_minutes == 300
        assert config.need_minutes == 300

    def test_groups_are_found_through_their_services(self, ctx):
        db = ctx["db"]
        line = MefService.create(db, {"mef_id": ctx["mef"].id, "subject_id": ctx["math"].id, "generates_class_services": False})
        group = Group.create(db, {"name": "1MATH1"})
        Service.create(db, {"mef_service_id": line.id, "group_id": group.id, "subject_id": ctx["math"].id, "discipline_id": ctx["math"].discipline_id})
        math_config = _config(ctx, ctx["math"], max_students_per_group=5)
        svt_config = _config(ctx, ctx["svt"], max_students_per_group=5)
        assert math_config.group_ids == [group.id]
        assert svt_config.group_ids == []
        assert svt_config.planned_group_sizes == ""


class TestAddRequestedSpecialties:
    def test_creates_missing_lines_with_the_default_setting(self, ctx):
        db = ctx["db"]
        SystemSetting.create(db, {"key": "SPECIALTY_GROUP_DEFAULT_MAX_STUDENTS", "value": "24"})
        _config(ctx, ctx["math"], max_students_per_group=30)

        result = SpecialtyGroupConfig.add_requested_specialties(db, ids=[])

        assert result == {"created_count": 1}
        svt_config = db.query(SpecialtyGroupConfig).filter(SpecialtyGroupConfig.subject_id == ctx["svt"].id).one()
        assert svt_config.max_students_per_group == 24
        # Relancer ne crée rien de plus.
        assert SpecialtyGroupConfig.add_requested_specialties(db, ids=[]) == {"created_count": 0}

    def test_default_is_35_without_setting(self, ctx):
        SpecialtyGroupConfig.add_requested_specialties(ctx["db"], ids=[])
        assert {c.max_students_per_group for c in ctx["db"].query(SpecialtyGroupConfig).all()} == {35}

    def test_action_is_offered_without_selection(self):
        action = next(a for a in SpecialtyGroupConfig.__actions__ if a["id"] == "add_requested_specialties")
        assert action["type"] == "bulk_api" and action["selection"] == "optional"


from backend.app.modules.timetable_preparation.wizards.specialty_group_creation import (  # noqa: E402
    WizardSpecialtyGroupCreation,
    create_specialty_groups,
)


def _services_of(db, line):
    return db.query(Service).filter(Service.mef_service_id == line.id).all()


class TestCreateGroups:
    def test_creates_empty_groups_with_planned_sizes_and_one_service_each(self, ctx):
        db = ctx["db"]
        config = _config(ctx, ctx["math"], max_students_per_group=2)

        result = create_specialty_groups(db, [config])

        assert result["created_groups"] == 3 and result["created_services"] == 3
        groups = db.query(Group).filter(Group.id.in_(config.group_ids)).order_by(Group.id).all()
        assert [g.student_count for g in groups] == [2, 2, 1]
        assert config.planned_group_sizes == "2 · 2 · 1"
        assert all(not g.class_parts for g in groups)
        line = db.query(MefService).filter(MefService.subject_id == ctx["math"].id).one()
        assert line.generates_class_services is False
        services = _services_of(db, line)
        assert sorted(s.group_id for s in services) == sorted(config.group_ids)
        assert all(s.mef_division_id is None for s in services)
        # Le besoin compte dans le TRMD par les services de groupe : 3 × 4h.
        assert sum(s.total_weekly_duration_minutes for s in services) == 3 * 240

    def test_existing_class_services_of_the_line_go_to_zero(self, ctx):
        db = ctx["db"]
        line = MefService.create(db, {"mef_id": ctx["mef"].id, "subject_id": ctx["math"].id, "weekly_duration_full_class_minutes": 240})
        assert len([s for s in _services_of(db, line) if s.mef_division_id]) == 2
        config = _config(ctx, ctx["math"], max_students_per_group=5)

        create_specialty_groups(db, [config])

        class_services = [s for s in _services_of(db, line) if s.mef_division_id]
        group_services = [s for s in _services_of(db, line) if s.group_id]
        assert len(class_services) == 2 and all(s.total_weekly_duration_minutes == 0 for s in class_services)
        assert len(group_services) == 1 and group_services[0].total_weekly_duration_minutes == 240

    def test_relaunch_replaces_groups_services_and_courses(self, ctx):
        from backend.app.modules.timetable_base.models.course import Course
        db = ctx["db"]
        config = _config(ctx, ctx["math"], max_students_per_group=2)
        create_specialty_groups(db, [config])
        first_ids = config.group_ids
        Course.create(db, {"subject_id": ctx["math"].id, "school_id": ctx["mef"].school_id, "duration_minutes": 60, "group_ids": [first_ids[0]]})

        preview = WizardSpecialtyGroupCreation(id=1).rpc_preview(db, config_ids=[config.id])
        row = preview["preview_rows"][0]
        assert (row["groups_to_create"], row["replaced_groups"], row["courses_removed"]) == (3, 3, 1)

        config.update(db, {"max_students_per_group": 5})
        create_specialty_groups(db, [config])

        # SQLite peut réutiliser un identifiant supprimé : on compte les groupes, pas leurs ids.
        assert len(config.group_ids) == 1
        assert db.query(Group).count() == 1
        line = db.query(MefService).filter(MefService.subject_id == ctx["math"].id).one()
        assert len(_services_of(db, line)) == 1
        assert db.query(Course).count() == 0

    def test_no_wish_creates_nothing_and_warns(self, ctx):
        db = ctx["db"]
        other = Subject.create(db, {"code": "SES", "code_nomenclature": "N_SES", "short_name": "SES", "name": "SES", "discipline_id": ctx["math"].discipline_id, "is_specialty": True})
        config = _config(ctx, other, max_students_per_group=10)
        preview = WizardSpecialtyGroupCreation(id=1).rpc_preview(db, config_ids=[config.id])
        assert "aucun vœu" in preview["warnings_html"]
        assert create_specialty_groups(db, [config])["created_groups"] == 0

    def test_action_opens_the_wizard_on_the_selection(self):
        action = next(a for a in SpecialtyGroupConfig.__actions__ if a["id"] == "create_specialty_groups")
        assert action["type"] == "bulk_wizard" and action["resourceKey"] == "wizard_specialty_group_creations"
