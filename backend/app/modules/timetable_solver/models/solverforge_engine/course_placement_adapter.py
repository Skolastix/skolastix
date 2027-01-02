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
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from klepsydrix_solver_py import score_course_placement, score_course_placement_heatmap, solve_course_placement
from sqlalchemy.orm import Session

from backend.app.modules.timetable_solver.models.course_placement_common import (
    gather_course_placement_data,
    write_back_course_placement_assignments,
)
from backend.app.modules.timetable_solver.models.engine_protocol import SolverEngine, TerminationPolicy
from backend.app.modules.timetable_solver.models.sites_collection import site_engine_view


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
    # Demi-pension (BR-006) : `None` sans service — les deux règles sont alors sans effet.
    half_board: Optional[Any] = None
    # Sites distants (BR-007) : `None` sans donnée de site — les règles sont alors sans effet.
    sites: Optional[Any] = None
    # Calcul par séance, étape 1 (lot 3 bis) : plages réelles des cours composés dont les séances
    # n'occupent pas tout le bloc (occupancy_collection.py), à plat — lues par les règles de trous et
    # les statistiques seulement ; vide, le bloc entier de chaque cours fait foi.
    occupancy: List[Any] = field(default_factory=list)
    # Profils d'élèves du suivi d'un calcul (architecture.md § 26.N) : tuples `(id, division_id,
    # [class_part_id], [cours ajoutés], [cours retirés], effectif)`, remplis par
    # `_build_course_placement_problem_for_solve` seulement — le score, l'aide au placement et le
    # tableau de bord n'en ont pas besoin.
    quality_profiles: List[Tuple] = field(default_factory=list)


@dataclass
class SolverForgeCoursePlacementSolution:
    """Le `solution` que `run_solve` retourne et que `write_back` consomme — `assignments` miroir
    exact du retour de `solve_course_placement` (`{course_id: (timeslot_idx, week_type)}`).
    `hard_score`/`medium_score`/`soft_score` : score final tel que retourné par le binding Rust —
    jamais lu par `write_back` (qui ne connaît que les affectations) ni par l'orchestrateur réel
    (qui ne lit que `on_progress`, voir engine_protocol.py), mais nécessaire pour comparer la
    qualité du résultat entre moteurs (plan_migration_multi_solver.md §3.1). `medium_score` porte
    désormais les anciens objectifs "soft" (préférences, efficacité, etc.) ; `soft_score` ne porte
    plus QUE `stability_penalty` — pur départage entre deux EDT à égalité sur tout le reste (§3.1,
    annexe "stabilité comme pur départage")."""
    assignments: Dict[int, Tuple[Optional[int], str]]
    timeslot_id_by_index: List[int]
    hard_score: int
    medium_score: int
    soft_score: int


