"""
Droits de l'import et de l'export génériques, par HTTP — voir architecture.md § 29 : appartenir au
groupe « Export de données » (ou « Import de données ») ET avoir les droits sur le modèle.
"""
import io
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.core.data_exchange import formats
from backend.app.core.database import get_db
from backend.app.core.models import IrModelAccess, ResGroup, SystemSetting, User
from backend.app.core.models.base import Base
from backend.app.core.models.user import UserIdentityProvider
from backend.app.core.modules.security import ADMIN, EXPORT_GROUP, IMPORT_GROUP, compute_rights
from backend.app.main import app
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.teacher import Teacher
from backend.tests.db_test_utils import make_test_engine

# Données de départ propres au module français (`School.uai`, ajouté par base_school_french) :
# fichier ignoré dans la passe « sans module » (architecture.md § 28.D).
pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@pytest.fixture(autouse=True)
def dependency_overrides():
    app.dependency_overrides[get_db] = override_get_db
    yield
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        school = School.create(session, {"uai": "1234567A", "name": "Collège Test"})
        Teacher.create(session, {"code": "T1", "first_name": "Ada", "last_name": "Lovelace", "school_id": school.id})
        Teacher.create(session, {"code": "T2", "first_name": "Bob", "last_name": "Caché", "school_id": school.id})
        for name in (EXPORT_GROUP, IMPORT_GROUP):
            ResGroup.create(session, {"name": name})
        # Comme core/security.json (appliqué par sync_rights) : le groupe d'import peut utiliser
        # l'assistant d'import.
        import_group = session.query(ResGroup).filter(ResGroup.name == IMPORT_GROUP).one()
        IrModelAccess.create(session, {"model": "wizard_data_imports", "group_id": import_group.id,
                                       "perm_read": True, "perm_write": True})
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _login(db, *, groups=(), grants=()):
    """Compte local connecté, membre de `groups`, avec les droits `grants` [(modèle, perms, domaine)]."""
    client = TestClient(app)
    identifier = f"user{db.query(User).count() + 1}@example.com"
    user = User.create(db, {"first_name": "Jean", "last_name": "Petit", "email": identifier})
    UserIdentityProvider.register_local_password(db, user.id, identifier, "Correct8!")
    own = ResGroup.create(db, {"name": f"Droits de {identifier}"})
    members = [own] + [db.query(ResGroup).filter(ResGroup.name == name).one() for name in groups]
    user.update(db, {"group_ids": [group.id for group in members]})
    for model, perms, domain in grants:
        IrModelAccess.create(db, {
            "model": model, "group_id": own.id, "perm_read": "r" in perms, "perm_write": "w" in perms,
            "perm_create": "c" in perms, "perm_unlink": "u" in perms,
            "domain": json.dumps(domain) if domain is not None else None,
        })
    db.commit()
    response = client.post("/api/auth/login/local", json={"identifier": identifier, "password": "Correct8!"})
    assert response.status_code == 200
    return client


def _export(client, **payload):
    body = {"fields": ["first_name", "last_name"], "format": "csv", **payload}
    return client.post("/api/generic/teachers/export", json=body)


class TestExportRights:
    def test_refused_without_the_export_group(self, db):
        client = _login(db, grants=[("teachers", "r", None)])
        response = _export(client)
        assert response.status_code == 403
        assert EXPORT_GROUP in response.json()["detail"]

    def test_refused_without_the_read_right_even_in_the_group(self, db):
        client = _login(db, groups=[EXPORT_GROUP], grants=[("schools", "r", None)])
        assert _export(client).status_code == 403

    def test_allowed_with_both_and_returns_a_file(self, db):
        client = _login(db, groups=[EXPORT_GROUP], grants=[("teachers", "r", None)])
        response = _export(client)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/csv")
        assert 'filename="teachers_' in response.headers["content-disposition"]
        table = formats.read("csv", response.content)
        assert table.header == ["Prénom", "Nom de famille"]
        assert sorted(row[0] for row in table.rows) == ["Ada", "Bob"]

    def test_a_restrictive_domain_still_applies(self, db):
        client = _login(db, groups=[EXPORT_GROUP], grants=[("teachers", "r", [("first_name", "=", "Ada")])])
        table = formats.read("csv", _export(client).content)
        assert [row[0] for row in table.rows] == ["Ada"]
        ids = [teacher.id for teacher in db.query(Teacher).all()]
        assert _export(client, ids=ids).status_code == 403  # lot désigné incomplet : refus, pas un fichier amputé

    @pytest.mark.parametrize("fmt", ["xlsx", "ods"])
    def test_spreadsheet_formats(self, db, fmt):
        client = _login(db, groups=[EXPORT_GROUP], grants=[("teachers", "r", None)])
        response = _export(client, format=fmt)
        assert response.status_code == 200
        assert len(formats.read(fmt, response.content).rows) == 2

    def test_unknown_format_or_field(self, db):
        client = _login(db, groups=[EXPORT_GROUP], grants=[("teachers", "r", None)])
        assert _export(client, format="pdf").status_code == 400
        assert _export(client, fields=["inexistant"]).status_code == 400


