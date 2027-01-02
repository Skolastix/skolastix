import logging
import threading
from dataclasses import asdict
from typing import Optional

from sqlalchemy.orm import Session
from timefold.solver import SolutionManager, SolverFactory
from timefold.solver.config import EnvironmentMode, ScoreDirectorFactoryConfig, SolverConfig, SolverConfigOverride

from backend.app.core.i18n import _
from backend.app.modules.timetable_solver.models.course_placement_common import (
    gather_course_placement_data,
    write_back_course_placement_assignments,
)
from backend.app.modules.timetable_solver.models.engine_protocol import (
    HeatmapUnavailableError,
    SolverEngine,
    TerminationPolicy,
)
from backend.app.modules.timetable_solver.models.sites_collection import site_engine_view
from backend.app.modules.timetable_solver.models.timefold_engine._termination import to_timefold_termination_config
from backend.app.modules.timetable_solver.models.timefold_engine.constraints import (
    PlanningClassPartLink,
    PlanningCourse,
    PlanningCourseToCourseConstraint,
    PlanningDetachedStudent,
    PlanningDivision,
    PlanningGroupDemand,
    PlanningHalfBoardDay,
    PlanningHalfBoardProfile,
    PlanningNonTeachingStaff,
    PlanningPreference,
    PlanningResourceConstraint,
    PlanningSiteResource,
    PlanningTeacher,
    PlanningTimeslot,
    PlanningTimetable,
    define_constraints,
)

logger = logging.getLogger(__name__)


def _half_board_days(data) -> list:
    """Demi-pension, règle 2 et équilibrage : mêmes jours que `impl From<ScheduleInput>` (domain.rs)
    — rien sans capacité renseignée ni équilibrage."""
    balance = bool(data.half_board_balance)
    if not balance and not any(s.for_divisions and s.capacity is not None for s in data.half_board_services):
        return []
    days = []
    for day in range(1, 8):
        windows = []
        for s in data.half_board_services:
            if s.for_divisions and day in s.days:
                windows += [s.start_minutes, s.end_minutes, s.capacity if s.capacity is not None else -1]
        seats = []
        for p in data.half_board_profiles:
            count = p.seats_by_day[day] if day < len(p.seats_by_day) else 0
            if count > 0:
                seats += [p.id, count]
        if windows and seats:
            days.append(PlanningHalfBoardDay(id=day, day=day, windows=windows, seats=seats, balance=balance))
    return days


_WEEK_CODES = {"": 0, "A": 1, "B": 2}


def _flat_teacher_segments(course) -> list:
    """Plages des enseignants d'un cours (calcul par séance, étape 1), à plat pour Timefold :
    [enseignant, décalage, durée, semaine (0 : celle du cours, 1 : A, 2 : B), ...]."""
    flat = []
    for s in course.teacher_segments:
        flat += [s.teacher_id, s.offset_minutes, s.duration_minutes, _WEEK_CODES.get(s.week_type, 0)]
    return flat


def _flat_division_segments(course) -> list:
    """Plages des classes d'un cours : une par séance et par classe qu'elle touche, même forme que
    `_flat_teacher_segments` — la règle de trous d'une classe lit les séances qui la touchent."""
    flat = []
    for s in course.audience_segments:
        for division_id in s.division_ids:
            flat += [division_id, s.offset_minutes, s.duration_minutes, _WEEK_CODES.get(s.week_type, 0)]
    return flat


