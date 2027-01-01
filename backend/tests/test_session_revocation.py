"""
Sessions révocables (audit d'architecture du 2026-12-29, SEC-5 point 5 ; core/session_revocation.py,
architecture.md § 17.D), rejouées sur de VRAIES bases SQLite dans un dossier temporaire, à travers les
routes HTTP et le vrai cookie signé :

- « Se déconnecter » inscrit la session dans la liste des révoquées de sa base : le cookie recopié
  avant la déconnexion est refusé, les autres sessions du même compte continuent ;
- identité fédérée : la révocation vaut dans chaque base où elle a un compte ;
- « Me déconnecter de tous mes appareils » avance `User.session_epoch` : toutes les sessions, celle
  qui fait le geste comprise ;
- durée de vie absolue ; cookie sans identifiant de session refusé ;
- console d'instance : mot de passe maître et super-administrateur nommé, par la date de `run/`.
"""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select

from backend.app.core import db_admin_ops, db_registry, session_revocation
from backend.app.core.config import DatabaseBackend, SuperAdminPair, settings
from backend.app.core.instance_session import COOKIE_NAME, _serializer
from backend.app.core.master_auth import MASTER_PROVIDER_KEY, MASTER_SUBJECT
from backend.app.core.models import ResGroup, User, UserIdentityProvider
from backend.app.core.models.base import Base
from backend.app.core.modules import upgrade
from backend.app.core.session_revocation import revoked_sessions
from backend.app.main import app

BASE_A = "rev_base_a"
BASE_B = "rev_base_b"
LOCAL_LOGIN = "ada@a.fr"
PASSWORD = "Correct8!"
FEDERATED = ("educonnect", "sub-federe")


def _seed(slug: str, provider_key: str, subject: str, password: str | None = None) -> None:
    db = db_registry.sessionmaker_for(slug)()
    try:
        user = User.create(db, {"first_name": "Ada", "last_name": slug, "email": f"{subject}@x.fr"})
        if password:
            UserIdentityProvider.register_local_password(db, user.id, subject, password)
        else:
            UserIdentityProvider.create(db, {"user_id": user.id, "provider_key": provider_key, "external_subject": subject})
        admin = db.query(ResGroup).filter(ResGroup.name == "Admin").first()
        if admin is None:
            ResGroup.create(db, {"name": "Admin", "user_ids": [user.id]})
        else:
            admin.update(db, {"user_ids": [*(u.id for u in admin.users), user.id]})
        db.commit()
    finally:
        db.close()


@pytest.fixture
def instance_dir(tmp_path, monkeypatch):
    """Deux bases A et B (dossier temporaire, registre isolé) : un compte local dans A, une
    identité fédérée dans A et B, tous deux administrateurs. Bases déclarées prêtes (pas de
    mise à niveau dans la suite de tests)."""
    monkeypatch.setattr(settings.database, "backend", DatabaseBackend.SQLITE)
    monkeypatch.setattr(settings.database, "directory", str(tmp_path))
    monkeypatch.setattr(settings, "super_admins", [])
    monkeypatch.setattr(settings, "demo_instance", False)
    monkeypatch.setattr(db_registry, "_engines", {})
    monkeypatch.setattr(db_registry, "_verified", set())
    monkeypatch.setattr(upgrade, "_STATUS", {BASE_A: ("ready", ""), BASE_B: ("ready", "")})
    monkeypatch.setenv("SKOLASTIX_RUNTIME_DIR", str(tmp_path / "run"))
    for slug in (BASE_A, BASE_B):
        db_admin_ops.create_database(slug)
        Base.metadata.create_all(bind=db_registry.engine_for(slug))
    _seed(BASE_A, "local", LOCAL_LOGIN, PASSWORD)
    for slug in (BASE_A, BASE_B):
        _seed(slug, *FEDERATED)
    yield tmp_path
    for slug in list(db_registry._engines):
        db_registry.dispose(slug)


