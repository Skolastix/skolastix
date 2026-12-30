//! Adaptateur serveur PyO3/Maturin (plan_migration_multi_solver.md §2.3) — relaie vers
//! `klepsydrix_solver_core`, zéro logique métier ici : chaque fonction exposée appelle
//! directement son équivalent du cœur.

use std::collections::HashMap;
use std::time::{Duration, Instant};

use klepsydrix_solver_core::course_placement::quality::ProgressMetrics;
use pyo3::prelude::*;

mod classroom_assignment;
mod course_placement;

/// Rythme maximal du rappel `on_metrics` pendant une résolution : la mesure (cours en conflit,
/// trous) coûte bien plus qu'un score, et l'interface ne lit l'état que toutes les 3 s.
const METRICS_INTERVAL: Duration = Duration::from_secs(2);

/// Rappel `on_metrics(dict)` du suivi d'un calcul (architecture.md § 26.N) : sur l'état de départ,
/// puis au plus toutes les `METRICS_INTERVAL` sur une nouvelle meilleure solution, et sur la
/// solution finale (`force`). La mesure tourne GIL relâché.
pub(crate) struct MetricsReporter {
    callback: Option<PyObject>,
    last: Option<Instant>,
}

impl MetricsReporter {
    pub(crate) fn new(callback: Option<PyObject>) -> Self {
        Self { callback, last: None }
    }

    /// Mesure tout de suite (sans tenir compte du rythme), pour un envoi différé par `send`.
    pub(crate) fn measure<S: Sync>(&mut self, py: Python<'_>, schedule: &S, measure: fn(&S) -> ProgressMetrics) -> Option<ProgressMetrics> {
        self.callback.as_ref()?;
        self.last = Some(Instant::now());
        Some(py.allow_threads(|| measure(schedule)))
    }

    pub(crate) fn send(&self, py: Python<'_>, metrics: Option<ProgressMetrics>) -> PyResult<()> {
        if let (Some(callback), Some(metrics)) = (&self.callback, metrics) {
            callback.call1(py, (metrics_dict(&metrics),))?;
        }
        Ok(())
    }

    pub(crate) fn report<S: Sync>(&mut self, py: Python<'_>, schedule: &S, measure: fn(&S) -> ProgressMetrics, force: bool) -> PyResult<()> {
        if !force && self.last.is_some_and(|last| last.elapsed() < METRICS_INTERVAL) {
            return Ok(());
        }
        let metrics = self.measure(py, schedule, measure);
        self.send(py, metrics)
    }
}

fn metrics_dict(m: &ProgressMetrics) -> HashMap<&'static str, Option<i64>> {
    HashMap::from([
        ("to_place", Some(m.to_place as i64)),
        ("pinned", Some(m.pinned as i64)),
        ("placed", Some(m.placed as i64)),
        ("conflicting", Some(m.conflicting as i64)),
        ("avoided_slots", Some(m.avoided_slots as i64)),
        ("teacher_gap_minutes", m.teacher_gap_minutes),
        ("student_gap_minutes", m.student_gap_minutes),
    ])
}

/// Version des règles du moteur (`klepsydrix_solver_core::RULES_VERSION`) : comparée à celle du
/// module WASM à la prise du verrou d'un calcul fait dans le navigateur.
#[pyfunction]
fn rules_version() -> &'static str {
    klepsydrix_solver_core::RULES_VERSION
}

#[pymodule]
fn klepsydrix_solver_py(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(rules_version, m)?)?;
    course_placement::register(m)?;
    classroom_assignment::register(m)?;
    Ok(())
}
