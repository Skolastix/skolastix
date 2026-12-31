"""
Page de réglages (`SystemSettingsForm`, ressource `system_settings_form`, architecture.md § 28.I) :
un enregistrement unique dont chaque paramètre déclaré est un champ, rangé par rubrique. Lecture des
valeurs (ou de la valeur par défaut déclarée), écriture des seuls paramètres modifiés, dans une
transaction : une erreur n'en enregistre aucun.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import current_db_user, get_db
from backend.app.core.models.base import Base
from backend.app.core.models.system_setting import SystemSetting, SystemSettingsForm, form_settings
from backend.app.main import app
from backend.tests.db_test_utils import make_admin_user_override, make_test_engine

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
    SystemSetting.create(db, {"key": "SCHOOL_YEAR", "value": "2026"})
    SystemSetting.create(db, {"key": "GROUP_NAME_SEPARATOR", "value": "G"})
    db.commit()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def _stored(db, key):
    db.expire_all()
    row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    return row.value if row else None


def test_fields_follow_sections_then_declarations():
    keys = SystemSettingsForm._fields
    assert keys == ["id", "display_name"] + [declaration.key for declaration in form_settings()]
    # « Année scolaire » (rang 10) avant le nommage des groupes (rang 40).
    assert keys.index("SCHOOL_YEAR") < keys.index("GROUP_NAME_SEPARATOR")
    info = SystemSettingsForm._field_info
    assert info["SCHOOL_YEAR"]["formGroup"] == "Année scolaire"
    assert info["GROUP_NAME_SEPARATOR"]["formGroup"] == "Nommage des groupes"
    assert info["SCHOOL_YEAR"]["required_field"] is True


def test_section_labels_are_translated_like_field_labels():
    # `formGroup` est une clé d'affichage (core/i18n::DISPLAY_KEYS) : la rubrique suit la langue de
    # l'utilisateur, comme le libellé et l'aide (catalogues réels des modules).
    from backend.app.core.i18n import translate_tree, use_language

    with use_language("en"):
        translated = translate_tree(SystemSettingsForm._field_info["SCHOOL_YEAR"])
    assert translated["formGroup"] == "School year"
    assert translated["label"] == "September year"
    assert SystemSettingsForm._field_info["SCHOOL_YEAR"]["formGroup"] == "Année scolaire"


def test_read_gives_typed_values_and_declared_defaults(db_session):
    response = client.get("/api/generic/system_settings_form/1")
    assert response.status_code == 200
    form = response.json()
    assert form["id"] == 1
    assert form["SCHOOL_YEAR"] == 2026
    assert form["GROUP_NAME_SEPARATOR"] == "G"
    # Pas de ligne en base : la valeur par défaut déclarée, typée (booléen).
    assert form["GROUP_NAME_HAS_DIV_CODE"] is True
    assert form["DIVISION_PART_NAME_SEPARATOR"] == "P"
    assert client.get("/api/generic/system_settings_form/2").status_code == 404


def test_update_writes_only_what_changed(db_session):
    response = client.patch("/api/generic/system_settings_form/1", json={
        "SCHOOL_YEAR": 2026, "GROUP_NAME_SEPARATOR": "-", "GROUP_NAME_HAS_DIV_CODE": False,
    })
    assert response.status_code == 200, response.text
    assert response.json()["GROUP_NAME_SEPARATOR"] == "-"
    assert _stored(db_session, "GROUP_NAME_SEPARATOR") == "-"
    # Ligne absente jusque-là : créée, en texte stocké.
    assert _stored(db_session, "GROUP_NAME_HAS_DIV_CODE") == "false"
    # Inchangé : aucune écriture (ni nouvelle ligne pour un défaut non modifié).
    assert _stored(db_session, "DIVISION_PART_NAME_SEPARATOR") is None


def test_an_error_saves_nothing_and_names_the_setting_by_its_label(db_session):
    response = client.patch("/api/generic/system_settings_form/1", json={
        "GROUP_NAME_SEPARATOR": "-", "GROUP_NAME_NUMBER_FORMAT": "zzz",
    })
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "Numérotation" in detail and "GROUP_NAME_NUMBER_FORMAT" not in detail
    assert _stored(db_session, "GROUP_NAME_SEPARATOR") == "G"


def test_required_setting_cannot_be_emptied(db_session):
    response = client.patch("/api/generic/system_settings_form/1", json={"SCHOOL_YEAR": None})
    assert response.status_code == 400
    assert "Millésime de septembre" in response.json()["detail"]
    assert _stored(db_session, "SCHOOL_YEAR") == "2026"


def test_bounds_of_a_number_are_checked(db_session):
    response = client.patch("/api/generic/system_settings_form/1", json={"SCHOOL_YEAR": 1990})
    assert response.status_code == 400
    assert _stored(db_session, "SCHOOL_YEAR") == "2026"