def _login_local() -> TestClient:
    client = TestClient(app)
    response = client.post("/api/auth/login/local", json={"identifier": LOCAL_LOGIN, "password": PASSWORD},
                           headers={"X-Skolastix-Database": BASE_A})
    assert response.status_code == 200, response.text
    return client


def _cookie(**fields) -> str:
    data = {"provider_key": FEDERATED[0], "subject": FEDERATED[1], "sid": "sid-federe",
            "logged_in_at": datetime.now(timezone.utc).isoformat()}
    data.update(fields)
    return _serializer.dumps({key: value for key, value in data.items() if value is not None})


def _client_with(token: str) -> TestClient:
    client = TestClient(app)
    client.cookies.set(COOKIE_NAME, token)
    return client


def _whoami(client: TestClient, slug: str = BASE_A):
    return client.get("/api/ui/whoami", headers={"X-Skolastix-Database": slug})


def _listed(slug: str) -> list[str]:
    with db_registry.engine_for(slug).connect() as connection:
        return [row.session_id for row in connection.execute(select(revoked_sessions.c.session_id))]


class TestLogout:
    def test_the_copied_cookie_is_refused_after_logout(self, instance_dir):
        client = _login_local()
        assert _whoami(client).status_code == 200
        copied = client.cookies.get(COOKIE_NAME)

        assert client.post("/api/auth/logout").status_code == 200

        replay = _whoami(_client_with(copied))
        assert replay.status_code == 401
        assert replay.json()["code"] == "NOT_AUTHENTICATED"
        assert len(_listed(BASE_A)) == 1

    def test_other_sessions_of_the_same_account_keep_working(self, instance_dir):
        leaving, staying = _login_local(), _login_local()
        leaving.post("/api/auth/logout")

        assert _whoami(staying).status_code == 200

    def test_the_console_refuses_the_revoked_session_too(self, instance_dir):
        client = _login_local()
        copied = client.cookies.get(COOKIE_NAME)
        assert client.get("/api/instance/admin/databases").json()["databases"] == [BASE_A]

        client.post("/api/auth/logout")

        replay = _client_with(copied)
        assert replay.get("/api/instance/admin/databases").json()["databases"] == []
        assert replay.get(f"/api/instance/admin/databases/{BASE_A}/backup").status_code == 403

    def test_logout_without_a_session_still_succeeds(self, instance_dir):
        assert TestClient(app).post("/api/auth/logout").status_code == 200

    def test_a_federated_identity_is_revoked_in_each_of_its_databases(self, instance_dir):
        token = _cookie()
        client = _client_with(token)
        assert _whoami(client, BASE_A).status_code == 200
        assert _whoami(client, BASE_B).status_code == 200

        client.post("/api/auth/logout")

        replay = _client_with(token)
        assert _whoami(replay, BASE_A).status_code == 401
        assert _whoami(replay, BASE_B).status_code == 401
        assert replay.get("/api/instance/my-databases").json()["databases"] == []

    def test_expired_entries_are_purged_at_the_next_logout(self, instance_dir):
        old = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=settings.auth.session_absolute_timeout_minutes + 1)
        with db_registry.engine_for(BASE_A).begin() as connection:
            connection.execute(insert(revoked_sessions).values(session_id="vieille", logged_in_at=old, revoked_at=old))

        _login_local().post("/api/auth/logout")

        listed = _listed(BASE_A)
        assert "vieille" not in listed and len(listed) == 1

    def test_a_database_without_the_table_does_not_block_the_logout(self, instance_dir):
        revoked_sessions.drop(bind=db_registry.engine_for(BASE_B))
        client = _client_with(_cookie())

        assert client.post("/api/auth/logout").status_code == 200
        assert len(_listed(BASE_A)) == 1


