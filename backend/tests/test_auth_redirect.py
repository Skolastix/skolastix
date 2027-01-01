"""
Redirection après connexion : audit d'architecture du 2026-12-29, SEC-4 « redirection ouverte »
(api/auth_endpoints.py::safe_next ; même règle que frontend/src/utils/safeNext.ts, mêmes cas de
test que safeNext.test.ts).

- `next` vers un autre site, `//site`, `/\\site`, `javascript:` : remplacé par `/` ;
- `next` ne voyage plus dans l'adresse de retour envoyée au fournisseur d'identité (où, collé sans
  encodage, un `&` y ajoutait des paramètres) : il attend dans la session, contrôlé, et le retour
  y redirige.
"""
import pytest
from fastapi.testclient import TestClient
from starlette.responses import RedirectResponse

from backend.app.core.api import auth_endpoints
from backend.app.core.api.auth_endpoints import safe_next
from backend.app.main import app


class TestSafeNext:
    @pytest.mark.parametrize("value", [
        "/", "/emplois-du-temps", "/admin?tab=bases#x", "/cours/12?next=/autre", "/chemin:avec:deux-points",
    ])
    def test_a_path_of_the_application_is_kept(self, value):
        assert safe_next(value) == value

    @pytest.mark.parametrize("value", [
        "https://site-piege.example", "http://site-piege.example/login", "//site-piege.example",
        "/\\site-piege.example", "javascript:alert(1)", "JaVaScRiPt:alert(1)",
        "data:text/html,<script>alert(1)</script>", "site-piege.example", "",
        "/\t/site-piege.example", "/\n/site-piege.example", "/\x00", None,
    ])
    def test_another_destination_is_replaced(self, value):
        assert safe_next(value) == "/"

    def test_the_default_can_be_chosen(self):
        assert safe_next("https://x.example", "/admin") == "/admin"


class _FakeOidcClient:
    """Fournisseur d'identité simulé : enregistre l'adresse de retour demandée, rend un jeton."""

    def __init__(self):
        self.redirect_uris: list[str] = []

    async def authorize_redirect(self, request, redirect_uri):
        self.redirect_uris.append(redirect_uri)
        return RedirectResponse(url="https://idp.example/authorize?state=abc")

    async def authorize_access_token(self, request):
        return {"userinfo": {"sub": "sujet-1", "email": "a@example.fr"}}


@pytest.fixture
def idp(monkeypatch):
    fake = _FakeOidcClient()
    monkeypatch.setattr(auth_endpoints.oauth, "create_client", lambda key: fake if key == "idp" else None)
    monkeypatch.setattr(auth_endpoints, "claim_mapping_for", lambda key: {"sub": "external_subject", "email": "email"})
    return fake


def _round_trip(next_value: str, idp: _FakeOidcClient) -> str:
    client = TestClient(app)
    response = client.get("/api/auth/oidc/login/idp", params={"next": next_value}, follow_redirects=False)
    assert response.status_code in (302, 307)
    callback = client.get("/api/auth/oidc/callback/idp", follow_redirects=False)
    assert callback.status_code in (302, 307)
    return callback.headers["location"]


class TestOidcRoundTrip:
    @pytest.mark.parametrize("value", ["https://site-piege.example", "//site-piege.example", "/\\site-piege.example"])
    def test_an_outside_destination_ends_on_the_home_page(self, idp, value):
        assert _round_trip(value, idp) == "/"

    def test_an_application_path_is_restored_from_the_session(self, idp):
        assert _round_trip("/emplois-du-temps?x=1&y=2", idp) == "/emplois-du-temps?x=1&y=2"

    def test_the_return_address_sent_to_the_provider_is_fixed(self, idp):
        _round_trip("/a?x=1&redirect_uri=https://site-piege.example", idp)
        _round_trip("/b", idp)
        assert len(set(idp.redirect_uris)) == 1
        assert "?" not in idp.redirect_uris[0] and "next" not in idp.redirect_uris[0]

    def test_a_callback_parameter_no_longer_chooses_the_destination(self, idp):
        client = TestClient(app)
        client.get("/api/auth/oidc/login/idp", params={"next": "/b"}, follow_redirects=False)
        callback = client.get("/api/auth/oidc/callback/idp", params={"next": "https://site-piege.example"}, follow_redirects=False)
        assert callback.headers["location"] == "/b"
