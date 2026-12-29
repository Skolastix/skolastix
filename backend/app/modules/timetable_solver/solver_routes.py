"""
Endpoints génériques pour le mode client (navigateur/WASM) de la Phase 5
(plan_migration_multi_solver.md §5.1-§5.3) — UN SEUL endpoint par sens, paramétré par domaine
(`kind`), plutôt qu'un par domaine : le comportement est dérivé des fonctions déjà exposées par
les adaptateurs SolverForge (`build_problem`/`write_back`, via les fonctions `*_to_json`/
`parse_*_solution` ci-dessous), jamais réécrit ici. Ajouter un domaine WASM-portable de plus =
une entrée dans les dicts `_PROBLEM_BUILDERS`/`_RESULT_HANDLERS`, pas un nouvel endpoint.

Ces endpoints sont TOUJOURS SolverForge, indépendamment de `solver_config.engine` (qui ne pilote
QUE le mode serveur, orthogonal à `SOLVER_EXECUTION_MODE`) : Timefold (JVM/JPype) ne peut
structurellement pas tourner dans un navigateur — WASM-en-navigateur n'a donc de sens qu'avec
SolverForge, rien à résoudre via `resolve_engine`/un registre ici.

Le pipeline "Optimiser" (`OPTIMIZE_COURSE_PLACEMENT`/`OPTIMIZE_CLASSROOM_ASSIGNMENT`, annexe point
22/28) EST branché ici : ce sont les 2 MÊMES domaines (COURSE_PLACEMENT/CLASSROOM_ASSIGNMENT —
`write_back`/`parse_*_solution` réutilisés tels quels, seule la politique de terminaison change),
chaînés via le champ `next` de la réponse `/result` plutôt qu'un 3ème jeu d'endpoints (voir
`_reset_classroom_requirements_to_groups`, réutilisée telle quelle depuis
`optimize_pipeline_solver.py` — même mutation intermédiaire que le chemin serveur).
"""
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.modules.timetable_base.timetable_routes import _require_course_access
from backend.app.modules.timetable_solver.models.config import solver_config
from backend.app.core.database import get_db
from backend.app.modules.timetable_solver.models.optimize_pipeline_solver import _reset_classroom_requirements_to_groups
from backend.app.modules.timetable_solver.models.solverforge_engine.classroom_assignment_adapter import (
    SOLVERFORGE_CLASSROOM_ASSIGNMENT,
    classroom_assignment_problem_to_json,
    parse_classroom_assignment_solution,
)
from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
    SOLVERFORGE_COURSE_PLACEMENT,
    course_placement_problem_to_json,
    parse_course_placement_solution,
)
from backend.app.core.i18n import _

router = APIRouter(prefix="/api/solver")


@router.get("/mode")
def get_solver_mode():
    """Découverte du mode serveur/navigateur (§5.1) — le navigateur lit cette valeur avant toute
    action plutôt que de la coder en dur, pour qu'une granularité plus fine (par établissement...)
    n'exige plus tard qu'un changement serveur."""
    return {"execution_mode": solver_config.execution_mode}


def _assert_half_board_ready(db: Session) -> None:
    """Services de demi-pension non conformes à la grille : le calcul ne démarre pas (spec.md §0ter)."""
    from backend.app.modules.timetable_base.models.half_board import assert_half_board_services_conform
    try:
        assert_half_board_services_conform(db)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def _course_placement_problem(
    db: Session, school_id: Optional[int], course_ids: Optional[List[int]] = None,
    max_no_progress_seconds: Optional[int] = None, soft_freeze: bool = False,
) -> dict:
    """`course_ids` : placement d'une sélection (même contrôle et mêmes réglages que l'assistant,
    wizards/course_placement.py) — arrêt « sans amélioration » et gel souple éventuel."""
    _assert_half_board_ready(db)
    unimproved = None
    if course_ids is not None:
        from backend.app.modules.timetable_solver.models.course_placement_common import movable_selected_course_ids
        from backend.app.modules.timetable_solver.wizards.course_placement import check_selection_max_no_progress_seconds
        try:
            course_ids = movable_selected_course_ids(db, course_ids)
            unimproved = check_selection_max_no_progress_seconds(max_no_progress_seconds)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    soft_freeze = soft_freeze and course_ids is not None
    problem = SOLVERFORGE_COURSE_PLACEMENT.build_problem(db, school_id, course_ids=course_ids, soft_freeze=soft_freeze)
    schedule = course_placement_problem_to_json(
        problem,
        spent_limit_seconds=solver_config.course_placement_ceiling_seconds,
        # Gel souple : pas d'arrêt à la 1re solution faisable (même règle que le chemin serveur,
        # course_placement_solver.py::build_course_placement_phases).
        best_score_feasible=not soft_freeze,
        unimproved_spent_limit_seconds=unimproved,
    )
    return {"schedule": schedule, "id_by_index": problem.timeslot_id_by_index}


