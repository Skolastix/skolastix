"""
Contraintes 2 à 2 d'une matière (Subject.subject_constraint_ids, module timetable_base) : champ
calculé, jamais stocké, qui liste les contraintes où la matière figure en A ou en B — pour les
afficher en lecture seule dans la fiche de la matière (onglet « Contraintes »), une contrainte
portant sur un couple de matières et se gérant dans son propre écran.
"""
import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.api.generic import make_pydantic_model
from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.timetable_base.models.constraint import SubjectToSubjectConstraint
from backend.tests.db_test_utils import make_test_engine

# code_nomenclature (module base_school_french) est obligatoire sur une matière.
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


def _subject(db, discipline, code):
    return _add(db, Subject(code=code, code_nomenclature=f"N_{code}", short_name=code, name=code, discipline_id=discipline.id))


def test_liste_les_contraintes_ou_la_matiere_est_a_ou_b(db):
    discipline = _add(db, Discipline(code="GEN", name="Général"))
    eps, maths, svt = (_subject(db, discipline, code) for code in ("EPS", "MATHS", "SVT"))
    a_eps = _add(db, SubjectToSubjectConstraint(target_subject_a_id=eps.id, target_subject_b_id=maths.id))
    eps_eps = _add(db, SubjectToSubjectConstraint(target_subject_a_id=eps.id, target_subject_b_id=eps.id))
    b_maths = _add(db, SubjectToSubjectConstraint(target_subject_a_id=svt.id, target_subject_b_id=maths.id))

    assert eps.subject_constraint_ids == [a_eps.id, eps_eps.id]   # en A, et en A et B à la fois (une seule fois)
    assert maths.subject_constraint_ids == [a_eps.id, b_maths.id]  # en B
    assert svt.subject_constraint_ids == [b_maths.id]


def test_matiere_sans_contrainte_ou_non_enregistree(db):
    discipline = _add(db, Discipline(code="GEN", name="Général"))
    assert _subject(db, discipline, "ART").subject_constraint_ids == []
    assert Subject(code="X", short_name="X", name="X").subject_constraint_ids == []


def test_publie_comme_liste_en_lecture_seule_de_contraintes():
    prop = make_pydantic_model(Subject, include_id=True).model_json_schema()["properties"]["subject_constraint_ids"]
    assert prop["resource"] == "subject_to_subject_constraints"
    assert prop["ui_type"] == "multiselect"
    assert prop["readOnly"] is True
