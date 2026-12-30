"""
Contraintes d'un cours (Course.course_constraint_ids, module timetable_base) : champ calculé, jamais
stocké, qui liste les contraintes entre cours où figure le cours — pour les afficher en lecture seule
dans la fiche du cours (onglet « Contraintes »), une contrainte reliant plusieurs cours et se gérant
dans son propre écran (« Cours › Contraintes »), comme les contraintes 2 à 2 des matières.
"""
import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.api.generic import make_pydantic_model
from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.school import School
from backend.app.modules.timetable_base.models.constraint import CourseToCourseConstraint
from backend.app.modules.timetable_base.models.course import Course
from backend.tests.db_test_utils import make_test_engine

# Données de départ propres au module français (`School.uai`, ajouté par base_school_french) :
# fichier ignoré dans la passe « sans module » (architecture.md § 28.D).
pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def _add(db, obj):
    obj._via_crud_mixin_create = True
    db.add(obj)
    db.flush()
    return obj


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _courses(db, *names):
    school = _add(db, School(uai="1234567A", name="Collège Test"))
    return [_add(db, Course(name=name, duration_minutes=60, school_id=school.id)) for name in names]


def _constraint(db, courses, ctype="ORDER"):
    return _add(db, CourseToCourseConstraint(type=ctype, scope=None, courses=courses))


def test_liste_les_contraintes_ou_figure_le_cours(db):
    a, b, c = _courses(db, "A", "B", "C")
    a_avant_b = _constraint(db, [a, b])
    b_et_c = _constraint(db, [c, b], "FORBID_CONSECUTIVE")

    assert a.course_constraint_ids == [a_avant_b.id]
    assert b.course_constraint_ids == [a_avant_b.id, b_et_c.id]
    assert c.course_constraint_ids == [b_et_c.id]


def test_cours_sans_contrainte_ou_non_enregistre(db):
    (seul,) = _courses(db, "Seul")
    assert seul.course_constraint_ids == []
    assert Course(name="Nouveau").course_constraint_ids == []


def test_publie_comme_liste_en_lecture_seule_de_contraintes():
    prop = make_pydantic_model(Course, include_id=True).model_json_schema()["properties"]["course_constraint_ids"]
    assert prop["resource"] == "course_to_course_constraints"
    assert prop["ui_type"] == "multiselect"
    assert prop["readOnly"] is True


def test_nom_affiche_libelle_sinon_nature_de_la_contrainte():
    # Sans champ `name`, le nom affiché par défaut retombait sur le seul numéro (onglet de la fiche,
    # sélecteurs) : le libellé saisi d'abord, sinon la nature de la contrainte.
    assert CourseToCourseConstraint(label="Maths avant EPS", type="ORDER").display_name == "Maths avant EPS"
    assert CourseToCourseConstraint(type="FORBID_CONSECUTIVE").display_name == "Interdire qu'ils soient consécutifs"
