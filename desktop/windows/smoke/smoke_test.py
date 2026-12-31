"""
Test de fumée de la distribution Windows, sur un vrai Windows : le runner GitHub `windows-2025`,
dont la session de bureau est ouverte (fenêtres, zone de notification, captures d'écran). Lancé
par le workflow « Distribution Windows » (.github/workflows/windows-package.yml), lui-même appelé
par « Publier une version » ; voir desktop/README.md, « Test de fumée sur un runner Windows ».

Usage (compte administrateur de la session de bureau, machine jetable : le script crée un compte
local et installe Skolastix deux fois) :

    python desktop/windows/smoke/smoke_test.py --installer dist\\Skolastix-X.Y.Z-setup.exe --out verification

Déroulé :
 1. installation silencieuse par un compte STANDARD créé pour l'occasion, via une tâche planifiée
    de niveau « limité » : ce compte ne peut obtenir aucune élévation, donc la réussite prouve que
    l'installateur n'en demande pas. Vérifie la jonction `current`, le raccourci du menu Démarrer,
    la désinstallation déclarée dans HKCU, l'absence du démarrage automatique et du raccourci du
    Bureau (cases décochées par défaut), et que l'interpréteur embarqué démarre ;
 2. installation silencieuse par le compte de la session, puis lancement par le raccourci du menu
    Démarrer, comme le ferait un utilisateur ;
 3. assistant du premier lancement (Tk) piloté au clavier : choix de la base de démonstration ;
 4. serveur qui répond, aucune console ouverte, et un deuxième lancement qui ne crée pas de second
    serveur ;
 5. connexion au compte de démonstration et impression d'un PDF (Pango, dans le processus
    d'impression séparé) ;
 6. icône de la zone de notification retrouvée, menu ouvert, « Quitter » : plus aucun processus
    Skolastix, port libéré ;
 7. désinstallation silencieuse : elle se termine sans attendre de réponse, retire le programme,
    ses raccourcis et sa clé HKCU, et CONSERVE les données (réponse par défaut « Non »).

Chaque étape laisse des captures d'écran et une ligne dans summary.md (repris dans le résumé du
job), dans le dossier --out publié comme pièce jointe du run : c'est ce qu'on regarde avant de
publier la Release. Ce qui demande une vraie session utilisateur (fenêtre UAC, fermeture et
réouverture de session) reste à vérifier à la main.
"""
import argparse
import ctypes
import http.cookiejar
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterator, List, Optional, Tuple

APP_NAME = "Skolastix"
# DEFAULT_PORT de desktop/skolastix_desktop/settings_store.py : aucun desktop.json n'existe encore.
PORT = 47390
BASE_URL = f"http://127.0.0.1:{PORT}"
# Compte et base de démonstration (backend/app/demo/init_demo.py, assistant du premier lancement).
DEMO_DB = "timetable"
DEMO_IDENTIFIER = "demo@skolastix.app"
DEMO_PASSWORD = "Demo1234!"
PREFERRED_REPORT = "timetable_division"
WIZARD_TITLE_RE = r"^Skolastix .* premi.re utilisation$"
STANDARD_USER = "skxstandard"
TASK_NAME = "SkolastixSmokeStandardUser"
SHARED_DIR = Path(r"C:\SkolastixSmoke")
UNINSTALL_KEY = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Skolastix"
RUN_KEY = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run"
SID_ADMINISTRATORS = "S-1-5-32-544"
SID_USERS = "S-1-5-32-545"

MANUAL_CHECKS = [
    "aucune fenêtre UAC lors d'une installation interactive par un compte standard (le test le "
    "prouve en silencieux : l'installateur n'a pas besoin d'élévation) ;",
    "« Démarrer avec Windows » : fermer puis rouvrir la session, le serveur est actif sans conflit "
    "de port ;",
    "mise à jour réelle depuis la Release précédente (desktop/README.md, point 7).",
]


