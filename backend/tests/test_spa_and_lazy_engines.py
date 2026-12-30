"""
Service de l'IHM compilée par le process FastAPI (core/spa.py), commun à tous les déploiements
compilés (serveur derrière Caddy, distribution Windows autonome), et registres de moteurs
paresseux (engine_protocol.lazy_engine — démarrer sans le paquet `timefold`).
"""
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route
from starlette.testclient import TestClient

from backend.app.core.spa import UI_CSP, SpaStaticFiles


@pytest.fixture
def spa_client(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>Skolastix</title>")
    (tmp_path / "assets" / "index-abc123.js").write_text("export const x = 1;")
    (tmp_path / "assets" / "solver_bg-abc123.wasm").write_bytes(b"\0asm\1\0\0\0")
    (tmp_path / "favicon.svg").write_text("<svg/>")
    (tmp_path / "sw.js").write_text("self.addEventListener('fetch', () => {});")
    (tmp_path / "manifest.webmanifest").write_text('{"name": "Skolastix"}')
    (tmp_path / "offline.html").write_text("<!doctype html><title>Hors ligne</title>")
    app = Starlette(routes=[
        Route("/api/health", lambda request: JSONResponse({"status": "online"})),
        Mount("/", SpaStaticFiles(tmp_path, "/api")),
    ])
    return TestClient(app)


def test_index_is_served_with_ui_csp_and_no_cache(spa_client):
    response = spa_client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["content-security-policy"] == UI_CSP
    assert "'wasm-unsafe-eval'" in UI_CSP and "'unsafe-eval'" not in UI_CSP.replace("'wasm-unsafe-eval'", "")


def test_unknown_route_falls_back_to_index(spa_client):
    response = spa_client.get("/timetable_root/timetable_viewer")
    assert response.status_code == 200 and "<title>Skolastix" in response.text


def test_unknown_api_route_stays_a_404(spa_client):
    assert spa_client.get("/api/does-not-exist").status_code == 404
    assert spa_client.get("/api").status_code == 404
    assert spa_client.get("/api/health").json() == {"status": "online"}


def test_missing_hashed_asset_is_a_real_404(spa_client):
    assert spa_client.get("/assets/index-old999.js").status_code == 404


def test_assets_have_forced_types_and_immutable_cache(spa_client):
    js = spa_client.get("/assets/index-abc123.js")
    assert js.headers["content-type"].startswith("text/javascript")
    assert "immutable" in js.headers["cache-control"]
    # Un Worker tire sa CSP de la réponse de son propre script : celle de l'IHM, pas celle de l'API.
    assert js.headers["content-security-policy"] == UI_CSP
    wasm = spa_client.get("/assets/solver_bg-abc123.wasm")
    assert wasm.headers["content-type"] == "application/wasm"


def test_installable_app_files_are_never_cached(spa_client):
    """Application installable (architecture.md § 32.D) : service worker, manifeste et page hors
    ligne ont des noms fixes, donc toujours revalidés, avec le type attendu par le navigateur."""
    sw = spa_client.get("/sw.js?build=abc")
    assert sw.status_code == 200
    assert sw.headers["content-type"].startswith("text/javascript")
    assert sw.headers["cache-control"] == "no-cache"
    manifest = spa_client.get("/manifest.webmanifest")
    assert manifest.headers["content-type"].startswith("application/manifest+json")
    assert manifest.headers["cache-control"] == "no-cache"
    assert spa_client.get("/offline.html").headers["cache-control"] == "no-cache"
    # Les autres fichiers de la racine gardent le comportement par défaut.
    assert "cache-control" not in spa_client.get("/favicon.svg").headers


def test_missing_build_answers_503_without_breaking_the_api(tmp_path):
    """IHM jamais compilée (`npm run build` pas lancé : dev, tests, CI) : le backend démarre et
    l'API répond ; l'IHM répond un 503 explicite au lieu de faire échouer le démarrage."""
    app = Starlette(routes=[
        Route("/api/health", lambda request: JSONResponse({"status": "online"})),
        Mount("/", SpaStaticFiles(tmp_path / "dist-absent", "/api")),
    ])
    client = TestClient(app)
    assert client.get("/api/health").status_code == 200
    for path in ("/", "/timetable_root/timetable_viewer"):
        response = client.get(path)
        assert response.status_code == 503
        assert "npm run build" in response.text
    assert client.get("/assets/index-abc123.js").status_code == 404


def test_the_real_application_serves_the_ui_and_keeps_api_404s_as_json():
    """Montage réel de main.py, dans TOUS les déploiements (plus de branche selon la config) :
    `/` et les routes de l'IHM sortent de core/spa.py, une route d'API inconnue reste un 404 JSON,
    et le healthcheck vit sous /api."""
    from backend.app.main import app
    client = TestClient(app)
    root = client.get("/")
    assert root.status_code in (200, 503)  # 503 si frontend/dist n'a pas été compilé ici
    assert root.headers["content-type"].startswith(("text/html", "text/plain"))
    assert client.get("/api/does-not-exist").headers["content-type"].startswith("application/json")
    assert client.get("/api/health").json()["status"] == "online"


@pytest.mark.requires_modules("timetable_solver")
def test_lazy_engine_resolves_only_when_selected():
    # Import dans le test : sans le module (passe « sans module », architecture.md § 28.D), le
    # reste du fichier tourne.
    from backend.app.modules.timetable_solver.models.engine_protocol import lazy_engine, resolve_engine

    registry = {
        "solverforge": lazy_engine("backend.app.modules.timetable_solver.models.engine_protocol", "TerminationPolicy"),
        "absent": lazy_engine("module_qui_n_existe_pas.adapter", "ENGINE"),
    }
    from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy
    assert resolve_engine(registry, "solverforge") is TerminationPolicy
    with pytest.raises(NotImplementedError, match="indisponible dans cette installation"):
        resolve_engine(registry, "absent")
    with pytest.raises(NotImplementedError, match="non disponible"):
        resolve_engine(registry, "inconnu")


@pytest.mark.requires_modules("timetable_solver")
def test_entry_registries_do_not_import_timefold_eagerly():
    import importlib
    for name in ("course_placement_solver", "classroom_assignment_solver", "optimize_pipeline_solver"):
        module = importlib.import_module(f"backend.app.modules.timetable_solver.models.{name}")
        registries = [v for k, v in vars(module).items() if k.endswith("_ENGINES")]
        assert registries, name
        for registry in registries:
            assert all(isinstance(entry, str) for entry in registry.values()), name
