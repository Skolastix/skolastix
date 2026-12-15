"""
Adaptateur SolverForge pour COURSE_PLACEMENT (plan_migration_multi_solver.md §2.1.b) — appelle
`gather_course_placement_data` (course_placement_common.py), LA MÊME fonction que l'adaptateur
Timefold, zéro duplication de lecture SQLAlchemy ; fait ensuite sa propre conversion mécanique
(DTO neutre -> format attendu par `klepsydrix_solver_py`) et implémente le contrat `SolverEngine`
(engine_protocol.py) pour ce domaine.

Deux différences structurelles avec `timefold_engine/course_placement_adapter.py`, toutes deux
dictées par le crate `solverforge` (zéro règle métier nouvelle, voir leurs commentaires) :
- `timeslot_idx`/`original_timeslot_idx`/`week_type_choice_idx` sont des INDEX (position dans la
  liste `timeslots` passée à `klepsydrix_solver_py`, PAS l'id BDD réel) — `_build_course_placement_
  problem` ci-dessous construit le mapping id<->index une fois et le porte dans le `problem` qu'il
  retourne, pour que `_write_back_course_placement` puisse le retraduire.
- `week_type` (une VRAIE variable de décision, voir `klepsydrix_solver_core::course_placement::
  domain::Course::week_type_range`) a besoin d'une plage explicite ("W" fixe, ou "A"/"B" pour un
  cours né "Q") — déjà calculée par `gather_course_placement_data` (`CourseData.week_type_range`),
  simplement propagée ici.
"""
import types
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from backend.app.solver.course_placement_common import gather_course_placement_data, write_back_course_placement_assignments
from backend.app.solver.engine_protocol import SolverEngine, TerminationPolicy
from klepsydrix_solver_py import score_course_placement, solve_course_placement


@dataclass
class SolverForgeCoursePlacementProblem:
    """Le `problem` passé à `run_solve`/`write_back` (engine_protocol.SolverEngine) — porte, EN
    PLUS des listes neutres attendues par `klepsydrix_solver_py`, le mapping index <-> id BDD réel
    des timeslots (voir le commentaire de module ci-dessus : l'index n'existe que côté Rust)."""
    timeslots: List[Any]
    courses: List[Any]
    preferences: List[Any]
    class_part_links: List[Any]
    teacher_ids: List[int]
    resource_constraints: List[Any]
    divisions: List[Any]
    course_to_course_constraints: List[Any]
    group_demands: List[Any]
    timeslot_id_by_index: List[int]


@dataclass
class SolverForgeCoursePlacementSolution:
    """Le `solution` que `run_solve` retourne et que `write_back` consomme — `assignments` miroir
    exact du retour de `solve_course_placement` (`{course_id: (timeslot_idx, week_type)}`).
    `hard_score`/`soft_score` : score final tel que retourné par le binding Rust — jamais lu par
    `write_back` (qui ne connaît que les affectations) ni par l'orchestrateur réel (qui ne lit que
    `on_progress`, voir engine_protocol.py), mais nécessaire pour comparer la qualité du résultat
    entre moteurs (plan_migration_multi_solver.md §3.1)."""
    assignments: Dict[int, Tuple[Optional[int], str]]
    timeslot_id_by_index: List[int]
    hard_score: int
    soft_score: int


