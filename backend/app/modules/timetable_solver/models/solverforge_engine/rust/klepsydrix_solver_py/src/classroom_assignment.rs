//! `#[pyfunction]` appelées par `solverforge_engine/classroom_assignment_adapter.py` (futur) et,
//! pour l'instant, directement par les tests paramétrés de `test_solver.py` — voir
//! `course_placement.rs` pour le détail de la démarche (`score_classroom_assignment` ci-dessous en
//! est la copie structurelle, struct `PyXxx` + `impl From<PyXxx> for Xxx` par fait/entité, pour les
//! mêmes raisons : pas de limite d'arité, lisible au fil des contraintes futures).

use std::collections::HashMap;

use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;

use klepsydrix_solver_core::classroom_assignment::{
    ClassroomInput, FixedRoomBookingInput, PreferenceInput, RoomAssignmentInput,
    RoomOptimizationSettingsInput, Schedule, ScheduleInput, MANAGER,
};
use klepsydrix_solver_core::classroom_assignment::progress::progress_metrics;
use solverforge::{analyze, SolverEvent};

/// Miroirs PyO3 de `ClassroomInput`/`FixedRoomBookingInput`/... (`klepsydrix_solver_core::
/// classroom_assignment`, voir le commentaire de module juste avant `ClassroomInput` dans
/// `domain.rs`) — chaque `impl From<PyXxx> for XxxInput` est une copie mécanique, champ à champ ;
/// la conversion EST déjà triviale dans ce domaine (aucun champ calculé, contrairement à
/// COURSE_PLACEMENT), mais vit maintenant au même endroit (`domain.rs`, `impl From<XxxInput> for
/// Xxx`), partagée avec `klepsydrix_solver_wasm` (plan_migration_multi_solver.md §5.2, annexe).
#[derive(FromPyObject)]
struct PyClassroom {
    id: usize,
    capacity: Option<i64>,
}

impl From<PyClassroom> for ClassroomInput {
    fn from(c: PyClassroom) -> Self {
        ClassroomInput { id: c.id, capacity: c.capacity }
    }
}

#[derive(FromPyObject)]
struct PyFixedRoomBooking {
    id: usize,
    classroom_idx: usize,
    day_of_week: i64,
    minutes_from_midnight: i64,
    duration_minutes: i64,
    week_type: String,
    period_mask: i64,
    teacher_ids: Vec<usize>,
    division_ids: Vec<usize>,
}

impl From<PyFixedRoomBooking> for FixedRoomBookingInput {
    fn from(b: PyFixedRoomBooking) -> Self {
        FixedRoomBookingInput {
            id: b.id,
            classroom_idx: b.classroom_idx,
            day_of_week: b.day_of_week,
            minutes_from_midnight: b.minutes_from_midnight,
            duration_minutes: b.duration_minutes,
            week_type: b.week_type,
            period_mask: b.period_mask,
            teacher_ids: b.teacher_ids,
            division_ids: b.division_ids,
        }
    }
}

/// Miroir PyO3 de `klepsydrix_solver_core::classroom_assignment::RoomOptimizationSettingsInput`.
#[derive(FromPyObject)]
struct PyRoomOptimizationSettings {
    id: usize,
    optimize_target: String,
}

impl From<PyRoomOptimizationSettings> for RoomOptimizationSettingsInput {
    fn from(s: PyRoomOptimizationSettings) -> Self {
        RoomOptimizationSettingsInput { id: s.id, optimize_target: s.optimize_target }
    }
}

/// Miroir PyO3 de `klepsydrix_solver_core::classroom_assignment::PreferenceInput` — PAS la même
/// struct Rust que `course_placement::PreferenceInput` (voir le commentaire de `domain.rs` sur la
/// duplication), mais un `PyPreference` structurellement identique à celui de
/// `course_placement.rs` : `resource_id` est ici dans l'espace d'index `Schedule::classrooms()`,
/// pas l'id BDD réel (voir `domain.rs`).
#[derive(FromPyObject)]
struct PyPreference {
    id: usize,
    resource_type: String,
    resource_id: i64,
    timeslot_idx: usize,
    preference_level: String,
    week_type: String,
    period_mask: i64,
}