def _build_course_placement_problem(db: Session, school_id: Optional[int] = None, course_ids=None,
                                    soft_freeze: bool = False) -> PlanningTimetable:
    """
    Domaine COURSE_PLACEMENT (voir plan salles §2) : ne résout que timeslot/week_type. La salle
    n'est pas une PlanningVariable ; elle devient une ressource contrainte via
    PlanningCourse.leaf_classroom_ids (salle-feuille précise) et PlanningGroupDemand (besoin de
    groupe).

    Toute la lecture SQLAlchemy et les règles métier vivent dans `gather_course_placement_data`
    (course_placement_common.py, zéro import Timefold — plan_migration_multi_solver.md §2.1) ;
    cette fonction ne fait plus qu'une conversion champ à champ, strictement mécanique, des DTOs
    neutres vers les types Timefold — aucune règle métier nouvelle ici.
    """
    data = gather_course_placement_data(db, school_id, course_ids, soft_freeze)

    # Demi-pension (BR-006) : fenêtres à plat [début, fin, masque des jours, ...], comme
    # `impl From<ScheduleInput> for Schedule` côté Rust (domain.rs) — mêmes données, même règle.
    def _flat_windows(public: str) -> list:
        flat = []
        for service in data.half_board_services:
            if getattr(service, public):
                mask = 0
                for day in service.days:
                    mask |= 1 << day
                flat += [service.start_minutes, service.end_minutes, mask]
        return flat
    teacher_windows = _flat_windows("for_teachers")
    division_windows = _flat_windows("for_divisions")
    step = data.half_board_step_minutes

    teachers_map = {t.id: PlanningTeacher(
        t.id, t.name,
        half_board_windows=[] if t.id in data.half_board_exempt_teacher_ids else list(teacher_windows),
        half_board_step=step,
    ) for t in data.teachers}
    non_teaching_staffs_map = {s.id: PlanningNonTeachingStaff(s.id, s.first_name, s.last_name) for s in data.non_teaching_staffs}
    divisions_map = {d.id: PlanningDivision(
        id=d.id,
        name=d.name,
        max_pedagogic_weight_per_day=d.max_pedagogic_weight_per_day,
        max_pedagogic_weight_per_morning=d.max_pedagogic_weight_per_morning,
        max_pedagogic_weight_per_afternoon=d.max_pedagogic_weight_per_afternoon,
        half_board_windows=[] if d.id in data.half_board_exempt_division_ids else list(division_windows),
    ) for d in data.divisions}
    timeslots_map = {t.id: PlanningTimeslot(
        t.id, t.day_of_week, t.minutes_from_midnight, t.absolute_end_of_day,
        t.noon_boundary_minutes, t.morning_break_minutes, t.afternoon_break_minutes,
    ) for t in data.timeslots}

    # Sites distants (spec.md BR-007) : une clé par ressource et ses segments à plat (vue commune aux
    # deux moteurs, sites_collection.site_engine_view).
    site_resources, site_segments = site_engine_view(data)
    site_segments_by_course: dict[int, list[int]] = {}
    for s in site_segments:
        site_segments_by_course.setdefault(s.course_id, []).extend(
            [s.resource_key, s.offset_minutes, s.duration_minutes, s.site_id if s.site_id is not None else -1]
        )
    planning_site_resources = []
    for r in site_resources:
        travels = []
        for travel in data.site_travels:
            breaks_only = travel.division_breaks_only if r.audience == "division" else travel.teacher_breaks_only
            travels += [travel.site_a_id, travel.site_b_id, travel.duration_minutes, 1 if breaks_only else 0]
        planning_site_resources.append(PlanningSiteResource(
            id=r.key, travels=travels, pauses=list(data.site_pause_minutes), step=data.site_step_minutes,
            max_changes_per_day=r.max_changes_per_day, max_changes_per_week=r.max_changes_per_week,
        ))

    courses_list = [
        PlanningCourse(
            id=c.id,
            subject_id=c.subject_id,
            teachers=[teachers_map[tid] for tid in c.teacher_ids if tid in teachers_map],
            non_teaching_staffs=[non_teaching_staffs_map[sid] for sid in c.non_teaching_staff_ids if sid in non_teaching_staffs_map],
            divisions=[divisions_map[did] for did in c.division_ids if did in divisions_map],
            # Gel souple : un cours gelé souple part NON placé pour Timefold (son créneau d'origine
            # reste dans original_timeslot_id) — sinon sa recherche locale ne le déplace jamais,
            # voir course_placement_common.py::PlacementScope.
            timeslot=timeslots_map.get(c.timeslot_id) if c.timeslot_id and not c.move_penalized else None,
            leaf_classroom_ids=c.leaf_classroom_ids,
            is_pinned=c.is_pinned,
            forbid_break_overlap=c.forbid_break_overlap,
            original_timeslot_id=c.original_timeslot_id,
            original_week_type=c.week_type,
            move_penalized=c.move_penalized,
            parent_id=c.parent_id,
            pedagogic_weight_total=c.pedagogic_weight_total,
            week_type=c.week_type,
            week_type_range=c.week_type_range,
            class_part_ids=c.class_part_ids,
            all_division_ids=c.all_division_ids,
            is_full_class=c.is_full_class,
            period_ids=c.period_ids,
            period_mask=c.period_mask,
            duration_minutes=c.duration_minutes,
            detached_students=[PlanningDetachedStudent(d.student_id, d.begin_day, d.end_day) for d in c.detached_students],
            half_board_profile_ids=list(c.half_board_profile_ids),
            site_segments=list(site_segments_by_course.get(c.id, [])),
            teacher_segments=_flat_teacher_segments(c),
            division_segments=_flat_division_segments(c),
        )
        for c in data.courses
    ]

    return PlanningTimetable(
        teachers=list(teachers_map.values()),
        non_teaching_staffs=list(non_teaching_staffs_map.values()),
        divisions=list(divisions_map.values()),
        timeslots=list(timeslots_map.values()),
        courses=courses_list,
        class_part_links=[PlanningClassPartLink(l.class_part_a_id, l.class_part_b_id) for l in data.class_part_links],
        preferences=[PlanningPreference(
            id=p.id, resource_type=p.resource_type, resource_id=p.resource_id,
            timeslot_id=p.timeslot_id, preference_level=p.preference_level,
            week_type=p.week_type, period_ids=p.period_ids, period_mask=p.period_mask,
        ) for p in data.preferences],
        resource_constraints=[PlanningResourceConstraint(**asdict(rc)) for rc in data.resource_constraints],
        course_to_course_constraints=[PlanningCourseToCourseConstraint(**asdict(cc)) for cc in data.course_to_course_constraints],
        group_demands=[PlanningGroupDemand(
            course_id=g.course_id, demand_key=g.demand_key, group_id=g.group_id,
            needed_count=g.needed_count, group_leaf_ids=g.group_leaf_ids,
        ) for g in data.group_demands],
        half_board_profiles=[PlanningHalfBoardProfile(
            id=p.id, division_id=p.division_id, half_board_windows=list(division_windows), half_board_step=step,
        ) for p in data.half_board_profiles],
        half_board_days=_half_board_days(data),
        site_resources=planning_site_resources,
    )

