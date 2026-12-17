"""Points d'entrée du module timetable_solver (voir core/modules/)."""


def on_startup(app):
    # Refuse de démarrer si SOLVER_ENGINE et SOLVER_EXECUTION_MODE sont incohérents — voir
    # solver_orchestration.py::assert_consistent_solver_configuration (aucun mode client pour
    # Timefold, structurellement).
    from backend.app.solver.solver_orchestration import assert_consistent_solver_configuration
    assert_consistent_solver_configuration()


def on_shutdown(app):
    # Arrêt du process : interrompre proprement les résolutions serveur en cours plutôt que de les
    # laisser mourir avec lui (threads daemon) — leur meilleure solution est enregistrée, comme
    # avec le bouton « Arrêter ». Voir SolverState.stop_all. (Appelé dans un thread, voir main.py.)
    from backend.app.core.config import settings
    from backend.app.solver.solver_orchestration import SolverState
    SolverState.stop_all(settings.server.shutdown_solver_timeout_seconds)