def _classroom_assignment_problem(db: Session, school_id: Optional[int], optimize_target: str) -> dict:
    problem = SOLVERFORGE_CLASSROOM_ASSIGNMENT.build_problem(db, school_id, optimize_target=optimize_target)
    schedule = classroom_assignment_problem_to_json(
        problem,
        spent_limit_seconds=solver_config.time_limit_seconds,
        best_score_feasible=False,
        unimproved_spent_limit_seconds=solver_config.unimproved_time_limit_seconds,
    )
    return {"schedule": schedule, "id_by_index": problem.classroom_id_by_index}


def _optimize_course_placement_problem(
    db: Session, school_id: Optional[int], max_compute_seconds: Optional[int], max_no_progress_seconds: Optional[int],
) -> dict:
    """Phase 4a du pipeline "Optimiser" (wizard_optimize_timetable.py) — MÊME domaine que
    COURSE_PLACEMENT, seule la politique de terminaison change : budget complet choisi par
    l'utilisateur (`max_compute_seconds`/`max_no_progress_seconds`, requis ici, PAS de valeur par
    défaut serveur) et `best_score_feasible=False` (voir optimize_pipeline_solver.py), là où
    COURSE_PLACEMENT seul s'arrête dès qu'une solution faisable existe."""
    if max_compute_seconds is None or max_no_progress_seconds is None:
        raise HTTPException(
            status_code=422,
            detail=_("OPTIMIZE_COURSE_PLACEMENT exige max_compute_seconds et max_no_progress_seconds en query params."),
        )
    _assert_half_board_ready(db)
    problem = SOLVERFORGE_COURSE_PLACEMENT.build_problem(db, school_id)
    schedule = course_placement_problem_to_json(
        problem,
        spent_limit_seconds=max_compute_seconds,
        best_score_feasible=False,
        unimproved_spent_limit_seconds=max_no_progress_seconds,
    )
    return {"schedule": schedule, "id_by_index": problem.timeslot_id_by_index}


# `id_by_index` : nom générique (ni "timeslot_id_by_index" ni "classroom_id_by_index") — le
# navigateur ne l'interprète jamais, il le reçoit ici et le renvoie tel quel à `/result` (voir
# plus bas). Chaque constructeur reçoit les 4 paramètres possibles, même ceux qu'il ignore
# (`optimize_target` n'a pas d'équivalent pour COURSE_PLACEMENT, `max_compute_seconds`/
# `max_no_progress_seconds` ne concernent que OPTIMIZE_COURSE_PLACEMENT — la phase salles du
# pipeline reste sur les valeurs par défaut serveur, voir wizard_optimize_timetable.py : ces 2
# réglages avancés n'y sont volontairement PAS exposés).
# `course_ids`/`soft_freeze` (placement d'une sélection, PlacementScope) : COURSE_PLACEMENT seul
# les lit, avec `max_no_progress_seconds` pour son arrêt « sans amélioration ».
_PROBLEM_BUILDERS: Dict[str, Callable[..., dict]] = {
    "COURSE_PLACEMENT": lambda db, school_id, optimize_target, max_compute_seconds, max_no_progress_seconds, course_ids, soft_freeze:
        _course_placement_problem(db, school_id, course_ids, max_no_progress_seconds, soft_freeze),
    "CLASSROOM_ASSIGNMENT": lambda db, school_id, optimize_target, max_compute_seconds, max_no_progress_seconds, course_ids, soft_freeze:
        _classroom_assignment_problem(db, school_id, optimize_target),
    "OPTIMIZE_COURSE_PLACEMENT": lambda db, school_id, optimize_target, max_compute_seconds, max_no_progress_seconds, course_ids, soft_freeze:
        _optimize_course_placement_problem(db, school_id, max_compute_seconds, max_no_progress_seconds),
    "OPTIMIZE_CLASSROOM_ASSIGNMENT": lambda db, school_id, optimize_target, max_compute_seconds, max_no_progress_seconds, course_ids, soft_freeze:
        _classroom_assignment_problem(db, school_id, "TEACHER"),
}


def _parse_course_ids(raw: Optional[str]) -> Optional[List[int]]:
    """`course_ids=4,9,12` (même forme compacte que le filtre `?ids=` de l'API générique) ; absent
    ou vide : pas de restriction."""
    if raw is None or not str(raw).strip():
        return None
    try:
        return [int(part) for part in str(raw).split(",") if part.strip()]
    except ValueError:
        raise HTTPException(status_code=422, detail=_("Liste de cours illisible : {raw!r}.", raw=raw))


@router.get("/{kind}/problem")
def get_solver_problem(
    kind: str, school_id: Optional[int] = None, optimize_target: str = "TEACHER",
    max_compute_seconds: Optional[int] = None, max_no_progress_seconds: Optional[int] = None,
    course_ids: Optional[str] = None, soft_freeze: bool = False,
    db: Session = Depends(get_db),
):
    _require_course_access(db, "read")
    builder = _PROBLEM_BUILDERS.get(kind)
    if builder is None:
        raise HTTPException(status_code=404, detail=_("Domaine solveur inconnu ou non WASM-portable : {kind!r}.", kind=kind))
    return builder(db, school_id, optimize_target, max_compute_seconds, max_no_progress_seconds, _parse_course_ids(course_ids), soft_freeze)