def _build_course_placement_problem(db: Session, school_id: Optional[int] = None, course_ids=None,
                                    soft_freeze: bool = False) -> SolverForgeCoursePlacementProblem:
    # course_ids/soft_freeze : périmètre du calcul (PlacementScope, course_placement_common.py).
    data = gather_course_placement_data(db, school_id, course_ids, soft_freeze)

    timeslot_id_by_index = [t.id for t in data.timeslots]
    # Clé `Optional` : un cours non placé (`timeslot_id` None) n'a pas d'index, `.get` rend None.
    index_by_timeslot_id: dict[Optional[int], int] = {t.id: i for i, t in enumerate(data.timeslots)}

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
            # Triplets (élève, début, fin) : tuples pour PyO3, tableaux dans le bundle JSON du
            # navigateur — serde lit un tableau comme la structure `DetachedStudent` (domain.rs).
            detached_students=[(d.student_id, d.begin_day, d.end_day) for d in c.detached_students],
            division_ids=c.division_ids, all_division_ids=c.all_division_ids,
            leaf_classroom_ids=c.leaf_classroom_ids, class_part_ids=c.class_part_ids,
            is_full_class=c.is_full_class, forbid_break_overlap=c.forbid_break_overlap,
            original_timeslot_idx=index_by_timeslot_id.get(c.original_timeslot_id),
            is_pinned=c.is_pinned,
            move_penalized=c.move_penalized,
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

    # Demi-pension (spec.md BR-006) : les profils portent la liste de leurs cours (l'inverse de
    # `CourseData.half_board_profile_ids`) ; la conversion en fenêtres vit côté Rust
    # (`impl From<ScheduleInput> for Schedule`), commune au serveur et au navigateur.
    half_board = None
    if data.half_board_services:
        courses_by_profile: Dict[int, List[int]] = {}
        for c in data.courses:
            for profile_id in c.half_board_profile_ids:
                courses_by_profile.setdefault(profile_id, []).append(c.id)
        half_board = types.SimpleNamespace(
            step_minutes=data.half_board_step_minutes,
            services=[
                types.SimpleNamespace(
                    start_minutes=s.start_minutes, end_minutes=s.end_minutes, days=list(s.days),
                    for_divisions=s.for_divisions, for_teachers=s.for_teachers, capacity=s.capacity,
                )
                for s in data.half_board_services
            ],
            profiles=[
                types.SimpleNamespace(
                    id=p.id, division_id=p.division_id, seats_by_day=list(p.seats_by_day),
                    course_ids=courses_by_profile.get(p.id, []),
                )
                for p in data.half_board_profiles
            ],
            exempt_teacher_ids=list(data.half_board_exempt_teacher_ids),
            exempt_division_ids=list(data.half_board_exempt_division_ids),
            balance=bool(data.half_board_balance),
        )

    # Sites distants (spec.md BR-007) : une clé par ressource et des segments à plat
    # (sites_collection.site_engine_view, commune aux deux moteurs) ; les faits `SiteResource` et
    # les segments des cours sont construits côté Rust (`impl From<ScheduleInput> for Schedule`).
    sites = None
    site_resources, site_segments = site_engine_view(data)
    if site_resources:
        sites = types.SimpleNamespace(
            step_minutes=data.site_step_minutes,
            pause_minutes=list(data.site_pause_minutes),
            travels=[
                types.SimpleNamespace(
                    site_a_id=t.site_a_id, site_b_id=t.site_b_id, duration_minutes=t.duration_minutes,
                    teacher_breaks_only=t.teacher_breaks_only, division_breaks_only=t.division_breaks_only,
                )
                for t in data.site_travels
            ],
            resources=[
                types.SimpleNamespace(
                    id=r.key, audience=r.audience,
                    max_changes_per_day=r.max_changes_per_day, max_changes_per_week=r.max_changes_per_week,
                )
                for r in site_resources
            ],
            segments=[
                types.SimpleNamespace(
                    course_id=s.course_id, resource_id=s.resource_key, offset_minutes=s.offset_minutes,
                    duration_minutes=s.duration_minutes, site_id=s.site_id,
                )
                for s in site_segments
            ],
        )

    occupancy = [
        types.SimpleNamespace(
            course_id=c.id, kind="teacher", resource_id=s.teacher_id, offset_minutes=s.offset_minutes,
            duration_minutes=s.duration_minutes, week_type=s.week_type, division_ids=[], direct_division_ids=[],
            class_part_ids=[],
        )
        for c in data.courses for s in c.teacher_segments
    ] + [
        types.SimpleNamespace(
            course_id=c.id, kind="audience", resource_id=0, offset_minutes=s.offset_minutes,
            duration_minutes=s.duration_minutes, week_type=s.week_type, division_ids=list(s.division_ids),
            direct_division_ids=list(s.direct_division_ids), class_part_ids=list(s.class_part_ids),
        )
        for c in data.courses for s in c.audience_segments
    ]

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
        half_board=half_board,
        sites=sites,
        occupancy=occupancy,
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
        "half_board": _half_board_to_json(problem.half_board),
        "sites": _sites_to_json(problem.sites),
        "occupancy": [vars(o) for o in problem.occupancy],
        "spent_limit_seconds": spent_limit_seconds,
        "best_score_feasible": best_score_feasible,
        "unimproved_spent_limit_seconds": unimproved_spent_limit_seconds,
        "quality_profiles": [
            {"id": pid, "division_id": division_id, "class_part_ids": list(parts), "added_course_ids": list(added),
             "removed_course_ids": list(removed), "student_count": count}
            for pid, division_id, parts, added, removed, count in problem.quality_profiles
        ],
    }


