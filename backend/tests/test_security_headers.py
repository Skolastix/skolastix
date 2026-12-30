"""
En-têtes de sécurité (core/security_headers.py). Rappel de portée : ces en-têtes valent pour les
réponses de l'API, pas pour l'IHM — la CSP qui protège la page HTML est servie avec index.html par
core/spa.py (voir test_spa_and_lazy_engines.py).
"""
from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.core.security_headers import API_CSP, HSTS_VALUE
from backend.app.main import app

client = TestClient(app)


def test_api_response_carries_the_security_headers():
    response = client.get("/api/health")  # healthcheck : aucune session requise

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "same-origin"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["content-security-policy"] == API_CSP


def test_interactive_documentation_keeps_working():
    """Swagger UI est une vraie page HTML qui charge ses scripts depuis un CDN : `default-src
    'none'` la rendrait blanche. La documentation reste un outil de travail du projet."""
    response = client.get("/api/docs")

    assert response.status_code == 200
    assert "content-security-policy" not in response.headers
    assert response.headers["x-content-type-options"] == "nosniff"  # les autres restent posés


def test_hsts_only_when_the_instance_is_published_in_https(monkeypatch):
    """HSTS d'un an quand `server.public_base_url` est en https, jamais en développement (audit
    d'architecture, SEC-5 point 4). Posé aussi sur l'IHM : le middleware enveloppe spa.py."""
    monkeypatch.setattr(settings.server, "public_base_url", "http://localhost:3000")
    assert "strict-transport-security" not in client.get("/api/health").headers

    monkeypatch.setattr(settings.server, "public_base_url", "https://skolastix.exemple.fr")
    assert client.get("/api/health").headers["strict-transport-security"] == HSTS_VALUE == "max-age=31536000"
    assert client.get("/").headers["strict-transport-security"] == HSTS_VALUE
