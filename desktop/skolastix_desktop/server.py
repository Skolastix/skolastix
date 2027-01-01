"""
Serveur uvicorn embarqué dans le process du lanceur, dans un thread d'arrière-plan — le thread
principal reste à la boucle de l'icône de notification (pystray, qui l'exige sous Windows, voir
tray.py). Un seul process Python par poste : pas de second interpréteur à surveiller, et l'état des
résolutions (`SolverState`) est directement consultable avant tout arrêt.

Écoute TOUJOURS sur 127.0.0.1 (plan §3.3 point 1) : aucune invite du pare-feu Windows, aucune
exposition réseau.
"""
import logging
import threading
import time
from typing import Optional

logger = logging.getLogger("skolastix_desktop.server")


class ServerStartError(RuntimeError):
    pass


class EmbeddedServer:
    def __init__(self, port: int, host: str = "127.0.0.1"):
        self.host = host
        self.port = port
        self._server = None
        self._thread: Optional[threading.Thread] = None
        self._error: Optional[BaseException] = None

    def start(self, timeout: float = 120.0) -> None:
        import uvicorn

        from backend.app.main import app

        config = uvicorn.Config(
            app, host=self.host, port=self.port,
            # log_config=None : uvicorn ne reconfigure PAS le logging — ses journaux (accès, erreurs)
            # remontent aux handlers racine posés par main.py (sortie + fichier tournant dans
            # logging.directory), un seul fichier à consulter.
            log_config=None,
            # Aucun rechargement, aucun worker : un seul process, piloté par le lanceur.
            reload=False, workers=1,
            # Laisse le temps à une réponse en cours (téléchargement d'un PDF, restauration) de se
            # terminer avant l'arrêt.
            timeout_graceful_shutdown=10,
        )
        self._server = uvicorn.Server(config)

        def run():
            try:
                self._server.run()
            except BaseException as exc:  # noqa: BLE001 — SystemExit compris (uvicorn sort ainsi sur un bind raté)
                self._error = exc

        self._thread = threading.Thread(target=run, name="skolastix-uvicorn", daemon=True)
        self._thread.start()

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._server.started:
                logger.info("Serveur à l'écoute sur http://%s:%s", self.host, self.port)
                return
            if not self._thread.is_alive():
                raise ServerStartError(
                    f"Le serveur s'est arrêté pendant son démarrage ({self._error!r}) — détail dans "
                    f"le journal skolastix.log."
                )
            time.sleep(0.1)
        self.stop()
        raise ServerStartError(f"Le serveur n'a pas démarré en {timeout:.0f} s.")

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and self._server and self._server.started)

    def stop(self, timeout: float = None) -> None:
        """Arrêt du serveur. Le délai par défaut laisse au `lifespan` du backend le temps
        d'interrompre proprement les résolutions encore en cours et d'enregistrer leur meilleure
        solution (`timetable_solver.shutdown_timeout_seconds`, voir SolverState.stop_all), plus une
        marge — un `force_exit` plus tôt sauterait cette étape."""
        if not self._server:
            return
        if timeout is None:
            from backend.app.modules.timetable_solver.models.config import solver_config
            timeout = solver_config.shutdown_timeout_seconds + 15
        self._server.should_exit = True
        if self._thread:
            self._thread.join(timeout)
            if self._thread.is_alive():
                # Dernier recours : uvicorn coupe alors les connexions restantes sans attendre.
                self._server.force_exit = True
                self._thread.join(5)
        logger.info("Serveur arrêté (port %s libéré).", self.port)


def active_solver_jobs() -> list:
    """Résolutions SERVEUR en cours/en file, toutes bases — voir SolverState.active_jobs."""
    try:
        from backend.app.modules.timetable_solver.models.solver_orchestration import SolverState
    except Exception:  # noqa: BLE001 — serveur jamais démarré (premier lancement annulé…)
        return []
    return SolverState.active_jobs()


def stop_solver_jobs(timeout: float = 120.0) -> bool:
    """Arrêt propre de toutes les résolutions serveur, AVANT d'arrêter le serveur, une fois
    l'accord de l'utilisateur obtenu (DesktopApp.confirm_interrupt) — le même mécanisme que celui
    que le backend applique de lui-même à l'arrêt du process (`SolverState.stop_all`, appelé par
    `main.py::lifespan`), ici déclenché plus tôt pour pouvoir annuler l'action si le délai est
    dépassé plutôt que de perdre le travail."""
    try:
        from backend.app.modules.timetable_solver.models.solver_orchestration import SolverState
    except ImportError:  # module timetable_solver absent : aucun calcul serveur à arrêter
        return True
    return SolverState.stop_all(timeout)


def describe_jobs(jobs: list) -> str:
    labels = {
        "COURSE_PLACEMENT": "placement des cours",
        "CLASSROOM_ASSIGNMENT": "attribution des salles",
        "OPTIMIZE_COURSE_PLACEMENT": "optimisation de l'emploi du temps",
        "OPTIMIZE_CLASSROOM_ASSIGNMENT": "optimisation des salles",
    }
    parts = []
    for slug, status, kind in jobs:
        what = labels.get(kind, kind or "résolution")
        parts.append(f"{what} sur la base « {slug} »" + (" (en file d'attente)" if status == "QUEUED" else ""))
    return ", ".join(parts)