class Abort(Exception):
    """Échec qui rend les étapes suivantes sans objet."""


# --- Compte rendu ------------------------------------------------------------------------------

class Report:
    def __init__(self, out: Path, version: str):
        self.out = out
        self.version = version
        self.out.mkdir(parents=True, exist_ok=True)
        self.checks: List[Tuple[str, str, bool, str]] = []
        self.shots: List[str] = []
        self.step_name = ""

    def check(self, label: str, ok: bool, detail: object = "") -> bool:
        detail = str(detail).strip()
        self.checks.append((self.step_name, label, bool(ok), detail))
        print(f"  {'OK   ' if ok else 'ÉCHEC'} {label}{' — ' + detail if detail else ''}", flush=True)
        return bool(ok)

    def require(self, label: str, ok: bool, detail: object = "") -> None:
        """Vérification dont l'échec rend la suite de l'étape (et des suivantes) sans objet."""
        if not self.check(label, ok, detail):
            raise Abort(label)

    def screenshot(self, name: str, bbox: Optional[Tuple[int, int, int, int]] = None) -> Optional[Path]:
        from PIL import ImageGrab
        path = self.out / f"{len(self.shots) + 1:02d}-{name}.png"
        try:
            ImageGrab.grab(bbox=bbox, all_screens=bbox is None).save(path)
        except Exception as exc:  # noqa: BLE001 — session sans bureau, fenêtre disparue entre-temps…
            print(f"  (capture « {name} » impossible : {exc})", flush=True)
            return None
        self.shots.append(path.name)
        print(f"  capture : {path.name}", flush=True)
        return path

    @contextmanager
    def step(self, name: str) -> Iterator[None]:
        self.step_name = name
        print(f"\n== {name}", flush=True)
        try:
            yield
        except Abort:
            self.screenshot("echec")
            raise
        except Exception as exc:
            traceback.print_exc()
            self.check("erreur inattendue", False, f"{type(exc).__name__}: {exc}")
            self.screenshot("echec")
            raise Abort(str(exc)) from exc

    @property
    def failed(self) -> bool:
        return any(not ok for _, _, ok, _ in self.checks)

    def write_summary(self) -> str:
        status = "❌ échec" if self.failed else "✅ réussi"
        lines = [
            f"## Test de fumée Windows — Skolastix {self.version} : {status}",
            "",
            "| Étape | Vérification | Résultat |",
            "|---|---|---|",
        ]
        for step, label, ok, detail in self.checks:
            cell = "✅" if ok else "❌"
            if detail:
                cell += " " + detail.replace("|", "\\|").replace("\n", " ")[:300]
            lines.append(f"| {step} | {label} | {cell} |")
        lines += [
            "",
            "Captures d'écran et journaux : pièce jointe **verification-windows** de ce run "
            f"({len(self.shots)} captures). À regarder avant de publier la Release.",
            "",
            "Reste à vérifier à la main, sur une vraie session :",
            "",
            *[f"- {item}" for item in MANUAL_CHECKS],
            "",
        ]
        text = "\n".join(lines)
        (self.out / "summary.md").write_text(text, encoding="utf-8")
        summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary_file:
            with open(summary_file, "a", encoding="utf-8") as fh:
                fh.write(text + "\n")
        return text


# --- Outils -------------------------------------------------------------------------------------

def run(args: List[str], timeout: float = 600, env: Optional[dict] = None) -> subprocess.CompletedProcess:
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                            env={**os.environ, **(env or {})}, errors="replace")
    print(f"  $ {' '.join(args[:3])}{' …' if len(args) > 3 else ''} -> {result.returncode}", flush=True)
    return result


def powershell(script: str, env: Optional[dict] = None, timeout: float = 600) -> subprocess.CompletedProcess:
    return run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                "-Command", script], env=env, timeout=timeout)


