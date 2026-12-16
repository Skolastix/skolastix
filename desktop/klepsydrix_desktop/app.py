"""
Contrôleur du lanceur : ce que font les entrées du menu de l'icône (tray.py) et la séquence de
mise à jour. Aucune interface ici — seulement des décisions, testables sous Linux.
"""
import logging
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Callable, Optional

from . import autostart, dialogs, updater, versions
from .instance_config import server_url
from .paths import Layout, python_executable
from .server import EmbeddedServer, active_solver_jobs, describe_jobs, stop_solver_jobs
from .settings_store import DesktopSettings

logger = logging.getLogger("klepsydrix_desktop.app")

BROWSER_SOLVE_WARNING = (
    "Si un calcul est en cours DANS LE NAVIGATEUR (mode client), attendez qu'il soit terminé : "
    "son résultat ne pourrait plus être enregistré une fois le serveur arrêté."
)


def _detached_popen(args: list) -> subprocess.Popen:
    """Lance un process qui survit à celui-ci (relance après mise à jour/redémarrage)."""
    kwargs = {"close_fds": True, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        DETACHED_PROCESS, CREATE_NEW_PROCESS_GROUP, CREATE_NO_WINDOW = 0x00000008, 0x00000200, 0x08000000
        kwargs["creationflags"] = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(args, **kwargs)


class DesktopApp:
    def __init__(self, layout: Layout, settings: DesktopSettings, server: EmbeddedServer):
        self.layout = layout
        self.settings = settings
        self.server = server
        self.available_update: Optional[updater.UpdateInfo] = None
        self.update_in_progress = False
        self._quit_callback: Optional[Callable[[], None]] = None
        self.notify: Callable[[str], None] = lambda message: logger.info("Notification : %s", message)
        # Options du lancement courant à conserver lors d'une relance (redémarrage, mise à jour,
        # retour arrière) — ex. --no-tray/--port d'un lancement de diagnostic.
        self.passthrough_args: list = []

    # --- état ---------------------------------------------------------------------------------
    @property
    def url(self) -> str:
        return server_url(self.server.port)

    def status_text(self) -> str:
        if not self.server.running:
            return "Serveur arrêté"
        jobs = active_solver_jobs()
        if jobs:
            return f"Résolution en cours : {describe_jobs(jobs)}"
        return f"Serveur actif — {self.url}"

    @property
    def manifest_url(self) -> Optional[str]:
        return self.settings.update.manifest_url or self.layout.build_info.get("update_manifest_url")

    @property
    def updates_supported(self) -> bool:
        return self.layout.packaged and bool(self.manifest_url)

    def set_quit_callback(self, callback: Callable[[], None]) -> None:
        self._quit_callback = callback

    # --- actions simples ----------------------------------------------------------------------
    def open_ui(self) -> None:
        webbrowser.open(self.url)

    def open_folder(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(path))  # explorateur Windows, aucune élévation
        else:
            _detached_popen(["xdg-open", str(path)])

    def autostart_enabled(self) -> bool:
        return autostart.is_enabled()

    def toggle_autostart(self) -> None:
        if not autostart.supported() or not self.layout.packaged:
            return
        if autostart.is_enabled():
            autostart.disable()
        else:
            autostart.enable(self.layout.install_root)

    def toggle_update_check(self) -> None:
        self.settings.update.check_on_startup = not self.settings.update.check_on_startup
        self.settings.save(self.layout.desktop_json)

    # --- arrêt propre -------------------------------------------------------------------------
    def confirm_interrupt(self, action: str) -> bool:
        """Avant tout arrêt du serveur : si une résolution SERVEUR tourne, demande l'accord puis
        l'arrête proprement (meilleure solution conservée) ; sinon simple avertissement pour le
        cas navigateur, que le serveur ne voit pas."""
        jobs = active_solver_jobs()
        if jobs:
            question = (
                f"Une résolution est en cours ({describe_jobs(jobs)}).\n\n"
                f"L'arrêter maintenant pour {action} ? La meilleure solution trouvée jusqu'ici sera "
                f"enregistrée, comme avec le bouton « Arrêter ».\n\n{BROWSER_SOLVE_WARNING}"
            )
            # `default` ne sert que sans boîte de dialogue (hors Windows : poste de dev, Linux) — on
            # poursuit alors : l'arrêt reste propre (meilleure solution enregistrée), alors que
            # refuser rendait l'action silencieusement impossible pendant toute la résolution.
            if not dialogs.ask_yes_no(question, default=True, warning=True):
                return False
            if not stop_solver_jobs():
                dialogs.error("La résolution ne s'est pas arrêtée dans le délai imparti — opération annulée.")
                return False
            return True
        return True

    def quit(self, ask: bool = True) -> None:
        if ask and not self.confirm_interrupt("quitter Klepsydrix"):
            return
        if self._quit_callback:
            self._quit_callback()

    def relaunch(self, version_dir: Path, extra_args: list) -> None:
        """Démarre un nouveau lanceur (même version ou nouvelle) qui attendra la fin de celui-ci
        (`--wait-pid`) avant de prendre le verrou d'instance — puis quitte."""
        interpreter = python_executable(version_dir)
        if not interpreter.exists():
            interpreter = Path(sys.executable)
        args = [str(interpreter), "-m", "klepsydrix_desktop", "--wait-pid", str(os.getpid()),
                *self.passthrough_args, *extra_args]
        logger.info("Relance : %s", args)
        _detached_popen(args)
        self.quit(ask=False)

    def restart(self) -> None:
        if not self.confirm_interrupt("redémarrer le serveur"):
            return
        self.relaunch(self.layout.app_dir, ["--background"])

    # --- retour arrière -----------------------------------------------------------------------
    def previous_version(self) -> Optional[str]:
        if not self.layout.packaged:
            return None
        return versions.previous_name(self.layout.install_root)

    def rollback(self) -> None:
        previous = self.previous_version()
        if not previous:
            return
        if not dialogs.ask_yes_no(f"Revenir à la version précédente ({previous}) ? Vos données ne sont pas modifiées."):
            return
        if not self.confirm_interrupt("revenir à la version précédente"):
            return
        self.relaunch(self.layout.install_root / previous, ["--activate", previous])

    # --- mise à jour --------------------------------------------------------------------------
    def check_for_update(self, interactive: bool) -> Optional[updater.UpdateInfo]:
        if not self.updates_supported:
            if interactive:
                dialogs.info("La mise à jour automatique n'est pas configurée pour cette installation.")
            return None
        try:
            info = updater.check_for_update(self.manifest_url, self.layout.version)
        except updater.UpdateError as exc:
            logger.warning("Vérification des mises à jour impossible : %s", exc)
            if interactive:
                dialogs.error(f"Vérification des mises à jour impossible : {exc}")
            return None
        self.available_update = info
        if info is None and interactive:
            dialogs.info(f"Klepsydrix est à jour (version {self.layout.version}).")
        return info

    def startup_update_check(self) -> None:
        """Appelé UNE fois, juste après le démarrage du serveur (jamais pendant la session) —
        plan §3.3 point 5 « opt-in, jamais silencieux en plein usage »."""
        if not self.settings.update.check_on_startup:
            return
        info = self.check_for_update(interactive=False)
        if info is None or info.version == self.settings.update.skipped_version:
            return
        self.offer_update(info)

    def offer_update(self, info: updater.UpdateInfo) -> None:
        if info.requires_manual_install:
            dialogs.info(
                f"La version {info.version} de Klepsydrix est disponible, mais ne peut pas être "
                f"installée automatiquement depuis la version {self.layout.version} (version "
                f"minimale requise : {info.min_version}). Téléchargez et lancez l'installateur "
                f"complet depuis la page des versions de Klepsydrix."
            )
            return
        answer = dialogs.ask_yes_no_cancel(
            f"La version {info.version} de Klepsydrix est disponible (installée : {self.layout.version}).\n\n"
            f"Oui : installer maintenant (le serveur redémarre, vos données sont conservées).\n"
            f"Non : plus tard (menu de l'icône > Installer la mise à jour).\n"
            f"Annuler : ignorer cette version.",
            default=dialogs.NO,
        )
        if answer == dialogs.YES:
            self.install_update(info)
        elif answer == dialogs.CANCEL:
            self.settings.update.skipped_version = info.version
            self.settings.save(self.layout.desktop_json)
        else:
            self.notify(f"Mise à jour {info.version} disponible — menu de l'icône pour l'installer.")

    def install_update(self, info: Optional[updater.UpdateInfo] = None) -> bool:
        info = info or self.available_update
        if info is None or self.update_in_progress or not self.layout.packaged:
            return False
        if not self.confirm_interrupt(f"installer la version {info.version}"):
            return False
        self.update_in_progress = True
        try:
            self.notify(f"Téléchargement de la version {info.version}…")
            archive = updater.download(info, self.layout.update_tmp)
            staged = updater.stage(
                archive, self.layout.install_root, info.version,
                require_signature=bool(self.layout.build_info.get("signed")),
            )
            updater.cleanup_downloads(self.layout.update_tmp)
        except updater.UpdateError as exc:
            logger.warning("Mise à jour %s abandonnée : %s", info.version, exc)
            dialogs.error(f"La mise à jour {info.version} n'a pas été appliquée : {exc}")
            self.update_in_progress = False
            return False
        logger.info("Version %s extraite et vérifiée (%s) — bascule au redémarrage.", info.version, staged)
        self.relaunch(self.layout.install_root / staged, ["--activate", staged, "--post-update"])
        return True

    def update_now(self) -> bool:
        """`--update-now` : vérifie et installe sans question (déploiement scripté, vérification
        de bout en bout du plan §3.3). Les garde-fous restent entiers : hash, signature, version
        minimale, et refus si une résolution serveur est en cours (aucune n'est acceptée sans
        accord interactif)."""
        info = self.check_for_update(interactive=False)
        if info is None:
            logger.info("--update-now : aucune version plus récente.")
            return False
        if info.requires_manual_install:
            logger.warning("--update-now : %s exige une installation manuelle (min_version %s).", info.version, info.min_version)
            return False
        return self.install_update(info)

    def start_update_check_thread(self) -> threading.Thread:
        thread = threading.Thread(target=self.startup_update_check, name="klepsydrix-update-check", daemon=True)
        thread.start()
        return thread
