"""
Notifications Web Push (architecture.md § 32.E, specs/archive/plan_pwa_mobile.md lot 3) : chiffrement conforme à la
RFC 8291, jeton VAPID (RFC 8292), routes limitées au compte connecté, envoi qui respecte les
événements décochés et supprime les abonnements expirés.
"""
import json

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.app.core import notifications
from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.core.models import ResGroup, User
from backend.app.core.models.base import Base
from backend.app.core.models.user import UserIdentityProvider
from backend.app.core.notifications import push_subscriptions, webpush
from backend.app.main import app
from backend.tests.db_test_utils import make_test_engine

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
VAPID_KEY = webpush.generate_vapid_private_key()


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
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def push_enabled(monkeypatch):
    monkeypatch.setattr(settings.push, "vapid_private_key", VAPID_KEY)
    monkeypatch.setattr(settings, "demo_instance", False)


def _user(db, identifier):
    user = User.create(db, {"first_name": "Jean", "last_name": identifier, "email": identifier})
    UserIdentityProvider.register_local_password(db, user.id, identifier, "Correct8!")
    own = ResGroup.create(db, {"name": f"Droits de {identifier}"})
    user.update(db, {"group_ids": [own.id]})
    db.commit()
    return user


def _login(db, identifier):
    user = _user(db, identifier)
    client = TestClient(app)
    assert client.post("/api/auth/login/local", json={"identifier": identifier, "password": "Correct8!"}).status_code == 200
    return client, user


def _subscription(n):
    return {"endpoint": f"https://fcm.googleapis.com/fcm/send/{n}", "keys": {"p256dh": f"p{n}", "auth": f"a{n}"},
            "label": f"Appareil {n}"}


class TestWebPushCrypto:
    def test_encryption_matches_the_rfc_8291_example(self):
        """RFC 8291, annexe A : mêmes clés, même sel, même corps chiffré à l'octet près."""
        body = webpush.encrypt(
            b"When I grow up, I want to be a watermelon",
            "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
            "BTBZMqHH6r4Tts7J_aSIgg",
            sender_private=webpush.private_key_from_b64("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"),
            salt=webpush.b64url_decode("DGv6ra1nlYgDCS1FRnbzlw"),
        )
        assert webpush.b64url_encode(body) == (
            "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8w"
            "EqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
        )

    def test_vapid_header_is_a_valid_es256_token_for_the_push_service_origin(self):
        key = webpush.private_key_from_b64(VAPID_KEY)
        header = webpush.vapid_authorization("https://push.example.com/send/abc?x=1", key, "mailto:admin@example.com")
        assert header.startswith("vapid t=")
        token, public = header[len("vapid t="):].split(", k=")
        assert public == webpush.public_key_b64(key)
        head, claims, signature = token.split(".")
        payload = json.loads(webpush.b64url_decode(claims))
        assert payload["aud"] == "https://push.example.com"
        assert payload["sub"] == "mailto:admin@example.com"
        raw = webpush.b64url_decode(signature)
        der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
        key.public_key().verify(der, f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256()))