def wait_until(predicate: Callable[[], bool], timeout: float, interval: float = 1.0) -> bool:
    deadline = time.monotonic() + timeout
    while True:
        try:
            if predicate():
                return True
        except Exception:  # noqa: BLE001 — un prédicat qui échoue (fenêtre pas encore là…) vaut « pas encore »
            pass
        if time.monotonic() >= deadline:
            return False
        time.sleep(interval)


def read_text(path: Path) -> str:
    """Sorties de cmd.exe : page de code OEM, jamais de l'UTF-8 garanti."""
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def http_request(opener: urllib.request.OpenerDirector, url: str, data: Optional[bytes] = None,
                 headers: Optional[dict] = None, timeout: float = 30) -> Tuple[int, dict, bytes]:
    request = urllib.request.Request(url, data=data, headers=headers or {}, method="POST" if data is not None else "GET")
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def health_ok() -> bool:
    try:
        with urllib.request.urlopen(f"{BASE_URL}/api/health", timeout=5) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def port_is_free() -> bool:
    # Même test que single_instance.port_is_free : sous Windows, seul SO_EXCLUSIVEADDRUSE répond
    # exactement à « quelqu'un écoute-t-il déjà ? ».
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", -5), 1)
        try:
            sock.bind(("127.0.0.1", PORT))
        except OSError:
            return False
        return True


def skolastix_processes(install_root: Path) -> list:
    """Processus dont l'exécutable vit sous la racine d'installation (lanceur, processus
    d'impression) — par la jonction `current` ou par le dossier de version, peu importe."""
    import psutil
    prefix = str(install_root).lower().rstrip("\\") + "\\"
    found = []
    for proc in psutil.process_iter(["pid", "name", "exe"]):
        exe = (proc.info.get("exe") or "").lower()
        if exe.startswith(prefix):
            found.append(proc)
    return found


def describe(processes: list) -> str:
    return ", ".join(f"{p.info.get('name')}#{p.pid}" for p in processes) or "aucun"


def window_bbox(window) -> Tuple[int, int, int, int]:
    rect = window.rectangle()
    return rect.left, rect.top, rect.right, rect.bottom


def inflate(bbox: Tuple[int, int, int, int], margin: int) -> Tuple[int, int, int, int]:
    left, top, right, bottom = bbox
    return max(0, left - margin), max(0, top - margin), right + margin, bottom + margin


def message_boxes() -> list:
    """Boîtes de dialogue natives du lanceur (dialogs.py : MessageBoxW, titre « Skolastix »)."""
    from pywinauto import Desktop
    return Desktop(backend="win32").windows(class_name="#32770", title=APP_NAME)


def dialog_text(window) -> str:
    try:
        return " ".join(child.window_text() for child in window.children() if child.window_text())
    except Exception:  # noqa: BLE001 — fenêtre disparue ou illisible entre-temps : son seul titre
        return window.window_text()


# --- 1. Installation par un compte standard ----------------------------------------------------

STANDARD_SCRIPT = r"""@echo off
rem Exécuté par la tâche planifiée, sous le compte standard (niveau limité, profil chargé).
set "OUT=%~dp0"
"{installer}" /S
>"%OUT%install.rc" echo %ERRORLEVEL%
>"%OUT%localappdata.txt" echo %LOCALAPPDATA%
>"%OUT%appdata.txt" echo %APPDATA%
>"%OUT%userprofile.txt" echo %USERPROFILE%
whoami /groups >"%OUT%groups.txt" 2>&1
reg query "{uninstall_key}" >"%OUT%uninstall_key.txt" 2>&1
>"%OUT%uninstall_key.rc" echo %ERRORLEVEL%
reg query "{run_key}" /v Skolastix >"%OUT%run_key.txt" 2>&1
>"%OUT%run_key.rc" echo %ERRORLEVEL%
"%LOCALAPPDATA%\Programs\Skolastix\current\python\python.exe" -m skolastix_desktop --version >"%OUT%version.txt" 2>&1
>"%OUT%version.rc" echo %ERRORLEVEL%
>"%OUT%done.txt" echo done
"""

