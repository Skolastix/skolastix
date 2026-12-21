"""
Vérification de bout en bout de la mise à jour automatique (plan §3.3, point 5), rejouée sous
Linux avec de VRAIS process du lanceur :

1. une installation versionnée `app-0.1.0` (interpréteur = petit script qui délègue au venv de
   développement, même rôle que `python/pythonw.exe` dans la distribution Windows) ;
2. un flux de test local (http.server sur 127.0.0.1) qui publie `latest.json` + l'archive 0.2.0 ;
3. la 0.1.0 démarre avec --update-now : détecte, télécharge, vérifie le SHA-256, extrait
   `app-0.2.0`, se relance en 0.2.0 qui bascule le pointeur et démarre ;
4. un manifeste 0.3.0 au hash FAUX, puis un flux injoignable (« réseau coupé ») : rien n'est
   appliqué, la version active reste 0.2.0 et le serveur continue de tourner.

Ce qui reste propre à Windows (jonction NTFS au lieu du lien symbolique, pythonw.exe, registre)
n'est pas couvert ici — voir desktop/README.md, « Vérifications restant à faire sur Windows ».
"""
import hashlib
import http.server
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name == "nt", reason="scénario Linux (lien symbolique, interpréteur script)")

DESKTOP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = DESKTOP_DIR.parent
LAUNCHER_SRC = DESKTOP_DIR / "skolastix_desktop"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _version_files(version: str, manifest_url: str, broken: bool = False) -> dict:
    """Contenu d'un dossier app-<version> (chemin relatif -> (octets, mode)). `broken` : une
    version dont le serveur refuse de démarrer (retour arrière automatique attendu)."""
    wrapper = (
        "#!/bin/sh\n"
        'HERE="$(cd "$(dirname "$0")/../.." && pwd)"\n'
        f'PYTHONPATH="$HERE/app:{REPO_ROOT}" exec "{sys.executable}" "$@"\n'
    )
    files = {
        "build-info.json": (json.dumps({"version": version, "update_manifest_url": manifest_url}).encode(), 0o644),
        "python/bin/python3": (wrapper.encode(), 0o755),
        "frontend/index.html": (f"<!doctype html><title>Skolastix {version}</title>".encode(), 0o644),
    }
    for path in LAUNCHER_SRC.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            data = path.read_bytes()
            if broken and path.name == "server.py":
                data = data.replace(
                    b"        import uvicorn\n",
                    b"        raise ServerStartError('version de test volontairement cassee')\n", 1)
            files[f"app/skolastix_desktop/{path.relative_to(LAUNCHER_SRC)}"] = (data, 0o644)
    return files


def _write_version_dir(install_root: Path, version: str, manifest_url: str) -> None:
    for rel, (data, mode) in _version_files(version, manifest_url).items():
        target = install_root / f"app-{version}" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(mode)


def _write_archive(path: Path, version: str, manifest_url: str, broken: bool = False) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for rel, (data, mode) in _version_files(version, manifest_url, broken).items():
            info = zipfile.ZipInfo(f"app-{version}/{rel}", (2020, 1, 1, 0, 0, 0))
            info.external_attr = mode << 16
            archive.writestr(info, data)


def _publish(feed: Path, version: str, base_url: str, manifest_url: str, corrupt_hash: bool = False,
             broken: bool = False) -> None:
    archive = feed / f"Skolastix-{version}-win-x64.zip"
    _write_archive(archive, version, manifest_url, broken)
    sha = hashlib.sha256(archive.read_bytes()).hexdigest()
    if corrupt_hash:
        sha = "0" * 64
    (feed / "latest.json").write_text(json.dumps({
        "version": version, "url": f"{base_url}/{archive.name}", "sha256": sha, "size": archive.stat().st_size,
    }))


def _wait_for(predicate, timeout: float, what: str):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.5)
    raise AssertionError(f"Délai dépassé : {what}")


def _instance(data_root: Path):
    try:
        return json.loads((data_root / "instance.json").read_text())
    except (OSError, ValueError):
        return None


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


