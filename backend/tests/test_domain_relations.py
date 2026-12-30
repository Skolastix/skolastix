"""
Domaine sur une liste multiple (architecture.md § 15.AO), côté serveur (`compile_domain`, qui valide
les filtres enregistrés et compile les domaines de droits) : nom publié de la collection, numéros
des enregistrements liés, « est vide », recherche par nom (`_rec_names_search`) et `any`.
"""
import json

import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.access_control import compile_domain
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


@pytest.fixture
def teachers(db):
    """Ada enseigne les maths et la physique, Alan l'informatique, Grace rien ; Alan est
    incompatible avec Ada."""
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.base_school.models.teacher import Teacher
    school_id = db.query(School).first().id
    disc = Discipline.create(db, {"code": "SCI", "name": "Sciences"}).id
    maths = Subject.create(db, {"code": "MATHS", "short_name": "MATHS", "code_nomenclature": "N1", "discipline_id": disc, "name": "Mathématiques"})
    physics = Subject.create(db, {"code": "PHYS", "short_name": "PHYS", "code_nomenclature": "N2", "discipline_id": disc, "name": "Physique"})
    computing = Subject.create(db, {"code": "INFO", "short_name": "INFO", "code_nomenclature": "N3", "discipline_id": disc, "name": "Informatique"})
    ada = Teacher.create(db, {"code": "T1", "first_name": "Ada", "last_name": "Lovelace", "school_id": school_id,
                              "subject_ids": [maths.id, physics.id]})
    alan = Teacher.create(db, {"code": "T2", "first_name": "Alan", "last_name": "Turing", "school_id": school_id,
                               "subject_ids": [computing.id], "incompatible_teacher_ids": [ada.id]})
    grace = Teacher.create(db, {"code": "T3", "first_name": "Grace", "last_name": "Hopper", "school_id": school_id})
    db.commit()
    return {"ada": ada, "alan": alan, "grace": grace, "maths": maths, "physics": physics, "computing": computing}


def _codes(db, domain):
    from backend.app.modules.base_school.models.teacher import Teacher
    clause = compile_domain(Teacher, json.dumps(domain), None)
    return sorted(t.code for t in db.query(Teacher).filter(clause))


class TestListeMultiple:
    def test_contient_l_un_de_et_aucun_de(self, db, teachers):
        ids = [teachers["maths"].id, teachers["computing"].id]
        assert _codes(db, [["subject_ids", "in", ids]]) == ["T1", "T2"]
        assert _codes(db, [["subject_ids", "not in", [teachers["maths"].id]]]) == ["T2", "T3"]

    def test_est_vide_et_n_est_pas_vide(self, db, teachers):
        assert _codes(db, [["subject_ids", "=", False]]) == ["T3"]
        assert _codes(db, [["subject_ids", "!=", False]]) == ["T1", "T2"]

    def test_cle_de_relation_ou_nom_publie(self, db, teachers):
        assert _codes(db, [["subjects", "in", [teachers["physics"].id]]]) == ["T1"]
        assert _codes(db, [["subject_ids.code", "=", "INFO"]]) == ["T2"]

    def test_recherche_par_nom_colonne_name(self, db, teachers):
        assert _codes(db, [["subject_ids", "ilike", "math"]]) == ["T1"]

    def test_recherche_par_nom_rec_names_search(self, db, teachers):
        # Enseignant : pas de colonne `name`, recherche dans nom, prénom, code.
        assert _codes(db, [["incompatible_teacher_ids", "ilike", "love"]]) == ["T2"]
        assert _codes(db, [["incompatible_teacher_ids", "ilike", "ada"]]) == ["T2"]

    def test_any_sous_domaine(self, db, teachers):
        assert _codes(db, [["subject_ids", "any", [["code", "in", ["PHYS", "INFO"]]]]]) == ["T1", "T2"]
        # Deux conditions sur le MÊME enregistrement lié : aucune matière n'est à la fois MATHS et PHYS.
        assert _codes(db, [["subject_ids", "any", ["&", ["code", "=", "MATHS"], ["name", "ilike", "phys"]]]]) == []
        # Imbriqué : un enseignant incompatible qui enseigne les maths.
        assert _codes(db, [["incompatible_teacher_ids", "any", [["subject_ids", "ilike", "math"]]]]) == ["T2"]

    def test_operateurs_refuses(self, db, teachers):
        from backend.app.modules.base_school.models.teacher import Teacher
        with pytest.raises(ValueError):
            compile_domain(Teacher, json.dumps([["subject_ids", ">", 1]]), None)
        with pytest.raises(ValueError):
            compile_domain(Teacher, json.dumps([["last_name", "any", []]]), None)


def test_recherche_par_nom_indisponible():
    from backend.app.core.access_control import _name_search_clause

    class _SansNom:
        __name__ = "SansNom"

        class __table__:
            columns = {}

    with pytest.raises(ValueError, match="recherche par nom"):
        _name_search_clause(_SansNom, "ilike", "x")


def test_filtre_enregistre_sur_liste_multiple_accepte(db, teachers):
    """La validation d'un filtre personnalisé accepte une liste multiple (refusée avant : le nom
    publié `subject_ids` n'était pas reconnu) et refuse toujours un chemin inconnu."""
    from backend.app.core.models.custom_filter import CustomFilter
    ok = CustomFilter(resource="teachers", domain=json.dumps([["subject_ids", "any", [["name", "ilike", "math"]]]]))
    ok._validate_domain(db)
    bad = CustomFilter(resource="teachers", domain=json.dumps([["subject_ids", "any", [["inconnu", "=", 1]]]]))
    with pytest.raises(ValueError, match="Domaine de filtre invalide"):
        bad._validate_domain(db)