REGISTER_TASK = r"""
$ErrorActionPreference = 'Stop'
$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument ('/d /c "' + $env:SKX_SCRIPT + '"')
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
  -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskName $env:SKX_TASK -Action $action -Settings $settings `
  -User ($env:COMPUTERNAME + '\' + $env:SKX_USER) -Password $env:SKX_PASSWORD -RunLevel Limited -Force | Out-Null
Start-ScheduledTask -TaskName $env:SKX_TASK
"""


def standard_user_install(report: Report, installer: Path) -> None:
    work = SHARED_DIR / "standard"
    if SHARED_DIR.exists():
        shutil.rmtree(SHARED_DIR)
    work.mkdir(parents=True)
    shared_installer = SHARED_DIR / installer.name
    shutil.copy2(installer, shared_installer)
    (work / "run.cmd").write_text(
        STANDARD_SCRIPT.format(installer=shared_installer, uninstall_key=UNINSTALL_KEY, run_key=RUN_KEY),
        encoding="ascii",
    )
    # Le compte standard lit l'installateur et écrit ses résultats ici.
    granted = run(["icacls", str(SHARED_DIR), "/grant", f"*{SID_USERS}:(OI)(CI)M", "/T", "/Q"])
    report.require("dossier d'échange accessible au groupe Utilisateurs", granted.returncode == 0, granted.stderr)

    # Mot de passe jetable, conforme à la stratégie de complexité par défaut ; jamais affiché.
    password = "Sk9!" + secrets.token_urlsafe(24)
    created = run(["net", "user", STANDARD_USER, password, "/add", "/y"])
    report.require("compte local standard créé", created.returncode == 0, created.stderr)
    members = powershell(f"Get-LocalGroupMember -SID {SID_ADMINISTRATORS} | ForEach-Object {{ $_.Name }}")
    report.require("le compte n'est pas membre du groupe Administrateurs",
                   members.returncode == 0 and STANDARD_USER.lower() not in members.stdout.lower(), members.stdout)

    env = {"SKX_SCRIPT": str(work / "run.cmd"), "SKX_TASK": TASK_NAME, "SKX_USER": STANDARD_USER, "SKX_PASSWORD": password}
    started = powershell(REGISTER_TASK, env=env)
    report.require("tâche planifiée lancée sous le compte standard (niveau limité)", started.returncode == 0, started.stderr)
    try:
        finished = wait_until(lambda: (work / "done.txt").exists(), timeout=20 * 60, interval=5)
        if not finished:
            info = powershell(f"Get-ScheduledTaskInfo -TaskName {TASK_NAME} | Format-List | Out-String")
            report.require("installation par le compte standard terminée", False, info.stdout)
    finally:
        powershell(f"Unregister-ScheduledTask -TaskName {TASK_NAME} -Confirm:$false")

    # Copie des sorties brutes dans le compte rendu (diagnostic).
    raw = report.out / "compte-standard"
    shutil.copytree(work, raw, ignore=shutil.ignore_patterns("*.exe"), dirs_exist_ok=True)

    report.require("installateur silencieux terminé sans élévation (code 0)", read_text(work / "install.rc") == "0",
                   f"code {read_text(work / 'install.rc')}")
    groups = read_text(work / "groups.txt")
    report.check("jeton sans le groupe Administrateurs (whoami /groups)", SID_ADMINISTRATORS not in groups)

    local_appdata = Path(read_text(work / "localappdata.txt"))
    appdata = Path(read_text(work / "appdata.txt"))
    profile = Path(read_text(work / "userprofile.txt"))
    install_root = local_appdata / "Programs" / APP_NAME
    current = install_root / "current"
    report.check("installé dans %LOCALAPPDATA%\\Programs\\Skolastix", (install_root / "uninstall.exe").exists(), install_root)
    report.check("« current » est une jonction NTFS créée sans droits", current.is_junction(), current)
    report.check(f"current.txt désigne app-{report.version}",
                 read_text(install_root / "current.txt") == f"app-{report.version}", read_text(install_root / "current.txt"))
    report.check("pythonw.exe joignable par la jonction", (current / "python" / "pythonw.exe").exists())
    shortcut = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / APP_NAME / f"{APP_NAME}.lnk"
    report.check("raccourci du menu Démarrer (utilisateur courant)", shortcut.exists(), shortcut)
    report.check("pas de raccourci sur le Bureau (case décochée par défaut)", not (profile / "Desktop" / f"{APP_NAME}.lnk").exists())
    report.check("désinstallation déclarée dans HKCU",
                 read_text(work / "uninstall_key.rc") == "0" and report.version in read_text(work / "uninstall_key.txt"),
                 read_text(work / "uninstall_key.txt")[:200])
    report.check("démarrage automatique non activé (case décochée par défaut)", read_text(work / "run_key.rc") != "0",
                 read_text(work / "run_key.txt")[:200])
    report.check("l'interpréteur embarqué démarre sous ce compte (--version)",
                 read_text(work / "version.txt") == report.version, read_text(work / "version.txt")[:300])


