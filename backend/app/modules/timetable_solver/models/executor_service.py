"""
L'exécuteur des calculs comme programme à part (`timetable_solver.server_executor: separate`) —
voir architecture.md §9.J.

    python -m backend.app.modules.timetable_solver.executor

Prend le verrou de l'instance (refus s'il est déjà tenu), reprend les bases (calcul interrompu,
demandes restées en file), ouvre le canal local, puis sert jusqu'à SIGTERM ou Ctrl+C. À l'arrêt, les
calculs en cours s'interrompent et enregistrent leur meilleure solution
(`timetable_solver.shutdown_timeout_seconds`) ; les demandes en file restent demandées en base.
"""
import logging
import signal
import sys
import threading

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def main() -> int:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    logger = logging.getLogger("backend.app.modules.timetable_solver.executor")

    import backend.app.core.models  # noqa: F401  (charge les modèles de tous les modules chargés)
    from backend.app.modules.timetable_solver.models.config import solver_config
    from backend.app.modules.timetable_solver.models.executor import (
        ExecutorAlreadyRunningError, shutdown_local_executor, start_local_executor,
    )
    from backend.app.modules.timetable_solver.models.executor_channel import ChannelServer
    from backend.app.modules.timetable_solver.models.solver_orchestration import (
        SolverConfigurationError, assert_consistent_solver_configuration,
    )

    if solver_config.server_executor != "separate":
        logger.error("timetable_solver.server_executor vaut « %s » : l'exécuteur des calculs vit dans le site. "
                     "Passez-le à « separate » pour le lancer à part.", solver_config.server_executor)
        return 2
    try:
        assert_consistent_solver_configuration()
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
