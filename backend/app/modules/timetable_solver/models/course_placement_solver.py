from typing import List, Optional

from backend.app.modules.timetable_solver.models.config import solver_config
from backend.app.core.database import DEFAULT_DB_NAME
from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy, lazy_engine, resolve_engine
from backend.app.modules.timetable_solver.models.solver_orchestration import SOLVER_ENGINE

# Registre PROPRE à ce fichier d'entrée — jamais importé depuis solver_orchestration.py ni depuis
# les autres fichiers d'entrée (optimize_pipeline_solver.py construit le sien séparément) : voir
# engine_protocol.py, principe d'injection de dépendance. `SOLVER_ENGINE` (solver_orchestration.py,
# lue depuis `solver_config.engine`/instance.yaml, config.py) vaut "solverforge" en production
# depuis le basculement (plan_migration_multi_solver.md §2.1.b/§3.1) — ce registre couvre les deux
# valeurs possibles, pas seulement celle active aujourd'hui. Entrées PARESSEUSES (lazy_engine) :
# le module Timefold (JPype/JVM) n'est importé que si ce moteur est réellement choisi — la
# distribution Windows autonome (§3.3) n'embarque aucune JVM.
_ENGINES = {
    "timefold": lazy_engine("backend.app.modules.timetable_solver.models.timefold_engine.course_placement_adapter", "TIMEFOLD_COURSE_PLACEMENT"),
    "solverforge": lazy_engine("backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter", "SOLVERFORGE_COURSE_PLACEMENT"),
}

# Ré-exportés pour compatibilité des tests existants (voir plan_migration_multi_solver.md §1.F,
# Option A) — ces 3 noms sont ceux que test_solver.py importait depuis l'ancien solver.py ; leur
# implémentation réelle vit dans timefold_engine/course_placement_adapter.py. Résolus à la demande
# (PEP 562) plutôt qu'importés au chargement, pour la même raison que le registre ci-dessus.
_TIMEFOLD_REEXPORTS = ("_build_course_placement_problem", "_get_solver_factory", "_write_back_course_placement")


def __getattr__(name):
    if name in _TIMEFOLD_REEXPORTS:
        from backend.app.modules.timetable_solver.models.timefold_engine import course_placement_adapter
        return getattr(course_placement_adapter, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def build_course_placement_phases(params: dict) -> list:
    """Phases du calcul COURSE_PLACEMENT, rebâties par l'exécuteur à partir de la demande
    enregistrée en base (job_kinds.py) : timeslot/week_type seuls, arrêt à la 1re solution
    faisable ou au plafond course_placement_ceiling_seconds. `course_ids` dans la demande :
    placement d'une sélection, le reste gelé (PlacementScope, course_placement_common.py), avec
    en plus un arrêt « sans amélioration » (`max_no_progress_seconds`, réglé dans l'assistant) et,
    sur demande, le gel souple (`soft_freeze`)."""
    engine = resolve_engine(_ENGINES, SOLVER_ENGINE)
    selection = params.get("course_ids") is not None
    soft_freeze = selection and bool(params.get("soft_freeze"))
    unimproved = params.get("max_no_progress_seconds") if selection else None
    phase = {
        "kind": "COURSE_PLACEMENT",
        "engine": engine,
        "policy": TerminationPolicy(
            best_score_feasible=True,
            spent_limit_seconds=solver_config.course_placement_ceiling_seconds,
            unimproved_spent_limit_seconds=unimproved,
        ),
    }
    if not selection:
        return [phase]
    # Placement d'une sélection : toujours une passe stricte d'abord (cours gelés épinglés).
    phase["scope"] = {"course_ids": params["course_ids"], "soft_freeze": False}
    if not soft_freeze:
        return [phase]
    # Gel souple : une 2ᵉ passe, seulement s'il reste des cours sélectionnés non placés — sans arrêt
    # à la 1re solution faisable, qui peut porter un déplacement inutile (PlacementScope,
    # course_placement_common.py).
    from backend.app.modules.timetable_solver.models.course_placement_common import selection_has_unplaced
    course_ids = list(params["course_ids"])
    soft_phase = {
        "kind": "COURSE_PLACEMENT",
        "engine": engine,
        "policy": TerminationPolicy(
            best_score_feasible=False,
            spent_limit_seconds=solver_config.course_placement_ceiling_seconds,
            unimproved_spent_limit_seconds=unimproved,
        ),
        "scope": {"course_ids": course_ids, "soft_freeze": True},
        "run_if": lambda db: selection_has_unplaced(db, course_ids),
    }
    return [phase, soft_phase]


def start_course_placement_async(school_id: Optional[int] = None, slug: Optional[str] = None, db=None,
                                 course_ids: Optional[List[int]] = None, max_no_progress_seconds: Optional[int] = None,
                                 soft_freeze: bool = False):
    """POST /course-placement (endpoint 2, plan salles §4) — remplace « Générer » : demande le
    calcul à l'exécuteur (executor.py::request_solve), qui le lancera dès qu'une place est libre.
    Ne fait rien si un calcul est déjà demandé ou en cours sur cette base. `course_ids` : seuls ces
    cours peuvent bouger, les autres sont gelés (placement d'une sélection) — gel souple avec
    `soft_freeze` ; `max_no_progress_seconds` : arrêt sans amélioration (sélection seulement)."""
    from backend.app.modules.timetable_solver.models.executor import request_solve
    params = {"school_id": school_id}
    if course_ids is not None:
        params["course_ids"] = [int(course_id) for course_id in course_ids]
        params["max_no_progress_seconds"] = max_no_progress_seconds
        params["soft_freeze"] = bool(soft_freeze)
    request_solve(slug or DEFAULT_DB_NAME, "COURSE_PLACEMENT", params, db=db)


def explain_timetable_score(db, school_id: Optional[int] = None) -> dict:
    """Façade — la logique réelle vit dans l'adaptateur du moteur configuré (voir engine_protocol.py,
    SolverEngine.explain). Corrigé comme `calculate_course_heatmap` ci-dessous : appelait
    `TIMEFOLD_COURSE_PLACEMENT.explain` EN DUR — avec `SOLVER_ENGINE="solverforge"`, le score affiché
    venait donc de Timefold/Java, et sans le paquet `timefold` (distribution Windows autonome, §3.3)
    la route `GET /api/timetable/score` répondait 500. Passe maintenant par le même registre
    `_ENGINES` que la résolution et la heatmap."""
    engine = resolve_engine(_ENGINES, SOLVER_ENGINE)
    return engine.explain(db, school_id)


def calculate_course_heatmap(db, course_id: int, school_id: Optional[int] = None) -> dict:
    """Façade — la logique réelle vit dans course_placement_adapter.py (voir engine_protocol.py,
    SolverEngine.compute_heatmap). Corrigé : appelait `TIMEFOLD_COURSE_PLACEMENT.compute_heatmap`
    EN DUR, sans passer par `resolve_engine`/`SOLVER_ENGINE` — en prod (`SOLVER_ENGINE="solverforge"`),
    la heatmap tournait donc silencieusement sur Timefold/Java quel que soit le moteur de résolution
    réellement utilisé pour Générer/Optimiser. Passe maintenant par le même registre `_ENGINES` que
    `start_course_placement_async` ci-dessus, cohérent avec le reste de ce fichier."""
    engine = resolve_engine(_ENGINES, SOLVER_ENGINE)
    return engine.compute_heatmap(db, course_id, school_id)