class TestLogoutEverywhere:
    def test_every_session_of_the_account_is_closed_this_one_included(self, instance_dir):
        here, elsewhere = _login_local(), _login_local()

        response = here.post("/api/auth/logout-everywhere", headers={"X-Skolastix-Database": BASE_A})

        assert response.status_code == 200, response.text
        assert _whoami(elsewhere).status_code == 401
        assert _whoami(_client_with(here.cookies.get(COOKIE_NAME) or "")).status_code == 401
        assert _whoami(_login_local()).status_code == 200  # une nouvelle connexion marche

    def test_a_federated_identity_is_closed_in_each_of_its_databases(self, instance_dir):
        token = _cookie()
        _client_with(token).post("/api/auth/logout-everywhere", headers={"X-Skolastix-Database": BASE_A})

        assert _whoami(_client_with(token), BASE_B).status_code == 401
        later = _cookie(sid="nouvelle", logged_in_at=(datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat())
        assert _whoami(_client_with(later), BASE_B).status_code == 200

    def test_refused_on_the_demo_instance(self, instance_dir, monkeypatch):
        monkeypatch.setattr(settings, "demo_instance", True)
        client = _login_local()

        response = client.post("/api/auth/logout-everywhere", headers={"X-Skolastix-Database": BASE_A})

        assert response.status_code == 403
        assert _whoami(client).status_code == 200

    def test_requires_a_session(self, instance_dir):
        response = TestClient(app).post("/api/auth/logout-everywhere", headers={"X-Skolastix-Database": BASE_A})
        assert response.status_code == 401


class TestCookie:
    def test_a_cookie_without_session_id_is_refused(self, instance_dir):
        assert _whoami(_client_with(_cookie(sid=None))).status_code == 401

    def test_the_absolute_lifetime_applies_even_to_an_active_session(self, instance_dir, monkeypatch):
        monkeypatch.setattr(settings.auth, "session_absolute_timeout_minutes", 60)
        # Cookie tout juste signé (actif), mais connexion d'il y a plus d'une heure.
        token = _cookie(logged_in_at=(datetime.now(timezone.utc) - timedelta(minutes=61)).isoformat())

        assert _whoami(_client_with(token)).status_code == 401
        fresh = _cookie(logged_in_at=(datetime.now(timezone.utc) - timedelta(minutes=59)).isoformat())
        assert _whoami(_client_with(fresh)).status_code == 200

    def test_the_cookie_expires_in_the_browser_at_the_absolute_deadline(self, instance_dir, monkeypatch):
        monkeypatch.setattr(settings.auth, "session_absolute_timeout_minutes", 60)
        response = TestClient(app).post(
            "/api/auth/login/local", json={"identifier": LOCAL_LOGIN, "password": PASSWORD},
            headers={"X-Skolastix-Database": BASE_A})
        header = next(v for k, v in response.headers.multi_items()
                      if k.lower() == "set-cookie" and v.startswith(f"{COOKIE_NAME}="))
        assert any(f"Max-Age={seconds}" in header for seconds in (3599, 3600))

    def test_the_reissued_cookie_keeps_its_session_id(self, instance_dir):
        token = _cookie(sid="garde-moi", logged_in_at=(datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat())
        # Signature d'il y a 10 minutes : au-delà du seuil de réémission (5 minutes).
        import time
        from unittest import mock
        with mock.patch("itsdangerous.timed.time.time", return_value=time.time() - 600):
            token = _serializer.dumps(_serializer.loads(token))
        response = _whoami(_client_with(token))
        reissued = response.cookies.get(COOKIE_NAME)
        assert reissued and _serializer.loads(reissued)["sid"] == "garde-moi"


class TestConsole:
    def _master_cookie(self, minutes_ago: int = 0) -> str:
        return _serializer.dumps({
            "provider_key": MASTER_PROVIDER_KEY, "subject": MASTER_SUBJECT, "sid": f"maitre-{minutes_ago}",
            "logged_in_at": (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat(),
        })

    def test_the_master_session_is_refused_after_its_logout(self, instance_dir):
        token = self._master_cookie(minutes_ago=1)
        client = _client_with(token)
        assert client.get("/api/instance/admin/databases").json()["is_super_admin"] is True

        client.post("/api/auth/logout")

        assert _client_with(token).get("/api/instance/admin/databases").status_code == 401
        assert (instance_dir / "run" / session_revocation.CONSOLE_EPOCH_FILE).exists()

    def test_a_named_super_admin_loses_the_console_but_keeps_his_databases(self, instance_dir, monkeypatch):
        monkeypatch.setattr(settings, "super_admins", [SuperAdminPair(provider_key=FEDERATED[0], subject=FEDERATED[1])])
        before = _cookie(sid="avant", logged_in_at=(datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat())
        assert _client_with(before).get("/api/instance/admin/databases").json()["is_super_admin"] is True

        # Un autre navigateur du mot de passe maître se déconnecte de la console.
        _client_with(self._master_cookie()).post("/api/auth/logout")

        assert _client_with(before).get("/api/instance/admin/databases").json()["is_super_admin"] is False
        assert _whoami(_client_with(before)).status_code == 200
        after = _cookie(sid="apres", logged_in_at=(datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat())
        assert _client_with(after).get("/api/instance/admin/databases").json()["is_super_admin"] is True


class TestStartupPurge:
    """Purge de la liste au démarrage du serveur (main.py::lifespan,
    session_revocation.purge_at_startup) : même règle que la déconnexion (`purge_expired`)."""

    AGES = {"echue": 1, "tout-juste-vivante": -1, "recente": None}

    def _fill(self, slug: str) -> None:
        """Une entrée échue (une minute au-delà de la durée de vie absolue), une encore vivante (une
        minute en deçà), une récente (connexion d'il y a une minute)."""
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        lifetime = timedelta(minutes=settings.auth.session_absolute_timeout_minutes)
        with db_registry.engine_for(slug).begin() as connection:
            for session_id, beyond in self.AGES.items():
                logged_in_at = now - timedelta(minutes=1) if beyond is None else now - lifetime - timedelta(minutes=beyond)
                connection.execute(insert(revoked_sessions).values(
                    session_id=session_id, logged_in_at=logged_in_at, revoked_at=now))

    def test_the_startup_removes_expired_entries_and_keeps_live_ones(self, instance_dir):
        for slug in (BASE_A, BASE_B):
            self._fill(slug)

        with TestClient(app):  # démarrage réel : lifespan
            pass

        for slug in (BASE_A, BASE_B):
            assert sorted(_listed(slug)) == ["recente", "tout-juste-vivante"]

    def test_the_same_rule_as_the_logout(self, instance_dir):
        from backend.app.core.instance_session import InstanceSession

        self._fill(BASE_A)
        self._fill(BASE_B)
        leaving = InstanceSession(provider_key=FEDERATED[0], subject=FEDERATED[1], session_id="partante",
                                  logged_in_at=datetime.now(timezone.utc))
        db = db_registry.sessionmaker_for(BASE_A)()
        try:
            session_revocation.record_revocation(db, leaving)  # purge d'une déconnexion
            db.commit()
        finally:
            db.close()
        session_revocation.purge_at_startup([BASE_B])  # purge du démarrage

        assert sorted(set(_listed(BASE_A)) - {"partante"}) == sorted(_listed(BASE_B)) == ["recente", "tout-juste-vivante"]

    def test_a_failing_database_is_skipped_without_blocking_the_startup(self, instance_dir, caplog):
        self._fill(BASE_A)
        self._fill(BASE_B)
        upgrade._STATUS[BASE_B] = ("failed", "Base « rev_base_b » indisponible : essai")

        with TestClient(app):
            pass

        assert sorted(_listed(BASE_A)) == ["recente", "tout-juste-vivante"]
        assert "echue" in _listed(BASE_B)  # base en échec de mise à niveau : pas touchée

    def test_a_database_without_the_table_is_logged_and_skipped(self, instance_dir, caplog):
        self._fill(BASE_B)
        revoked_sessions.drop(bind=db_registry.engine_for(BASE_A))

        session_revocation.purge_at_startup([BASE_A, BASE_B])

        assert sorted(_listed(BASE_B)) == ["recente", "tout-juste-vivante"]
        assert any("rev_base_a" in record.getMessage() and record.levelname == "ERROR" for record in caplog.records)
