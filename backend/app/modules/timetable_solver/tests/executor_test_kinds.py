"""
Type de calcul factice des tests de l'exécuteur (`TEST_SCRIPTED`, job_kinds.py) : un « moteur » qui
attend, plante ou échoue selon `params["script"]`, sans rien calculer ni écrire de données — pour
éprouver la file, l'arrêt, la reprise et les processus de calcul en quelques dixièmes de seconde.

Reconnu seulement quand la suite de tests l'active (SKOLASTIX_TEST_JOB_KINDS=1, conftest.py) ;
importable par un processus de calcul démarré par `spawn`.

params :
- `script` : `wait` (défaut : attend `duration` secondes ou l'arrêt), `raise` (erreur Python),
  `crash` (le processus meurt net, `os._exit`), `fail_build` (erreur dès la préparation) ;
- `duration` : durée maximale d'attente, en secondes (défaut 30) ;
- `total_steps` : nombre de phases (défaut 1) ;
- `marker` : fichier où chaque phase écrit son numéro de processus (pour savoir qui a calculé).
"""
import os
import threading

from backend.app.modules.timetable_solver.models.engine_protocol import SolverEngine, TerminationPolicy


class _Handle:
    def __init__(self):
        self.stopped = threading.Event()

    def terminate_early(self):
        self.stopped.set()


def _engine(params: dict) -> SolverEngine:
    script = params.get("script", "wait")

    def build_problem(db, school_id):
        return None

    def run_solve(problem, policy, on_progress, on_started, on_metrics=None):
        handle = _Handle()
        on_started(handle)
        if script == "crash":
            os._exit(17)
        if script == "raise":
            raise RuntimeError("calcul factice en erreur")
        on_progress(0, -1, -5)
        handle.stopped.wait(float(params.get("duration", 30)))
        return "solution"

    def write_back(db, school_id, solution):
        marker = params.get("marker")
        if marker:
            with open(marker, "a", encoding="utf-8") as handle:
                handle.write(f"{os.getpid()}\n")

    return SolverEngine(build_problem=build_problem, run_solve=run_solve, write_back=write_back)


def build_scripted_phases(params: dict) -> list:
    if params.get("script") == "fail_build":
        raise RuntimeError("préparation factice en erreur")
    engine = _engine(params)
    return [
        {"kind": "TEST_SCRIPTED", "engine": engine, "policy": TerminationPolicy(spent_limit_seconds=60)}
        for _ in range(int(params.get("total_steps", 1)))
    ]
