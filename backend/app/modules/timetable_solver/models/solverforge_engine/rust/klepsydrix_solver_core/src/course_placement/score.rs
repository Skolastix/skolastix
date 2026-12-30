//! Score détaillé d'un emploi du temps COURSE_PLACEMENT : le total et le détail par règle —
//! partagé par le serveur (`klepsydrix_solver_py::score_course_placement`, route
//! `GET /api/timetable/score`) ET par le navigateur (`klepsydrix_solver_wasm::course_placement_score`,
//! Worker de la heatmap en mode client, architecture.md § 26.I). Un seul code pour les deux chemins :
//! le score affiché en mode client est identique, par construction, à celui du serveur (audit
//! d'architecture, BACK-1).

use std::collections::BTreeMap;

use solverforge::analyze;

use super::domain::Schedule;

/// Impact d'une règle sur le score, et son nombre de cas.
#[derive(serde::Serialize, Debug, Clone, PartialEq, Eq)]
pub struct ConstraintScore {
    pub name: String,
    pub hard: i64,
    pub medium: i64,
    pub soft: i64,
    pub count: usize,
}

/// Score total et détail par règle (toutes les règles évaluées, déclenchées ou non, triées par nom).
#[derive(serde::Serialize, Debug, Clone, PartialEq, Eq)]
pub struct ScoreDetail {
    pub hard: i64,
    pub medium: i64,
    pub soft: i64,
    pub constraints: Vec<ConstraintScore>,
}

/// Évaluation complète (`analyze()`) de `schedule`, détail agrégé par nom de règle.
///
/// Agrégation par `entry`, PAS une simple collecte : `subject_default_incompatible_same_day`
/// (constraints.rs) est portée comme DEUX `IncrementalConstraint` Rust distincts partageant le MÊME
/// `.named()` (une pénalité « de base » et une récompense d'annulation en cas de surcharge — voir son
/// commentaire). Une collecte naïve vers une table écraserait la première entrée par la seconde au
/// lieu de sommer leurs scores.
pub fn score_detail(schedule: &Schedule) -> ScoreDetail {
    let analysis = analyze(schedule);
    let mut by_name: BTreeMap<String, ConstraintScore> = BTreeMap::new();
    for c in analysis.constraints {
        let entry = by_name.entry(c.name.clone()).or_insert_with(|| ConstraintScore {
            name: c.name,
            hard: 0,
            medium: 0,
            soft: 0,
            count: 0,
        });
        entry.hard += c.score.hard();
        entry.medium += c.score.medium();
        entry.soft += c.score.soft();
        entry.count += c.match_count;
    }
    ScoreDetail {
        hard: analysis.score.hard(),
        medium: analysis.score.medium(),
        soft: analysis.score.soft(),
        constraints: by_name.into_values().collect(),
    }
}