# --- 2 à 6. Installation et usage dans la session de bureau -----------------------------------

def local_appdata() -> Path:
    return Path(os.environ["LOCALAPPDATA"])


def interactive_install(report: Report, installer: Path) -> Tuple[Path, Path]:
    result = run([str(installer), "/S"], timeout=20 * 60)
    report.require("installateur silencieux (compte de la session)", result.returncode == 0, f"code {result.returncode}")
    install_root = local_appdata() / "Programs" / APP_NAME
    shortcut = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / APP_NAME / f"{APP_NAME}.lnk"
    report.require("raccourci du menu Démarrer présent", shortcut.exists(), shortcut)
    return install_root, shortcut


def first_run_wizard(report: Report, install_root: Path, shortcut: Path) -> None:
    from pywinauto import Desktop
    from pywinauto.keyboard import send_keys

    os.startfile(str(shortcut))  # comme un clic sur le raccourci
    wizard = None

    def wizard_visible() -> bool:
        nonlocal wizard
        windows = Desktop(backend="win32").windows(title_re=WIZARD_TITLE_RE)
        wizard = windows[0] if windows else None
        return wizard is not None or bool(message_boxes())  # une erreur : inutile d'attendre

    wait_until(wizard_visible, timeout=180, interval=2)
    if wizard is None:
        boxes = message_boxes()
        report.require("assistant du premier lancement affiché", False,
                       dialog_text(boxes[0]) if boxes else f"processus : {describe(skolastix_processes(install_root))}")
    report.check("assistant du premier lancement affiché", True, wizard.window_text())
    time.sleep(2)  # rendu Tk complet avant la capture
    report.screenshot("assistant-premier-lancement", inflate(window_bbox(wizard), 8))

    # Pilotage au clavier (les widgets Tk ne sont pas des contrôles Win32) : le focus est sur
    # « Prénom » ; Maj+Tab remonte au bouton radio « base de démonstration », Espace le coche (le
    # cadre du compte administrateur disparaît), puis Tab, Tab mène à « Créer et démarrer ».
    wizard.set_focus()
    time.sleep(1)
    send_keys("+{TAB}")
    time.sleep(0.5)
    send_keys("{SPACE}")
    time.sleep(1.5)
    report.screenshot("assistant-base-de-demonstration", inflate(window_bbox(wizard), 8))
    send_keys("{TAB}{TAB}")
    time.sleep(0.5)
    send_keys("{SPACE}")

    # Création de la base de démonstration, puis démarrage du serveur ; une boîte d'erreur (de
    # l'assistant ou du lanceur) arrête l'attente.
    wait_until(lambda: health_ok() or bool(message_boxes()), timeout=10 * 60, interval=3)
    if not health_ok():
        boxes = message_boxes()
        report.require("base de démonstration créée et serveur démarré (/api/health)", False,
                       dialog_text(boxes[0]) if boxes else "délai dépassé (10 min)")
    report.check("base de démonstration créée et serveur démarré (/api/health)", True)
    report.check("assistant refermé", not Desktop(backend="win32").windows(title_re=WIZARD_TITLE_RE))


