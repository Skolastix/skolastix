"""
Adaptateur SolverForge pour CLASSROOM_ASSIGNMENT (plan_migration_multi_solver.md §2.1.b) — appelle
`gather_classroom_assignment_data` (classroom_assignment_common.py), LA MÊME fonction que
l'adaptateur Timefold, zéro duplication de lecture SQLAlchemy ; fait ensuite sa propre conversion
mécanique (DTO neutre -> format attendu par `klepsydrix_solver_py`) et implémente le contrat
`SolverEngine` (engine_protocol.py) pour ce domaine. Voir `course_placement_adapter.py` pour le
détail général de la démarche.

Différence avec COURSE_PLACEMENT : `timeslot_idx` (`RoomAssignment`/`Preference`) n'est PAS un
index dans une collection — `klepsydrix_solver_core::classroom_assignment` n'a aucune entité
`Timeslot` (voir `domain.rs`), c'est un simple entier de CORRÉLATION entre les deux facts ; l'id
BDD réel du timeslot convient donc directement, sans traduction. Seul `classroom_idx` (et tout ce
qui s'y réfère : `candidate_classroom_idxs`, `FixedRoomBooking.classroom_idx`, `Preference.
resource_id` pour une préférence de type "Classroom") a besoin du mapping id<->index, puisque
`Schedule::classrooms()` est bien une collection indexée réelle côté Rust.
"""
import types
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from klepsydrix_solver_py import solve_classroom_assignment
from sqlalchemy.orm import Session

from backend.app.modules.timetable_solver.models.classroom_assignment_common import (
    gather_classroom_assignment_data,
    write_back_classroom_assignment_requirements,
)
from backend.app.modules.timetable_solver.models.engine_protocol import SolverEngine, TerminationPolicy


@dataclass
class SolverForgeClassroomAssignmentProblem:
    """Le `problem` passé à `run_solve`/`write_back` — porte, en plus des listes neutres
    attendues par `klepsydrix_solver_py`, le mapping index <-> id BDD réel des salles (l'index
    n'existe que côté Rust, voir le commentaire de module)."""
    assignments: List[Any]
    classrooms: List[Any]
    fixed_bookings: List[Any]
    preferences: List[Any]
    optimization_settings: List[Any]
    classroom_id_by_index: List[int]


@dataclass
class SolverForgeClassroomAssignmentSolution:
    """Le `solution` que `run_solve` retourne et que `write_back` consomme — `assignments` miroir
    exact du retour de `solve_classroom_assignment` (`{assignment_id: classroom_idx|None}`).
    `hard_score`/`soft_score` : voir le commentaire équivalent sur `SolverForgeCoursePlacement
    Solution` (course_placement_adapter.py) — même raison d'être, même limite (jamais lu par
    `write_back`/l'orchestrateur réel)."""
    assignments: Dict[int, Optional[int]]
    classroom_id_by_index: List[int]
    hard_score: int
    soft_score: int


