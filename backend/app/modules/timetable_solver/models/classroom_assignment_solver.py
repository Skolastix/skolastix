import threading
from dataclasses import replace
from functools import partial
from typing import Optional

from backend.app.modules.timetable_solver.models.config import solver_config
from backend.app.core.database import DEFAULT_DB_NAME
from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy, lazy_engine, resolve_engine
from backend.app.modules.timetable_solver.models.solver_orchestration import SOLVER_ENGINE, SolverState, _run_job

# Registre PROPRE à ce fichier d'entrée — voir course_placement_solver.py pour le même principe
# (entrées paresseuses comprises : aucun import Timefold/JPype tant que ce moteur n'est pas choisi).
# SOLVER_ENGINE (solver_orchestration.py, lue depuis solver_config.engine/instance.yaml) vaut
# "solverforge" en production depuis le basculement — ce registre couvre les deux valeurs
# possibles, pas seulement celle active aujourd'hui.
_ENGINES = {
    "timefold": lazy_engine("backend.app.modules.timetable_solver.models.timefold_engine.classroom_assignment_adapter", "TIMEFOLD_CLASSROOM_ASSIGNMENT"),
    "solverforge": lazy_engine("backend.app.modules.timetable_solver.models.solverforge_engine.classroom_assignment_adapter", "SOLVERFORGE_CLASSROOM_ASSIGNMENT"),
}


def start_classroom_assignment_async(
    school_id: Optional[int] = None, slug: Optional[str] = None, optimize_target: str = "TEACHER"
):
    """POST /classroom-assignment (endpoint 3, plan salles §4) — « Attribuer les salles »,
    résout la salle précise (domaine CLASSROOM_ASSIGNMENT) sur tous les cours porteurs d'une
    exigence de groupe, mêmes conditions d'arrêt (durée/sans-amélioration) que le point d'entrée COURSE_PLACEMENT en dehors du cas best_score_feasible.

    optimize_target ("TEACHER" ou "DIVISION") : axe de continuité de salle choisi par
    l'utilisateur dans le wizard "Attribuer les salles" (voir wizard_classroom_assignment.py) —
    injecté dans `build_problem` via `dataclasses.replace`/`functools.partial` sur le
    `SolverEngine` résolu (voir engine_protocol.py) : `engine.build_problem` est toujours appelé
    avec exactement (db, school_id) par solver_orchestration._run_solve_phase."""
    slug = slug or DEFAULT_DB_NAME
    if SolverState.get_status(slug) in ("SOLVING", "QUEUED"):
        return
    base_engine = resolve_engine(_ENGINES, SOLVER_ENGINE)
    engine = replace(base_engine, build_problem=partial(base_engine.build_problem, optimize_target=optimize_target))
    SolverState.enqueue(slug, kind="CLASSROOM_ASSIGNMENT", pipeline_total_steps=1)
    policy = TerminationPolicy(
        spent_limit_seconds=solver_config.time_limit_seconds,
        unimproved_spent_limit_seconds=solver_config.unimproved_time_limit_seconds,
    )
    phases = [{
        "kind": "CLASSROOM_ASSIGNMENT",
        "engine": engine,
        "policy": policy,
    }]
    thread = threading.Thread(target=_run_job, kwargs={
        "school_id": school_id, "slug": slug, "kind": "CLASSROOM_ASSIGNMENT", "phases": phases,
    })
    thread.daemon = True
    thread.start()