@pytest.fixture
def feed(tmp_path):
    directory = tmp_path / "feed"
    directory.mkdir()
    handler = lambda *a, **kw: http.server.SimpleHTTPRequestHandler(*a, directory=str(directory), **kw)
    handler.log_message = lambda *a, **kw: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield directory, f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def test_update_detected_verified_applied_and_bad_hash_refused(tmp_path, feed):
    feed_dir, base_url = feed
    manifest_url = f"{base_url}/latest.json"
    install, data_root = tmp_path / "install", tmp_path / "data"
    port = _free_port()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SKOLASTIX", "KLEPSYDRIX", "SERVER__", "SOLVER_", "TIMETABLE_SOLVER__"))}
    env["SKOLASTIX_HOME"] = str(data_root)

    _write_version_dir(install, "0.1.0", manifest_url)
    (install / "current.txt").write_text("app-0.1.0\n")
    _publish(feed_dir, "0.2.0", base_url, manifest_url)

    launcher = [str(install / "app-0.1.0" / "python" / "bin" / "python3"), "-m", "skolastix_desktop",
                "--no-tray", "--background", "--port", str(port)]
    first = subprocess.Popen([*launcher, "--init-demo", "--update-now"], env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    new_pid = None
    try:
        # 0.1.0 -> télécharge, vérifie, extrait, se relance en 0.2.0 (process DISTINCT).
        info = _wait_for(lambda: (i := _instance(data_root)) and i["version"] == "0.2.0" and i, 240,
                         "la 0.2.0 n'a jamais pris la main")
        new_pid = info["pid"]
        assert new_pid != first.pid
        first.wait(timeout=60)
        assert (install / "current.txt").read_text().strip() == "app-0.2.0"
        assert (install / "previous.txt").read_text().strip() == "app-0.1.0"
        assert os.path.realpath(install / "current") == str(install / "app-0.2.0")
        assert not list((tmp_path / "data").glob("**/*.partial-*"))
        launcher_log = (data_root / "logs" / "launcher.log").read_text(encoding="utf-8")
        assert "Mise à jour appliquée : version 0.2.0 active." in launcher_log

        # Le serveur 0.2.0 répond.
        with socket.create_connection(("127.0.0.1", port), timeout=5):
            pass
    finally:
        if new_pid and _pid_alive(new_pid):
            os.kill(new_pid, signal.SIGTERM)
            _wait_for(lambda: not _pid_alive(new_pid), 60, "arrêt de la 0.2.0")
        if first.poll() is None:
            first.kill()

    # --- Hash invalide : aucune mise à jour appliquée -------------------------------------------
    _publish(feed_dir, "0.3.0", base_url, manifest_url, corrupt_hash=True)
    # --- puis flux injoignable (« réseau coupé ») ------------------------------------------------
    for scenario in ("bad-hash", "network-down"):
        if scenario == "network-down":
            dead = f"http://127.0.0.1:{_free_port()}/latest.json"
            (data_root / "desktop.json").write_text(json.dumps({"update": {"manifest_url": dead}}))
        proc = subprocess.Popen([*[str(install / "app-0.2.0" / "python" / "bin" / "python3")], *launcher[1:], "--update-now"],
                                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            _wait_for(lambda: (i := _instance(data_root)) and i["pid"] == proc.pid, 120, f"démarrage ({scenario})")
            expected = "abandonnée" if scenario == "bad-hash" else "Vérification des mises à jour impossible"
            _wait_for(lambda: expected in (data_root / "logs" / "launcher.log").read_text(encoding="utf-8"), 60,
                      f"refus journalisé ({scenario})")
            assert proc.poll() is None, "le serveur doit continuer de tourner"
            assert (install / "current.txt").read_text().strip() == "app-0.2.0"
            assert not (install / "app-0.3.0").exists()
            assert not list(install.glob("app-0.3.0.partial-*"))
        finally:
            proc.send_signal(signal.SIGTERM)
            proc.wait(timeout=60)


def test_a_version_that_cannot_start_rolls_back_automatically(tmp_path, feed):
    feed_dir, base_url = feed
    manifest_url = f"{base_url}/latest.json"
    install, data_root = tmp_path / "install", tmp_path / "data"
    port = _free_port()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SKOLASTIX", "KLEPSYDRIX", "SERVER__", "SOLVER_", "TIMETABLE_SOLVER__"))}
    env["SKOLASTIX_HOME"] = str(data_root)

    _write_version_dir(install, "0.1.0", manifest_url)
    (install / "current.txt").write_text("app-0.1.0\n")
    _publish(feed_dir, "0.2.0", base_url, manifest_url, broken=True)

    first = subprocess.Popen(
        [str(install / "app-0.1.0" / "python" / "bin" / "python3"), "-m", "skolastix_desktop",
         "--no-tray", "--background", "--port", str(port), "--init-demo", "--update-now"],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    back_pid = None
    try:
        log = data_root / "logs" / "launcher.log"
        _wait_for(lambda: log.exists() and "retour à app-0.1.0" in log.read_text(encoding="utf-8"), 240,
                  "retour arrière automatique")
        # La 0.1.0 reprend la main (troisième process), pointeur rétabli, 0.2.0 plus reproposée.
        info = _wait_for(lambda: (i := _instance(data_root)) and i["version"] == "0.1.0" and i["pid"] != first.pid and i,
                         120, "redémarrage de la 0.1.0")
        back_pid = info["pid"]
        assert (install / "current.txt").read_text().strip() == "app-0.1.0"
        assert os.path.realpath(install / "current") == str(install / "app-0.1.0")
        assert json.loads((data_root / "desktop.json").read_text())["update"]["skipped_version"] == "0.2.0"
    finally:
        if back_pid and _pid_alive(back_pid):
            os.kill(back_pid, signal.SIGTERM)
            _wait_for(lambda: not _pid_alive(back_pid), 60, "arrêt de la 0.1.0")
        if first.poll() is None:
            first.kill()