def _build_classroom_assignment_problem(
    db: Session, school_id: Optional[int] = None, optimize_target: str = "TEACHER"
) -> SolverForgeClassroomAssignmentProblem:
    data = gather_classroom_assignment_data(db, school_id, optimize_target)

    classroom_id_by_index = [c.id for c in data.classrooms]
    index_by_classroom_id = {c.id: i for i, c in enumerate(data.classrooms)}

    classrooms = [
        types.SimpleNamespace(id=i, capacity=c.capacity)
        for i, c in enumerate(data.classrooms)
    ]

    fixed_bookings = [
        types.SimpleNamespace(
            id=i, classroom_idx=index_by_classroom_id[b.classroom_id], day_of_week=b.day_of_week,
            minutes_from_midnight=b.minutes_from_midnight, duration_minutes=b.duration_minutes,
            week_type=b.week_type, period_mask=b.period_mask,
            teacher_ids=b.teacher_ids, division_ids=b.division_ids,
        )
        for i, b in enumerate(data.fixed_bookings)
    ]

    preferences = [
        types.SimpleNamespace(
            id=p.id, resource_type=p.resource_type,
            # -1 : sentinelle "aucune correspondance" (même convention que les sentinelles
            # établies côté COURSE_PLACEMENT) pour une préférence "Classroom" dont la salle n'est
            # candidate d'AUCUNE affectation de ce solve — ne matche alors jamais aucun
            # `classroom_idx` réel. Les préférences d'un autre type gardent leur `resource_id` tel
            # quel (non utilisé par les contraintes Classroom, donc sans incidence).
            resource_id=(
                index_by_classroom_id.get(p.resource_id, -1) if p.resource_type == "Classroom" else p.resource_id
            ),
            # Entier de corrélation, PAS un index — voir le commentaire de module.
            timeslot_idx=p.timeslot_id,
            preference_level=p.preference_level, week_type=p.week_type, period_mask=p.period_mask,
        )
        for p in data.preferences
    ]

    assignments = [
        types.SimpleNamespace(
            id=a.id, day_of_week=a.day_of_week, minutes_from_midnight=a.minutes_from_midnight,
            duration_minutes=a.duration_minutes, week_type=a.week_type, period_mask=a.period_mask,
            timeslot_idx=a.timeslot_id,
            teacher_preferred_classroom_ids=[
                index_by_classroom_id[cid] for cid in a.teacher_preferred_classroom_ids if cid in index_by_classroom_id
            ],
            division_preferred_classroom_ids=[
                index_by_classroom_id[cid] for cid in a.division_preferred_classroom_ids if cid in index_by_classroom_id
            ],
            effective_headcount=a.effective_headcount,
            teacher_ids=a.teacher_ids, division_ids=a.division_ids,
            candidate_classroom_idxs=[index_by_classroom_id[cid] for cid in a.candidate_classroom_ids],
            # Valeur de DÉPART, toujours non résolue ici (`gather_classroom_assignment_data` ne
            # produit que des affectations en attente, jamais déjà résolues — voir son commentaire
            # de module) : `None`, comme `PlanningRoomAssignment.classroom` côté Timefold (jamais
            # pré-rempli non plus par `_build_classroom_assignment_problem`).
            classroom_idx=None,
        )
        for a in data.assignments
    ]

    optimization_settings = [types.SimpleNamespace(id=0, optimize_target=data.optimize_target)]

    return SolverForgeClassroomAssignmentProblem(
        assignments=assignments,
        classrooms=classrooms,
        fixed_bookings=fixed_bookings,
        preferences=preferences,
        optimization_settings=optimization_settings,
        classroom_id_by_index=classroom_id_by_index,
    )


def classroom_assignment_problem_to_json(
    problem: SolverForgeClassroomAssignmentProblem,
    spent_limit_seconds: int, best_score_feasible: bool, unimproved_spent_limit_seconds: Optional[int],
) -> dict:
    """Sérialise `problem` au format JSON "brut" attendu par `klepsydrix_solver_wasm::classroom_
    assignment_schedule_from_raw` (plan_migration_multi_solver.md §5.2/§5.3, annexe point 23) —
    EXACTEMENT la même forme que ce qui est déjà passé à `solve_classroom_assignment`/`score_
    classroom_assignment` (klepsydrix_solver_py) côté serveur. Ce domaine n'a aucun champ calculé
    (contrairement à COURSE_PLACEMENT) — `vars()` suffisait déjà partout — mais la conversion vers
    la forme interne du `Schedule` Rust vit désormais, pour les deux domaines, au même endroit
    (`klepsydrix_solver_core::classroom_assignment::domain`, `impl From<ScheduleInput> for
    Schedule`), réutilisée par le binding PyO3 ET le binaire WASM : même principe, même garantie
    de non-divergence, même si ici elle ne changeait déjà rien en pratique."""
    return {
        "classrooms": [vars(c) for c in problem.classrooms],
        "fixed_bookings": [vars(b) for b in problem.fixed_bookings],
        "preferences": [vars(p) for p in problem.preferences],
        "optimization_settings": [vars(s) for s in problem.optimization_settings],
        "assignments": [vars(a) for a in problem.assignments],
        "spent_limit_seconds": spent_limit_seconds,
        "best_score_feasible": best_score_feasible,
        "unimproved_spent_limit_seconds": unimproved_spent_limit_seconds,
    }


