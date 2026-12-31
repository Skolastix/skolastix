from dataclasses import replace
from functools import partial
from typing import Optional

from backend.app.core.database import DEFAULT_DB_NAME
from backend.app.modules.timetable_solver.models.config import solver_config
from backend.app.modules.timetable_solver.models.engine_protocol import (
    CLASSROOM_ASSIGNMENT,
    TerminationPolicy,
    resolve_engine,
)

# Moteur résolu dans le registre unique (engine_protocol.register_engine), comme
# course_placement_solver.py : plus de dictionnaire de moteurs ici (audit d'architecture, MOD-3).


def build_classroom_assignment_phases(params: dict) -> list:
    """Phases du calcul CLASSROOM_ASSIGNMENT, rebâties par l'exécuteur à partir de la demande
    enregistrée en base (job_kinds.py). `params["optimize_target"]` ("TEACHER" ou "DIVISION") : axe
    de continuité de salle choisi dans l'assistant « Attribuer les salles », injecté dans
    `build_problem` via `dataclasses.replace`/`functools.partial` sur le `SolverEngine` résolu (voir
    engine_protocol.py) : `engine.build_problem` est toujours appelé avec exactement
    (db, school_id) par solver_orchestration._run_solve_phase."""
    base_engine = resolve_engine(CLASSROOM_ASSIGNMENT)
    optimize_target = params.get("optimize_target", "TEACHER")
    engine = replace(base_engine, build_problem=partial(base_engine.build_problem, optimize_target=optimize_target))
    policy = TerminationPolicy(
        spent_limit_seconds=solver_config.time_limit_seconds,
        unimproved_spent_limit_seconds=solver_config.unimproved_time_limit_seconds,
    )
    return [{
        "kind": "CLASSROOM_ASSIGNMENT",
        "engine": engine,
        "policy": policy,
    }]


def start_classroom_assignment_async(
    school_id: Optional[int] = None, slug: Optional[str] = None, optimize_target: str = "TEACHER", db=None
):
    """POST /classroom-assignment (endpoint 3, plan salles §4) — « Attribuer les salles », résout
    la salle précise (domaine CLASSROOM_ASSIGNMENT) sur tous les cours porteurs d'une exigence de
    groupe, mêmes conditions d'arrêt (durée/sans-amélioration) que le point d'entrée
    COURSE_PLACEMENT en dehors du cas best_score_feasible. Demande le calcul à l'exécuteur
    (executor.py::request_solve) ; ne fait rien si un calcul est déjà demandé ou en cours."""
    from backend.app.modules.timetable_solver.models.executor import request_solve
    request_solve(slug or DEFAULT_DB_NAME, "CLASSROOM_ASSIGNMENT",
                  {"school_id": school_id, "optimize_target": optimize_target}, db=db)