def running_server(report: Report, install_root: Path, shortcut: Path) -> None:
    import psutil
    from pywinauto import Desktop

    instance_json = local_appdata() / APP_NAME / "instance.json"
    info = json.loads(read_text(instance_json) or "{}")
    launcher_pid = int(info.get("pid") or 0)
    report.require("instance.json écrit par le lanceur", launcher_pid > 0, info)
    report.check(f"version active {report.version}", info.get("version") == report.version, info.get("version"))

    processes = skolastix_processes(install_root)
    names = {(p.info.get("name") or "").lower() for p in processes}
    report.check("le lanceur tourne sous pythonw.exe", names == {"pythonw.exe"}, describe(processes))
    children = []
    for proc in processes:
        try:
            children += proc.children(recursive=True)
        except psutil.Error:
            pass
    consoles = [c for c in children if c.name().lower() in ("conhost.exe", "python.exe", "cmd.exe", "powershell.exe")]
    console_windows = [w for w in Desktop(backend="win32").windows(class_name="ConsoleWindowClass")
                       if w.process_id() in {p.pid for p in processes + children}]
    report.check("aucune console ouverte par le lanceur", not consoles and not console_windows,
                 ", ".join(f"{c.name()}#{c.pid}" for c in consoles) or "")

    time.sleep(10)  # le navigateur s'ouvre sur l'application
    report.screenshot("navigateur-ouvert")

    # Deuxième lancement (raccourci recliqué) : il trouve le verrou, ouvre le navigateur sur
    # l'instance active et s'arrête — jamais un second serveur.
    os.startfile(str(shortcut))
    time.sleep(15)
    settled = wait_until(lambda: {p.pid for p in skolastix_processes(install_root)} <= {p.pid for p in processes},
                         timeout=60, interval=2)
    report.check("deuxième lancement : aucun second serveur, le premier continue",
                  settled and psutil.pid_exists(launcher_pid) and health_ok(),
                  describe(skolastix_processes(install_root)))
    launcher_log = read_text(local_appdata() / APP_NAME / "logs" / "launcher.log")
    report.check("deuxième lancement journalisé (« instance est déjà active »)", "déjà active" in launcher_log)


def print_pdf(report: Report, install_root: Path) -> None:
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    headers = {"X-Skolastix-Database": DEMO_DB}
    payload = json.dumps({"identifier": DEMO_IDENTIFIER, "password": DEMO_PASSWORD}).encode()
    status, _, body = http_request(opener, f"{BASE_URL}/api/auth/login/local", data=payload,
                                   headers={**headers, "Content-Type": "application/json"})
    report.require("connexion au compte de démonstration", status == 200, f"HTTP {status} {body[:200]!r}")

    status, _, body = http_request(opener, f"{BASE_URL}/api/report/registry", headers=headers)
    report.require("liste des rapports", status == 200, f"HTTP {status}")
    names = [entry["name"] for entry in json.loads(body)]
    report.require("au moins un rapport disponible", bool(names))
    name = PREFERRED_REPORT if PREFERRED_REPORT in names else names[0]

    started = time.monotonic()
    status, response_headers, pdf = http_request(opener, f"{BASE_URL}/api/report/{name}", headers=headers, timeout=600)
    elapsed = time.monotonic() - started
    ok = status == 200 and pdf.startswith(b"%PDF")
    if ok:
        (report.out / f"{name}.pdf").write_bytes(pdf)
    report.require(f"impression PDF « {name} » (Pango)", ok,
                   f"{len(pdf) // 1024} Ko en {elapsed:.0f} s" if ok else f"HTTP {status} {pdf[:300]!r}")
    # Pango tourne dans un processus d'impression à part (printing.workers: 1, architecture.md
    # §22.J), lancé par pythonw.exe en mode spawn : un deuxième pythonw.exe, sans console.
    processes = skolastix_processes(install_root)
    pythonw = [p for p in processes if (p.info.get("name") or "").lower() == "pythonw.exe"]
    report.check("processus d'impression séparé (deuxième pythonw.exe)", len(pythonw) >= 2, describe(processes))
    report.check("aucun python.exe à console", len(pythonw) == len(processes), describe(processes))