def _build_course_placement_problem(db: Session, school_id: Optional[int] = None) -> SolverForgeCoursePlacementProblem:
    data = gather_course_placement_data(db, school_id)

    timeslot_id_by_index = [t.id for t in data.timeslots]
    index_by_timeslot_id = {t.id: i for i, t in enumerate(data.timeslots)}

    timeslots = [
        types.SimpleNamespace(
            index=i, day_of_week=t.day_of_week, minutes_from_midnight=t.minutes_from_midnight,
            absolute_end_of_day=t.absolute_end_of_day, noon_boundary_minutes=t.noon_boundary_minutes,
            morning_break_minutes=t.morning_break_minutes, afternoon_break_minutes=t.afternoon_break_minutes,
        )
        for i, t in enumerate(data.timeslots)
    ]

    courses = [
        types.SimpleNamespace(
            id=c.id, parent_id=c.parent_id, subject_id=c.subject_id, duration_minutes=c.duration_minutes,
            period_mask=c.period_mask, week_type=c.week_type, week_type_range=list(c.week_type_range),
            teacher_ids=c.teacher_ids, non_teaching_staff_ids=c.non_teaching_staff_ids,
            division_ids=c.division_ids, all_division_ids=c.all_division_ids,
            leaf_classroom_ids=c.leaf_classroom_ids, class_part_ids=c.class_part_ids,
            is_full_class=c.is_full_class, forbid_break_overlap=c.forbid_break_overlap,
            original_timeslot_idx=index_by_timeslot_id.get(c.original_timeslot_id),
            timeslot_idx=index_by_timeslot_id.get(c.timeslot_id),
            pedagogic_weight_total=c.pedagogic_weight_total,
        )
        for c in data.courses
    ]

    # Sentinelle catch-all de `classroom_group_capacity` (gather_course_placement_data,
    # resource_id=timeslot_id=-1) exclue de la traduction d'index ci-dessous (-1 n'est jamais une
    # position réelle), puis réinjectée séparément avec `timeslot_idx=0` : jamais lu, `resource_id
    # == -1` court-circuite le filtre Rust avant que `timeslot_idx` ne compte (voir
    # constraints.rs::classroom_group_capacity) — valeur arbitraire, sûre même sans aucun timeslot.
    preferences = [
        types.SimpleNamespace(
            id=p.id, resource_type=p.resource_type, resource_id=p.resource_id,
            timeslot_idx=index_by_timeslot_id[p.timeslot_id], preference_level=p.preference_level,
            week_type=p.week_type, period_mask=p.period_mask,
        )
        for p in data.preferences if p.timeslot_id != -1
    ]
    preferences.append(types.SimpleNamespace(
        # `id=0`, PAS `-1` comme côté Python (`PreferenceData.id`) : `Preference.id: usize`
        # (planning_id) ne peut pas représenter `-1` côté Rust — `id` n'est de toute façon jamais lu
        # par aucune contrainte (seul `resource_id == -1` compte), même convention que `_rust_pref`
        # dans test_solver.py (`_rust_pref(0, "__SENTINEL__", -1, 0, "Neutral")`).
        id=0, resource_type="__SENTINEL__", resource_id=-1, timeslot_idx=0,
        preference_level="Neutral", week_type="W", period_mask=0,
    ))

    class_part_links = [
        types.SimpleNamespace(id=i, class_part_a_id=link.class_part_a_id, class_part_b_id=link.class_part_b_id)
        for i, link in enumerate(data.class_part_links)
    ]

    group_demands = [
        types.SimpleNamespace(
            id=i, course_id=g.course_id, demand_key=g.demand_key, group_id=g.group_id,
            needed_count=g.needed_count, group_leaf_ids=g.group_leaf_ids,
        )
        for i, g in enumerate(data.group_demands)
    ]

    # `resource_constraints`/`course_to_course_constraints`/`divisions` : passés TELS QUELS, sans
    # wrapper — `ResourceConstraintData`/`CourseToCourseConstraintData`/`DivisionData` exposent déjà
    # tous les attributs que `klepsydrix_solver_py` lit par nom (`#[derive(FromPyObject)]` fait un
    # `getattr`, pas une lecture de dict : un dataclass Python convient aussi bien qu'un
    # `SimpleNamespace`), sans translation d'index à faire pour aucun de ces trois. Seul filtre :
    # `resource_id` est `Optional[int]` côté Python, `usize` non optionnel côté Rust (voir domain.rs)
    # — une ligne sans resource_id ne matcherait jamais rien de réel de toute façon côté Python non
    # plus, l'exclure ici est donc un simple garde-fou de typage, pas une règle métier nouvelle.
    resource_constraints = [rc for rc in data.resource_constraints if rc.resource_id is not None]

    return SolverForgeCoursePlacementProblem(
        timeslots=timeslots,
        courses=courses,
        preferences=preferences,
        class_part_links=class_part_links,
        teacher_ids=[t.id for t in data.teachers],
        resource_constraints=resource_constraints,
        divisions=data.divisions,
        course_to_course_constraints=data.course_to_course_constraints,
        group_demands=group_demands,
        timeslot_id_by_index=timeslot_id_by_index,
    )


