"""
Bout en bout sur le BUNDLE CONSTRUIT et servi par `spa.py`, avec la politique de sécurité du contenu
de production — audit d'architecture du 2026-12-29, SEP-2 (architecture.md § 5.F, « Conditions d'interface déclaratives », et § 23.C).

Pourquoi ce test existe : les expressions JavaScript des écrans (`new Function`) échouaient en
silence en production, parce que `script-src 'self' 'wasm-unsafe-eval'` interdit `eval`, alors que
le serveur de développement Vite, sur lequel tournent les autres tests de bout en bout, ne pose
aucune politique. Ici, tout est celui de la production : `vite build`, le service de l'IHM par le
process FastAPI (`core/spa.py`), sa politique, un vrai Chromium.

Le test démarre une instance temporaire (SQLite, base créée et remplie par
`spa_bundle_bootstrap.py`), la sert avec uvicorn, puis pilote Chromium (`spa_bundle_harness.mjs`) :
- la politique est bien posée (sans 'unsafe-eval') et appliquée (un script inline est refusé) ;
- aucune violation de la politique pendant le parcours ;
- une condition d'écran (`readOnlyExpr` du « Motif de sortie » d'un élève) s'applique, et suit la
  saisie.

Lancement, après construction du bundle (`cd frontend && npm run build`, ou un autre dossier
désigné par SKOLASTIX_E2E_DIST) :

    SKOLASTIX_E2E_BUNDLE=1 backend/.venv/bin/python -m pytest backend/tests/test_spa_bundle_e2e.py

Hors de cette variable, le test est ignoré : un bundle plus ancien que le code donnerait un faux
échec, et la suite ordinaire ne construit pas l'IHM.
"""
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
FRONTEND = REPO / "frontend"
DIST = Path(os.environ.get("SKOLASTIX_E2E_DIST", FRONTEND / "dist"))
CHROMIUM = os.environ.get("SKOLASTIX_E2E_CHROMIUM", "/usr/bin/chromium-browser")
HERE = Path(__file__).resolve().parent

pytestmark = [
    pytest.mark.skipif(not os.environ.get("SKOLASTIX_E2E_BUNDLE"), reason="test de bout en bout du bundle : SKOLASTIX_E2E_BUNDLE=1"),
    pytest.mark.requires_modules("base_school_french"),
]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_until_up(url: str, process: subprocess.Popen, timeout: float = 60) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"le serveur s'est arrêté : {process.stdout.read() if process.stdout else ''}")
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except OSError:
            time.sleep(0.5)
    raise TimeoutError(f"serveur injoignable : {url}")


def test_conditions_work_in_the_built_bundle_under_the_production_csp(tmp_path):
    from backend.app.core.modules import loaded_modules
    from backend.app.core.spa import UI_CSP

    for requirement in (DIST / "index.html", Path(CHROMIUM), FRONTEND / "node_modules" / "playwright-core"):
        if not requirement.exists():
            pytest.fail(f"prérequis absent : {requirement}")
    if shutil.which("node") is None:
        pytest.fail("prérequis absent : node")

    modules = [manifest.name for manifest in loaded_modules()]
    config = tmp_path / "instance.yaml"
    config.write_text(json.dumps({
        "database": {"backend": "sqlite", "directory": str(tmp_path / "db")},
        "secret_key": secrets.token_urlsafe(48),
        "identity_providers": [{"key": "local", "label": "Compte local", "protocol": "local_password", "active": True}],
        "modules": modules,
        "modules_acknowledged": modules,
        "server": {"frontend_dist": str(DIST)},
    }), encoding="utf-8")
    (tmp_path / "db").mkdir()
    env = {**os.environ, "SKOLASTIX_CONFIG": str(config)}
    # La base par défaut de l'instance (db_registry.DEFAULT_DB_NAME), ouverte dès le démarrage.
    database, email, password = "timetable", "bundle@skolastix.test", f"Bundle-{secrets.token_urlsafe(9)}-9a!"

    bootstrap = subprocess.run(
        [sys.executable, "-m", "backend.tests.spa_bundle_bootstrap", database, email, password],
        cwd=REPO, env=env, capture_output=True, text=True, timeout=300,
    )
    assert bootstrap.returncode == 0, bootstrap.stderr[-3000:]
    student_id = json.loads(bootstrap.stdout.strip().splitlines()[-1])["student_id"]

    port = _free_port()
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=REPO, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        base_url = f"http://127.0.0.1:{port}"
        _wait_until_up(f"{base_url}/", server)
        run = subprocess.run(
            ["node", str(HERE / "spa_bundle_harness.mjs"), base_url, database, email, password,
             str(student_id), CHROMIUM, str(FRONTEND)],
            capture_output=True, text=True, timeout=180,
        )
        # Le début de l'erreur dit quel élément Playwright attendait ; la fin, l'état de la page.
        assert run.returncode == 0, (run.stderr if len(run.stderr) <= 6000
                                     else f"{run.stderr[:3500]}\n[…]\n{run.stderr[-2500:]}")
        report = json.loads(run.stdout.strip().splitlines()[-1])
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()

    # La page est servie avec la politique de production, et le navigateur l'applique.
    assert report["csp"] == UI_CSP
    assert "unsafe-eval" not in report["csp"].replace("wasm-unsafe-eval", "")
    assert report["inlineScriptBlocked"] is True
    # Aucune violation pendant le parcours, hormis le script inline que le test injecte exprès.
    assert [v for v in report["violations"] if v != "script-src-elem inline"] == []
    assert [e for e in report["consoleErrors"] if "EvalError" in e or "Evaluating a string as JavaScript" in e] == []
    # La condition déclarative s'applique, et suit la saisie.
    assert report["exitReason"] == {"withoutExitDate": True, "withExitDate": False}
