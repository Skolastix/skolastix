"""
Point d'entrée de l'exécuteur des calculs à part (`timetable_solver.server_executor: separate`) :

    python -m backend.app.modules.timetable_solver.executor [--check]

Voir models/executor_service.py. Le garde `__main__` est indispensable : les processus de calcul
(`server_calculations: process`) sont démarrés par `spawn`, qui réimporte ce fichier.
"""
import sys

if __name__ == "__main__":
    from backend.app.modules.timetable_solver.models.executor_service import main
    sys.exit(main(sys.argv[1:]))
