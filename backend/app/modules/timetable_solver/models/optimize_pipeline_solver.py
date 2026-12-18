from typing import Optional

from sqlalchemy import select

from backend.app.modules.timetable_solver.models.config import solver_config
from backend.app.core.database import DEFAULT_DB_NAME
from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy, lazy_engine, resolve_engine
from backend.app.modules.timetable_solver.models.solver_orchestration import SOLVER_ENGINE

# Registres PROPRES à ce fichier d'entrée, un par domaine — construits directement depuis les
# adaptateurs de chaque moteur, jamais en important course_placement_solver.py ou
# classroom_assignment_solver.py (voir engine_protocol.py : les 3 fichiers d'entrée sont des
# "peers", ils ne s'importent jamais entre eux). SOLVER_ENGINE (solver_orchestration.py, lue
# depuis solver_config.engine/instance.yaml) vaut "solverforge" en production depuis le
# basculement — ces registres couvrent les deux valeurs possibles, pas seulement celle active.
# Entrées paresseuses : voir course_placement_solver.py (aucune JVM dans la distribution §3.3).
_COURSE_PLACEMENT_ENGINES = {
    "timefold": lazy_engine("backend.app.modules.timetable_solver.models.timefold_engine.course_placement_adapter", "TIMEFOLD_COURSE_PLACEMENT"),
    "solverforge": lazy_engine("backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter", "SOLVERFORGE_COURSE_PLACEMENT"),
}
_CLASSROOM_ASSIGNMENT_ENGINES = {
    "timefold": lazy_engine("backend.app.modules.timetable_solver.models.timefold_engine.classroom_assignment_adapter", "TIMEFOLD_CLASSROOM_ASSIGNMENT"),
    "solverforge": lazy_engine("backend.app.modules.timetable_solver.models.solverforge_engine.classroom_assignment_adapter", "SOLVERFORGE_CLASSROOM_ASSIGNMENT"),
}


def build_optimize_pipeline_phases(params: dict) -> list:
    """Phases du pipeline OPTIMIZE (endpoint 4a/4b, plan salles §4), rebâties par l'exécuteur à
    partir de la demande enregistrée en base (job_kinds.py) : 1 ou 2 phases dans une seule fenêtre
    de mode exclusif — 4a (COURSE_PLACEMENT, budget complet, pas de best_score_feasible) puis, si
    `replace_rooms_with_groups`, la mutation "salle précise -> groupe parent" et 4b
    (CLASSROOM_ASSIGNMENT)."""
    course_placement_engine = resolve_engine(_COURSE_PLACEMENT_ENGINES, SOLVER_ENGINE)
    classroom_assignment_engine = resolve_engine(_CLASSROOM_ASSIGNMENT_ENGINES, SOLVER_ENGINE)

    phases = [{
        "kind": "OPTIMIZE_COURSE_PLACEMENT",
        "engine": course_placement_engine,
        "policy": TerminationPolicy(
            best_score_feasible=False,
            spent_limit_seconds=params["max_compute_seconds"],
            unimproved_spent_limit_seconds=params["max_no_progress_seconds"],
        ),
    }]
    if params.get("replace_rooms_with_groups"):
        classroom_spent_limit = params.get("max_compute_classroom_seconds") or solver_config.time_limit_seconds
        classroom_unimproved_limit = params.get("max_no_progress_classroom_seconds") or solver_config.unimproved_time_limit_seconds
        phases.append({
            "kind": "OPTIMIZE_CLASSROOM_ASSIGNMENT",
            "mutation_before": _reset_classroom_requirements_to_groups,
            "engine": classroom_assignment_engine,
            "policy": TerminationPolicy(
                spent_limit_seconds=classroom_spent_limit,
                unimproved_spent_limit_seconds=classroom_unimproved_limit,
            ),
        })
    return phases


