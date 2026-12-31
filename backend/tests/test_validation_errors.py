"""
Erreurs de validation des données reçues (422, Pydantic) : une phrase en clair par champ, avec le
libellé du champ, dans la langue de l'utilisateur (core/error_handlers.py,
request_validation_error_handler) — et non « body.name : Field required ».
"""
import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.models.base import Base
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from backend.app.core.database import current_db_user, get_db
    from backend.app.main import app
    from backend.tests.db_test_utils import make_admin_user_override

    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        session = TestSessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_db_user, None)
        Base.metadata.drop_all(bind=test_engine)


def test_champ_obligatoire_avec_son_libelle(client):
    response = client.post("/api/generic/sites", json={"code": "ANNEXE"})
    assert response.status_code == 422
    assert response.json()["detail"] == "Le champ « Nom du site » est obligatoire."
    assert response.json()["details"]["errors"][0]["loc"] == ["body", "name"]  # le détail technique reste disponible


def test_nombre_attendu_avec_son_libelle(client):
    a = client.post("/api/generic/sites", json={"code": "A", "name": "Principal"}).json()["id"]
    b = client.post("/api/generic/sites", json={"code": "B", "name": "Annexe"}).json()["id"]
    response = client.post("/api/generic/site_travel_times", json={"from_site_id": a, "to_site_id": b, "duration_minutes": "beaucoup"})
    assert response.status_code == 422
    assert response.json()["detail"] == "Le champ « Durée (min) » attend un nombre entier."


def test_message_en_anglais_pour_un_utilisateur_anglophone(client):
    response = client.post("/api/generic/sites", json={"code": "ANNEXE"}, headers={"Accept-Language": "en"})
    assert response.status_code == 422
    assert "Nom du site" not in response.json()["detail"]
    assert "required" in response.json()["detail"]
