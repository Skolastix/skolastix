"""
Sites distants, lot 1 (spec.md BR-007, §8, §8b, §10, §15) : données et saisie.

- temps de trajet : une ligne par couple de sites, valable dans les deux sens, rangée dans l'ordre
  des identifiants quel que soit l'ordre de saisie ; moments de changement ;
- un seul site par groupe de salles (adoption, refus, report sur toutes les salles) ;
- maximums de changements de site, saisis dans les fiches enseignant et classe ;
- migration 1.9.0 de timetable_base (clé du mode d'évaluation des classes, ancien champ `Site`).
"""
import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.school import School
from backend.app.modules.timetable_base.models.classroom import Classroom
from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
from backend.app.modules.timetable_base.models.site import Site, SiteTravelTime
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        School.create(session, {"uai": "1234567A", "name": "Collège Test"})
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def sites(db):
    main = Site.create(db, {"code": "PRINC", "name": "Principal"})
    annex = Site.create(db, {"code": "ANNEXE", "name": "Annexe"})
    return main, annex


def _room(db, code, **vals):
    school = db.query(School).first()
    return Classroom.create(db, {"code": code, "name": f"Salle {code}", "school_id": school.id, **vals})


class TestTempsDeTrajet:
    def test_saisie_dans_l_autre_ordre_rangee_dans_l_ordre(self, db, sites):
        main, annex = sites
        travel = SiteTravelTime.create(db, {"from_site_id": annex.id, "to_site_id": main.id, "duration_minutes": 30})
        assert (travel.from_site_id, travel.to_site_id) == (main.id, annex.id)

    def test_moments_a_tout_moment_par_defaut(self, db, sites):
        main, annex = sites
        travel = SiteTravelTime.create(db, {"from_site_id": main.id, "to_site_id": annex.id})
        assert travel.teacher_change_moment == "anytime" and travel.division_change_moment == "anytime"
        travel.update(db, {"division_change_moment": "breaks"})
        assert travel.division_change_moment == "breaks"

    def test_moment_inconnu_refuse(self, db, sites):
        main, annex = sites
        with pytest.raises(ValueError):
            SiteTravelTime.create(db, {"from_site_id": main.id, "to_site_id": annex.id, "teacher_change_moment": "never"})

    def test_un_seul_site_refuse(self, db, sites):
        main, _ = sites
        with pytest.raises(ValueError, match="deux sites différents"):
            SiteTravelTime.create(db, {"from_site_id": main.id, "to_site_id": main.id})

    def test_une_seule_ligne_par_couple_dans_les_deux_sens(self, db, sites):
        main, annex = sites
        SiteTravelTime.create(db, {"from_site_id": main.id, "to_site_id": annex.id})
        with pytest.raises(ValueError, match="deux sens"):
            SiteTravelTime.create(db, {"from_site_id": annex.id, "to_site_id": main.id})

    def test_modification_d_un_site_rangee_dans_l_ordre(self, db, sites):
        main, annex = sites
        gym = Site.create(db, {"code": "GYM", "name": "Gymnase"})
        travel = SiteTravelTime.create(db, {"from_site_id": annex.id, "to_site_id": gym.id})
        travel.update(db, {"to_site_id": main.id})
        assert (travel.from_site_id, travel.to_site_id) == (main.id, annex.id)


class TestUnSeulSiteParGroupe:
    def test_une_salle_sans_site_prend_celui_du_groupe(self, db, sites):
        main, _ = sites
        group = _room(db, "GRP", site_id=main.id)
        room = _room(db, "S1", parent_classroom_id=group.id)
        assert room.site_id == main.id

    def test_une_salle_d_un_autre_site_est_refusee(self, db, sites):
        main, annex = sites
        group = _room(db, "GRP", site_id=main.id)
        room = _room(db, "S1", site_id=annex.id)
        with pytest.raises(ValueError, match="même site"):
            room.update(db, {"parent_classroom_id": group.id})

    def test_un_groupe_sans_site_refuse_une_salle_qui_en_a_un(self, db, sites):
        main, _ = sites
        group = _room(db, "GRP")
        with pytest.raises(ValueError, match="même site"):
            _room(db, "S1", site_id=main.id, parent_classroom_id=group.id)

    def test_le_site_d_un_groupe_s_applique_a_toutes_ses_salles(self, db, sites):
        main, annex = sites
        group = _room(db, "GRP", site_id=main.id)
        subgroup = _room(db, "SUB", parent_classroom_id=group.id)
        leaf = _room(db, "S1", parent_classroom_id=subgroup.id)
        group.update(db, {"site_id": annex.id})
        db.refresh(subgroup)
        db.refresh(leaf)
        assert subgroup.site_id == annex.id and leaf.site_id == annex.id

    def test_changer_le_site_d_une_salle_membre_est_refuse(self, db, sites):
        main, annex = sites
        group = _room(db, "GRP", site_id=main.id)
        room = _room(db, "S1", parent_classroom_id=group.id)
        with pytest.raises(ValueError, match="Changez le site du groupe"):
            room.update(db, {"site_id": annex.id})


