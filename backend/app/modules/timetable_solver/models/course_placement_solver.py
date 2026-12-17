import threading
from typing import Optional

from backend.app.modules.timetable_solver.models.config import solver_config
from backend.app.core.database import DEFAULT_DB_NAME
from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy, lazy_engine, resolve_engine
from backend.app.modules.timetable_solver.models.solver_orchestration import SOLVER_ENGINE, SolverState, _run_job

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


def start_course_placement_async(school_id: Optional[int] = None, slug: Optional[str] = None):
    """POST /course-placement (endpoint 2, plan salles §4) — remplace « Générer », résout
    timeslot/week_type seuls (domaine COURSE_PLACEMENT), s'arrête à la 1ère solution faisable ou
    au plafond SOLVER_COURSE_PLACEMENT_CEILING_SECONDS."""
    slug = slug or DEFAULT_DB_NAME
    if SolverState.get_status(slug) in ("SOLVING", "QUEUED"):
        return
    engine = resolve_engine(_ENGINES, SOLVER_ENGINE)
    SolverState.enqueue(slug, kind="COURSE_PLACEMENT", pipeline_total_steps=1)
    policy = TerminationPolicy(
        best_score_feasible=True,
        spent_limit_seconds=solver_config.course_placement_ceiling_seconds,
    )
    phases = [{
        "kind": "COURSE_PLACEMENT",
        "engine": engine,
        "policy": policy,
    }]
    thread = threading.Thread(target=_run_job, kwargs={
        "school_id": school_id, "slug": slug, "kind": "COURSE_PLACEMENT", "phases": phases,
    })
    thread.daemon = True
    thread.start()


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
