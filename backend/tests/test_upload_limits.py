"""
Plafond de taille des corps de requête (core/upload_limits.py). Le durcissement de l'analyse XML du
flux STS-web, longtemps réuni ici (même risque : un fichier fourni par l'utilisateur qui coûte au
serveur bien plus que sa propre taille), a suivi le flux dans le module base_school_french.
"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.core.config import ServerConfig, settings
from backend.app.core.upload_limits import ContentLengthLimitMiddleware, assert_within_limit


@pytest.fixture(autouse=True)
def _small_limits():
    original = settings.server
    settings.server = ServerConfig(max_upload_mb=1, max_restore_upload_mb=5)
    yield
    settings.server = original


@pytest.fixture
def client():
    app = FastAPI()
    app.add_middleware(ContentLengthLimitMiddleware)

    @app.post("/api/generic/teachers")
    def create():
        return {"status": "ok"}

    @app.post("/api/instance/admin/databases/college-a/restore")
    def restore():
        return {"status": "ok"}

    return TestClient(app)


class TestContentLengthLimit:
    def test_an_ordinary_body_passes(self, client):
        assert client.post("/api/generic/teachers", content=b"x" * 1024).status_code == 200

    def test_an_oversized_body_is_refused_with_413(self, client):
        response = client.post("/api/generic/teachers", content=b"x" * (2 * 1024 * 1024))

        assert response.status_code == 413
        assert "1 Mo" in response.json()["detail"]

    def test_restore_has_its_own_larger_limit(self, client):
        """Une sauvegarde d'établissement pèse légitimement bien plus qu'une photo."""
        body = b"x" * (2 * 1024 * 1024)  # au-delà du plafond ordinaire, sous celui de restore

        assert client.post("/api/instance/admin/databases/college-a/restore", content=body).status_code == 200

    def test_the_restore_limit_is_not_unlimited(self, client):
        response = client.post(
            "/api/instance/admin/databases/college-a/restore",
            content=b"x" * (6 * 1024 * 1024),
        )
        assert response.status_code == 413


def _chunks(total: int, size: int = 64 * 1024):
    """Corps envoyé par morceaux (`Transfer-Encoding: chunked`), donc SANS `Content-Length`."""
    sent = 0
    while sent < total:
        part = min(size, total - sent)
        sent += part
        yield b"x" * part


@pytest.fixture
def reading_client():
    """Routes qui LISENT leur corps — comme toutes les routes JSON de l'application."""
    from pydantic import BaseModel
    from starlette.requests import Request

    class Payload(BaseModel):
        identifier: str = ""

    app = FastAPI()
    app.add_middleware(ContentLengthLimitMiddleware)

    @app.post("/api/auth/login/local")
    def login(payload: Payload):
        return {"status": "ok"}

    @app.post("/api/raw")
    async def raw(request: Request):
        return {"size": len(await request.body())}

    return TestClient(app)


class TestBytesAreCounted:
    """Audit d'architecture du 2026-12-29, SEC-4 « corps de requête sans plafond réel » : sans
    `Content-Length`, le corps passait sans limite, lu en mémoire avant toute authentification."""

    def test_a_chunked_body_over_the_limit_gets_a_413(self, reading_client):
        response = reading_client.post("/api/auth/login/local", content=_chunks(3 * 1024 * 1024),
                                       headers={"Content-Type": "application/json"})
        assert response.status_code == 413
        assert "1 Mo" in response.json()["detail"]

    def test_a_chunked_body_over_the_limit_read_as_raw_bytes_gets_a_413(self, reading_client):
        assert reading_client.post("/api/raw", content=_chunks(3 * 1024 * 1024)).status_code == 413

    def test_a_chunked_body_within_the_limit_passes(self, reading_client):
        response = reading_client.post("/api/raw", content=_chunks(512 * 1024))
        assert response.status_code == 200
        assert response.json() == {"size": 512 * 1024}

    def test_reading_stops_at_the_limit(self):
        """Au niveau ASGI : un en-tête qui ment (petit), des morceaux qui continuent — la lecture
        s'arrête au premier morceau qui fait dépasser la limite, le reste n'est jamais demandé."""
        import asyncio

        requested = []

        async def receive():
            requested.append(1)
            if len(requested) > 50:   # sans plafond, l'application lirait sans fin
                raise RuntimeError("corps lu sans limite")
            return {"type": "http.request", "body": b"x" * (256 * 1024), "more_body": True}

        async def app(scope, receive, send):
            while True:
                await receive()

        sent = []

        async def send(message):
            sent.append(message)

        scope = {"type": "http", "method": "POST", "path": "/api/raw", "headers": [(b"content-length", b"10")]}
        asyncio.run(ContentLengthLimitMiddleware(app)(scope, receive, send))
        assert sent[0]["status"] == 413
        assert len(requested) == 5   # 4 × 256 Ko = 1 Mo tout juste ; le 5e morceau dépasse

    def test_the_real_login_route_refuses_before_authentication(self):
        from backend.app.main import app

        response = TestClient(app).post("/api/auth/login/local", content=_chunks(3 * 1024 * 1024),
                                        headers={"Content-Type": "application/json", "X-Skolastix-Database": "timetable"})
        assert response.status_code == 413


class TestPerFieldMessage:
    def test_says_which_file_is_too_large(self):
        with pytest.raises(ValueError, match="Le fichier STS-web"):
            assert_within_limit(b"x" * (2 * 1024 * 1024), "Le fichier STS-web")

    def test_a_file_within_the_limit_is_returned_unchanged(self):
        data = b"contenu"
        assert assert_within_limit(data) is data


# TestXmlHardening (durcissement de l'analyse XML du flux STS-web) : déplacé avec le flux dans le
# module base_school_french (modules/base_school_french/tests/test_sts_flux_hardening.py).