def course_placement_problem_to_json(
    problem: SolverForgeCoursePlacementProblem,
    spent_limit_seconds: int, best_score_feasible: bool, unimproved_spent_limit_seconds: Optional[int],
) -> dict:
    """Sérialise `problem` au format JSON "brut" attendu par `klepsydrix_solver_wasm::course_
    placement_schedule_from_raw` (plan_migration_multi_solver.md §5.2/§5.3, annexe point 23) —
    EXACTEMENT la même forme que ce qui est déjà passé à `solve_course_placement`/`score_course_
    placement` (klepsydrix_solver_py) côté serveur, PAS la forme interne du `Schedule` Rust : la
    VRAIE conversion (`week_type_choice_idx` calculé, `*_x10` arrondi, `type` -> `kind`) vit
    maintenant UNE SEULE FOIS, côté Rust (`klepsydrix_solver_core::course_placement::domain`,
    `impl From<ScheduleInput> for Schedule`), réutilisée par le binding PyO3 ET le binaire WASM —
    ce sérialiseur ne fait plus que des `vars()`/passthroughs, plus aucune règle métier ici."""
    return {
        "timeslots": [vars(t) for t in problem.timeslots],
        "courses": [vars(c) for c in problem.courses],
        "preferences": [vars(p) for p in problem.preferences],
        "class_part_links": [vars(l) for l in problem.class_part_links],
        "teacher_ids": list(problem.teacher_ids),
        "resource_constraints": [vars(rc) for rc in problem.resource_constraints],
        "divisions": [vars(d) for d in problem.divisions],
        "course_to_course_constraints": [vars(c) for c in problem.course_to_course_constraints],
        "group_demands": [vars(g) for g in problem.group_demands],
        "spent_limit_seconds": spent_limit_seconds,
        "best_score_feasible": best_score_feasible,
        "unimproved_spent_limit_seconds": unimproved_spent_limit_seconds,
    }


def parse_course_placement_solution(schedule: dict, timeslot_id_by_index: List[int]) -> "SolverForgeCoursePlacementSolution":
    """Reconstruit une `SolverForgeCoursePlacementSolution` depuis le JSON brut d'un `Schedule`
    résolu côté navigateur (`klepsydrix_solver_wasm::solve_course_placement_chunk`) — PAS la forme
    `(hard, soft, {course_id: (timeslot_idx, week_type)})` que `solve_course_placement` (PyO3,
    chemin serveur) renvoie déjà toute prête : ici c'est le `Schedule` ENTIER, sérialisé tel quel
    par serde, mêmes noms de champs que `klepsydrix_solver_core::course_placement::domain::Course`
    (`id`, `timeslot_idx`, `week_type_choice_idx`, `week_type_range`). `week_type_choice_idx` ->
    chaîne : réplique EXACTEMENT `Course::week_type()` (domain.rs) côté Python, puisque le JSON ne
    porte que l'index, jamais la valeur résolue, contrairement au chemin serveur. `timeslot_id_by_
    index` est celui reçu avec le problème (jamais régénéré ici) — la mutation de la base entre la
    récupération du problème et la soumission du résultat n'invaliderait alors que CE solve précis,
    jamais silencieusement un autre cours."""
    assignments = {}
    for c in schedule["courses"]:
        week_type_range = c["week_type_range"]
        choice_idx = c["week_type_choice_idx"]
        if choice_idx is not None and choice_idx < len(week_type_range):
            week_type = week_type_range[choice_idx]
        else:
            week_type = week_type_range[0] if week_type_range else "W"
        assignments[c["id"]] = (c["timeslot_idx"], week_type)
    score = schedule.get("score") or {}
    return SolverForgeCoursePlacementSolution(
        assignments=assignments, timeslot_id_by_index=timeslot_id_by_index,
        hard_score=score.get("hard", 0), soft_score=score.get("soft", 0),
    )


