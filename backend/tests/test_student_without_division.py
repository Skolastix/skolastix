"""
Élève sans classe (spec.md §6ter, « Élève sans classe ») : la classe d'un élève est facultative, son
MEF reste obligatoire ; changer ou vider sa classe clôt ses rattachements aux parties de l'ancienne
classe ; supprimer une classe rend ses élèves « sans classe » au lieu de les supprimer.
"""
from datetime import date, timedelta

import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.models import SystemSetting
from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.group import ClassPart, Partition
from backend.app.modules.base_school.models.mef import Mef, MefDivision
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.student import Student, StudentClassPartLink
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
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _scaffold(db):
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    grade = RefGrade.create(db, {"name": "6EME"})
    mef = Mef.create(db, {
        "school_id": school.id, "code_national": "MEF_6", "name": "6e", "ref_grade_id": grade.id,
        "max_students_per_class": 30, "forecast_student_count": 60,
    })
    other_mef = Mef.create(db, {
        "school_id": school.id, "code_national": "MEF_5", "name": "5e", "ref_grade_id": grade.id,
        "max_students_per_class": 30, "forecast_student_count": 30,
    })
    six_a = Division.create(db, {"code": "6A", "name": "6e A", "school_id": school.id})
    six_b = Division.create(db, {"code": "6B", "name": "6e B", "school_id": school.id})
    for division in (six_a, six_b):
        MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 30})
    partition = Partition.create(db, {"code": "6A-LV", "name": "Langues", "division_id": six_a.id})
    german = ClassPart.create(db, {"partition_id": partition.id, "name": "Allemand"})
    return {"mef": mef, "other_mef": other_mef, "six_a": six_a, "six_b": six_b, "german": german}


class TestCreation:
    def test_eleve_sans_classe_accepte(self, db):
        ctx = _scaffold(db)
        student = Student.create(db, {"first_name": "Léa", "last_name": "Martin", "mef_id": ctx["mef"].id})
        assert student.division_id is None

    def test_le_mef_reste_obligatoire(self, db):
        _scaffold(db)
        with pytest.raises(Exception):
            Student.create(db, {"first_name": "Léa", "last_name": "Martin"})

    def test_sans_classe_aucune_coherence_mef_classe_exigee(self, db):
        """Le MEF « 5e » n'est lié à aucune classe : sans classe, l'élève est accepté."""
        ctx = _scaffold(db)
        student = Student.create(db, {"first_name": "Léa", "last_name": "Martin", "mef_id": ctx["other_mef"].id})
        assert student.id

    def test_avec_classe_la_coherence_mef_classe_reste_verifiee(self, db):
        ctx = _scaffold(db)
        with pytest.raises(ValueError, match="MEF"):
            Student.create(db, {
                "first_name": "Léa", "last_name": "Martin", "mef_id": ctx["other_mef"].id, "division_id": ctx["six_a"].id,
            })

    def test_affecter_une_classe_plus_tard(self, db):
        ctx = _scaffold(db)
        student = Student.create(db, {"first_name": "Léa", "last_name": "Martin", "mef_id": ctx["mef"].id})
        student.update(db, {"division_id": ctx["six_a"].id})
        assert student.division_id == ctx["six_a"].id


