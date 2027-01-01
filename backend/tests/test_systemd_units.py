"""
Unités systemd durcies (audit d'architecture du 2026-12-29, SEC-5 point 6 ; architecture.md § 27.J) :
les services du paquet (`deploy/deb/*.service`) et les exemples d'une installation par le dépôt
(`deploy/systemd/*.service.example`) portent le même bloc de durcissement. Ce test empêche qu'un
des quatre fichiers s'écarte des autres, ou perde une protection, sans que personne ne le voie.

Vérifié aussi en vrai (entrée 28 du suivi de l'audit) : le site, l'impression et la JVM de Timefold
tournent sous ce bloc. Les deux options qui les casseraient sont interdites ici.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
PACKAGE_UNITS = [DEPLOY / "deb" / "skolastix.service", DEPLOY / "deb" / "skolastix-solver.service"]
EXAMPLE_UNITS = [DEPLOY / "systemd" / "skolastix.service.example", DEPLOY / "systemd" / "skolastix-solver.service.example"]
ALL_UNITS = PACKAGE_UNITS + EXAMPLE_UNITS

# Identiques dans les quatre unités.
SHARED = {
    "NoNewPrivileges": "true",
    "PrivateTmp": "true",
    "PrivateDevices": "true",
    "ProtectSystem": "strict",
    "ProtectKernelTunables": "true",
    "ProtectKernelModules": "true",
    "ProtectKernelLogs": "true",
    "ProtectControlGroups": "true",
    "ProtectClock": "true",
    "ProtectHostname": "true",
    "ProtectProc": "invisible",
    "RestrictAddressFamilies": "AF_UNIX AF_INET AF_INET6",
    "RestrictNamespaces": "true",
    "RestrictRealtime": "true",
    "RestrictSUIDSGID": "true",
    "LockPersonality": "true",
    "CapabilityBoundingSet": "",
    "AmbientCapabilities": "",
    "SystemCallArchitectures": "native",
    "SystemCallFilter": "@system-service",
    "SystemCallErrorNumber": "EPERM",
    "UMask": "0027",
    "MemoryMax": "75%",
    "KillMode": "mixed",
    "TimeoutStopSec": "90",
}
# Casseraient l'application : la JVM de Timefold écrit puis exécute du code (compilation à la
# volée) ; l'impression et la JVM lisent /proc/meminfo et /proc/cpuinfo ; RemoveIPC, au départ d'un
# des deux services (même compte), supprimerait les sémaphores de l'autre.
FORBIDDEN = ("MemoryDenyWriteExecute", "ProcSubset", "RemoveIPC", "PrivateNetwork")


def _service_section(path: Path) -> dict[str, list[str]]:
    """Clés de la section [Service], chaque valeur dans l'ordre (une clé systemd peut se répéter)."""
    values: dict[str, list[str]] = {}
    section = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("["):
            section = line
            continue
        if section == "[Service]" and "=" in line:
            key, value = line.split("=", 1)
            values.setdefault(key.strip(), []).append(value.strip())
    return values


