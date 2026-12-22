"""
Instance de démonstration publique (`demo_instance: true`, voir specs/architecture.md §27.I) : les
visiteurs partagent un compte. Ce que le booléen déclenche dans le socle : aucune route de mot de
passe, aucun envoi d'email, réglage publié avant la connexion (bandeau), pages non indexées. Le refus
du calcul côté serveur est testé avec le module timetable_solver (test_solver_config.py).
"""
import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.core import mailer, rate_limit
from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.core.models.base import Base
from backend.app.core.models.user import User, UserIdentityProvider
from backend.app.main import app
from backend.tests.db_test_utils import make_test_engine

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
def setup():
    app.dependency_overrides[get_db] = override_get_db
    Base.metadata.create_all(bind=test_engine)
    rate_limit.reset_all()
    yield
    Base.metadata.drop_all(bind=test_engine)
    app.dependency_overrides.pop(get_db, None)
    rate_limit.reset_all()


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.setattr(settings, "demo_instance", True)


@pytest.fixture
def client():
    return TestClient(app)  # un jar de cookies vide par test


def _logged_in_local_user(client, identifier="demo@example.com", password="Correct8!"):
    db = TestSessionLocal()
    user = User.create(db, {"first_name": "Compte", "last_name": "Public", "email": identifier})
    UserIdentityProvider.register_local_password(db, user.id, identifier, password)
    db.commit()
    db.close()
    assert client.post("/api/auth/login/local", json={"identifier": identifier, "password": password}).status_code == 200


def test_password_change_is_refused_and_the_password_still_works(demo, client):
    _logged_in_local_user(client)
    response = client.post("/api/auth/password/change", json={"current_password": "Correct8!", "new_password": "NewGood9!"})
    assert response.status_code == 403
    assert "démonstration" in response.json()["detail"]
    # Le visiteur suivant se connecte toujours avec le mot de passe publié.
    again = TestClient(app).post("/api/auth/login/local", json={"identifier": "demo@example.com", "password": "Correct8!"})
    assert again.status_code == 200


def test_password_reset_routes_are_refused(demo, client, monkeypatch):
    sent = []
    monkeypatch.setattr("backend.app.core.api.auth_endpoints.send_password_reset_email",
                        lambda *args: sent.append(args))
    assert client.post("/api/auth/password-reset/request", json={"identifier": "demo@example.com"}).status_code == 403
    assert client.post("/api/auth/password-reset/confirm", json={"token": "x", "new_password": "NewGood9!"}).status_code == 403
    assert sent == []


def test_password_change_works_outside_a_demo_instance(client):
    _logged_in_local_user(client)
    response = client.post("/api/auth/password/change", json={"current_password": "Correct8!", "new_password": "NewGood9!"})
    assert response.status_code == 200


def test_no_email_is_ever_sent(demo, monkeypatch):
    # Même avec une section smtp: complète : le verrou passe avant la configuration.
    monkeypatch.setattr(settings.smtp, "host", "smtp.example.com")
    with pytest.raises(RuntimeError, match="démonstration"):
        asyncio.run(mailer.send_password_reset_email("quelqu.un@example.com", "https://lien"))


def test_the_flag_is_published_before_login(demo, client):
    assert client.get("/api/ui/language").json()["demo_instance"] is True


def test_the_flag_is_false_by_default(client):
    assert client.get("/api/ui/language").json()["demo_instance"] is False


def test_every_response_asks_not_to_be_indexed(demo, client):
    assert client.get("/api/health").headers["x-robots-tag"] == "noindex, nofollow"


def test_no_robots_header_outside_a_demo_instance(client):
    assert "x-robots-tag" not in client.get("/api/health").headers