def find_tray_icon():
    """Bouton de l'icône dans la zone de notification (nom UIA = info-bulle de pystray,
    « Skolastix X.Y.Z »), en ouvrant au besoin le panneau des icônes cachées."""
    from pywinauto import Desktop

    pattern = re.compile(rf"^{APP_NAME} \d+\.\d+\.\d+")
    tray_classes = ("Shell_TrayWnd", "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland")

    def search():
        for cls in tray_classes:
            for window in Desktop(backend="uia").windows(class_name=cls):
                for element in window.descendants():
                    if pattern.match(element.window_text() or ""):
                        return element
        return None

    icon = search()
    if icon is not None:
        return icon, False
    for window in Desktop(backend="uia").windows(class_name="Shell_TrayWnd"):
        for element in window.descendants():
            name = (element.window_text() or "").lower()
            if "hidden icons" in name or "chevron" in name or "icônes cachées" in name:
                element.click_input()
                time.sleep(2)
                return search(), True
    return None, False


def tray_and_quit(report: Report, install_root: Path) -> None:
    from pywinauto import Desktop
    from pywinauto.keyboard import send_keys

    icon, overflow = find_tray_icon()
    if icon is None:
        report.screenshot("zone-de-notification")
        report.check("icône Skolastix dans la zone de notification", False, "introuvable par UI Automation")
        return
    report.check("icône Skolastix dans la zone de notification", True,
                 f"« {icon.window_text()} »" + (" (icônes cachées)" if overflow else ""))
    rect = icon.rectangle()
    report.screenshot("icone-notification", inflate((rect.left, rect.top, rect.right, rect.bottom), 160))

    icon.click_input(button="right")
    time.sleep(2)
    report.screenshot("menu-icone")
    clicked = False
    for menu in Desktop(backend="uia").windows(class_name="#32768"):
        for item in menu.descendants(control_type="MenuItem"):
            if (item.window_text() or "").strip() == "Quitter":
                item.click_input()
                clicked = True
                break
        if clicked:
            break
    if not clicked:
        # Repli : dans un menu Win32 ouvert sans sélection, Haut sélectionne la dernière entrée.
        send_keys("{UP}{ENTER}")
    report.check("menu de l'icône ouvert, « Quitter » choisi", True, "par UI Automation" if clicked else "au clavier")

    stopped = wait_until(lambda: not skolastix_processes(install_root), timeout=60, interval=2)
    report.check("« Quitter » : plus aucun processus Skolastix (lanceur et impression)", stopped,
                 describe(skolastix_processes(install_root)))
    report.check("« Quitter » : port local libéré", wait_until(port_is_free, timeout=30))
    report.check("« Quitter » : instance.json retiré", not (local_appdata() / APP_NAME / "instance.json").exists())
    report.screenshot("apres-quitter")