# Cache process-vie du SolverFactory (voir java_heatmap_hook/README.md § 5.1) : SolverFactory.
# create() traduit le bytecode Python de constraints.py/PlanningCourse en classes JVM — un coût
# mesuré ~0.6-0.9s, indépendant des données, qui ne dépend QUE du code source (constraints.py,
# domain.py), jamais rebuilt tant que le process tourne. Aucun termination_config n'est baké ici :
# les limites de temps du solveur (solver_config, y compris les overrides de test) doivent
# rester dynamiques — passées via solver_config_override à build_solver() (voir _run_solve
# ci-dessous), sans jamais retraduire le bytecode. Double-checked locking : plusieurs threads
# peuvent appeler _get_solver_factory() concurremment (solve async + heatmap), on ne veut
# construire qu'une seule fois.
#
# Volontairement privé à ce fichier — PAS exposé dans le SolverEngine (voir engine_protocol.py) :
# SolverForge, en Rust compilé nativement, n'a probablement aucun équivalent à cacher (voir
# plan_migration_multi_solver.md, annexe) — sa liaison aux contraintes se fait par monomorphisation
# à la compilation du crate, jamais à l'exécution.
_SOLVER_FACTORY_CACHE = None
_SOLVER_FACTORY_LOCK = threading.Lock()


def _get_solver_factory():
    global _SOLVER_FACTORY_CACHE
    if _SOLVER_FACTORY_CACHE is None:
        with _SOLVER_FACTORY_LOCK:
            if _SOLVER_FACTORY_CACHE is None:
                solver_config = SolverConfig(
                    environment_mode=EnvironmentMode.NO_ASSERT,
                    solution_class=PlanningTimetable,
                    entity_class_list=[PlanningCourse],
                    score_director_factory_config=ScoreDirectorFactoryConfig(
                        constraint_provider_function=define_constraints
                    ),
                )
                _SOLVER_FACTORY_CACHE = SolverFactory.create(solver_config)
    return _SOLVER_FACTORY_CACHE


