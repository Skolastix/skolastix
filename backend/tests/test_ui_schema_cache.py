"""
Schéma de l'interface versionné et mis en cache (audit d'architecture FRONT-6 point 2,
architecture.md § 15.AQ) : `whoami` annonce la version du schéma, empreinte de son contenu
(application, modules actifs de la base, langue) ; `/api/ui/schema?v=<version>` est servi déjà encodé
et compressé, avec `Cache-Control: private, max-age=31536000, immutable`.
"""
import gzip
import json
from unittest import mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.core.api import ui_endpoints
from backend.app.core.database import current_db_user, get_db
from backend.app.core.instance_session import InstanceSession, require_instance_session
from backend.app.core.models.base import Base
from backend.app.core.modules import loaded_modules
from backend.app.core.modules.activation import set_module_active
from backend.app.core.modules.state import ir_modules
from backend.app.main import app
from backend.tests.db_test_utils import make_admin_user_override, make_test_engine

pytestmark = pytest.mark.requires_modules("timetable_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        for manifest in loaded_modules():
            db.execute(ir_modules.insert().values(name=manifest.name, version=str(manifest.version), state="installed"))
        db.commit()
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def client(db_session):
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

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
    app.dependency_overrides[require_instance_session] = lambda: InstanceSession(provider_key="local", subject="admin")
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_db_user, None)
        app.dependency_overrides.pop(require_instance_session, None)


def _version(client, **headers) -> str:
    data = client.get("/api/ui/whoami", headers=headers).json()
    assert "ui_schema_version" in data, data
    version = data["ui_schema_version"]
    assert isinstance(version, str) and len(version) == 16
    return version


def test_versioned_address_is_kept_by_the_browser(client):
    version = _version(client)
    response = client.get(f"/api/ui/schema?v={version}", headers={"Accept-Encoding": "gzip"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, max-age=31536000, immutable"
    assert response.headers["content-encoding"] == "gzip"
    assert response.headers["etag"] == f'"{version}"'
    assert "Accept-Encoding" in response.headers["vary"]
    schema = response.json()  # décompressé par le client HTTP
    assert "subjects_ReadPayload" in schema["components"]["schemas"]


def test_without_or_with_a_stale_version_the_schema_is_revalidated(client):
    version = _version(client)
    for url in ("/api/ui/schema", "/api/ui/schema?v=0000000000000000"):
        response = client.get(url)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, no-cache"
    # Même contenu, quelle que soit l'adresse ; ETag = version : 304 sans corps.
    response = client.get("/api/ui/schema", headers={"If-None-Match": f'"{version}"'})
    assert response.status_code == 304
    assert response.content == b""


def test_uncompressed_body_for_a_client_without_gzip(client):
    version = _version(client)
    response = client.get(f"/api/ui/schema?v={version}", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in response.headers
    assert json.loads(response.content)["components"]["schemas"]


def test_encoded_and_compressed_once(client):
    version = _version(client)
    encoded = next(e for e in ui_endpoints._ENCODED_SCHEMAS.values() if e.version == version)
    assert gzip.decompress(encoded.gzipped) == encoded.body
    with mock.patch.object(ui_endpoints.json, "dumps", side_effect=AssertionError("réencodé")):
        for _ in range(3):
            assert client.get(f"/api/ui/schema?v={version}").status_code == 200


def test_version_follows_modules_and_language(client, db_session):
    initial = _version(client)

    set_module_active(db_session, "timetable_french", False)
    db_session.commit()
    without_module = _version(client)
    assert without_module != initial
    schema = client.get(f"/api/ui/schema?v={without_module}").json()
    assert "is_excluded_from_sts" not in schema["components"]["schemas"]["subjects_ReadPayload"]["properties"]

    set_module_active(db_session, "timetable_french", True)
    db_session.commit()
    assert _version(client) == initial

    # Langue de la requête (ici celle du navigateur ; pour un compte, celle de ses préférences).
    english = _version(client, **{"Accept-Language": "en"})
    assert english != initial
    schema = client.get(f"/api/ui/schema?v={english}", headers={"Accept-Language": "en"})
    assert schema.headers["cache-control"] == "private, max-age=31536000, immutable"