def _run_solve(problem: SolverForgeCoursePlacementProblem, policy: TerminationPolicy, on_progress, on_started):
    """Implémentation SolverForge de `SolverEngine.run_solve` (engine_protocol.py) — `handle`
    remonté à `on_started` expose déjà `.terminate_early()` (`SolveHandle`, `klepsydrix_solver_py`),
    même contrat que le `Solver` Timefold remonté tel quel par l'adaptateur Timefold."""
    hard, soft, assignments = solve_course_placement(
        problem.timeslots, problem.courses,
        policy.spent_limit_seconds, policy.best_score_feasible, policy.unimproved_spent_limit_seconds,
        preferences=problem.preferences, class_part_links=problem.class_part_links,
        teacher_ids=problem.teacher_ids, resource_constraints=problem.resource_constraints,
        divisions=problem.divisions, course_to_course_constraints=problem.course_to_course_constraints,
        group_demands=problem.group_demands,
        on_progress=on_progress, on_started=on_started,
    )
    return SolverForgeCoursePlacementSolution(
        assignments=assignments, timeslot_id_by_index=problem.timeslot_id_by_index,
        hard_score=hard, soft_score=soft,
    )


def _write_back_course_placement(db, school_id, solution: SolverForgeCoursePlacementSolution):
    """Implémentation SolverForge de `SolverEngine.write_back` (engine_protocol.py) — ne fait que
    traduire `solution.assignments` (dict indexé par `timeslot_idx`, espace interne Rust) vers la
    forme commune `{course_id: (timeslot_id réel ou None, week_type)}` via `timeslot_id_by_index`,
    puis délègue à `write_back_course_placement_assignments` (course_placement_common.py,
    plan_migration_multi_solver.md §5.3, annexe point 22) — EXACTEMENT la même fonction que
    l'adaptateur Timefold appelle, plus de boucle/cascade dupliquée entre les deux moteurs."""
    assignments = {
        course_id: (solution.timeslot_id_by_index[timeslot_idx] if timeslot_idx is not None else None, week_type)
        for course_id, (timeslot_idx, week_type) in solution.assignments.items()
    }
    write_back_course_placement_assignments(db, school_id, assignments)


