"""
Noms d'usage (architecture.md § 15.AN) : un modèle sans champ `name` ne s'affiche plus par son
numéro. Repli générique du socle (noms des enregistrements obligatoirement rattachés) et noms
calculés des modèles où ce repli ne suffit pas.
"""
import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.models import SystemSetting
from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.school import School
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
        School.create(session, {"uai": "1234567A", "name": "Collège Test"})
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _teacher(db):
    from backend.app.modules.base_school.models.teacher import Teacher
    return Teacher.create(db, {"code": "T1", "first_name": "Ada", "last_name": "Lovelace", "school_id": db.query(School).first().id})


class TestRepliGenerique:
    def test_noms_des_enregistrements_rattaches(self, db):
        from backend.app.modules.timetable_base.models.site import Site, SiteTravelTime
        a = Site.create(db, {"code": "P", "name": "Principal"})
        b = Site.create(db, {"code": "A", "name": "Annexe"})
        travel = SiteTravelTime.create(db, {"from_site_id": a.id, "to_site_id": b.id})
        assert travel.display_name == "Principal — Annexe"

    def test_discipline_d_un_enseignant(self, db):
        from backend.app.modules.base_school.models.discipline import Discipline
        from backend.app.modules.base_school.models.teacher import TeacherDiscipline
        teacher = _teacher(db)
        discipline = Discipline.create(db, {"code": "MATH", "name": "Mathématiques"})
        line = TeacherDiscipline.create(db, {"teacher_id": teacher.id, "discipline_id": discipline.id})
        assert line.display_name == f"{teacher.display_name} — Mathématiques"

    def test_relations_retenues_obligatoires_hors_tracabilite(self):
        from backend.app.modules.base_school.models.teacher import TeacherDiscipline
        assert TeacherDiscipline._required_relation_keys() == ["teacher", "discipline"]

    def test_un_nom_repete_n_apparait_qu_une_fois(self):
        from backend.app.modules.base_school.models.ref_grade import RefGrade
        from backend.app.modules.base_school.models.subject import Subject
        from backend.app.modules.timetable_preparation.models.specialty_group_config import SpecialtyGroupConfig
        config = SpecialtyGroupConfig(subject=Subject(name="Latin"), ref_grade=RefGrade(name="Latin"))
        assert config.display_name == "Latin"


class TestNomsCalcules:
    def test_parametre_systeme_par_son_libelle(self, db):
        setting = db.query(SystemSetting).filter_by(key="STANDARD_TIMESLOT_DURATION").one()
        assert setting.display_name not in ("", str(setting.id), "STANDARD_TIMESLOT_DURATION")

    def test_contrainte_et_voeu_de_ressource_par_la_ressource(self, db):
        from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
        from backend.app.modules.timetable_base.models.preference import ResourcePreference
        from backend.app.modules.timetable_base.models.timeslot import Timeslot
        table = Base.metadata.tables["grid_day_settings"]
        for day in range(1, 8):
            db.execute(table.insert().values(day_of_week=day, hour_day_start_minutes_after_midnight=480, hour_day_end_minutes_after_midnight=1080))
        teacher = _teacher(db)
        constraint = db.query(ResourceConstraint).filter_by(resource_type="Teacher", resource_id=teacher.id).first() or ResourceConstraint.create(
            db, {"resource_type": "Teacher", "resource_id": teacher.id})
        assert constraint.display_name == f"Contraintes de {teacher.display_name}"
        slot = Timeslot.create(db, {"day_of_week": 3, "minutes_from_midnight": 480})
        preference = ResourcePreference.create(db, {"resource_type": "Teacher", "resource_id": teacher.id, "timeslot_id": slot.id, "preference_level": "Unsuited"})
        assert preference.display_name == f"{teacher.display_name} — {slot.display_name}"

    def test_service_et_service_mef_par_matiere_et_public(self):
        from backend.app.modules.base_school.models.division import Division
        from backend.app.modules.base_school.models.group import Group
        from backend.app.modules.base_school.models.mef import Mef, MefDivision, MefService
        from backend.app.modules.base_school.models.service import Service
        from backend.app.modules.base_school.models.subject import Subject
        maths = Subject(name="Mathématiques")
        mef = Mef(name="6EME GENERALE")
        assert MefService(subject=maths, mef=mef).display_name == "Mathématiques — 6EME GENERALE"
        division = Division(name="6A")
        assert Service(subject=maths, mef_division=MefDivision(division=division, mef=mef)).display_name == "Mathématiques — 6A"
        assert Service(subject=maths, group=Group(name="6AG1")).display_name == "Mathématiques — 6AG1"

    def test_correspondance_d_import_par_le_titre_de_l_ecran(self):
        from backend.app.core.models.data_import_mapping import DataImportMapping
        assert DataImportMapping(id=3, resource="teachers").display_name == "Import : Enseignants"

    def test_ponderation_d_un_enseignant_sur_un_cours(self):
        from backend.app.modules.base_school.models.teacher import Teacher
        from backend.app.modules.timetable_base.models.course import Course
        from backend.app.modules.timetable_preparation.models.course_teacher import CourseTeacherWeighting
        from backend.app.modules.timetable_preparation.models.ref_weighting_coefficient import RefWeightingCoefficient
        weighting = CourseTeacherWeighting(
            teacher=Teacher(first_name="Ada", last_name="Lovelace"), course=Course(name="Maths 6A"),
            weighting_coefficient_ref=RefWeightingCoefficient(weighting_coefficient=1.1),
        )
        assert weighting.display_name.startswith(weighting.teacher.display_name + " — Maths 6A (pondération ")
