"""
Résumé d'une base pour le sélecteur de base (core/database_summary.py) et routes qui l'exposent :
`GET /api/instance/my-databases` (liste enrichie) et le nom de la base dans la console
d'administration (voir spec.md, « Choisir sa base »).
"""
import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from backend.app.core import database_summary as summary_module
from backend.app.core.api import instance_endpoints
from backend.app.core.database_summary import (
    DATABASE_LABEL,
    DATABASE_LABEL_MAX_LENGTH,
    read_database_label,
    set_database_label,
    summarize_database,
)
from backend.app.core.instance_session import InstanceSession
from backend.app.core.models.base import Base
from backend.tests.db_test_utils import make_test_engine

# Données de départ propres au module français (`School.uai`, ajouté par base_school_french) :
# fichier ignoré dans la passe « sans module » (architecture.md § 28.D).
pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def _seed(db, *, label="Emploi du temps", year="2026"):
    db.execute(text("INSERT INTO schools (id, name, uai) VALUES (1, 'Collège Jean Jaurès', '0750001A'), (2, 'Lycée Jean Jaurès', '0750002B')"))
    db.execute(text("INSERT INTO system_settings (key, value) VALUES ('SCHOOL_YEAR', :year)"), {"year": year})
    set_database_label(db, label)
    db.commit()


class TestSummarizeDatabase:
    def test_reads_the_label_the_schools_with_their_uai_and_the_school_year(self, db_session):
        _seed(db_session)

        summary = summarize_database(db_session, "college-a")

        assert summary["slug"] == "college-a"
        assert summary["label"] == "Emploi du temps"
        assert summary["school_year"] == "2026"
        assert [(s["name"], s["uai"]) for s in summary["schools"]] == [
            ("Collège Jean Jaurès", "0750001A"), ("Lycée Jean Jaurès", "0750002B"),
        ]

    def test_an_empty_database_gives_an_empty_summary(self, db_session):
        assert summarize_database(db_session, "vide") == {"slug": "vide", "label": None, "schools": [], "school_year": None}

    def test_an_inactive_module_adds_nothing(self, db_session, monkeypatch):
        _seed(db_session)
        monkeypatch.setattr("backend.app.core.modules.activation.inactive_modules", lambda db: frozenset({"base_school_french"}))

        summary = summarize_database(db_session, "college-a")

        assert summary["schools"] and all("uai" not in school for school in summary["schools"])

    def test_a_failing_module_does_not_hide_what_the_others_read(self, db_session, monkeypatch):
        """Base pas encore mise à niveau, par exemple : le sélecteur affiche quand même la base."""
        _seed(db_session)

        def broken(db, summary):
            db.execute(text("SELECT missing_column FROM schools"))

        monkeypatch.setattr(summary_module, "_PROVIDERS", [("broken", broken), *summary_module._PROVIDERS])

        summary = summarize_database(db_session, "college-a")

        assert summary["label"] == "Emploi du temps"
        assert summary["school_year"] == "2026"


class TestDatabaseLabel:
    def test_the_label_is_trimmed_and_capped(self, db_session):
        set_database_label(db_session, "  " + "x" * (DATABASE_LABEL_MAX_LENGTH + 10) + "  ")

        assert read_database_label(db_session) == "x" * DATABASE_LABEL_MAX_LENGTH

    def test_an_empty_label_removes_the_setting(self, db_session):
        set_database_label(db_session, "Essai")
        set_database_label(db_session, "   ")

        assert read_database_label(db_session) is None
        assert db_session.execute(text("SELECT COUNT(*) FROM system_settings WHERE key = :k"), {"k": DATABASE_LABEL}).scalar() == 0

    def test_the_setting_is_declared_read_only(self):
        from backend.app.core.models.system_setting import declared_settings

        declaration = next(d for d in declared_settings() if d.key == DATABASE_LABEL)
        assert declaration.read_only is True


class TestMyDatabasesRoute:
    def _wire(self, monkeypatch, slugs):
        monkeypatch.setattr(instance_endpoints, "databases_for_identity", lambda session: slugs)
        monkeypatch.setattr("backend.app.core.db_registry.sessionmaker_for", lambda slug: TestSessionLocal)

    def test_a_local_identity_gets_its_single_database_and_is_flagged(self, db_session, monkeypatch):
        _seed(db_session)
        self._wire(monkeypatch, ["college-a"])
        session = InstanceSession(provider_key="local", subject="a@example.fr", db_slug="college-a")

        result = instance_endpoints.list_my_databases(session=session)

        assert result["local_identity"] is True
        assert result["databases"] == [{
            "slug": "college-a", "label": "Emploi du temps", "school_year": "2026",
            "schools": [{"name": "Collège Jean Jaurès", "uai": "0750001A"}, {"name": "Lycée Jean Jaurès", "uai": "0750002B"}],
        }]

    def test_a_federated_identity_is_not_flagged_as_local(self, db_session, monkeypatch):
        _seed(db_session)
        self._wire(monkeypatch, ["college-a"])

        result = instance_endpoints.list_my_databases(session=InstanceSession(provider_key="educonnect", subject="sub-1"))

        assert result["local_identity"] is False


class TestConsoleLabelRoute:
    def test_the_label_is_updated(self, db_session, monkeypatch):
        monkeypatch.setattr("backend.app.core.db_registry.is_known_slug", lambda slug: True)
        monkeypatch.setattr("backend.app.core.db_registry.sessionmaker_for", lambda slug: TestSessionLocal)

        result = instance_endpoints.update_database_label(
            "college-a", instance_endpoints.DatabaseLabelPayload(label=" Essai demi-groupes "), session=None,
        )

        assert result["label"] == "Essai demi-groupes"

    def test_an_unknown_database_is_refused(self, monkeypatch):
        monkeypatch.setattr("backend.app.core.db_registry.is_known_slug", lambda slug: False)

        with pytest.raises(HTTPException) as refusal:
            instance_endpoints.update_database_label("absente", instance_endpoints.DatabaseLabelPayload(label="x"), session=None)
        assert refusal.value.status_code == 404

    def test_only_a_super_admin_may_rename(self):
        """Même droit que la création d'une base (create_database)."""
        from fastapi.routing import APIRoute

        from backend.app.core.instance_admin import require_super_admin

        route = next(r for r in instance_endpoints.router.routes if isinstance(r, APIRoute) and r.path.endswith("/admin/databases/{slug}/label"))
        assert any(dependency.call is require_super_admin for dependency in route.dependant.dependencies)
