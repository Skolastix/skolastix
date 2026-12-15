"""
Endpoints génériques pour le mode client (navigateur/WASM) de la Phase 5
(plan_migration_multi_solver.md §5.1-§5.3) — UN SEUL endpoint par sens, paramétré par domaine
(`kind`), plutôt qu'un par domaine : le comportement est dérivé des fonctions déjà exposées par
les adaptateurs SolverForge (`build_problem`/`write_back`, via les fonctions `*_to_json`/
`parse_*_solution` ci-dessous), jamais réécrit ici. Ajouter un domaine WASM-portable de plus =
une entrée dans les dicts `_PROBLEM_BUILDERS`/`_RESULT_HANDLERS`, pas un nouvel endpoint.

Ces endpoints sont TOUJOURS SolverForge, indépendamment de `settings.SOLVER_ENGINE` (qui ne pilote
QUE le mode serveur, orthogonal à `SOLVER_EXECUTION_MODE`) : Timefold (JVM/JPype) ne peut
structurellement pas tourner dans un navigateur — WASM-en-navigateur n'a donc de sens qu'avec
SolverForge, rien à résoudre via `resolve_engine`/un registre ici.

Le pipeline "Optimiser" (`OPTIMIZE_COURSE_PLACEMENT`/`OPTIMIZE_CLASSROOM_ASSIGNMENT`, annexe point
22) n'est PAS encore branché ici — seuls les deux domaines simples (COURSE_PLACEMENT,
CLASSROOM_ASSIGNMENT) le sont pour l'instant, chantier suivant.
"""
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.api.endpoints import _require_course_access
from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.solver.solverforge_engine.classroom_assignment_adapter import (
    SOLVERFORGE_CLASSROOM_ASSIGNMENT,
    classroom_assignment_problem_to_json,
    parse_classroom_assignment_solution,
)
from backend.app.solver.solverforge_engine.course_placement_adapter import (
    SOLVERFORGE_COURSE_PLACEMENT,
    course_placement_problem_to_json,
    parse_course_placement_solution,
)

router = APIRouter(prefix="/api/solver")


@router.get("/mode")
def get_solver_mode():
    """Découverte du mode serveur/navigateur (§5.1) — le navigateur lit cette valeur avant toute
    action plutôt que de la coder en dur, pour qu'une granularité plus fine (par établissement...)
    n'exige plus tard qu'un changement serveur."""
    return {"execution_mode": settings.SOLVER_EXECUTION_MODE}


def _course_placement_problem(db: Session, school_id: Optional[int]) -> dict:
    problem = SOLVERFORGE_COURSE_PLACEMENT.build_problem(db, school_id)
    schedule = course_placement_problem_to_json(
        problem,
        spent_limit_seconds=settings.SOLVER_COURSE_PLACEMENT_CEILING_SECONDS,
        best_score_feasible=True,
        unimproved_spent_limit_seconds=None,
    )
    return {"schedule": schedule, "id_by_index": problem.timeslot_id_by_index}


def _classroom_assignment_problem(db: Session, school_id: Optional[int], optimize_target: str) -> dict:
    problem = SOLVERFORGE_CLASSROOM_ASSIGNMENT.build_problem(db, school_id, optimize_target=optimize_target)
    schedule = classroom_assignment_problem_to_json(
        problem,
        spent_limit_seconds=settings.SOLVER_TIME_LIMIT_SECONDS,
        best_score_feasible=False,
        unimproved_spent_limit_seconds=settings.SOLVER_UNIMPROVED_TIME_LIMIT_SECONDS,
    )
    return {"schedule": schedule, "id_by_index": problem.classroom_id_by_index}


# `id_by_index` : nom générique (ni "timeslot_id_by_index" ni "classroom_id_by_index") — le
# navigateur ne l'interprète jamais, il le reçoit ici et le renvoie tel quel à `/result` (voir
# plus bas). Chaque constructeur prend (db, school_id, optimize_target) ; `optimize_target` est
# ignoré par COURSE_PLACEMENT (aucun équivalent dans ce domaine).
_PROBLEM_BUILDERS: Dict[str, Callable[[Session, Optional[int], str], dict]] = {
    "COURSE_PLACEMENT": lambda db, school_id, optimize_target: _course_placement_problem(db, school_id),
    "CLASSROOM_ASSIGNMENT": _classroom_assignment_problem,
}


@router.get("/{kind}/problem")
def get_solver_problem(
    kind: str, school_id: Optional[int] = None, optimize_target: str = "TEACHER",
    db: Session = Depends(get_db),
):
    _require_course_access(db, "read")
    builder = _PROBLEM_BUILDERS.get(kind)
    if builder is None:
        raise HTTPException(status_code=404, detail=f"Domaine solveur inconnu ou non WASM-portable : {kind!r}.")
    return builder(db, school_id, optimize_target)


# (write_back, parse_solution) par domaine — `write_back` est la fonction DÉJÀ mutualisée avec le
# chemin serveur (voir course_placement_common.py/classroom_assignment_common.py, §5.3 annexe
# point 22) : ce endpoint ne sait traduire QUE la forme JSON du `Schedule` résolu vers la forme
# commune, jamais l'écriture elle-même.
_RESULT_HANDLERS: Dict[str, "tuple[Callable[..., Any], Callable[[dict, List[int]], Any]]"] = {
    "COURSE_PLACEMENT": (SOLVERFORGE_COURSE_PLACEMENT.write_back, parse_course_placement_solution),
    "CLASSROOM_ASSIGNMENT": (SOLVERFORGE_CLASSROOM_ASSIGNMENT.write_back, parse_classroom_assignment_solution),
}


@router.post("/{kind}/result")
def post_solver_result(
    kind: str, body: dict = Body(...), school_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    """Reçoit le `Schedule` résolu côté navigateur (`body["schedule"]`, JSON brut sérialisé par
    serde) et `body["id_by_index"]` (échos du même champ reçu depuis `GET .../problem` — JAMAIS
    régénéré ici : si la base a changé entre temps, seul CE solve est invalidé, pas un autre cours
    silencieusement). Persiste via la MÊME fonction `write_back` que le chemin serveur."""
    _require_course_access(db, "write")
    handlers = _RESULT_HANDLERS.get(kind)
    if handlers is None:
        raise HTTPException(status_code=404, detail=f"Domaine solveur inconnu ou non WASM-portable : {kind!r}.")
    write_back, parse_solution = handlers
    try:
        schedule = body["schedule"]
        id_by_index = body["id_by_index"]
    except KeyError as error:
        raise HTTPException(status_code=422, detail=f"Champ manquant dans le corps de la requête : {error}.")
    solution = parse_solution(schedule, id_by_index)
    write_back(db, school_id, solution)
    db.commit()
    return {"status": "success", "hard_score": solution.hard_score, "soft_score": solution.soft_score}
