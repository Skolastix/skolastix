//! Heatmap d'un cours COURSE_PLACEMENT — pour chaque créneau, le delta de score si ce cours y
//! était placé (plan_migration_multi_solver.md §5.4). Porté ici depuis l'ancienne boucle Python
//! (`solverforge_engine/course_placement_adapter.py::_calculate_course_heatmap_solverforge`,
//! désormais supprimée) pour être réutilisé TEL QUEL par le binding PyO3 (serveur,
//! `klepsydrix_solver_py::score_course_placement_heatmap`) ET par `klepsydrix_solver_wasm`
//! (navigateur) — zéro algorithme de scoring dupliqué entre les deux chemins, même raisonnement
//! que `domain.rs::ScheduleInput`/`impl From<...> for ...` pour la construction du problème.

use std::collections::HashMap;

use solverforge::analyze;

use super::domain::Schedule;

/// Édition locale pas encore reflétée dans le `Schedule` fourni (navigateur uniquement — un
/// déplacement manuel confirmé par le serveur mais pas encore re-fetché dans le cache local, voir
/// `useLocalHeatmap.ts` côté frontend). Toujours vide côté serveur, qui reconstruit `schedule` à
/// jour depuis la BDD à chaque appel (`course_placement_adapter.py::_build_course_placement_
/// problem`) — jamais besoin d'overrides sur ce chemin.
#[derive(serde::Deserialize)]
pub struct CourseOverride {
    pub course_id: usize,
    pub timeslot_idx: Option<usize>,
    pub week_type: Option<String>,
}

#[derive(serde::Serialize)]
pub struct HeatmapReason {
    pub name: String,
    pub impact_hard: i64,
    pub impact_soft: i64,
}

#[derive(serde::Serialize)]
pub struct HeatmapEntry {
    pub timeslot_idx: usize,
    pub hard: i64,
    pub soft: i64,
    pub reasons: Vec<HeatmapReason>,
}

/// Applique les `overrides` sur une COPIE de `schedule` — jamais le `Schedule` d'origine, qui
/// reste la base stable réutilisée par chaque candidat ci-dessous. `week_type` résolu dans
/// l'espace propre au cours (`week_type_range`), même règle que `domain.rs::impl From<CourseInput>
/// for Course`.
fn apply_overrides(schedule: &Schedule, overrides: &[CourseOverride]) -> Schedule {
    let mut patched = schedule.clone();
    for ov in overrides {
        if let Some(course) = patched.courses.iter_mut().find(|c| c.id == ov.course_id) {
            course.timeslot_idx = ov.timeslot_idx;
            if let Some(week_type) = &ov.week_type {
                course.week_type_choice_idx = course.week_type_range.iter().position(|r| r == week_type);
            }
        }
    }
    patched
}

/// Score `schedule` avec le cours `course_id` forcé sur `timeslot_idx` (`None` = non assigné) —
/// même mécanique que `klepsydrix_solver_py::score_course_placement`, mais appliquée à un SEUL
/// cours (clone jetable, jamais `schedule` lui-même) et répétée pour chaque créneau candidat par
/// `heatmap_for_course` ci-dessous.
fn score_with_target_timeslot(
    schedule: &Schedule,
    course_id: usize,
    timeslot_idx: Option<usize>,
) -> (i64, i64, HashMap<String, (i64, i64, usize)>) {
    let mut probe = schedule.clone();
    if let Some(course) = probe.courses.iter_mut().find(|c| c.id == course_id) {
        course.timeslot_idx = timeslot_idx;
    }
    let analysis = analyze(&probe);
    // `fold`, PAS `.collect()` direct : `subject_default_incompatible_same_day` (constraints.rs)
    // est portée comme DEUX `IncrementalConstraint` Rust distincts partageant le MÊME `.named()`
    // — voir `score_course_placement` (klepsydrix_solver_py/src/course_placement.rs) pour
    // l'explication complète, identique ici.
    let mut breakdown: HashMap<String, (i64, i64, usize)> = HashMap::new();
    for c in analysis.constraints {
        let entry = breakdown.entry(c.name).or_insert((0, 0, 0));
        entry.0 += c.score.hard();
        entry.1 += c.score.soft();
        entry.2 += c.match_count;
    }
    (analysis.score.hard(), analysis.score.soft(), breakdown)
}

/// Heatmap du cours `course_id` : pour chaque créneau de `schedule`, le delta hard/soft par
/// rapport au cours non assigné (le "+1" en hard annule la pénalité `penalize_unassigned_course`,
/// constraints.rs — mirroir exact de l'ancienne implémentation Java `HeatmapEvaluator.
/// calculateIsofunctionalHeatmap`) et le détail des contraintes responsables d'un delta négatif.
/// `week_type` n'est jamais varié pour le cours ciblé (identique à Java/à l'ancienne implémentation
/// Python) — seul `timeslot_idx` l'est.
pub fn heatmap_for_course(
    schedule: &Schedule,
    course_id: usize,
    overrides: &[CourseOverride],
) -> Vec<HeatmapEntry> {
    let base = apply_overrides(schedule, overrides);
    let (base_hard, base_soft, base_breakdown) = score_with_target_timeslot(&base, course_id, None);

    base.timeslots
        .iter()
        .map(|ts| {
            let (cur_hard, cur_soft, cur_breakdown) =
                score_with_target_timeslot(&base, course_id, Some(ts.index));
            let delta_hard = cur_hard - (base_hard + 1);
            let delta_soft = cur_soft - base_soft;

            let mut reasons = Vec::new();
            if delta_hard < 0 || delta_soft < 0 {
                for (name, (cur_h, cur_s, _)) in &cur_breakdown {
                    let (base_h, base_s, _) = base_breakdown.get(name).copied().unwrap_or((0, 0, 0));
                    let diff_hard = cur_h - base_h;
                    let diff_soft = cur_s - base_s;
                    if diff_hard < 0 || diff_soft < 0 {
                        reasons.push(HeatmapReason {
                            name: name.clone(),
                            impact_hard: diff_hard,
                            impact_soft: diff_soft,
                        });
                    }
                }
            }
            HeatmapEntry { timeslot_idx: ts.index, hard: delta_hard, soft: delta_soft, reasons }
        })
        .collect()
}
