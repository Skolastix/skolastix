"""
Sites distants, lot 2 (spec.md BR-007) : préparation des données du calcul, commune aux deux
moteurs (sites_collection.py) — site effectif d'un cours, segments par ressource (cours composés
compris), unités de classe dans les deux modes, maximums, pauses, et rien sans donnée déclenchante.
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
from backend.app.modules.timetable_base.models.classroom import Classroom
from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
from backend.app.modules.timetable_base.models.site import Site, SiteTravelTime
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.app.modules.timetable_solver.models.course_placement_common import gather_course_placement_data
from backend.app.modules.timetable_solver.models.sites_collection import (
    RESOURCE_STAFF,
    RESOURCE_TEACHER,
    RESOURCE_UNIT,
    SiteTravelData,
    travel_between,
)
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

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
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


class Scaffold:
    """
    Une classe 6A dédoublée en G1 / G2, deux enseignants ; sites Principal et Annexe ; salles S1
    (Principal), S2 (Annexe), groupe « Labos » (Annexe, deux salles) et une salle sans site.
    """

    def __init__(self, db):
        self.db = db
        self.school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
        discipline = Discipline.create(db, {"code": "GEN", "name": "Général"})
        self.subject = Subject.create(db, {"code": "MATH", "code_nomenclature": "N_MATH", "short_name": "MATH",
                                           "name": "MATH", "discipline_id": discipline.id})
        grade = RefGrade.create(db, {"name": "6EME"})
        self.mef = Mef.create(db, {"school_id": self.school.id, "code_national": "MEF_6", "name": "6e", "ref_grade_id": grade.id,
                                   "max_students_per_class": 30, "forecast_student_count": 30})
        self.division = Division.create(db, {"code": "6A", "name": "6A", "school_id": self.school.id, "student_count": 28})
        MefDivision.create(db, {"mef_id": self.mef.id, "division_id": self.division.id, "forecast_student_count": 30})
        partition = Partition.create(db, {"code": "6A-DEMI", "name": "Demi-classe", "division_id": self.division.id})
        self.g1 = ClassPart.create(db, {"partition_id": partition.id, "name": "G1"})
        self.g2 = ClassPart.create(db, {"partition_id": partition.id, "name": "G2"})
        self.t1 = Teacher.create(db, {"code": "T1", "first_name": "Prof", "last_name": "Un", "school_id": self.school.id})
        self.t2 = Teacher.create(db, {"code": "T2", "first_name": "Prof", "last_name": "Deux", "school_id": self.school.id})
        self.main = Site.create(db, {"code": "PRINC", "name": "Principal"})
        self.annex = Site.create(db, {"code": "ANNEXE", "name": "Annexe"})
        self.s1 = self._room("S1", site_id=self.main.id)
        self.s2 = self._room("S2", site_id=self.annex.id)
        self.labs = self._room("LABOS", site_id=self.annex.id)
        self._room("L1", parent_classroom_id=self.labs.id)
        self._room("L2", parent_classroom_id=self.labs.id)
        self.nosite = self._room("NS")
        db.commit()

    def _room(self, code, **vals):
        return Classroom.create(self.db, {"code": code, "name": code, "school_id": self.school.id, **vals})

    def course(self, rooms=(), **vals):
        data = {"subject_id": self.subject.id, "school_id": self.school.id, "duration_minutes": 60, **vals}
        course = Course.create(self.db, data)
        for room in rooms:
            CourseClassroomRequirement.create(self.db, {"course_id": course.id, "classroom_id": room.id, "quantity": 1})
        return course

    def travel(self, duration=30, **vals):
        return SiteTravelTime.create(self.db, {"from_site_id": self.main.id, "to_site_id": self.annex.id, "duration_minutes": duration, **vals})

    def students(self):
        for first_name, part in (("A", self.g1), ("B", self.g2)):
            student = Student.create(self.db, {"first_name": first_name, "last_name": "Test", "division_id": self.division.id, "mef_id": self.mef.id})
            StudentClassPartLink.create(self.db, {"student_id": student.id, "class_part_id": part.id, "begin_date": date(2026, 9, 1)})

    def problem(self):
        self.db.commit()
        return gather_course_placement_data(self.db)


@pytest.fixture
def ctx(db):
    return Scaffold(db)


def _segments(problem, course_id, kind=None):
    course = next(c for c in problem.courses if c.id == course_id)
    return [s for s in course.site_segments if kind is None or s.resource_kind == kind]


class TestDeclenchement:
    def test_sans_donnee_de_site_rien_n_est_produit(self, ctx):
        course = ctx.course(rooms=[ctx.s1], teacher_ids=[ctx.t1.id])
        problem = ctx.problem()
        assert problem.sites_active is False
        assert _segments(problem, course.id) == [] and problem.site_travels == [] and problem.site_units == []

    def test_une_ligne_de_trajet_de_duree_nulle_a_tout_moment_ne_declenche_rien(self, ctx):
        ctx.travel(duration=0)
        assert ctx.problem().sites_active is False

    def test_un_changement_aux_pauses_declenche(self, ctx):
        ctx.travel(duration=0, division_change_moment="breaks")
        problem = ctx.problem()
        assert problem.sites_active is True
        assert problem.site_travels == [SiteTravelData(ctx.main.id, ctx.annex.id, 0, False, True)]

    def test_un_maximum_seul_declenche(self, ctx):
        ResourceConstraint.create(ctx.db, {"resource_type": "Teacher", "resource_id": ctx.t1.id, "max_site_changes_per_day": 1})
        problem = ctx.problem()
        assert problem.sites_active is True
        assert [(m.teacher_id, m.max_changes_per_day, m.max_changes_per_week) for m in problem.site_teacher_max_changes] == [(ctx.t1.id, 1, None)]


class TestSiteEffectif:
    def test_salle_groupe_et_cas_inconnus(self, ctx):
        ctx.travel()
        by_room = ctx.course(rooms=[ctx.s1], teacher_ids=[ctx.t1.id])
        by_group = ctx.course(rooms=[ctx.labs], teacher_ids=[ctx.t1.id])
        no_room = ctx.course(teacher_ids=[ctx.t1.id])
        two_sites = ctx.course(rooms=[ctx.s1, ctx.s2], teacher_ids=[ctx.t1.id])
        no_site = ctx.course(rooms=[ctx.nosite], teacher_ids=[ctx.t1.id])
        problem = ctx.problem()
        site = lambda course: _segments(problem, course.id, RESOURCE_TEACHER)[0].site_id
        assert site(by_room) == ctx.main.id
        assert site(by_group) == ctx.annex.id
        assert site(no_room) is None and site(two_sites) is None and site(no_site) is None
        assert problem.site_unknown_course_ids == sorted([no_room.id, two_sites.id, no_site.id])

    def test_segment_d_un_cours_simple(self, ctx):
        ctx.travel()
        course = ctx.course(rooms=[ctx.s2], teacher_ids=[ctx.t1.id], duration_minutes=90)
        (seg,) = _segments(ctx.problem(), course.id, RESOURCE_TEACHER)
        assert (seg.resource_id, seg.offset_minutes, seg.duration_minutes, seg.site_id) == (ctx.t1.id, 0, 90, ctx.annex.id)


class TestCoursCompose:
    def _composed(self, ctx):
        parent = ctx.course(division_ids=[ctx.division.id], duration_minutes=90)
        child1 = ctx.course(rooms=[ctx.s1], parent_id=parent.id, teacher_ids=[ctx.t1.id], class_part_ids=[ctx.g1.id], duration_minutes=60)
        child2 = ctx.course(rooms=[ctx.s2], parent_id=parent.id, teacher_ids=[ctx.t2.id], class_part_ids=[ctx.g2.id], duration_minutes=60)
        child2._via_crud_mixin_update = True
        child2.parent_timeslot_offset = 1  # un créneau (30 minutes) après le début du parent
        ctx.db.flush()
        return parent, child1, child2

    def test_chaque_enseignant_sur_le_site_de_son_cours_enfant(self, ctx):
        ctx.travel()
        parent, _, _ = self._composed(ctx)
        teachers = {s.resource_id: (s.offset_minutes, s.duration_minutes, s.site_id) for s in _segments(ctx.problem(), parent.id, RESOURCE_TEACHER)}
        assert teachers == {ctx.t1.id: (0, 60, ctx.main.id), ctx.t2.id: (30, 60, ctx.annex.id)}

    def test_par_classe_la_classe_entiere_est_sur_les_deux_sites(self, ctx):
        ctx.travel()
        parent, _, _ = self._composed(ctx)
        problem = ctx.problem()
        assert [(u.division_id, u.name) for u in problem.site_units] == [(ctx.division.id, "6A")]
        unit_sites = sorted((s.offset_minutes, s.site_id) for s in _segments(problem, parent.id, RESOURCE_UNIT))
        assert unit_sites == [(0, ctx.main.id), (30, ctx.annex.id)]

    def test_par_eleves_chaque_profil_sur_le_site_de_son_groupe(self, ctx):
        ctx.travel()
        parent, _, _ = self._composed(ctx)
        ctx.students()
        problem = ctx.problem()
        assert len(problem.site_units) == 2
        by_unit = {}
        for seg in _segments(problem, parent.id, RESOURCE_UNIT):
            by_unit.setdefault(seg.resource_id, []).append((seg.offset_minutes, seg.site_id))
        assert sorted(by_unit.values()) == [[(0, ctx.main.id)], [(30, ctx.annex.id)]]


class TestUnitesEtMaximums:
    def test_maximum_de_la_classe_reporte_sur_ses_unites(self, ctx):
        ctx.travel()
        ResourceConstraint.create(ctx.db, {"resource_type": "Division", "resource_id": ctx.division.id,
                                           "max_site_changes_per_day": 2, "max_site_changes_per_week": 5})
        ctx.course(rooms=[ctx.s1], class_part_ids=[ctx.g1.id])
        ctx.students()
        problem = ctx.problem()
        assert problem.site_units and all((u.max_changes_per_day, u.max_changes_per_week) == (2, 5) for u in problem.site_units)

    def test_personnel_evalue_comme_un_enseignant(self, ctx):
        from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
        ctx.travel()
        staff = NonTeachingStaff.create(ctx.db, {"first_name": "Vie", "last_name": "Scolaire", "role": "CPE", "school_id": ctx.school.id})
        course = ctx.course(rooms=[ctx.s1], non_teaching_staff_ids=[staff.id])
        (seg,) = _segments(ctx.problem(), course.id, RESOURCE_STAFF)
        assert (seg.resource_id, seg.site_id) == (staff.id, ctx.main.id)


class TestPausesEtTrajets:
    def test_pauses_recreations_et_cesure_de_midi(self, ctx):
        ctx.travel()
        for minutes in (480, 600, 840):
            Timeslot.create(ctx.db, {"day_of_week": 1, "minutes_from_midnight": minutes})
        SystemSetting.create(ctx.db, {"key": "HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT", "value": "600"})
        problem = ctx.problem()
        noon = problem.timeslots[0].noon_boundary_minutes
        assert problem.site_pause_minutes == sorted({600, noon})
        assert problem.site_step_minutes == 30

    def test_trajet_dans_les_deux_sens_et_sans_ligne(self):
        travels = [SiteTravelData(1, 2, 30, True, False)]
        assert travel_between(travels, 2, 1).duration_minutes == 30
        assert travel_between(travels, 1, 3) == SiteTravelData(1, 3, 0, False, False)