impl From<PyPreference> for PreferenceInput {
    fn from(p: PyPreference) -> Self {
        PreferenceInput {
            id: p.id,
            resource_type: p.resource_type,
            resource_id: p.resource_id,
            timeslot_idx: p.timeslot_idx,
            preference_level: p.preference_level,
            week_type: p.week_type,
            period_mask: p.period_mask,
        }
    }
}

#[derive(FromPyObject)]
struct PyRoomAssignment {
    id: usize,
    day_of_week: i64,
    minutes_from_midnight: i64,
    duration_minutes: i64,
    week_type: String,
    period_mask: i64,
    timeslot_idx: usize,
    teacher_preferred_classroom_ids: Vec<usize>,
    division_preferred_classroom_ids: Vec<usize>,
    effective_headcount: Option<i64>,
    teacher_ids: Vec<usize>,
    division_ids: Vec<usize>,
    candidate_classroom_idxs: Vec<usize>,
    classroom_idx: Option<usize>,
}

impl From<PyRoomAssignment> for RoomAssignmentInput {
    fn from(a: PyRoomAssignment) -> Self {
        RoomAssignmentInput {
            id: a.id,
            day_of_week: a.day_of_week,
            minutes_from_midnight: a.minutes_from_midnight,
            duration_minutes: a.duration_minutes,
            week_type: a.week_type,
            period_mask: a.period_mask,
            timeslot_idx: a.timeslot_idx,
            teacher_preferred_classroom_ids: a.teacher_preferred_classroom_ids,
            division_preferred_classroom_ids: a.division_preferred_classroom_ids,
            effective_headcount: a.effective_headcount,
            teacher_ids: a.teacher_ids,
            division_ids: a.division_ids,
            candidate_classroom_idxs: a.candidate_classroom_idxs,
            classroom_idx: a.classroom_idx,
        }
    }
}

/// Construit un `Schedule` à partir des mêmes `PyXxx` que `score_classroom_assignment`/
/// `solve_classroom_assignment`, traduits en `XxxInput` (`klepsydrix_solver_core`, copie
/// mécanique) puis assemblés par l'unique `impl From<ScheduleInput> for Schedule` (domain.rs) —
/// factorisé ici pour ne pas dupliquer cette traduction (voir `course_placement.rs::
/// build_schedule`, même motif), et partagé avec `klepsydrix_solver_wasm`.
fn build_schedule(
    assignments: Vec<PyRoomAssignment>,
    classrooms: Vec<PyClassroom>,
    fixed_bookings: Vec<PyFixedRoomBooking>,
    preferences: Vec<PyPreference>,
    optimization_settings: Vec<PyRoomOptimizationSettings>,
    spent_limit_seconds: u64,
    best_score_feasible: bool,
    unimproved_spent_limit_seconds: Option<u64>,
) -> Schedule {
    ScheduleInput {
        classrooms: classrooms.into_iter().map(ClassroomInput::from).collect(),
        fixed_bookings: fixed_bookings.into_iter().map(FixedRoomBookingInput::from).collect(),
        preferences: preferences.into_iter().map(PreferenceInput::from).collect(),
        optimization_settings: optimization_settings.into_iter().map(RoomOptimizationSettingsInput::from).collect(),
        assignments: assignments.into_iter().map(RoomAssignmentInput::from).collect(),
        spent_limit_seconds, best_score_feasible, unimproved_spent_limit_seconds,
    }
    .into()
}

