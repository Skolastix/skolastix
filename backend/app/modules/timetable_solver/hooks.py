"""Points d'entrée du module timetable_solver (voir core/modules/)."""


def on_startup(app):
    # Refuse de démarrer si SOLVER_ENGINE et SOLVER_EXECUTION_MODE sont incohérents — voir
    # solver_orchestration.py::assert_consistent_solver_configuration (aucun mode client pour
    # Timefold, structurellement).
    from backend.app.modules.timetable_solver.models.solver_orchestration import assert_consistent_solver_configuration
    assert_consistent_solver_configuration()

    # `server_executor: in_web` : l'exécuteur des calculs vit dans ce processus web, et reprend les
    # bases (calcul interrompu par un arrêt brutal, demandes restées en file). Refuse de démarrer si
    # un autre processus de l'instance le tient déjà (deuxième worker web) — après avoir attendu
    # quelques secondes qu'un prédécesseur en cours d'arrêt le libère (rechargement de
    # start_services.sh). En `separate`, l'exécuteur est un programme à part : rien à démarrer ici.
    # Voir architecture.md §9.J.
    from backend.app.modules.timetable_solver.models.config import solver_config
    if solver_config.server_executor == "in_web":
        from backend.app.modules.timetable_solver.models.executor import start_local_executor
        start_local_executor(lock_timeout=15.0)
    else:
        # Rien à démarrer, mais un exécuteur absent doit se voir dès le démarrage du site.
        import logging

        from backend.app.modules.timetable_solver.models.executor_channel import ExecutorUnavailableError, call
        try:
            call("ping")
        except ExecutorUnavailableError as error:
            logging.getLogger(__name__).warning(
                "Exécuteur des calculs injoignable au démarrage du site (%s) : les calculs serveur attendront "
                "qu'il démarre (python -m backend.app.modules.timetable_solver.executor).", error)


def on_shutdown(app):
    # Arrêt du process : interrompre proprement les résolutions serveur en cours plutôt que de les
    # laisser mourir avec lui — leur meilleure solution est enregistrée, comme avec le bouton
    # « Arrêter » ; les demandes en file restent demandées, pour le prochain démarrage. Voir
    # SolverState.stop_all. (Appelé dans un thread, voir main.py.)
    from backend.app.modules.timetable_solver.models.config import solver_config
    from backend.app.modules.timetable_solver.models.executor import shutdown_local_executor
    shutdown_local_executor(solver_config.shutdown_timeout_seconds)
