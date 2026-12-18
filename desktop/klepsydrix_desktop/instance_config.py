"""
Configuration du serveur embarqué — AUCUN nouveau mécanisme de configuration : instance.yaml (le
même fichier, le même chargeur `backend/app/core/config.py` que toute autre instance) pointé vers
le dossier de données via `KLEPSYDRIX_CONFIG`, plus quelques variables d'environnement qui
dépendent de la version EN COURS (emplacement de l'IHM, port) et ne doivent donc jamais être
figées dans un fichier qui survit aux mises à jour.

Doit être appliqué AVANT le premier import de `backend.app.core.config` : `settings` y est
instancié une fois pour toutes, au chargement du module.
"""
import json
import re
import secrets
from pathlib import Path

from .paths import Layout


class DesktopConfigError(RuntimeError):
    """Configuration incompatible avec ce mode de distribution — message destiné à l'utilisateur."""


def _yaml_str(value: str) -> str:
    # Une chaîne JSON est une chaîne YAML double-quotée valide, échappements compris — indispensable
    # pour un chemin Windows (antislashs) sans dépendre de PyYAML ici.
    return json.dumps(value, ensure_ascii=False)


def ensure_instance_yaml(layout: Layout) -> bool:
    """Crée instance.yaml au premier lancement (secret_key aléatoire propre à l'installation).
    Ne réécrit JAMAIS un fichier existant. Retourne True si le fichier vient d'être créé."""
    from backend.app.core.modules.instance_file import available_modules, ensure_modules_line, modules_block

    if layout.instance_yaml.exists():
        # Le fichier appartient à l'utilisateur ; seule la liste des modules est complétée lors
        # d'une mise à jour (ligne ajoutée la première fois, modules extraits — voir instance_file.py).
        ensure_modules_line(layout.instance_yaml)
        return False
    names = [manifest.name for manifest in available_modules()]
    template = layout.instance_template.read_text(encoding="utf-8")
    content = template.format(
        data_dir=_yaml_str(str(layout.data_dir)),
        logs_dir=_yaml_str(str(layout.logs_dir)),
        secret_key=_yaml_str(secrets.token_urlsafe(48)),
        modules_block=modules_block(names) + "\n" + modules_block(names, "modules_acknowledged"),
    )
    layout.instance_yaml.parent.mkdir(parents=True, exist_ok=True)
    tmp = layout.instance_yaml.with_suffix(".yaml.tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(layout.instance_yaml)
    return True


def _has_printing_section(instance_yaml: Path) -> bool:
    """Section `printing:` de premier niveau présente (sans dépendre de PyYAML, comme le reste de
    ce module)."""
    if not instance_yaml.exists():
        return False
    return re.search(r"(?m)^printing\s*:", instance_yaml.read_text(encoding="utf-8")) is not None


def server_url(port: int) -> str:
    return f"http://127.0.0.1:{port}"


def environment(layout: Layout, port: int) -> dict:
    """Variables d'environnement du serveur embarqué (priorité : env > instance.yaml, voir
    config.py::settings_customise_sources). `SERVER__…` : délimiteur imbriqué `__` de Settings."""
    env = {
        "KLEPSYDRIX_CONFIG": str(layout.instance_yaml),
        "SERVER__FRONTEND_DIST": str(layout.frontend_dist),
        # Écoute ET URL publique en loopback strict (jamais 0.0.0.0 : aucune invite du pare-feu
        # Windows, aucun accès depuis le réseau).
        "SERVER__PUBLIC_BASE_URL": server_url(port),
        # Seul moteur embarqué — imposé, pas seulement suggéré par le gabarit.
        "TIMETABLE_SOLVER__ENGINE": "solverforge",
        # Aucun .pyc écrit à côté du code : le dossier de version reste strictement en lecture
        # seule après extraction (les .pyc sont précompilés au build, voir build_windows_package.sh).
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    if not _has_printing_section(layout.instance_yaml):
        # Un seul processus d'impression (architecture.md §22.J) : un poste, un utilisateur, rien à
        # paralléliser — mais Pango tourne hors du processus du serveur, donc un plantage pendant
        # un rendu ne fait plus tomber toute l'application. Seulement si instance.yaml ne règle pas
        # l'impression lui-même : les installations créées avant ce réglage n'ont pas la section
        # (le gabarit la contient désormais), et une variable d'environnement l'emporterait sur un
        # choix explicite de l'utilisateur.
        env["PRINTING__WORKERS"] = "1"
    if layout.gtk_bin.is_dir():
        # WeasyPrint (impression PDF) charge Pango via ces dossiers (os.add_dll_directory) — voir
        # weasyprint/text/ffi.py. Fontconfig trouve sa configuration relativement à sa DLL
        # (../etc/fonts), et met son cache sous %LOCALAPPDATA%\fontconfig.
        env["WEASYPRINT_DLL_DIRECTORIES"] = str(layout.gtk_bin)
        fonts_conf = layout.gtk_bin.parent / "etc" / "fonts"
        if fonts_conf.is_dir():
            env["FONTCONFIG_PATH"] = str(fonts_conf)
    return env


def assert_supported_configuration() -> None:
    """Refus explicite, au démarrage, de tout réglage hors du périmètre de ce mode de distribution
    (plan §3.3, « décision de périmètre ») — plutôt qu'un échec obscur au premier accès base ou à
    la première résolution. À appeler APRÈS l'application de `environment()`."""
    from backend.app.core.config import DatabaseBackend, settings
    from backend.app.modules.timetable_solver.models.config import solver_config

    if settings.database.backend != DatabaseBackend.SQLITE:
        raise DesktopConfigError(
            "Cette installation autonome ne gère que SQLite (database.backend: sqlite dans "
            "instance.yaml). PostgreSQL demande un serveur dédié : utilisez l'installation "
            "serveur classique."
        )
    if solver_config.engine != "solverforge":
        raise DesktopConfigError(
            "Cette installation autonome n'embarque que le moteur SolverForge (aucune JVM) : "
            "timetable_solver.engine (ancien nom : SOLVER_ENGINE) doit valoir solverforge."
        )
    directory = Path(settings.database.directory or "")
    if not directory.is_absolute():
        raise DesktopConfigError(
            f"database.directory doit être un chemin absolu dans {settings.model_config.get('yaml_file')} "
            f"(valeur actuelle : {settings.database.directory!r})."
        )
