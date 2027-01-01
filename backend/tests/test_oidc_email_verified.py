"""
`email_verified` au retour d'un fournisseur OIDC (audit d'architecture du 2026-12-29, SEC-5
point 2) : auth_endpoints.py::oidc_callback range dans la session si le fournisseur garantit
l'adresse, et database.py::current_db_user ne promeut un compte « en attente » que dans ce cas
(voir test_instance_admin.py::TestPendingPairingPromotion).

Garantie : revendication `email_verified` vraie, ou fournisseur déclaré `trust_email: true` dans
instance.yaml (désactivé par défaut).
"""
import pytest
from fastapi.testclient import TestClient

from backend.app.core import instance_session
from backend.app.core.api import auth_endpoints
from backend.app.core.config import IdentityProviderConfig, settings
from backend.app.core.oidc import claim_is_true
from backend.app.main import app


class _FakeOidcClient:
    def __init__(self, userinfo: dict):
        self.userinfo = userinfo

    async def authorize_access_token(self, request):
        return {"userinfo": self.userinfo}


def _provider(trust_email: bool = False) -> IdentityProviderConfig:
    return IdentityProviderConfig(key="idp", label="Annuaire", protocol="oidc", trust_email=trust_email)


def _session_after_callback(monkeypatch, userinfo: dict, trust_email: bool = False, mapping: dict | None = None):
    monkeypatch.setattr(settings, "identity_providers", [_provider(trust_email)])
    monkeypatch.setattr(auth_endpoints.oauth, "create_client", lambda key: _FakeOidcClient(userinfo))
    monkeypatch.setattr(auth_endpoints, "claim_mapping_for",
                        lambda key: mapping or {"sub": "external_subject", "email": "email"})
    client = TestClient(app)
    response = client.get("/api/auth/oidc/callback/idp", follow_redirects=False)
    assert response.status_code in (302, 307)
    return instance_session._serializer.loads(client.cookies[instance_session.COOKIE_NAME])


class TestCallback:
    def test_a_verified_address_is_vouched_for(self, monkeypatch):
        data = _session_after_callback(monkeypatch, {"sub": "s1", "email": "a@example.fr", "email_verified": True})
        assert data["email_verified"] is True

    @pytest.mark.parametrize("claim", [False, "false", None, 1, "yes"])
    def test_an_unverified_or_missing_claim_is_not(self, monkeypatch, claim):
        userinfo = {"sub": "s1", "email": "a@example.fr"}
        if claim is not None:
            userinfo["email_verified"] = claim
        assert _session_after_callback(monkeypatch, userinfo)["email_verified"] is False

    def test_the_string_true_sent_by_some_providers_counts(self, monkeypatch):
        data = _session_after_callback(monkeypatch, {"sub": "s1", "email": "a@example.fr", "email_verified": "True"})
        assert data["email_verified"] is True

    def test_trust_email_vouches_without_the_claim(self, monkeypatch):
        data = _session_after_callback(monkeypatch, {"sub": "s1", "email": "a@example.fr"}, trust_email=True)
        assert data["email_verified"] is True

    def test_no_address_is_never_vouched_for(self, monkeypatch):
        data = _session_after_callback(monkeypatch, {"sub": "s1", "email_verified": True}, trust_email=True)
        assert data["email_verified"] is False

    def test_claim_mapping_can_name_the_claim(self, monkeypatch):
        mapping = {"sub": "external_subject", "mail": "email", "mail_checked": "email_verified"}
        data = _session_after_callback(monkeypatch, {"sub": "s1", "mail": "a@example.fr", "mail_checked": True}, mapping=mapping)
        assert (data["email"], data["email_verified"]) == ("a@example.fr", True)


class TestSession:
    def test_the_flag_survives_the_sliding_reissue(self, monkeypatch):
        from fastapi import Response
        from starlette.requests import Request

        response = Response()
        instance_session.set_session_cookie(response, provider_key="idp", subject="s1", email="a@example.fr", email_verified=True)
        token = response.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]
        request = Request({"type": "http", "headers": [(b"cookie", f"{instance_session.COOKIE_NAME}={token}".encode())]})
        monkeypatch.setattr(instance_session, "_REFRESH_THRESHOLD_SECONDS", -1)   # réémission forcée
        reissued = Response()
        session = instance_session.require_instance_session(request, reissued)
        assert session.email_verified is True
        new_token = reissued.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]
        assert instance_session._serializer.loads(new_token)["email_verified"] is True

    def test_a_cookie_issued_before_the_flag_is_not_vouched_for(self):
        from fastapi import Response
        from starlette.requests import Request

        token = instance_session._serializer.dumps({"provider_key": "idp", "subject": "s1", "email": "a@example.fr", "sid": "s"})
        request = Request({"type": "http", "headers": [(b"cookie", f"{instance_session.COOKIE_NAME}={token}".encode())]})
        assert instance_session.require_instance_session(request, Response()).email_verified is False


class TestConfig:
    def test_trust_email_is_off_by_default(self):
        assert IdentityProviderConfig(key="k", label="K", protocol="oidc").trust_email is False

    @pytest.mark.parametrize("value, expected", [(True, True), ("true", True), (" TRUE ", True), (False, False), ("1", False), (None, False)])
    def test_claim_is_true(self, value, expected):
        assert claim_is_true(value) is expected