class TestMaximumsDeChangementsDeSite:
    def test_publies_sur_les_fiches_enseignant_et_classe(self):
        from backend.app.core.api.generic import make_pydantic_model
        from backend.app.modules.base_school.models.division import Division
        from backend.app.modules.base_school.models.teacher import Teacher
        for model in (Teacher, Division):
            properties = make_pydantic_model(model, include_id=True).model_json_schema()["properties"]
            assert properties["max_site_changes_per_day"]["title"] == "Changements de site max par jour"
            assert properties["max_site_changes_per_week"]["title"] == "Changements de site max par semaine"
            assert {"type": "integer"} in properties["max_site_changes_per_day"]["anyOf"]

    def test_saisis_sur_la_fiche_ecrits_dans_la_contrainte(self, db):
        from backend.app.modules.base_school.models.division import Division
        from backend.app.modules.base_school.models.teacher import Teacher
        school = db.query(School).first()
        teacher = Teacher.create(db, {"code": "T1", "first_name": "Ada", "last_name": "Lovelace", "school_id": school.id})
        division = Division.create(db, {"code": "6A", "name": "6ème A", "school_id": school.id})
        assert teacher.max_site_changes_per_day is None and division.max_site_changes_per_week is None
        teacher.update(db, {"max_site_changes_per_day": 2, "max_site_changes_per_week": 6})
        division.update(db, {"max_site_changes_per_day": 1})
        teacher_rc = db.query(ResourceConstraint).filter_by(resource_type="Teacher", resource_id=teacher.id).one()
        division_rc = db.query(ResourceConstraint).filter_by(resource_type="Division", resource_id=division.id).one()
        assert (teacher_rc.max_site_changes_per_day, teacher_rc.max_site_changes_per_week) == (2, 6)
        assert (division_rc.max_site_changes_per_day, division_rc.max_site_changes_per_week) == (1, None)

    def test_l_ancien_champ_par_site_a_disparu(self):
        assert "max_travel_trips_per_day" not in ResourceConstraint.__table__.c


class TestMigration190:
    """timetable_base 1.9.0 : clé du mode d'évaluation des classes, ancien champ de type `Site`."""

    def _run(self, tmp_path, settings, with_new_key=False):
        from sqlalchemy import create_engine, inspect, text
        from sqlalchemy.orm import Session

        from backend.app.modules.timetable_base.migrations.v1_9_0.pre_sites import migrate

        engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}")
        with engine.begin() as c:
            c.execute(text('CREATE TABLE system_settings (id INTEGER PRIMARY KEY, key VARCHAR(49) NOT NULL UNIQUE, value TEXT NOT NULL)'))
            c.execute(text('CREATE TABLE resource_constraints (id INTEGER PRIMARY KEY, resource_type VARCHAR(30) NOT NULL, '
                           'resource_id INTEGER NOT NULL, max_travel_trips_per_day INTEGER)'))
            for key, value in settings.items():
                c.execute(text("INSERT INTO system_settings (key, value) VALUES (:k, :v)"), {"k": key, "v": value})
            c.execute(text("INSERT INTO resource_constraints (resource_type, resource_id, max_travel_trips_per_day) VALUES ('Site', 1, 2), ('Teacher', 1, NULL)"))
        with Session(engine) as db:
            migrate(db, "1.8.0")
            db.commit()
        with engine.begin() as c:
            columns = {col["name"] for col in inspect(c).get_columns("resource_constraints")}
            types = [row[0] for row in c.execute(text("SELECT resource_type FROM resource_constraints"))]
            result = dict(c.execute(text("SELECT key, value FROM system_settings")).all())
        engine.dispose()
        return result, columns, types

    def test_cle_renommee_valeur_conservee(self, tmp_path):
        settings, columns, types = self._run(tmp_path, {"HALF_BOARD_EVALUATION_MODE": "division", "HALF_BOARD_BALANCE": "true"})
        assert settings == {"CLASS_EVALUATION_MODE": "division", "HALF_BOARD_BALANCE": "true"}
        assert "max_travel_trips_per_day" not in columns
        assert types == ["Teacher"]

    def test_nouvelle_cle_deja_presente_l_ancienne_disparait(self, tmp_path):
        settings, _, _ = self._run(tmp_path, {"HALF_BOARD_EVALUATION_MODE": "division", "CLASS_EVALUATION_MODE": "students"})
        assert settings == {"CLASS_EVALUATION_MODE": "students"}
