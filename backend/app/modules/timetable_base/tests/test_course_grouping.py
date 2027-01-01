"""
Actions groupées « Regrouper en un cours composé » et « Dissocier les cours composés » de la liste
des cours (Course.group_courses_bulk, Course.ungroup_courses_bulk) : la cinématique « bottom-up » de
la spec (des cours simples non placés deviennent les enfants d'un nouveau cours composé) et son
inverse.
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
from backend.app.modules.timetable_base.models.timeslot import Timeslot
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
        Subject.create(db, {"code": f"S{i}", "code_nomenclature": f"N{i}", "short_name": f"S{i}", "name": f"Matière {i}", "discipline_id": discipline.id})
        for i in range(2)
    ]
    teachers = [
        Teacher.create(db, {"code": f"T{i}", "last_name": f"Prof{i}", "first_name": "A", "school_id": school.id})
        for i in range(3)
    ]
    division = Division.create(db, {"code": "6A", "name": "6A", "school_id": school.id})
    return {"school": school, "subjects": subjects, "teachers": teachers, "division": division}


def _course(db, ctx, subject_index=0, teacher_index=0, duration=60, **extra):
    return Course.create(db, {
        "school_id": ctx["school"].id,
        "subject_id": ctx["subjects"][subject_index].id,
        "teacher_ids": [ctx["teachers"][teacher_index].id],
        "division_ids": [ctx["division"].id],
        "duration_minutes": duration,
        "week_type": "W",
        **extra,
    })


def test_les_deux_actions_sont_declarees_pour_la_liste():
    actions = {a["id"]: a for a in Course.__actions__}
    assert actions["group_courses_bulk"]["type"] == "bulk_api"
    assert actions["group_courses_bulk"]["condition"]["min_records"] == 2
    assert actions["ungroup_courses_bulk"]["type"] == "bulk_api"


def test_regrouper_cree_un_parent_et_rattache_les_cours(db, ctx):
    first = _course(db, ctx, subject_index=0, teacher_index=0, duration=60)
    second = _course(db, ctx, subject_index=1, teacher_index=1, duration=90)

    result = Course.group_courses_bulk(db, [first.id, second.id])

    parent = db.get(Course, result["parent_id"])
    assert parent.is_composed
    assert {c.id for c in parent.children} == {first.id, second.id}
    assert parent.duration_minutes == 90
    # Matières différentes : un pôle, sans matière propre.
    assert parent.subject_id is None
    assert {t.id for t in parent.teachers} == {ctx["teachers"][0].id, ctx["teachers"][1].id}
    assert parent.decomposition_status.value == "FULLY_VENTILATED"


def test_regrouper_garde_la_matiere_commune(db, ctx):
    first = _course(db, ctx, teacher_index=0)
    second = _course(db, ctx, teacher_index=1)
    parent = db.get(Course, Course.group_courses_bulk(db, [first.id, second.id])["parent_id"])
    assert parent.subject_id == ctx["subjects"][0].id


@pytest.mark.parametrize("cas", ["un_seul", "place", "enfant", "compose", "etablissements"])
def test_regrouper_refuse_sans_rien_creer(db, ctx, cas):
    first = _course(db, ctx, teacher_index=0)
    second = _course(db, ctx, teacher_index=1)
    ids = [first.id, second.id]
    if cas == "un_seul":
        ids = [first.id]
    elif cas == "place":
        timeslot = Timeslot.create(db, {"day_of_week": 1, "minutes_from_midnight": 480})
        second.update(db, {"timeslot_id": timeslot.id})
    elif cas == "enfant":
        third = _course(db, ctx, teacher_index=2)
        Course.group_courses_bulk(db, [second.id, third.id])
    elif cas == "compose":
        third = _course(db, ctx, teacher_index=2)
        ids = [first.id, Course.group_courses_bulk(db, [second.id, third.id])["parent_id"]]
    elif cas == "etablissements":
        other = School.create(db, {"uai": "7654321B", "name": "Lycée"})
        second.update(db, {"school_id": other.id})
    before = db.query(Course).count()

    with pytest.raises(ValueError):
        Course.group_courses_bulk(db, ids)

    assert db.query(Course).count() == before
    assert db.get(Course, first.id).parent_id is None


def test_dissocier_libere_les_enfants_et_supprime_le_parent(db, ctx):
    first = _course(db, ctx, teacher_index=0)
    second = _course(db, ctx, teacher_index=1)
    parent_id = Course.group_courses_bulk(db, [first.id, second.id])["parent_id"]

    # Un enfant coché avec son parent (vue arbre) est ignoré.
    result = Course.ungroup_courses_bulk(db, [parent_id, first.id])

    assert result == {"ungrouped_count": 1, "children_count": 2}
    assert db.get(Course, parent_id) is None
    for course_id in (first.id, second.id):
        course = db.get(Course, course_id)
        assert course is not None and course.parent_id is None and not course.is_composed


def test_dissocier_refuse_sans_cours_compose(db, ctx):
    first = _course(db, ctx)
    with pytest.raises(ValueError, match="aucun cours composé"):
        Course.ungroup_courses_bulk(db, [first.id])


def test_dissocier_un_cours_compose_place_garde_les_creneaux(db, ctx):
    """D5 (proposition_decomposition_cours.md, P6) : dissocier un cours placé laisse chaque séance,
    devenue un cours simple, à son créneau et à sa semaine."""
    other = Division.create(db, {"code": "6B", "name": "6B", "school_id": ctx["school"].id})
    first = _course(db, ctx, teacher_index=0)
    second = _course(db, ctx, teacher_index=1, division_ids=[other.id])
    parent_id = Course.group_courses_bulk(db, [first.id, second.id])["parent_id"]
    timeslot = Timeslot.create(db, {"day_of_week": 1, "minutes_from_midnight": 480})
    db.get(Course, parent_id).update(db, {"timeslot_id": timeslot.id})

    Course.ungroup_courses_bulk(db, [parent_id])

    assert db.get(Course, parent_id) is None
    for course_id in (first.id, second.id):
        course = db.get(Course, course_id)
        assert course.parent_id is None and course.timeslot_id == timeslot.id
        assert course.status.value == "PLACED"


def test_dissocier_un_cours_place_dont_les_seances_se_genent_est_refuse(db, ctx):
    """Deux séances de la même classe, ensemble dans un cours : séparées au même créneau, elles se
    chevaucheraient — la dissociation est refusée (le contrôle de conflit habituel)."""
    from backend.app.modules.timetable_base.models.course import PlacementConflictError
    first = _course(db, ctx, teacher_index=0)
    second = _course(db, ctx, teacher_index=1)
    parent_id = Course.group_courses_bulk(db, [first.id, second.id])["parent_id"]
    timeslot = Timeslot.create(db, {"day_of_week": 1, "minutes_from_midnight": 480})
    db.get(Course, parent_id).update(db, {"timeslot_id": timeslot.id})
    with pytest.raises(PlacementConflictError):
        Course.ungroup_courses_bulk(db, [parent_id])