def _calculate_course_heatmap_solverforge(db: Session, course_id: int, school_id: Optional[int] = None) -> dict:
    """Implémentation SolverForge de `SolverEngine.compute_heatmap` (engine_protocol.py) — comblait
    un manquement réel (pas une hypothèse) : avant cette fonction, `SOLVERFORGE_COURSE_PLACEMENT.
    compute_heatmap` valait `None`, et la façade (`course_placement_solver.py::calculate_course_
    heatmap`) appelait `TIMEFOLD_COURSE_PLACEMENT.compute_heatmap` SANS PASSER PAR `resolve_engine`
    — en prod, avec `SOLVER_ENGINE="solverforge"`, la heatmap tournait donc quand même sur
    Timefold/Java, silencieusement. Les deux sont corrigés ensemble (voir la façade) : il aurait été
    dangereux de brancher `resolve_engine` seul sans ceci, `compute_heatmap=None` aurait fait
    planter tout appel à la heatmap en prod.

    AUCUN nouveau moteur de scoring Rust nécessaire : `score_course_placement` (`klepsydrix_solver_py`)
    fait déjà exactement ce qu'il faut — un simple `Analyzable::analyze()` (auto-généré par la macro
    `#[planning_solution(constraints = ...)]`, `solverforge-solver`, PAS une résolution, jamais
    `run_solve`), déjà exposé et testé (`test_solver.py`) mais jusqu'ici jamais branché à un endpoint
    de production. Même algorithme que `HeatmapEvaluator.calculateIsofunctionalHeatmap` (Java,
    `java_heatmap_hook/`) : score de base (cours cible non assigné), puis un score par créneau
    candidat, delta = courant − (base + 1) en hard (le "+1" annule la pénalité `ONE_HARD` de
    `penalize_unassigned_course`, constraints.rs — mirroir exact, même nom de contrainte, du
    "Pénaliser les cours non assignés (Overconstrained Planning)" côté Java) et delta = courant − base
    en soft. `week_type` n'est jamais varié (identique à Java) — et CONTRAIREMENT à Java, aucun repli
    manuel n'est nécessaire pour un cours "Q" non résolu : `Course::week_type()` (domain.rs) applique
    déjà ce repli en interne (`week_type_range[0]`), `week_type_choice_idx=None` est un état d'entrée
    valide tel quel, jamais vu par les contraintes.
    """
    problem = _build_course_placement_problem(db, school_id)
    target = next((c for c in problem.courses if c.id == course_id), None)
    if target is None:
        return {}

    def _score_with_target_timeslot_idx(timeslot_idx):
        courses = [
            c if c.id != course_id else types.SimpleNamespace(**{**vars(c), "timeslot_idx": timeslot_idx})
            for c in problem.courses
        ]
        return score_course_placement(
            problem.timeslots, courses,
            preferences=problem.preferences, class_part_links=problem.class_part_links,
            teacher_ids=problem.teacher_ids, resource_constraints=problem.resource_constraints,
            divisions=problem.divisions, course_to_course_constraints=problem.course_to_course_constraints,
            group_demands=problem.group_demands,
        )

    base_hard, base_soft, base_breakdown = _score_with_target_timeslot_idx(None)

    heatmap: Dict[str, Any] = {}
    for ts in problem.timeslots:
        cur_hard, cur_soft, cur_breakdown = _score_with_target_timeslot_idx(ts.index)
        delta_hard = cur_hard - (base_hard + 1)
        delta_soft = cur_soft - base_soft

        reasons = []
        if delta_hard < 0 or delta_soft < 0:
            for name, (cur_h, cur_s, _count) in cur_breakdown.items():
                base_h, base_s, _ = base_breakdown.get(name, (0, 0, 0))
                diff_hard = cur_h - base_h
                diff_soft = cur_s - base_s
                if diff_hard < 0 or diff_soft < 0:
                    reasons.append({"name": name, "impact_hard": diff_hard, "impact_soft": diff_soft})

        real_timeslot_id = problem.timeslot_id_by_index[ts.index]
        heatmap[str(real_timeslot_id)] = {"hard": delta_hard, "soft": delta_soft, "reasons": reasons}

    return heatmap


# SolverEngine (engine_protocol.py) pour le domaine COURSE_PLACEMENT, implémentation SolverForge —
# consommé par course_placement_solver.py (registre {"timefold": ..., "solverforge": ...}, voir
# plan_migration_multi_solver.md §2.1.b). `explain` reste `None` (pas demandé, pas construit) ;
# `compute_heatmap` est maintenant implémenté ci-dessus (voir son commentaire).
SOLVERFORGE_COURSE_PLACEMENT = SolverEngine(
    build_problem=_build_course_placement_problem,
    run_solve=_run_solve,
    write_back=_write_back_course_placement,
    compute_heatmap=_calculate_course_heatmap_solverforge,
)
