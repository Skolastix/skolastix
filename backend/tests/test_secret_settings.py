"""
Paramètres système secrets (`declare_setting(..., secret=True)`, voir architecture.md § 28.I) : leur
valeur ne quitte jamais le serveur en clair, quel que soit le chemin de l'API générique.

Aucun module livré ne déclare encore de clé secrète : ces tests rendent secrète, le temps du test,
une clé déjà déclarée. Une clé déclarée pendant le test ne conviendrait pas : le schéma de réponse de
l'API (énumération des clés) est figé au démarrage.
"""
import dataclasses

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import current_db_user, get_db
from backend.app.core.models import system_setting as system_setting_module
from backend.app.core.models.base import Base
from backend.app.core.models.system_setting import (
    SystemSetting,
    SystemSettingsForm,
    mask_secret_value,
    secret_setting_keys,
)
from backend.app.main import app
from backend.tests.db_test_utils import make_admin_user_override, make_test_engine

# Paramètres de base_school, sans contrôle de valeur.
SECRET_KEY = "GROUP_NAME_SEPARATOR"
PLAIN_KEY = "DIVISION_PART_NAME_SEPARATOR"
SECRET_VALUE = "sk-test-0123456789abcdef"

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
client = TestClient(app)

pytestmark = pytest.mark.requires_modules("base_school")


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
def secret_declared():
    declarations = system_setting_module._DECLARATIONS
    original = declarations[SECRET_KEY]
    declarations[SECRET_KEY] = dataclasses.replace(original, secret=True)
    system_setting_module._refresh_settings_form()
    yield
    declarations[SECRET_KEY] = original
    system_setting_module._refresh_settings_form()


@pytest.fixture(autouse=True)
def api_overrides():
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
    yield
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(current_db_user, None)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def settings(db_session):
    secret = SystemSetting.create(db_session, {"key": SECRET_KEY, "value": SECRET_VALUE})
    plain = SystemSetting.create(db_session, {"key": PLAIN_KEY, "value": "visible"})
    db_session.commit()
    return secret.id, plain.id


def _stored_value(db_session, setting_id):
    db_session.expire_all()
    return db_session.get(SystemSetting, setting_id).value


def test_mask_shows_last_characters_of_long_secrets_only():
    assert mask_secret_value("") == ""
    assert mask_secret_value(None) == ""
    assert mask_secret_value("court") == "••••••••"
    assert mask_secret_value(SECRET_VALUE) == "••••cdef"


def test_secret_keys_get_the_secret_widget_in_the_settings_form():
    assert SECRET_KEY in secret_setting_keys() and PLAIN_KEY not in secret_setting_keys()
    assert SystemSettingsForm._field_info[SECRET_KEY]["widget"] == "secret"
    assert "widget" not in SystemSettingsForm._field_info[PLAIN_KEY]


def test_settings_form_masks_the_secret_and_keeps_it_when_the_mask_comes_back(db_session, settings):
    form = client.get("/api/generic/system_settings_form/1").json()
    assert form[SECRET_KEY] == "••••cdef" and form[PLAIN_KEY] == "visible"
    response = client.patch("/api/generic/system_settings_form/1", json={SECRET_KEY: "••••cdef", PLAIN_KEY: "autre"})
    assert response.status_code == 200, response.text
    assert response.json()[SECRET_KEY] == "••••cdef"
    secret_id, plain_id = settings
    assert _stored_value(db_session, secret_id) == SECRET_VALUE
    assert _stored_value(db_session, plain_id) == "autre"


def test_read_returns_the_mask(settings):
    secret_id, plain_id = settings

    listed = {item["key"]: item["value"] for item in client.get("/api/generic/system_settings").json()["items"]}
    assert listed[SECRET_KEY] == "••••cdef"
    assert listed[PLAIN_KEY] == "visible"

    assert client.get(f"/api/generic/system_settings/{secret_id}").json()["value"] == "••••cdef"


def test_server_code_reads_the_real_value(db_session, settings):
    assert SystemSetting.get_system_setting_value(db_session, SECRET_KEY) == SECRET_VALUE


def test_mask_sent_back_keeps_the_value(db_session, settings):
    secret_id, _ = settings
    response = client.patch(f"/api/generic/system_settings/{secret_id}", json={"value": "••••cdef"})
    assert response.status_code == 200
    assert response.json()["value"] == "••••cdef"
    assert _stored_value(db_session, secret_id) == SECRET_VALUE


def test_new_value_replaces_the_secret_and_comes_back_masked(db_session, settings):
    secret_id, _ = settings
    response = client.patch(f"/api/generic/system_settings/{secret_id}", json={"value": "sk-new-value-99999999"})
    assert response.status_code == 200
    assert response.json()["value"] == "••••9999"
    assert _stored_value(db_session, secret_id) == "sk-new-value-99999999"


def test_empty_value_clears_the_secret(db_session, settings):
    secret_id, _ = settings
    response = client.patch(f"/api/generic/system_settings/{secret_id}", json={"value": ""})
    assert response.status_code == 200
    assert response.json()["value"] == ""
    assert _stored_value(db_session, secret_id) == ""


def test_filter_on_value_never_finds_a_secret(settings):
    found = client.get("/api/generic/system_settings", params={"value": SECRET_VALUE}).json()
    assert found["total"] == 0 and found["items"] == []
    # Les paramètres ordinaires restent filtrables.
    found = client.get("/api/generic/system_settings", params={"value": "visible"}).json()
    assert [item["key"] for item in found["items"]] == [PLAIN_KEY]


def test_key_of_a_secret_cannot_be_changed(db_session, settings):
    secret_id, _ = settings
    with pytest.raises(ValueError, match="paramètre secret"):
        db_session.get(SystemSetting, secret_id).update(db_session, {"key": PLAIN_KEY})
