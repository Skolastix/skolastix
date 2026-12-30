"""
Identifiant de la compilation de l'interface sur chaque réponse d'API (`X-Skolastix-Build`,
core/build_id.py ; audit d'architecture SEP-3 point 3, avancé avec SEP-1) : l'interface le compare
au sien et propose de recharger après une mise à jour.
"""
import pytest
from fastapi.testclient import TestClient

from backend.app.core import build_id
from backend.app.core.config import settings
from backend.app.main import app

client = TestClient(app)


@pytest.fixture
def dist(tmp_path, monkeypatch):
    monkeypatch.setattr(settings.server, "frontend_dist", str(tmp_path))
    monkeypatch.setattr(build_id, "_cache", {"checked_at": 0.0, "mtime": None, "value": None})
    return tmp_path


def test_api_responses_carry_the_build_of_the_served_interface(dist):
    (dist / "build-id.txt").write_text("mj4x2k1\n", encoding="utf-8")
    response = client.get("/api/health")
    assert response.headers["X-Skolastix-Build"] == "mj4x2k1"


def test_no_header_without_a_compiled_interface(dist):
    assert "X-Skolastix-Build" not in client.get("/api/health").headers


def test_a_rebuilt_interface_is_seen_without_restarting(dist, monkeypatch):
    (dist / "build-id.txt").write_text("premiere", encoding="utf-8")
    assert client.get("/api/health").headers["X-Skolastix-Build"] == "premiere"
    path = dist / "build-id.txt"
    path.write_text("seconde", encoding="utf-8")
    import os
    os.utime(path, (path.stat().st_atime, path.stat().st_mtime + 5))
    monkeypatch.setitem(build_id._cache, "checked_at", 0.0)  # délai de relecture écoulé
    assert client.get("/api/health").headers["X-Skolastix-Build"] == "seconde"


def test_an_unprintable_identifier_is_ignored(dist):
    (dist / "build-id.txt").write_text("a\x00b", encoding="utf-8")
    assert "X-Skolastix-Build" not in client.get("/api/health").headers