def _write_back_course_placement(db, school_id, solution, course_ids=None, soft_freeze: bool = False):
    """Implémentation Timefold de `SolverEngine.write_back` (engine_protocol.py) — ne fait que
    traduire `solution.courses` (liste de `PlanningCourse`) vers la forme commune `{course_id:
    (timeslot_id réel ou None, week_type)}`, puis délègue à `write_back_course_placement_
    assignments` (course_placement_common.py, plan_migration_multi_solver.md §5.3, annexe point
    22) — la boucle + la cascade cours composé, qui vivaient ICI en double avec l'adaptateur
    SolverForge, sont désormais mutualisées là-bas. Salle : jamais écrite ici — COURSE_PLACEMENT
    ne résout plus que timeslot/week_type (voir plan salles §2), l'attribution des salles précises
    est du ressort du domaine CLASSROOM_ASSIGNMENT (classroom_assignment_adapter.py)."""
    assignments = {pc.id: (pc.timeslot.id if pc.timeslot else None, pc.week_type) for pc in solution.courses}
    write_back_course_placement_assignments(db, school_id, assignments, course_ids, soft_freeze)


def _run_solve(problem, policy: TerminationPolicy, on_progress, on_started, on_metrics=None):
    # `on_metrics` (suivi d'un calcul, architecture.md § 26.N) : pas de mesure avec Timefold.
    """
    Implémentation Timefold du contrat `SolverEngine.run_solve` (engine_protocol.py) : construit
    le solveur avec le `TerminationConfig` traduit de `policy`, remonte le solveur lui-même comme
    handle annulable via `on_started` (expose déjà `.terminate_early()`, voir
    solver_orchestration.SolverState.stop_solving) AVANT l'appel bloquant, branche le listener de
    progression, puis résout.

    Même mise en garde que pour explain_timetable_score/calculate_course_heatmap ci-dessous : ne
    jamais lire les champs des entités de `event.new_best_solution`, seul `event.new_best_score`
    est sûr (limitation connue du paquet timefold 1.24.0b0 installé).
    """
    solver_factory = _get_solver_factory()
    solver = solver_factory.build_solver(solver_config_override=SolverConfigOverride(
        termination_config=to_timefold_termination_config(policy),
    ))
    on_started(solver)

    def _on_best_solution_changed(event):
        score = event.new_best_score
        on_progress(
            score.hard_score if hasattr(score, 'hard_score') else 0,
            score.medium_score if hasattr(score, 'medium_score') else 0,
            score.soft_score if hasattr(score, 'soft_score') else 0,
        )

    solver.add_event_listener(_on_best_solution_changed)
    return solver.solve(problem)


def explain_timetable_score(db: Session, school_id: Optional[int] = None) -> dict:
    problem = _build_course_placement_problem(db, school_id)
    solver_factory = _get_solver_factory()
    solution_manager = SolutionManager.create(solver_factory)
    score_explanation = solution_manager.explain(problem)
    score = score_explanation.score

    matches_detail = {}
    for cmt in score_explanation.constraint_match_total_map.values():
        matches_detail[cmt.constraint_ref.constraint_name] = {
            "hard": cmt.score.hard_score if hasattr(cmt.score, 'hard_score') else 0,
            "medium": cmt.score.medium_score if hasattr(cmt.score, 'medium_score') else 0,
            "soft": cmt.score.soft_score if hasattr(cmt.score, 'soft_score') else 0,
            "count": len(cmt.constraint_match_set)
        }

    # Calcul d'un score medium épuré de la pénalité artificielle d'Overconstrained Planning — ex-
    # "soft" avant le passage à `HardMediumSoftScore` (plan_migration_multi_solver.md, annexe
    # "stabilité comme pur départage") : `penalize_unassigned_course` est pondérée `ONE_HARD`
    # (jamais `medium`), donc `unassigned_medium_impact` vaut structurellement toujours 0 — ce
    # nettoyage était déjà un no-op avant ce changement, inchangé ici (pas la portée de cette
    # annexe, juste préservé tel quel).
    original_medium_score = score.medium_score if score else 0
    unassigned_constraint_name = "Pénaliser les cours non assignés (Overconstrained Planning)"
    unassigned_medium_impact = 0
    if unassigned_constraint_name in matches_detail:
        unassigned_medium_impact = matches_detail[unassigned_constraint_name]["medium"]

    clean_medium_score = original_medium_score - unassigned_medium_impact

    return {
        "hard_score": score.hard_score if score else 0,
        "medium_score": clean_medium_score,
        "soft_score": score.soft_score if score else 0,
        "summary": score_explanation.summary,
        "matches": matches_detail
    }