class TestPushRoutes:
    def test_disabled_without_a_vapid_key(self, db, monkeypatch):
        monkeypatch.setattr(settings.push, "vapid_private_key", None)
        client, _ = _login(db, "a@example.com")
        config = client.get("/api/push/config").json()
        assert config["enabled"] is False and config["public_key"] is None
        assert client.post("/api/push/subscriptions", json=_subscription(1)).status_code == 404

    def test_always_disabled_on_a_demo_instance(self, db, push_enabled, monkeypatch):
        monkeypatch.setattr(settings, "demo_instance", True)
        client, _ = _login(db, "a@example.com")
        assert client.get("/api/push/config").json()["enabled"] is False

    @pytest.mark.requires_modules("timetable_solver")
    def test_config_lists_the_declared_events(self, db, push_enabled):
        client, _ = _login(db, "a@example.com")
        config = client.get("/api/push/config").json()
        assert config["enabled"] is True
        assert config["public_key"] == webpush.public_key_b64(webpush.private_key_from_b64(VAPID_KEY))
        codes = {event["code"] for event in config["events"]}
        assert {"solver_done", "solver_failed", "solver_stopped"} <= codes
        assert "push_test" not in codes

    def test_each_account_sees_and_removes_only_its_own_devices(self, db, push_enabled):
        alice, _ = _login(db, "alice@example.com")
        bob, _ = _login(db, "bob@example.com")
        created = alice.post("/api/push/subscriptions", json=_subscription(1)).json()
        bob.post("/api/push/subscriptions", json=_subscription(2))
        assert [s["endpoint"] for s in alice.get("/api/push/subscriptions").json()] == [_subscription(1)["endpoint"]]
        assert bob.delete(f"/api/push/subscriptions/{created['id']}").status_code == 404
        assert alice.delete(f"/api/push/subscriptions/{created['id']}").status_code == 200
        assert alice.get("/api/push/subscriptions").json() == []

    def test_a_device_follows_the_last_account_that_subscribed_it(self, db, push_enabled):
        alice, _ = _login(db, "alice@example.com")
        bob, _ = _login(db, "bob@example.com")
        alice.post("/api/push/subscriptions", json=_subscription(1))
        bob.post("/api/push/subscriptions", json=_subscription(1))
        assert alice.get("/api/push/subscriptions").json() == []
        assert len(bob.get("/api/push/subscriptions").json()) == 1

    @pytest.mark.requires_modules("timetable_solver")
    def test_unknown_events_are_dropped_and_preferences_saved(self, db, push_enabled):
        client, _ = _login(db, "a@example.com")
        saved = client.post("/api/push/subscriptions", json={**_subscription(1), "disabled_events": ["solver_done", "inconnu"]}).json()
        assert saved["disabled_events"] == ["solver_done"]

    def test_endpoint_must_be_https(self, db, push_enabled):
        client, _ = _login(db, "a@example.com")
        response = client.post("/api/push/subscriptions", json={**_subscription(1), "endpoint": "http://evil.example/x"})
        assert response.status_code == 400

    @pytest.mark.parametrize("endpoint", [
        # SSRF (audit d'architecture, SEC-4) : le serveur posterait ensuite à cette adresse.
        "https://169.254.169.254/latest/meta-data/",
        "https://localhost:5432/",
        "https://intranet.lycee.local/admin",
        "https://push.example.com/send/1",
        "https://fcm.googleapis.com.evil.example/send/1",
        "https://fcm.googleapis.com@127.0.0.1/send/1",
        "https://notify.windows.com/x",
        "http://fcm.googleapis.com/fcm/send/1",
    ])
    def test_only_browser_push_services_are_accepted(self, db, push_enabled, endpoint):
        client, _ = _login(db, "a@example.com")
        response = client.post("/api/push/subscriptions", json={**_subscription(1), "endpoint": endpoint})
        assert response.status_code == 400
        assert client.get("/api/push/subscriptions").json() == []

    @pytest.mark.parametrize("endpoint", [
        "https://fcm.googleapis.com/fcm/send/abc",
        "https://updates.push.services.mozilla.com/wpush/v2/abc",
        "https://web.push.apple.com/QGx",
        "https://wns2-par02p.notify.windows.com/w/?token=abc",
    ])
    def test_the_browser_push_services_are_accepted(self, db, push_enabled, endpoint):
        client, _ = _login(db, "a@example.com")
        assert client.post("/api/push/subscriptions", json={**_subscription(1), "endpoint": endpoint}).status_code == 200


class TestSendGuard:
    """À l'envoi aussi : un abonnement enregistré avant la liste n'est plus servi, et la connexion ne
    part que vers une adresse publique (core/outbound.py)."""

    def _send(self, endpoint):
        key = webpush.private_key_from_b64(VAPID_KEY)
        ua = ec.generate_private_key(ec.SECP256R1())
        subscription = {"endpoint": endpoint, "p256dh": webpush.b64url_encode(webpush._public_bytes(ua.public_key())),
                        "auth": webpush.b64url_encode(b"0123456789abcdef")}
        return webpush.send(subscription, {"title": "t"}, key, "mailto:admin@example.com")

    def test_a_stored_endpoint_outside_the_list_is_not_contacted(self, push_enabled):
        from backend.app.core.outbound import BlockedDestination
        with pytest.raises(BlockedDestination):
            self._send("https://169.254.169.254/latest/meta-data/")

    def test_an_allowed_name_resolving_to_a_private_address_is_not_contacted(self, push_enabled, monkeypatch):
        import socket

        from backend.app.core.outbound import BlockedDestination
        # « DNS rebinding » : le nom autorisé répond soudain par une adresse interne.
        monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 443))])
        with pytest.raises(BlockedDestination):
            self._send("https://fcm.googleapis.com/fcm/send/abc")


