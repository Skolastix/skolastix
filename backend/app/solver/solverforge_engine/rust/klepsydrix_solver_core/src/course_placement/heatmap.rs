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

/// Score `probe` (déjà construit/muté en place par l'appelant) avec le cours d'index `course_idx`
/// forcé sur `timeslot_idx` (`None` = non assigné) — PAS de clone ici : `heatmap_for_course`
/// ci-dessous réutilise LE MÊME `Schedule` pour chaque créneau candidat, en ne mutant que ce seul
/// champ entre deux appels, plutôt que de recloner un `Schedule` complet (`courses`/`preferences`/
/// `resource_constraints`/...) à chaque candidat — simplification/économie d'allocations réelle,
/// mais mesurée comme MARGINALE sur le temps total (toujours ~2,7-3,2s/108 créneaux avec ou sans
/// ce correctif, plan_migration_multi_solver.md annexe) : le coût dominant est `analyze()`
/// lui-même, un recalcul COMPLET et NON incrémental de toutes les contraintes à chaque candidat
/// (~109 appels) — pas quelque chose que ce correctif, à lui seul, peut résoudre.
fn score_with_target_timeslot(
    probe: &mut Schedule,
    course_idx: Option<usize>,
    timeslot_idx: Option<usize>,
) -> (i64, i64, HashMap<String, (i64, i64, usize)>) {
    if let Some(idx) = course_idx {
        probe.courses[idx].timeslot_idx = timeslot_idx;
    }
    let analysis = analyze(&*probe);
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
    // UN SEUL clone pour tout l'appel (overrides compris) — réutilisé/muté en place pour chaque
    // créneau candidat ci-dessous, voir le commentaire de `score_with_target_timeslot`.
    let mut probe = apply_overrides(schedule, overrides);
    let course_idx = probe.courses.iter().position(|c| c.id == course_id);
    let (base_hard, base_soft, base_breakdown) = score_with_target_timeslot(&mut probe, course_idx, None);

    // Copie légère (`usize`) des index de créneaux AVANT la boucle : emprunter `probe.timeslots`
    // tout en mutant `probe.courses` dans la même boucle violerait l'emprunt unique de Rust.
    let timeslot_indices: Vec<usize> = probe.timeslots.iter().map(|ts| ts.index).collect();

    timeslot_indices
        .into_iter()
        .map(|timeslot_idx| {
            let (cur_hard, cur_soft, cur_breakdown) =
                score_with_target_timeslot(&mut probe, course_idx, Some(timeslot_idx));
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
            HeatmapEntry { timeslot_idx, hard: delta_hard, soft: delta_soft, reasons }
        })
        .collect()
}