def _half_board_to_json(half_board) -> Optional[dict]:
    if half_board is None:
        return None
    return {
        "step_minutes": half_board.step_minutes,
        "services": [vars(s) for s in half_board.services],
        "profiles": [vars(p) for p in half_board.profiles],
        "exempt_teacher_ids": list(half_board.exempt_teacher_ids),
        "exempt_division_ids": list(half_board.exempt_division_ids),
        "balance": bool(getattr(half_board, "balance", False)),
    }


def _sites_to_json(sites) -> Optional[dict]:
    if sites is None:
        return None
    return {
        "step_minutes": sites.step_minutes,
        "pause_minutes": list(sites.pause_minutes),
        "travels": [vars(t) for t in sites.travels],
        "resources": [vars(r) for r in sites.resources],
        "segments": [vars(s) for s in sites.segments],
    }


def parse_course_placement_solution(schedule: dict, timeslot_id_by_index: List[int]) -> "SolverForgeCoursePlacementSolution":
    """Reconstruit une `SolverForgeCoursePlacementSolution` depuis le JSON brut d'un `Schedule`
    résolu côté navigateur (`klepsydrix_solver_wasm::solve_course_placement_chunk`) — PAS la forme
    `(hard, medium, soft, {course_id: (timeslot_idx, week_type)})` que `solve_course_placement` (PyO3,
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
        hard_score=score.get("hard", 0), medium_score=score.get("medium", 0), soft_score=score.get("soft", 0),
    )


def _build_course_placement_problem_for_solve(db: Session, school_id: Optional[int] = None, course_ids=None,
                                              soft_freeze: bool = False) -> SolverForgeCoursePlacementProblem:
    """`SolverEngine.build_problem` : le problème de `_build_course_placement_problem`, plus les
    profils d'élèves dont le suivi d'un calcul tire les trous moyens par élève (architecture.md
    § 26.N) — serveur (`_run_solve`) comme navigateur (`course_placement_problem_to_json`)."""
    from backend.app.modules.timetable_solver.models.timetable_quality import student_profiles
    problem = _build_course_placement_problem(db, school_id, course_ids, soft_freeze)
    problem.quality_profiles = [
        (p["id"], p["division_id"], p["class_part_ids"], p["added_course_ids"], p["removed_course_ids"], p["student_count"])
        for p in student_profiles(db)
    ]
    return problem


def _run_solve(problem: SolverForgeCoursePlacementProblem, policy: TerminationPolicy, on_progress, on_started,
               on_metrics=None):
    """Implémentation SolverForge de `SolverEngine.run_solve` (engine_protocol.py) — `handle`
    remonté à `on_started` expose déjà `.terminate_early()` (`SolveHandle`, `klepsydrix_solver_py`),
    même contrat que le `Solver` Timefold remonté tel quel par l'adaptateur Timefold."""
    hard, medium, soft, assignments = solve_course_placement(
        problem.timeslots, problem.courses,
        policy.spent_limit_seconds, policy.best_score_feasible, policy.unimproved_spent_limit_seconds,
        preferences=problem.preferences, class_part_links=problem.class_part_links,
        teacher_ids=problem.teacher_ids, resource_constraints=problem.resource_constraints,
        divisions=problem.divisions, course_to_course_constraints=problem.course_to_course_constraints,
        group_demands=problem.group_demands, half_board=problem.half_board, sites=problem.sites, occupancy=problem.occupancy,
        on_progress=on_progress, on_started=on_started,
        quality_profiles=problem.quality_profiles, on_metrics=on_metrics,
    )
    return SolverForgeCoursePlacementSolution(
        assignments=assignments, timeslot_id_by_index=problem.timeslot_id_by_index,
        hard_score=hard, medium_score=medium, soft_score=soft,
    )


def _write_back_course_placement(db, school_id, solution: SolverForgeCoursePlacementSolution, course_ids=None,
                                 soft_freeze: bool = False):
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
    write_back_course_placement_assignments(db, school_id, assignments, course_ids, soft_freeze)