def parse_classroom_assignment_solution(schedule: dict, classroom_id_by_index: List[int]) -> "SolverForgeClassroomAssignmentSolution":
    """Reconstruit une `SolverForgeClassroomAssignmentSolution` depuis le JSON brut d'un `Schedule`
    résolu côté navigateur — PAS la forme déjà prête que `solve_classroom_assignment` (PyO3, chemin
    serveur) renvoie : ici c'est le `Schedule` ENTIER, sérialisé tel quel par serde, mêmes noms de
    champs que `klepsydrix_solver_core::classroom_assignment::domain::RoomAssignment` (`id`,
    `classroom_idx`) — plus simple que côté COURSE_PLACEMENT, `classroom_idx` est déjà directement
    l'index (ou `None`), aucune résolution de plage à répliquer. `classroom_id_by_index` est celui
    reçu avec le problème (jamais régénéré ici), même raisonnement que côté COURSE_PLACEMENT."""
    assignments = {a["id"]: a["classroom_idx"] for a in schedule["assignments"]}
    score = schedule.get("score") or {}
    return SolverForgeClassroomAssignmentSolution(
        assignments=assignments, classroom_id_by_index=classroom_id_by_index,
        hard_score=score.get("hard", 0), soft_score=score.get("soft", 0),
    )


def _run_solve(problem: SolverForgeClassroomAssignmentProblem, policy: TerminationPolicy, on_progress, on_started,
               on_metrics=None):
    """Implémentation SolverForge de `SolverEngine.run_solve` (engine_protocol.py) — même contrat
    que `course_placement_adapter._run_solve` (`handle` remonté à `on_started` expose déjà
    `.terminate_early()`)."""
    hard, soft, assignments = solve_classroom_assignment(
        problem.assignments,
        policy.spent_limit_seconds, policy.best_score_feasible, policy.unimproved_spent_limit_seconds,
        classrooms=problem.classrooms, fixed_bookings=problem.fixed_bookings,
        preferences=problem.preferences, optimization_settings=problem.optimization_settings,
        on_progress=on_progress, on_started=on_started, on_metrics=on_metrics,
    )
    return SolverForgeClassroomAssignmentSolution(
        assignments=assignments, classroom_id_by_index=problem.classroom_id_by_index,
        hard_score=hard, soft_score=soft,
    )


def _write_back_classroom_assignment(db, solution: SolverForgeClassroomAssignmentSolution):
    """Implémentation SolverForge de `SolverEngine.write_back` (engine_protocol.py) — ne fait que
    traduire `solution.assignments` (dict indexé par `classroom_idx`, espace interne Rust) vers la
    forme commune `{assignment_id: classroom_id réel ou None}` via `classroom_id_by_index`, puis
    délègue à `write_back_classroom_assignment_requirements` (classroom_assignment_common.py,
    plan_migration_multi_solver.md §5.3, annexe point 22) — EXACTEMENT la même fonction que
    l'adaptateur Timefold appelle, plus de boucle/cascade dupliquée entre les deux moteurs."""
    assignments = {
        assignment_id: (solution.classroom_id_by_index[classroom_idx] if classroom_idx is not None else None)
        for assignment_id, classroom_idx in solution.assignments.items()
    }
    write_back_classroom_assignment_requirements(db, assignments)


# SolverEngine (engine_protocol.py) pour le domaine CLASSROOM_ASSIGNMENT, implémentation
# SolverForge — consommé par classroom_assignment_solver.py/optimize_pipeline_solver.py (registre
# {"timefold": ..., "solverforge": ...}, voir plan_migration_multi_solver.md §2.1.b).
# `write_back` enveloppé en lambda : ce domaine n'a jamais eu besoin de `school_id` pour écrire
# (voir `_write_back_classroom_assignment` côté Timefold, même convention) — seul le contrat
# `SolverEngine.write_back(db, school_id, solution)` l'exige.
SOLVERFORGE_CLASSROOM_ASSIGNMENT = SolverEngine(
    build_problem=_build_classroom_assignment_problem,
    run_solve=_run_solve,
    write_back=lambda db, school_id, solution: _write_back_classroom_assignment(db, solution),
)