/// Score un `Schedule` CLASSROOM_ASSIGNMENT (les 13 contraintes réelles, voir
/// `klepsydrix_solver_core::classroom_assignment::define_room_constraints`) — même démarche que
/// `score_course_placement` (`course_placement.rs`), même format de retour
/// `(hard_total, soft_total, par_contrainte)`. `optimization_settings` : défaut vide comme les
/// autres listes (PAS la défense "toujours exactement une instance" du docstring Python de
/// `PlanningRoomOptimizationSettings` — c'est une contrainte de l'adaptateur réel, §2.1.b, pas de
/// cet oracle de test) : une liste vide fait simplement disparaître toute ligne de la jointure à
/// clé constante (`domain.rs`), donc les 9 contraintes du premier lot (aucune n'en dépend)
/// restent inchangées pour les tests déjà écrits qui n'en passent pas.
#[pyfunction]
#[pyo3(signature = (assignments, classrooms=Vec::new(), fixed_bookings=Vec::new(), preferences=Vec::new(), optimization_settings=Vec::new()))]
fn score_classroom_assignment(
    assignments: Vec<PyRoomAssignment>,
    classrooms: Vec<PyClassroom>,
    fixed_bookings: Vec<PyFixedRoomBooking>,
    preferences: Vec<PyPreference>,
    optimization_settings: Vec<PyRoomOptimizationSettings>,
) -> (i64, i64, HashMap<String, (i64, i64, usize)>) {
    // `analyze()` ne regarde jamais `config` — voir `score_course_placement`, même raisonnement.
    let schedule = build_schedule(
        assignments, classrooms, fixed_bookings, preferences, optimization_settings, 0, false, None,
    );
    let analysis = analyze(&schedule);
    let mut breakdown: HashMap<String, (i64, i64, usize)> = HashMap::new();
    for c in analysis.constraints {
        let entry = breakdown.entry(c.name).or_insert((0, 0, 0));
        entry.0 += c.score.hard();
        entry.1 += c.score.soft();
        entry.2 += c.match_count;
    }
    (analysis.score.hard(), analysis.score.soft(), breakdown)
}

/// Voir `course_placement.rs::SolveHandle` pour la justification complète — type RUST distinct
/// (PAS le même `SolveHandle`) : les deux fichiers enregistrent leurs classes dans le MÊME module
/// Python plat (`klepsydrix_solver_py`, voir `lib.rs`), un nom Rust partagé collisionnerait.
#[pyclass]
struct ClassroomAssignmentSolveHandle {
    job_id: usize,
}

#[pymethods]
impl ClassroomAssignmentSolveHandle {
    fn terminate_early(&self) {
        let _ = MANAGER.cancel(self.job_id);
    }
}