@pytest.mark.parametrize("path", ALL_UNITS, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_every_unit_carries_the_shared_hardening(path):
    service = _service_section(path)
    for key, expected in SHARED.items():
        assert service.get(key) == [expected], f"{path.name} : {key}={service.get(key)} au lieu de {expected!r}"
    for key in FORBIDDEN:
        assert key not in service, f"{path.name} : {key} casserait l'application (voir la docstring)"
    assert service.get("ReadWritePaths"), f"{path.name} : ProtectSystem=strict sans ReadWritePaths"


@pytest.mark.parametrize("path", PACKAGE_UNITS, ids=lambda p: p.name)
def test_the_package_writes_only_its_state_directory(path):
    service = _service_section(path)
    assert service["ReadWritePaths"] == ["/var/lib/skolastix"]
    assert service["ProtectHome"] == ["true"]
    # Bases, run/ et HOME de l'application : le dossier que postinst crée et que la commande
    # `skolastix` désigne (deploy/deb/skolastix).
    launcher = (DEPLOY / "deb" / "skolastix").read_text(encoding="utf-8")
    assert "STATE_DIR=/var/lib/skolastix" in launcher
    assert 'SKOLASTIX_RUNTIME_DIR="${SKOLASTIX_RUNTIME_DIR:-$STATE_DIR/run}"' in launcher


@pytest.mark.parametrize("path", EXAMPLE_UNITS, ids=lambda p: p.name)
def test_the_examples_list_data_run_and_jvm_logs(path):
    service = _service_section(path)
    writable = service["ReadWritePaths"][0].split()
    assert writable == ["/chemin/vers/skolastix/data", "/chemin/vers/skolastix/run", "/chemin/vers/skolastix/logs"]
    # Le dépôt peut vivre sous /home : lisible, jamais inscriptible.
    assert service["ProtectHome"] == ["read-only"]
    assert service["CacheDirectory"] == ["skolastix"]


def _unit_section(path: Path) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    section = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("["):
            section = line
        elif section == "[Unit]" and "=" in line and not line.startswith(("#", ";")):
            key, value = line.split("=", 1)
            values.setdefault(key.strip(), []).append(value.strip())
    return values


@pytest.mark.parametrize("site,solver", [PACKAGE_UNITS, EXAMPLE_UNITS], ids=["deb", "exemples"])
def test_the_solver_starts_with_the_site_and_steps_aside_with_in_web(site, solver):
    """Exécuteur à part par défaut dans le paquet (audit BACK-8) : le site l'entraîne (Wants, pas
    Requires : relancer l'un ne relance pas l'autre) et démarre après lui ; avec `in_web`, le service
    de calcul est sauté sans erreur (ExecCondition sur `--check`) et ne redémarre pas en boucle sur
    une configuration incohérente (sortie 2)."""
    unit = _unit_section(site)
    assert unit["Wants"] == ["skolastix-solver.service"]
    assert "skolastix-solver.service" in unit["After"][0].split()
    assert "Requires" not in unit and "BindsTo" not in unit
    service = _service_section(solver)
    assert len(service["ExecCondition"]) == 1 and service["ExecCondition"][0].endswith(" --check")
    assert service["ExecStart"][0] + " --check" == service["ExecCondition"][0]
    assert service["RestartPreventExitStatus"] == ["2"]


def test_the_package_computes_its_workers_and_defaults_to_the_separate_executor():
    """Plus de `SKOLASTIX_WORKERS=1` figé dans le service : `skolastix serve` calcule le nombre de
    workers (un par cœur, 4 au plus, avec l'exécuteur à part ; 1 avec in_web) ; le gabarit
    d'instance.yaml porte `separate`, et postinst l'ajoute à une configuration qui n'en dit rien."""
    import yaml

    assert "SKOLASTIX_WORKERS" not in "".join(_service_section(DEPLOY / "deb" / "skolastix.service").get("Environment", []))
    launcher = (DEPLOY / "deb" / "skolastix").read_text(encoding="utf-8")
    assert '--workers "$workers"' in launcher and '[ "$cores" -gt 4 ] && cores=4' in launcher
    assert "timetable_solver.executor --check" in launcher
    template = yaml.safe_load((DEPLOY / "deb" / "instance.template.yaml").read_text(encoding="utf-8"))
    assert template["timetable_solver"]["server_executor"] == "separate"
    postinst = (DEPLOY / "deb" / "postinst").read_text(encoding="utf-8")
    assert "ensure-setting \"$CONFIG\" timetable_solver.server_executor separate" in postinst
    # Le dépôt (développement, start_services.sh) et la version de bureau gardent in_web.
    repo = DEPLOY.parent
    assert yaml.safe_load((repo / "instance.example.yaml").read_text(encoding="utf-8"))["timetable_solver"]["server_executor"] == "in_web"
    # Gabarit de la version de bureau (mono-processus) : un format à trous, lu comme du texte.
    desktop = (repo / "desktop" / "skolastix_desktop" / "resources" / "instance.template.yaml").read_text(encoding="utf-8")
    assert "server_executor: separate" not in desktop


@pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="systemd-analyze absent")
@pytest.mark.parametrize("path", ALL_UNITS, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_systemd_rates_the_units_as_hardened(path, tmp_path):
    """Note d'exposition de `systemd-analyze security` (0 sûr, 10 exposé) : 8,4 et 8,7 avant le
    durcissement, 1,5 et 1,6 après (systemd 259). Seuil large : la note varie d'une version de
    systemd à l'autre."""
    unit = tmp_path / path.name.replace(".example", "")
    unit.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    result = subprocess.run(
        ["systemd-analyze", "security", "--offline=true", "--no-pager", str(unit)],
        capture_output=True, text=True, timeout=60,
    )
    last = (result.stdout.strip().splitlines() or [""])[-1]
    if "Overall exposure level" not in last:
        pytest.skip(f"systemd-analyze security hors ligne indisponible : {result.stderr.strip()[:200]}")
    score = float(last.split(":", 1)[1].split()[0])
    assert score <= 3.0, last
