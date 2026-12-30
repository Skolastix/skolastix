"""
Nom d'un cours (Course.name) : calculé d'après ses ressources tant qu'il n'a pas été saisi
(has_custom_name, Course._resolve_name_vals), et, pour un cours composé sans matière, construit
d'après les matières de ses enfants au lieu de « Composé : Cours ».
"""
import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.models import SystemSetting
from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.course import Course
from backend.tests.db_test_utils import make_test_engine

# Matières avec code national (module base_school_french), comme test_composition_mode.py.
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


@pytest.fixture
def ctx(db):
    school = School.create(db, {"uai": "1234567A", "name": "Collège"})
    discipline = Discipline.create(db, {"code": "GEN", "name": "Général"})
    subjects = [
        Subject.create(db, {"code": code, "code_nomenclature": f"N{i}", "short_name": code, "name": name, "discipline_id": discipline.id})
        for i, (code, name) in enumerate([("FR", "Français"), ("HG", "Histoire-géographie")])
    ]
    teachers = [
        Teacher.create(db, {"code": f"T{i}", "last_name": name, "first_name": "A", "school_id": school.id})
        for i, name in enumerate(["Dupont", "Martin"])
    ]
    division = Division.create(db, {"code": "6A", "name": "6A", "school_id": school.id})
    return {"school": school, "subjects": subjects, "teachers": teachers, "division": division}


def _course(db, ctx, subject_index=0, teacher_index=0, **extra):
    return Course.create(db, {
        "school_id": ctx["school"].id,
        "subject_id": ctx["subjects"][subject_index].id,
        "teacher_ids": [ctx["teachers"][teacher_index].id],
        "division_ids": [ctx["division"].id],
        "duration_minutes": 60,
        "week_type": "W",
        **extra,
    })


def test_cours_compose_sans_matiere_nomme_d_apres_ses_enfants(db, ctx):
    first = _course(db, ctx, subject_index=0, teacher_index=0)
    second = _course(db, ctx, subject_index=1, teacher_index=1)
    parent = db.get(Course, Course.group_courses_bulk(db, [first.id, second.id])["parent_id"])
    assert parent.name == "Composé : Français / Histoire-géographie - 6A"
    assert parent.display_name == parent.name
    assert not parent.has_custom_name


def test_le_nom_du_pole_suit_la_matiere_de_ses_enfants(db, ctx):
    first = _course(db, ctx, subject_index=0, teacher_index=0)
    second = _course(db, ctx, subject_index=0, teacher_index=1)
    parent_id = Course.group_courses_bulk(db, [first.id, second.id])["parent_id"]
    parent = db.get(Course, parent_id)
    # Même matière : le parent la reprend, nom inchangé (« Composé : Matière »).
    assert parent.name == "Composé : Français"
    parent.update(db, {"subject_id": None})
    second.update(db, {"subject_id": ctx["subjects"][1].id})
    assert db.get(Course, parent_id).name == "Composé : Français / Histoire-géographie - 6A"


def test_un_nom_saisi_n_est_plus_recalcule(db, ctx):
    course = _course(db, ctx)
    course.update(db, {"name": "Pôle Sciences"})
    assert course.has_custom_name
    course.update(db, {"teacher_ids": [ctx["teachers"][1].id]})
    assert course.name == "Pôle Sciences"


def test_le_nom_renvoye_tel_quel_par_la_fiche_reste_calcule(db, ctx):
    course = _course(db, ctx)
    assert course.name == "Français - 6A - Dupont"
    # La fiche envoie tous ses champs : l'ancien nom accompagne le nouveau professeur.
    course.update(db, {"name": course.name, "teacher_ids": [ctx["teachers"][1].id]})
    assert not course.has_custom_name
    assert course.name == "Français - 6A - Martin"


def test_effacer_un_nom_saisi_revient_au_nom_calcule(db, ctx):
    course = _course(db, ctx)
    course.update(db, {"name": "Pôle Sciences"})
    course.update(db, {"name": ""})
    assert not course.has_custom_name
    assert course.name == "Français - 6A - Dupont"


def test_creation_avec_un_nom(db, ctx):
    named = _course(db, ctx, name="Atelier théâtre")
    assert named.has_custom_name and named.name == "Atelier théâtre"
    # Nom identique au nom calculé (import d'un export) : il reste calculé.
    same = _course(db, ctx, name="Français - 6A - Dupont")
    assert not same.has_custom_name


def test_un_nom_calcule_trop_long_est_tronque(db, ctx):
    long_name = Course._truncate_name("x" * 150)
    assert len(long_name) == 100 and long_name.endswith("…")
    assert Course._truncate_name("court") == "court"