def silent_uninstall(report: Report, install_root: Path) -> None:
    cleanup(install_root)  # « Quitter » a pu échouer : rien ne doit tenir un fichier ouvert
    uninstaller = install_root / "uninstall.exe"
    report.require("uninstall.exe présent", uninstaller.exists(), uninstaller)
    # Le désinstallateur NSIS se recopie dans %TEMP% et relance cette copie : la commande rend la
    # main tout de suite, la fin se constate à la disparition du dossier d'installation.
    started = run([str(uninstaller), "/S"], timeout=120)
    report.require("désinstallateur lancé en silencieux", started.returncode == 0, f"code {started.returncode}")
    finished = wait_until(lambda: not install_root.exists(), timeout=180, interval=2)
    if not finished:
        boxes = [w for w in message_boxes_any() if w.is_visible()]
        report.screenshot("desinstallation-bloquee")
        report.require("désinstallation silencieuse terminée sans question", False,
                       dialog_text(boxes[0]) if boxes else f"{install_root} toujours présent après 3 min")
    report.check("désinstallation silencieuse terminée sans question (programme retiré)", True)
    start_menu = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / APP_NAME
    report.check("raccourcis du menu Démarrer retirés", not start_menu.exists(), start_menu)
    key = run(["reg", "query", UNINSTALL_KEY])
    report.check("clé de désinstallation HKCU retirée", key.returncode != 0)
    data_root = local_appdata() / APP_NAME
    report.check("données conservées (réponse par défaut « Non »)",
                 (data_root / "instance.yaml").exists() and (data_root / "data" / f"{DEMO_DB}.db").exists(), data_root)


def message_boxes_any() -> list:
    """Toute boîte de dialogue standard (#32770), quel que soit son titre (désinstallateur NSIS)."""
    from pywinauto import Desktop
    return Desktop(backend="win32").windows(class_name="#32770")


# --- Programme principal ------------------------------------------------------------------------

def cleanup(install_root: Optional[Path]) -> None:
    if install_root is None:
        return
    for proc in skolastix_processes(install_root):
        try:
            proc.kill()
        except Exception:  # noqa: BLE001 — nettoyage au mieux : processus déjà terminé ou inaccessible
            pass


def collect_logs(report: Report) -> None:
    logs = local_appdata() / APP_NAME / "logs"
    if logs.is_dir():
        shutil.copytree(logs, report.out / "journaux", dirs_exist_ok=True)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--installer", required=True, type=Path, help="Skolastix-X.Y.Z-setup.exe")
    parser.add_argument("--out", required=True, type=Path, help="Dossier des captures et du compte rendu.")
    parser.add_argument("--skip-standard-user", action="store_true",
                        help="Sans l'installation par un compte standard (poste qui n'est pas jetable).")
    args = parser.parse_args(argv)

    if os.name != "nt":
        sys.exit("Ce test ne tourne que sous Windows.")
    installer = args.installer.resolve()
    match = re.match(r"^Skolastix-(\d+\.\d+\.\d+)-setup\.exe$", installer.name)
    if not match or not installer.exists():
        sys.exit(f"Installateur introuvable ou mal nommé : {installer}")
    report = Report(args.out.resolve(), match.group(1))
    if not args.skip_standard_user and not ctypes.windll.shell32.IsUserAnAdmin():
        sys.exit("Lancer en administrateur (création du compte standard), ou --skip-standard-user.")

    install_root: Optional[Path] = None
    try:
        if not args.skip_standard_user:
            # Indépendante de la suite : son échec n'empêche pas de tester l'usage.
            try:
                with report.step("1. Compte standard"):
                    standard_user_install(report, installer)
            except Abort:
                pass
        with report.step("2. Installation"):
            install_root, shortcut = interactive_install(report, installer)
        with report.step("3. Premier lancement"):
            first_run_wizard(report, install_root, shortcut)
        with report.step("4. Serveur"):
            running_server(report, install_root, shortcut)
        with report.step("5. Impression"):
            print_pdf(report, install_root)
        with report.step("6. Icône et « Quitter »"):
            tray_and_quit(report, install_root)
        with report.step("7. Désinstallation silencieuse"):
            silent_uninstall(report, install_root)
    except Abort:
        pass
    finally:
        cleanup(install_root)
        collect_logs(report)
        print("\n" + report.write_summary(), flush=True)
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
