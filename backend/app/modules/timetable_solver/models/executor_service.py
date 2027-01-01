"""
L'exécuteur des calculs comme programme à part (`timetable_solver.server_executor: separate`) —
voir architecture.md §9.J.

    python -m backend.app.modules.timetable_solver.executor
    python -m backend.app.modules.timetable_solver.executor --check

Met à niveau les bases en retard (comme le site au démarrage, sous le même verrou d'instance : le
premier des deux le fait, l'autre les trouve prêtes), prend le verrou de l'exécuteur (refus s'il est
déjà tenu), reprend les bases (calcul interrompu, demandes restées en file), ouvre le canal local,
puis sert jusqu'à SIGTERM ou Ctrl+C. À l'arrêt, les calculs en cours s'interrompent et enregistrent
leur meilleure solution (`timetable_solver.shutdown_timeout_seconds`) ; les demandes en file restent
demandées en base.

`--check` ne démarre rien : sortie 0 si la configuration demande l'exécuteur à part
(`server_executor: separate`), 1 sinon. Sert au service systemd (`ExecCondition=` : avec `in_web`,
le service est sauté, sans erreur ni redémarrage en boucle) et à la commande `skolastix serve` du
paquet, qui en déduit le nombre de workers (deploy/deb/skolastix, architecture.md § 27.J).
"""
import logging
import signal
import sys
import threading
from typing import Sequence

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def separate_executor_configured() -> bool:
    """La configuration (instance.yaml, variables d'environnement) demande l'exécuteur à part."""
    from backend.app.modules.timetable_solver.models.config import solver_config

    return solver_config.server_executor == "separate"


def _upgrade_databases(logger: logging.Logger) -> None:
    """Même passage que le site au démarrage (main.py) : sans lui, un exécuteur démarré avant le
    site, après une mise à jour, lirait les bases dans leur ancien schéma pour les reprendre."""
    from backend.app.core import db_registry
    from backend.app.core.modules.upgrade import DatabaseUnavailable, ensure_database_ready

    for slug in sorted(db_registry.known_slugs()):
        try:
            ensure_database_ready(slug)
        except DatabaseUnavailable as unavailable:
            logger.error(unavailable.message)


def main(argv: Sequence[str] = ()) -> int:
    if "--check" in argv:
        configured = separate_executor_configured()
        if not configured:
            print("timetable_solver.server_executor ne vaut pas « separate » : l'exécuteur des calculs vit "
                  "dans le site, pas de service à part.")
        return 0 if configured else 1

    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    logger = logging.getLogger("backend.app.modules.timetable_solver.executor")

    import backend.app.core.models  # noqa: F401  (charge les modèles de tous les modules chargés)
    from backend.app.modules.timetable_solver.models.config import solver_config
    from backend.app.modules.timetable_solver.models.executor import (
        ExecutorAlreadyRunningError,
        shutdown_local_executor,
        start_local_executor,
    )
    from backend.app.modules.timetable_solver.models.executor_channel import ChannelServer
    from backend.app.modules.timetable_solver.models.solver_orchestration import (
        SolverConfigurationError,
        assert_consistent_solver_configuration,
    )

    if solver_config.server_executor != "separate":
        logger.error("timetable_solver.server_executor vaut « %s » : l'exécuteur des calculs vit dans le site. "
                     "Passez-le à « separate » pour le lancer à part.", solver_config.server_executor)
        return 2
    try:
        assert_consistent_solver_configuration()
        _upgrade_databases(logger)
        executor = start_local_executor(lock_timeout=15.0)
    except ExecutorAlreadyRunningError as error:
        logger.error("%s", error)
        return 1
    except SolverConfigurationError as error:
        logger.error("%s", error)
        return 2

    channel = ChannelServer(executor)
    channel.start()

    stop = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    logger.info("Exécuteur des calculs prêt.")
    while not stop.wait(1.0):
        pass

    logger.info("Arrêt de l'exécuteur des calculs.")
    channel.stop()
    stopped = shutdown_local_executor(solver_config.shutdown_timeout_seconds)
    return 0 if stopped else 3


if __name__ == "__main__":
    sys.exit(main())