class TestChangementDeClasse:
    def _student_in_german(self, db, ctx, begin):
        student = Student.create(db, {
            "first_name": "Léa", "last_name": "Martin", "mef_id": ctx["mef"].id, "division_id": ctx["six_a"].id,
        })
        link = StudentClassPartLink.create(db, {
            "student_id": student.id, "class_part_id": ctx["german"].id, "begin_date": begin,
        })
        return student, link

    def test_changer_de_classe_clot_le_lien_commence(self, db):
        ctx = _scaffold(db)
        student, link = self._student_in_german(db, ctx, date.today() - timedelta(days=30))
        student.update(db, {"division_id": ctx["six_b"].id})
        db.refresh(link)
        assert link.end_date == date.today() - timedelta(days=1)
        assert student.class_parts == []

    def test_changer_de_classe_supprime_le_lien_pas_encore_commence(self, db):
        ctx = _scaffold(db)
        student, link = self._student_in_german(db, ctx, date.today() + timedelta(days=10))
        link_id = link.id
        student.update(db, {"division_id": ctx["six_b"].id})
        db.expire_all()
        assert db.get(StudentClassPartLink, link_id) is None

    def test_changer_de_classe_garde_les_liens_de_la_nouvelle_classe(self, db):
        """Fiche de l'élève : nouvelle classe et nouvelle partie de classe dans le même
        enregistrement. Seuls les liens vers une AUTRE classe prennent fin. Jusqu'au 2026-12-31, le
        filtre comparait `ClassPart.division_id`, un champ lié (propriété Python) : la comparaison
        valait `True` (`WHERE true`) et le lien tout juste ajouté était supprimé."""
        ctx = _scaffold(db)
        student, german_link = self._student_in_german(db, ctx, date.today() - timedelta(days=30))
        partition_b = Partition.create(db, {"code": "6B-LV", "name": "Langues", "division_id": ctx["six_b"].id})
        spanish_b = ClassPart.create(db, {"partition_id": partition_b.id, "name": "Espagnol"})

        student.update(db, {"division_id": ctx["six_b"].id, "class_part_link_ids": [
            {"id": german_link.id},
            {"class_part_id": spanish_b.id, "begin_date": date.today()},
        ]})
        db.expire_all()

        assert db.get(StudentClassPartLink, german_link.id).end_date == date.today() - timedelta(days=1)
        assert [part.id for part in db.get(Student, student.id).class_parts] == [spanish_b.id]

    def test_vider_la_classe_clot_aussi_les_liens(self, db):
        ctx = _scaffold(db)
        student, link = self._student_in_german(db, ctx, date.today() - timedelta(days=30))
        student.update(db, {"division_id": None})
        db.refresh(link)
        assert link.end_date is not None
        assert student.division_id is None

    def test_rester_dans_sa_classe_ne_touche_pas_aux_liens(self, db):
        ctx = _scaffold(db)
        student, link = self._student_in_german(db, ctx, date.today() - timedelta(days=30))
        student.update(db, {"last_name": "Dupont"})
        db.refresh(link)
        assert link.end_date is None


class TestSuppressionDeClasse:
    def test_supprimer_une_classe_rend_ses_eleves_sans_classe(self, db):
        ctx = _scaffold(db)
        student = Student.create(db, {
            "first_name": "Léa", "last_name": "Martin", "mef_id": ctx["mef"].id, "division_id": ctx["six_b"].id,
        })
        ctx["six_b"].delete(db)
        db.expire_all()
        survivor = db.get(Student, student.id)
        assert survivor is not None
        assert survivor.division_id is None


class TestLecturesSansClasse:
    """Lot A2 : les lectures qui supposaient une classe ignorent ou rattachent l'élève sans classe."""

    def test_le_filtre_sans_classe_est_declare(self):
        import json
        from pathlib import Path
        ui = Path(__file__).resolve().parents[1] / "app" / "modules" / "base_school" / "ui.json"
        assert '"name": "Sans classe"' in ui.read_text(encoding="utf-8")
        json.loads(ui.read_text(encoding="utf-8"))

    def test_aucun_cours_structurel_pour_un_eleve_sans_classe(self, db):
        pytest.importorskip("backend.app.modules.timetable_base.models.student_timetable")
        from backend.app.modules.timetable_base.models.student_timetable import structural_courses
        ctx = _scaffold(db)
        student = Student.create(db, {"first_name": "Léa", "last_name": "Martin", "mef_id": ctx["mef"].id})
        assert structural_courses(db, student, date.today()) == []

    @pytest.mark.requires_modules("timetable_solver")
    def test_profils_du_tableau_de_bord_sans_eleve_sans_classe(self, db):
        from backend.app.modules.timetable_solver.models.timetable_quality import student_profiles
        ctx = _scaffold(db)
        Student.create(db, {"first_name": "Léa", "last_name": "Martin", "mef_id": ctx["mef"].id})
        Student.create(db, {"first_name": "Tom", "last_name": "Petit", "mef_id": ctx["mef"].id, "division_id": ctx["six_a"].id})
        profiles = student_profiles(db)
        assert [p["division_id"] for p in profiles] == [ctx["six_a"].id]
        assert sum(p["student_count"] for p in profiles) == 1

    def test_export_siecle_rattache_l_eleve_sans_classe_par_son_mef(self, db):
        from backend.app.modules.base_school_french.models.eleves_export import eligible_and_excluded_students
        ctx = _scaffold(db)
        school = db.get(School, ctx["mef"].school_id)
        student = Student.create(db, {
            "first_name": "Léa", "last_name": "Martin", "mef_id": ctx["mef"].id,
            "siecle_id": "10001", "birth_date": date(2015, 4, 15),
        })
        eligibles, exclus = eligible_and_excluded_students(db, school)
        assert [(s.id, n) for s, n in eligibles] == [(student.id, 0)]
        assert exclus == []