class TestDelivery:
    @pytest.fixture
    def sent(self, monkeypatch, push_enabled):
        calls, statuses = [], {}

        def fake_send(subscription, payload, private_key, subject):
            calls.append((subscription["endpoint"], payload))
            return statuses.get(subscription["endpoint"], 201)

        monkeypatch.setattr(webpush, "send", fake_send)
        monkeypatch.setattr("backend.app.core.db_registry.sessionmaker_for", lambda slug: TestSessionLocal)
        return calls, statuses

    @pytest.mark.requires_modules("timetable_solver")
    def test_sends_to_enabled_devices_and_prunes_expired_ones(self, db, sent):
        calls, statuses = sent
        user = _user(db, "a@example.com")
        for n, disabled in ((1, []), (2, ["solver_done"]), (3, [])):
            notifications.save_subscription(db, user.id, f"https://push.example.com/{n}", "p", "a", None, disabled)
        statuses["https://push.example.com/3"] = 410

        notifications._deliver("timetable", user.id, "solver_done", "Skolastix", "Placement terminé.", "/x")

        assert sorted(endpoint for endpoint, _ in calls) == ["https://push.example.com/1", "https://push.example.com/3"]
        assert calls[0][1] == {"title": "Skolastix", "body": "Placement terminé.", "path": "/x", "db": "timetable", "event": "solver_done"}
        remaining = {s["endpoint"]: s for s in notifications.list_subscriptions(db, user.id)}
        assert set(remaining) == {"https://push.example.com/1", "https://push.example.com/2"}
        assert remaining["https://push.example.com/1"]["last_success_at"] is not None

    def test_an_inactive_account_receives_nothing(self, db, sent):
        calls, _ = sent
        user = _user(db, "a@example.com")
        notifications.save_subscription(db, user.id, "https://push.example.com/1", "p", "a", None, [])
        db.execute(User.__table__.update().where(User.__table__.c.id == user.id).values(active=False))
        db.commit()
        notifications._deliver("timetable", user.id, "solver_done", "Skolastix", "x", "/")
        assert calls == []

    def test_notify_does_nothing_when_disabled(self, db, monkeypatch):
        monkeypatch.setattr(settings.push, "vapid_private_key", None)
        submitted = []
        monkeypatch.setattr(notifications._pool, "submit", lambda *args: submitted.append(args))
        notifications.notify("timetable", 1, "solver_done", "t", "b")
        assert submitted == []

    def test_deleting_an_account_removes_its_devices(self, db, push_enabled):
        user = _user(db, "a@example.com")
        notifications.save_subscription(db, user.id, "https://push.example.com/1", "p", "a", None, [])
        db.execute(User.__table__.delete().where(User.__table__.c.id == user.id))
        db.commit()
        if test_engine.dialect.name == "sqlite":
            pytest.skip("SQLite sans PRAGMA foreign_keys : la cascade relève de PostgreSQL")
        assert db.execute(select(push_subscriptions)).all() == []


@pytest.mark.requires_modules("timetable_solver")
class TestSolverJobEnd:
    """Fin d'un calcul serveur (timetable_solver, executor.py::_notify_job_end) : le demandeur est
    prévenu selon l'issue lue en base ; rien pour un demandeur qui n'est pas un compte."""

    @pytest.fixture
    def job_end(self, monkeypatch, push_enabled):
        from backend.app.modules.timetable_solver.models import executor
        sent, job = [], {}
        monkeypatch.setattr(executor, "read_job", lambda db: dict(job))
        monkeypatch.setattr(executor.notifications, "notify", lambda *args: sent.append(args))

        class _Session:
            def close(self):
                pass

        def run(**values):
            job.clear()
            job.update(values)
            executor._notify_job_end(lambda slug: _Session(), "timetable")
        return run, sent

    def test_the_requester_is_told_how_the_job_ended(self, job_end):
        run, sent = job_end
        run(kind="COURSE_PLACEMENT", requested_by="7", outcome="done")
        run(kind="CLASSROOM_ASSIGNMENT", requested_by="7", outcome="failed")
        assert [(args[1], args[2]) for args in sent] == [(7, "solver_done"), (7, "solver_failed")]
        assert "Placement automatique" in sent[0][4]

    def test_no_notification_without_an_account_or_an_outcome(self, job_end):
        run, sent = job_end
        run(kind="COURSE_PLACEMENT", requested_by="w", outcome="done")
        run(kind="COURSE_PLACEMENT", requested_by="7", outcome=None)
        assert sent == []