/// Résout RÉELLEMENT un `Schedule` CLASSROOM_ASSIGNMENT — voir `course_placement.rs::
/// solve_course_placement` pour la justification complète (même structure, même contrat
/// `engine_protocol.SolverEngine.run_solve`, même pont GIL/callbacks). Retourne
/// `(hard, soft, {assignment_id: classroom_idx})` — `week_type`/`day_of_week`/etc. ne sont PAS des
/// variables de décision dans ce domaine (contrairement à `week_type` côté COURSE_PLACEMENT, voir
/// `domain.rs::Course::week_type_range`), donc seul `classroom_idx` (la vraie, unique, variable de
/// décision de ce domaine) a besoin d'être remonté à l'appelant Python.
#[pyfunction]
#[pyo3(signature = (
    assignments, spent_limit_seconds, best_score_feasible=false, unimproved_spent_limit_seconds=None,
    classrooms=Vec::new(), fixed_bookings=Vec::new(), preferences=Vec::new(), optimization_settings=Vec::new(),
    on_progress=None, on_started=None, on_metrics=None,
))]
#[allow(clippy::too_many_arguments)]
fn solve_classroom_assignment(
    py: Python<'_>,
    assignments: Vec<PyRoomAssignment>,
    spent_limit_seconds: u64,
    best_score_feasible: bool,
    unimproved_spent_limit_seconds: Option<u64>,
    classrooms: Vec<PyClassroom>,
    fixed_bookings: Vec<PyFixedRoomBooking>,
    preferences: Vec<PyPreference>,
    optimization_settings: Vec<PyRoomOptimizationSettings>,
    on_progress: Option<PyObject>,
    on_started: Option<PyObject>,
    on_metrics: Option<PyObject>,
) -> PyResult<(i64, i64, HashMap<usize, Option<usize>>)> {
    // Voir `course_placement.rs::solve_course_placement` : même pile `rayon` globale partagée
    // entre les deux domaines (un seul pool process-wide), `std::sync::Once` évite toute double
    // construction — nécessaire ici aussi, `MANAGER.solve` lance pareillement sur `rayon::spawn`.
    klepsydrix_solver_core::ensure_large_stack_rayon_pool();

    let schedule = build_schedule(
        assignments, classrooms, fixed_bookings, preferences, optimization_settings,
        spent_limit_seconds, best_score_feasible, unimproved_spent_limit_seconds,
    );
    // Mesure de l'état de départ AVANT le lancement (le `Schedule` part au solveur), remise à
    // l'appelant APRÈS `on_started`, qui ouvre la phase côté Python (`SolverState.set_solving`).
    let mut metrics = crate::MetricsReporter::new(on_metrics);
    let initial = metrics.measure(py, &schedule, progress_metrics);

    let (job_id, mut receiver) = MANAGER
        .solve(schedule)
        .map_err(|e| PyRuntimeError::new_err(e.to_string()))?;

    if let Some(on_started) = &on_started {
        on_started.call1(py, (ClassroomAssignmentSolveHandle { job_id },))?;
    }
    metrics.send(py, initial)?;

    let mut last_best: Option<Schedule> = None;
    let solution = loop {
        let event = py.allow_threads(|| receiver.blocking_recv());
        match event {
            Some(SolverEvent::BestSolution { metadata, solution }) => {
                if let Some(on_progress) = &on_progress {
                    let score = metadata.best_score.unwrap_or(solverforge::HardSoftScore::ZERO);
                    on_progress.call1(py, (score.hard(), score.soft()))?;
                }
                metrics.report(py, &solution, progress_metrics, false)?;
                last_best = Some(solution);
            }
            Some(SolverEvent::Completed { solution, .. }) => break solution,
            Some(SolverEvent::Cancelled { .. }) => {
                break last_best.ok_or_else(|| PyRuntimeError::new_err(
                    "résolution annulée avant la moindre solution connue",
                ))?;
            }
            Some(SolverEvent::Failed { error, .. }) => return Err(PyRuntimeError::new_err(error)),
            Some(_) => continue,
            None => break last_best.ok_or_else(|| PyRuntimeError::new_err(
                "le canal d'événements du solveur s'est fermé sans événement terminal",
            ))?,
        }
    };
    let _ = MANAGER.delete(job_id);
    metrics.report(py, &solution, progress_metrics, true)?;

    let assignments = solution.assignments.into_iter().map(|a| (a.id, a.classroom_idx)).collect();
    let score = solution.score.unwrap_or(solverforge::HardSoftScore::ZERO);
    Ok((score.hard(), score.soft(), assignments))
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn rooms_overlap(
    day1: i64, week1: &str, period1: i64, start1: i64, dur1: i64,
    day2: i64, week2: &str, period2: i64, start2: i64, dur2: i64,
) -> bool {
    klepsydrix_solver_core::classroom_assignment::rooms_overlap(
        day1, week1, period1, start1, dur1, day2, week2, period2, start2, dur2,
    )
}

pub fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(rooms_overlap, m)?)?;
    m.add_function(wrap_pyfunction!(score_classroom_assignment, m)?)?;
    m.add_function(wrap_pyfunction!(solve_classroom_assignment, m)?)?;
    m.add_class::<ClassroomAssignmentSolveHandle>()?;
    Ok(())
}