def _calculate_course_heatmap_solverforge(db: Session, course_id: int, school_id: Optional[int] = None) -> dict:
    """Implémentation SolverForge de `SolverEngine.compute_heatmap` (engine_protocol.py) — comblait
    un manquement réel (pas une hypothèse) : avant cette fonction, `SOLVERFORGE_COURSE_PLACEMENT.
    compute_heatmap` valait `None`, et la façade (`course_placement_solver.py::calculate_course_
    heatmap`) appelait `TIMEFOLD_COURSE_PLACEMENT.compute_heatmap` SANS PASSER PAR `resolve_engine`
    — en prod, avec `SOLVER_ENGINE="solverforge"`, la heatmap tournait donc quand même sur
    Timefold/Java, silencieusement. Les deux sont corrigés ensemble (voir la façade) : il aurait été
    dangereux de brancher `resolve_engine` seul sans ceci, `compute_heatmap=None` aurait fait
    planter tout appel à la heatmap en prod.

    AUCUN nouveau moteur de scoring Rust nécessaire : `score_course_placement_heatmap`
    (`klepsydrix_solver_py`) fait déjà exactement ce qu'il faut — relais direct vers
    `klepsydrix_solver_core::course_placement::heatmap::heatmap_for_course`, qui porte l'algorithme
    (base = cours cible non assigné, puis un `Analyzable::analyze()` par créneau candidat, delta =
    courant − (base + 1) en hard — le "+1" annule la pénalité `ONE_HARD` de
    `penalize_unassigned_course`, constraints.rs) — même algorithme que `HeatmapEvaluator.
    calculateIsofunctionalHeatmap` (Java, `java_heatmap_hook/`), et EXACTEMENT la même fonction
    Rust que réutilise `klepsydrix_solver_wasm::course_placement_heatmap` côté navigateur
    (plan_migration_multi_solver.md §5.4) : la boucle sur les créneaux candidats, auparavant ici en
    Python (un `score_course_placement` par créneau, reconstruisant un `Schedule` complet à chaque
    appel PyO3), tourne désormais entièrement côté Rust, en un seul appel. `week_type` n'est jamais
    varié (identique à Java) — et aucun repli manuel n'est nécessaire pour un cours "Q" non résolu :
    `Course::week_type()` (domain.rs) applique déjà ce repli en interne (`week_type_range[0]`),
    `week_type_choice_idx=None` est un état d'entrée valide tel quel, jamais vu par les contraintes.
    """
    problem = _build_course_placement_problem(db, school_id)
    target = next((c for c in problem.courses if c.id == course_id), None)
    if target is None:
        return {}

    raw = score_course_placement_heatmap(
        problem.timeslots, problem.courses, course_id,
        preferences=problem.preferences, class_part_links=problem.class_part_links,
        teacher_ids=problem.teacher_ids, resource_constraints=problem.resource_constraints,
        divisions=problem.divisions, course_to_course_constraints=problem.course_to_course_constraints,
        group_demands=problem.group_demands, half_board=problem.half_board, sites=problem.sites, occupancy=problem.occupancy,
    )

    heatmap: Dict[str, Any] = {}
    for timeslot_idx, (delta_hard, delta_medium, delta_soft, reasons) in raw.items():
        real_timeslot_id = problem.timeslot_id_by_index[timeslot_idx]
        heatmap[str(real_timeslot_id)] = {
            "hard": delta_hard,
            "medium": delta_medium,
            "soft": delta_soft,
            "reasons": [
                {"name": name, "impact_hard": impact_hard, "impact_medium": impact_medium, "impact_soft": impact_soft}
                for name, impact_hard, impact_medium, impact_soft in reasons
            ],
        }

    return heatmap