# (write_back, parse_solution) par domaine — `write_back` est la fonction DÉJÀ mutualisée avec le
# chemin serveur (voir course_placement_common.py/classroom_assignment_common.py, §5.3 annexe
# point 22) : ce endpoint ne sait traduire QUE la forme JSON du `Schedule` résolu vers la forme
# commune, jamais l'écriture elle-même. OPTIMIZE_COURSE_PLACEMENT/OPTIMIZE_CLASSROOM_ASSIGNMENT
# réutilisent tels quels les handlers de leur domaine respectif : une politique de terminaison
# différente ne change rien à la FORME du `Schedule` résolu ni à son écriture.
_RESULT_HANDLERS: Dict[str, "tuple[Callable[..., Any], Callable[[dict, List[int]], Any]]"] = {
    "COURSE_PLACEMENT": (SOLVERFORGE_COURSE_PLACEMENT.write_back, parse_course_placement_solution),
    "CLASSROOM_ASSIGNMENT": (SOLVERFORGE_CLASSROOM_ASSIGNMENT.write_back, parse_classroom_assignment_solution),
    "OPTIMIZE_COURSE_PLACEMENT": (SOLVERFORGE_COURSE_PLACEMENT.write_back, parse_course_placement_solution),
    "OPTIMIZE_CLASSROOM_ASSIGNMENT": (SOLVERFORGE_CLASSROOM_ASSIGNMENT.write_back, parse_classroom_assignment_solution),
}


@router.post("/{kind}/result")
def post_solver_result(
    kind: str, body: dict = Body(...), school_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    """Reçoit le `Schedule` résolu côté navigateur (`body["schedule"]`, JSON brut sérialisé par
    serde) et `body["id_by_index"]` (échos du même champ reçu depuis `GET .../problem` — JAMAIS
    régénéré ici : si la base a changé entre temps, seul CE solve est invalidé, pas un autre cours
    silencieusement). Persiste via la MÊME fonction `write_back` que le chemin serveur.

    Pour `OPTIMIZE_COURSE_PLACEMENT` avec `body["replace_rooms_with_groups"]` vrai (wizard
    wizard_optimize_timetable.py, même sémantique que `start_optimize_pipeline_async`) : applique
    la MÊME mutation intermédiaire que le chemin serveur
    (`_reset_classroom_requirements_to_groups`, voir optimize_pipeline_solver.py) puis annonce la
    phase suivante via `next` plutôt qu'un 3ème jeu d'endpoints — le navigateur enchaîne alors sur
    `GET/POST .../OPTIMIZE_CLASSROOM_ASSIGNMENT/...` de lui-même. Sans cette case cochée (ou pour
    OPTIMIZE_CLASSROOM_ASSIGNMENT lui-même), `next` est absent : le pipeline s'arrête là, comme
    côté serveur."""
    _require_course_access(db, "write")
    handlers = _RESULT_HANDLERS.get(kind)
    if handlers is None:
        raise HTTPException(status_code=404, detail=_("Domaine solveur inconnu ou non WASM-portable : {kind!r}.", kind=kind))
    write_back, parse_solution = handlers
    try:
        schedule = body["schedule"]
        id_by_index = body["id_by_index"]
    except KeyError as error:
        raise HTTPException(status_code=422, detail=_("Champ manquant dans le corps de la requête : {error}.", error=error))
    solution = parse_solution(schedule, id_by_index)
    # `course_ids` : renvoyé par le navigateur avec le résultat, comme `id_by_index` — même
    # périmètre qu'au `GET .../problem`, filet de sécurité de `write_back` (PlacementScope).
    course_ids = body.get("course_ids")
    if course_ids is not None and kind == "COURSE_PLACEMENT":
        write_back(db, school_id, solution, course_ids=[int(course_id) for course_id in course_ids],
                   soft_freeze=bool(body.get("soft_freeze")))
    else:
        write_back(db, school_id, solution)
    db.commit()
    response = {"status": "success", "hard_score": solution.hard_score, "soft_score": solution.soft_score}
    # COURSE_PLACEMENT/OPTIMIZE_COURSE_PLACEMENT seuls portent `medium_score` (HardMediumSoftScore,
    # plan_migration_multi_solver.md, annexe "stabilité comme pur départage") — CLASSROOM_
    # ASSIGNMENT reste à 2 niveaux, `getattr` évite de lui supposer un attribut qu'il n'a pas.
    medium_score = getattr(solution, "medium_score", None)
    if medium_score is not None:
        response["medium_score"] = medium_score
    if kind == "OPTIMIZE_COURSE_PLACEMENT" and body.get("replace_rooms_with_groups"):
        _reset_classroom_requirements_to_groups(db)
        db.commit()
        response["next"] = {"kind": "OPTIMIZE_CLASSROOM_ASSIGNMENT"}
    return response