def calculate_course_heatmap(db: Session, course_id: int, school_id: Optional[int] = None) -> dict:
    """
    ⚠️ Ne passe JAMAIS par `_SOLVE_SEMAPHORE`/la file d'attente (voir architecture.md, "Concurrence
    des résolutions") — délibéré, pas un oubli. La heatmap n'exécute aucune résolution complète
    (jamais `solver.solve()`, jamais de phase de recherche locale) : elle appelle directement
    `HeatmapEvaluator.calculateIsofunctionalHeatmap` sur le `ScoreDirectorFactory`, un simple calcul
    de score répété sur chaque créneau candidat — nettement moins coûteux en CPU qu'une résolution
    complète, et surtout SYNCHRONE dans le thread de la requête HTTP elle-même (pas de thread
    d'arrière-plan comme les résolutions elles-mêmes) : la mettre derrière la même file d'attente
    qu'un solve de plusieurs minutes la ferait attendre potentiellement aussi longtemps, alors
    qu'elle doit rester réactive (l'IHM l'appelle en direct au survol/à la sélection d'un cours).
    Reste néanmoins soumise à la contention CPU RÉELLE d'un solve concurrent en cours sur une AUTRE
    base (même JVM partagée par tout le process, voir §9.F/G) — ralentie, jamais mise en attente.
    """
    problem = _build_course_placement_problem(db, school_id)
    solver_factory = _get_solver_factory()

    # --- EXPERIMENTAL JAVA HOOK ---
    import os
    import sys
    # 6 niveaux : de backend/app/modules/timetable_solver/models/timefold_engine/ à la racine du dépôt
    # (module timetable_solver, plan de modularité lot 7).
    sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../../../")))

    try:
        from backend.app.modules.timetable_solver.models.timefold_engine.java_heatmap_hook.heatmap_proxy import (
            calculate_heatmap_java,
        )
        return calculate_heatmap_java(problem, solver_factory, course_id)
    except Exception as error:
        # La cause et sa pile d'appels vont au journal du serveur, jamais au navigateur (audit
        # d'architecture du 2026-12-29, MOD-4 : l'ancien `{"error", "traceback"}` y exposait le
        # détail interne du serveur). Le code Java, lui, n'est pas touché (décision du même jour).
        logger.exception("Aide au placement Timefold impossible pour le cours %s", course_id)
        raise HeatmapUnavailableError(
            _("L'aide au placement n'a pas pu être calculée pour ce cours. L'erreur est consignée dans le journal du serveur.")
        ) from error
    # ------------------------------


# SolverEngine (engine_protocol.py) pour le domaine COURSE_PLACEMENT, implémentation Timefold —
# consommé par course_placement_solver.py et optimize_pipeline_solver.py via leur propre registre
# {"timefold": TIMEFOLD_COURSE_PLACEMENT, "solverforge": ...} (voir solver_orchestration.py,
# principe d'injection de dépendance : ni ce fichier ni l'orchestrateur générique ne choisissent
# le moteur, seuls les fichiers d'entrée le font).
TIMEFOLD_COURSE_PLACEMENT = SolverEngine(
    build_problem=_build_course_placement_problem,
    run_solve=_run_solve,
    write_back=_write_back_course_placement,
    explain=explain_timetable_score,
    compute_heatmap=calculate_course_heatmap,
)