def start_optimize_pipeline_async(
    school_id: Optional[int],
    slug: Optional[str],
    max_compute_seconds: int,
    max_no_progress_seconds: int,
    replace_rooms_with_groups: bool,
    max_compute_classroom_seconds: Optional[int] = None,
    max_no_progress_classroom_seconds: Optional[int] = None,
    db=None,
):
    """POST /optimize — demande le pipeline à l'exécuteur (executor.py::request_solve) ; ne fait
    rien si un calcul est déjà demandé ou en cours. Le kind de la demande est celui de la 1re phase
    (toujours OPTIMIZE_COURSE_PLACEMENT) ; chaque phase affiche ensuite le sien
    (solver_orchestration._run_solve_phase)."""
    from backend.app.modules.timetable_solver.models.executor import request_solve
    request_solve(slug or DEFAULT_DB_NAME, "OPTIMIZE_COURSE_PLACEMENT", {
        "school_id": school_id,
        "max_compute_seconds": max_compute_seconds,
        "max_no_progress_seconds": max_no_progress_seconds,
        "replace_rooms_with_groups": bool(replace_rooms_with_groups),
        "max_compute_classroom_seconds": max_compute_classroom_seconds,
        "max_no_progress_classroom_seconds": max_no_progress_classroom_seconds,
    }, db=db)


def _reset_classroom_requirements_to_groups(db):
    """
    Mutation intermédiaire du pipeline /optimize (4a -> 4b, plan salles §4, case "remplacer les
    salles par leur groupe") : chaque exigence de salle PRÉCISE dont la salle a un parent est
    remontée d'un cran vers ce parent — remontée d'UN SEUL cran, pas jusqu'à la racine
    (comportement voulu, décidé en amont, voir "Décisions déjà tranchées").

    `classroom_id` est IMMUTABLE après création (`CourseClassroomRequirement.
    _validate_classroom_id_immutable`, @validates natif SQLAlchemy — inconditionnel, ne regarde
    jamais `_via_crud_mixin_update`) : remonter d'un cran veut donc dire scinder, EXACTEMENT comme
    `write_back_classroom_assignment_requirements` (classroom_assignment_common.py) le fait déjà
    pour la résolution normale — une nouvelle ligne au niveau du parent, l'ancienne supprimée.
    `_skip_ancestor_decrement=True` sur la nouvelle ligne, même raison que là-bas : l'unité de
    besoin a déjà été décomptée auprès d'un éventuel ancêtre à la création de la ligne d'origine,
    la recompter ici la compterait deux fois.

    Fusionne les exigences qui remontent vers le même groupe sur un même cours (contrainte
    d'unicité (course_id, classroom_id)) plutôt que d'échouer ou de laisser un doublon. Une
    exigence déjà au niveau groupe, ou une salle sans parent (racine), n'est jamais concernée.
    Ne fait PAS le commit — à la charge de l'appelant (solver_orchestration._run_job_phases).
    """
    reqs = db.execute(select(CourseClassroomRequirement)).scalars().unique().all()
    by_course = {}
    for req in reqs:
        by_course.setdefault(req.course_id, []).append(req)

    for course_id, course_reqs in by_course.items():
        existing_by_classroom = {r.classroom_id: r for r in course_reqs}
        for req in course_reqs:
            classroom = req.classroom
            if classroom.parent_classroom_id is None or classroom.children_classrooms:
                continue  # racine (rien à remonter), ou déjà un groupe (rien à remonter deux fois)
            parent_id = classroom.parent_classroom_id
            target = existing_by_classroom.get(parent_id)
            if target is not None and target is not req:
                target._via_crud_mixin_update = True
                target.quantity += req.quantity
                req._via_crud_mixin_delete = True
                db.delete(req)
            else:
                new_req = CourseClassroomRequirement.create(db, {
                    "course_id": course_id,
                    "classroom_id": parent_id,
                    "quantity": req.quantity,
                    "_skip_ancestor_decrement": True,
                })
                req._via_crud_mixin_delete = True
                db.delete(req)
                existing_by_classroom[parent_id] = new_req