def _explain_timetable_score_solverforge(db: Session, school_id: Optional[int] = None) -> dict:
    """Implémentation SolverForge de `SolverEngine.explain` (engine_protocol.py) — le score détaillé
    de l'EDT persisté, lu par `GET /api/solver/score` (badge de score de la grille, alertes
    « 🚨 Règle enfreinte » après chaque déplacement manuel, `App.vue::refreshScoreAndNotify`).

    Comblait le même manquement que `compute_heatmap` ci-dessus : `explain` valait `None` et la
    façade appelait `TIMEFOLD_COURSE_PLACEMENT.explain` en dur. Avec SOLVER_ENGINE="solverforge",
    le score affiché était donc calculé par Timefold/Java — et sans le paquet `timefold` (distribution
    Windows autonome, §3.3, aucune JVM), la route répondait 500 : badge figé sur « ? », plus aucune
    alerte de dégradation.

    AUCUN nouveau code Rust : `score_course_placement` (`klepsydrix_solver_py`, un `analyze()` sur le
    `Schedule` courant) renvoie déjà le total ET le détail par contrainte, sous les MÊMES noms que
    Timefold (`.named()` Rust == `.as_constraint()` Python, vérifié contrainte par contrainte) —
    c'est d'ailleurs l'outil des tests différentiels Rust/Timefold de test_solver.py.

    Même forme de retour que l'adaptateur Timefold (`hard_score`, `medium_score`, `soft_score`,
    `summary`, `matches[nom] = {hard, medium, soft, count}`), à deux nuances près, toutes deux
    invisibles pour le frontend actuel :
    - `matches` ne contient que les contraintes effectivement déclenchées (`count > 0` ou impact
      non nul), triées de la plus grave à la moins grave (hard, puis medium, puis soft).
      `refreshScoreAndNotify` signale la PREMIÈRE contrainte dont le nombre de matches a augmenté :
      avec cet ordre, c'est la plus grave — chez Timefold, l'ordre d'itération d'une map Java.
    - `summary` (infobulle du badge) est un résumé en français, pas le texte anglais de Timefold.
    Pas de « nettoyage » du medium de `penalize_unassigned_course` comme côté Timefold : cette
    contrainte est pondérée `ONE_HARD` (constraints.rs), son impact medium est structurellement nul
    — ce nettoyage y est un no-op documenté comme tel."""
    problem = _build_course_placement_problem(db, school_id)
    hard, medium, soft, breakdown = score_course_placement(
        problem.timeslots, problem.courses,
        preferences=problem.preferences, class_part_links=problem.class_part_links,
        teacher_ids=problem.teacher_ids, resource_constraints=problem.resource_constraints,
        divisions=problem.divisions, course_to_course_constraints=problem.course_to_course_constraints,
        group_demands=problem.group_demands, half_board=problem.half_board, sites=problem.sites, occupancy=problem.occupancy,
    )

    triggered = [
        (name, c_hard, c_medium, c_soft, count)
        for name, (c_hard, c_medium, c_soft, count) in breakdown.items()
        if count or c_hard or c_medium or c_soft
    ]
    triggered.sort(key=lambda t: (t[1], t[2], t[3], t[0]))
    matches = {
        name: {"hard": c_hard, "medium": c_medium, "soft": c_soft, "count": count}
        for name, c_hard, c_medium, c_soft, count in triggered
    }

    lines = [f"Score : {hard}H / {medium}M / {soft}S"]
    lines += [
        f"  {c_hard}H/{c_medium}M/{c_soft}S : {name} ({count} occurrence{'s' if count > 1 else ''})"
        for name, c_hard, c_medium, c_soft, count in triggered
        if c_hard or c_medium or c_soft
    ]
    return {
        "hard_score": hard,
        "medium_score": medium,
        "soft_score": soft,
        "summary": "\n".join(lines),
        "matches": matches,
    }


# SolverEngine (engine_protocol.py) pour le domaine COURSE_PLACEMENT, implémentation SolverForge —
# consommé par course_placement_solver.py (registre {"timefold": ..., "solverforge": ...}, voir
# plan_migration_multi_solver.md §2.1.b). `explain` et `compute_heatmap` implémentés ci-dessus.
SOLVERFORGE_COURSE_PLACEMENT = SolverEngine(
    build_problem=_build_course_placement_problem_for_solve,
    run_solve=_run_solve,
    write_back=_write_back_course_placement,
    explain=_explain_timetable_score_solverforge,
    compute_heatmap=_calculate_course_heatmap_solverforge,
)