class TestCatalogueEndpoint:
    def test_fields_of_a_readable_resource(self, db):
        client = _login(db, grants=[("teachers", "r", None)])
        response = client.get("/api/generic/teachers/exchange_fields")
        assert response.status_code == 200
        by_name = {f["name"]: f for f in response.json()}
        assert by_name["school_id"]["kind"] == "many2one" and by_name["school_id"]["resource"] == "schools"

    def test_refused_without_read_right(self, db):
        client = _login(db, grants=[("schools", "r", None)])
        assert client.get("/api/generic/teachers/exchange_fields").status_code == 403


class TestCapabilities:
    def test_whoami_announces_the_capabilities(self, db):
        assert _login(db).get("/api/ui/whoami").json()["capabilities"] == {"export": False, "import": False}
        both = _login(db, groups=[EXPORT_GROUP, IMPORT_GROUP])
        assert both.get("/api/ui/whoami").json()["capabilities"] == {"export": True, "import": True}

    def test_admin_implies_both_groups(self):
        groups, _rules = compute_rights()
        admin = next(group for group in groups if group.name == ADMIN)
        assert {EXPORT_GROUP, IMPORT_GROUP} <= set(admin.implies)

    def test_the_import_group_may_use_the_import_wizard(self):
        _groups, rules = compute_rights()
        assert any(rule.group == IMPORT_GROUP and rule.model == "wizard_data_imports" and "write" in rule.perms
                   for rule in rules)


def _csv_upload(text: str) -> dict:
    import base64
    return {"filename": "enseignants.csv", "mime_type": "text/csv",
            "data_base64": base64.b64encode(text.encode("utf-8")).decode("ascii")}


def _call(client, method: str, **kwargs):
    return client.post(f"/api/generic/wizard_data_imports/1/call/{method}", json={"kwargs": kwargs})


CSV = "code;Prénom;Nom de famille;Établissement principal\nT3;Grace;Hopper;Collège Test\n"


class TestImportRights:
    def test_import_action_requires_the_import_group(self, db):
        client = _login(db, grants=[("teachers", "rwc", None)])
        assert client.get("/api/generic/teachers/import_action").status_code == 403
        allowed = _login(db, groups=[IMPORT_GROUP], grants=[("teachers", "rwc", None)])
        response = allowed.get("/api/generic/teachers/import_action")
        assert response.status_code == 200
        steps = response.json()["steps"]
        assert [step["rpc"] for step in steps[:3]] == ["rpc_analyze", "rpc_test", "rpc_import"]
        options = steps[1]["fields"][1]["widgetParams"]["columns"][2]["options"]
        assert {"value": "school_id/id", "label": "Établissement Principal / Identifiant externe"} in options

    def test_wizard_calls_require_the_import_group(self, db):
        client = _login(db, grants=[("teachers", "rwc", None), ("wizard_data_imports", "rw", None)])
        response = _call(client, "rpc_analyze", target_resource="teachers", data_file=_csv_upload(CSV))
        assert response.status_code == 403

    def test_analyze_test_and_import_through_the_wizard(self, db):
        client = _login(db, groups=[IMPORT_GROUP], grants=[("teachers", "rwc", None), ("schools", "r", None)])
        analysis = _call(client, "rpc_analyze", target_resource="teachers", data_file=_csv_upload(CSV))
        assert analysis.status_code == 200, analysis.text
        rows = analysis.json()["mapping_rows"]
        assert [row["target"] for row in rows] == ["code", "first_name", "last_name", "school_id"]
        params = {"target_resource": "teachers", "data_file": _csv_upload(CSV), "mapping_rows": rows}
        test = _call(client, "rpc_test", **params)
        assert test.json()["test_report"]["created"] == 1 and not test.json()["test_report"]["errors"]
        assert db.query(Teacher).filter(Teacher.code == "T3").count() == 0  # le test n'écrit rien
        result = _call(client, "rpc_import", **params)
        assert result.json()["result_report"]["applied"] is True
        db.expire_all()
        assert db.query(Teacher).filter(Teacher.code == "T3").count() == 1

    def test_creation_needs_the_create_right_on_the_model(self, db):
        client = _login(db, groups=[IMPORT_GROUP], grants=[("teachers", "rw", None), ("schools", "r", None)])
        rows = _call(client, "rpc_analyze", target_resource="teachers", data_file=_csv_upload(CSV)).json()["mapping_rows"]
        report = _call(client, "rpc_import", target_resource="teachers", data_file=_csv_upload(CSV), mapping_rows=rows).json()["result_report"]
        assert not report["applied"] and report["errors"]
        assert db.query(Teacher).filter(Teacher.code == "T3").count() == 0
