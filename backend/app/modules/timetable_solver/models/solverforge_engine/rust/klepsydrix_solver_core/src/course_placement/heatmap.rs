//! Heatmap d'un cours COURSE_PLACEMENT — pour chaque créneau, le delta de score si ce cours y
//! était placé (plan_migration_multi_solver.md §5.4). Porté ici depuis l'ancienne boucle Python
//! (`solverforge_engine/course_placement_adapter.py::_calculate_course_heatmap_solverforge`,
//! désormais supprimée) pour être réutilisé TEL QUEL par le binding PyO3 (serveur,
//! `klepsydrix_solver_py::score_course_placement_heatmap`) ET par `klepsydrix_solver_wasm`
//! (navigateur) — zéro algorithme de scoring dupliqué entre les deux chemins, même raisonnement
//! que `domain.rs::ScheduleInput`/`impl From<...> for ...` pour la construction du problème.
//!
//! **Scoring incrémental, pas `analyze()`** (plan_migration_multi_solver.md, annexe — diagnostic
//! d'un temps de réponse heatmap anormalement élevé) : `analyze()` reconstruit un `ScoreDirector`
//! JETABLE et refait une évaluation COMPLÈTE de toutes les contraintes à chaque appel — exactement
//! le défaut qui rendait l'ancienne heatmap Timefold/Java inutilisable (~16,5s, voir
//! `timefold_engine/java_heatmap_hook/README.md` §3/§6 : `SolutionManager.update()` par créneau,
//! jamais de mutation incrémentale). Son correctif d'alors (`HeatmapEvaluator.java`,
//! `beforeVariableChanged`/`afterVariableChanged`, gain x10) a un équivalent direct ici :
//! `solverforge::ScoreDirector` (la MÊME machinerie qu'`analyze()` utilise en interne, voir le code
//! généré par `#[planning_solution(constraints = ...)]` — `ScoreDirector::with_descriptor` +
//! `calculate_score()` + `constraint_match_totals()`, jamais réinventée ici) exposée directement,
//! réutilisable : UN SEUL director construit par appel (coût d'init payé une fois), `do_change(...)`
//! pour chaque créneau candidat (incrémental — ne retraite QUE le cours ciblé, pas tout le planning).
//! `constraint_match_totals()` (le détail par contrainte, nécessaire pour les "raisons") reste LUI
//! un recalcul complet à chaque appel (vérifié dans le code de `solverforge-scoring` : délègue à
//! `ConstraintSet::evaluate_each`, indépendant de l'état incrémental) — jamais appelé pour un
//! candidat au score inchangé, seulement pour ceux dont le delta est réellement négatif.

use std::collections::HashMap;

use solverforge::{ConstraintSet, HardMediumSoftScore, ScoreDirector};

use super::constraints::define_constraints;
use super::domain::Schedule;

/// `Schedule` n'a qu'UN SEUL champ `#[planning_entity_collection]` (`courses`) — `descriptor_index`
/// (`ScoreDirector::before/after_variable_changed`) vaut donc toujours 0 ; vérifié dans le code
/// généré par `solverforge-macros` (`scalar_setup.rs`, énumération des champs `#[planning_entity_
/// collection]`), pas une convention devinée.
const COURSES_DESCRIPTOR_INDEX: usize = 0;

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
    pub impact_medium: i64,
    pub impact_soft: i64,
}

#[derive(serde::Serialize)]
pub struct HeatmapEntry {
    pub timeslot_idx: usize,
    pub hard: i64,
    pub medium: i64,
    pub soft: i64,
    pub reasons: Vec<HeatmapReason>,
}

/// Applique les `overrides` sur une COPIE de `schedule` — jamais le `Schedule` d'origine, qui
/// reste la base stable réutilisée par chaque candidat de la heatmap et par le score
/// (`klepsydrix_solver_wasm::course_placement_score`). `week_type` résolu dans l'espace propre au
/// cours (`week_type_range`), même règle que `domain.rs::impl From<CourseInput> for Course`.
///
/// La place surchargée devient aussi la place « d'origine » (`original_timeslot_idx`,
/// `original_week_type_choice_idx`), comme pour le serveur, qui reconstruit le `Schedule` depuis la
/// base à chaque appel : la place enregistrée y est la place d'origine
/// (`course_placement_common.py`, `original_timeslot_id=c.timeslot_id`). Sans cela, un cours
/// déplacé compterait localement comme « dérangé » (`stability_penalty`, −1 soft) alors que le
/// serveur ne le compte pas : le score local divergerait de celui du serveur.
pub fn apply_overrides(schedule: &Schedule, overrides: &[CourseOverride]) -> Schedule {
    let mut patched = schedule.clone();
    for ov in overrides {
        if let Some(course) = patched.courses.iter_mut().find(|c| c.id == ov.course_id) {
            course.timeslot_idx = ov.timeslot_idx;
            course.original_timeslot_idx = ov.timeslot_idx;
            if let Some(week_type) = &ov.week_type {
                // Même règle que `impl From<CourseInput> for Course` : un cours à semaine unique
                // n'a pas de choix, sa variable reste `None`.
                if course.week_type_choices.len() > 1 {
                    course.week_type_choice_idx = course.week_type_range.iter().position(|r| r == week_type);
                    course.original_week_type_choice_idx = course.week_type_choice_idx;
                }
            }
        }
    }
    patched
}

/// Détail par contrainte du `director` dans son état COURANT — recalcul complet
/// (`constraint_match_totals()`, voir le commentaire de module), à n'appeler que pour les
/// candidats dont le delta de score est déjà connu comme négatif.
fn constraint_breakdown<C>(director: &ScoreDirector<Schedule, C>) -> HashMap<String, (i64, i64, i64, usize)>
where
    C: ConstraintSet<Schedule, HardMediumSoftScore>,
{
    // `fold`, PAS `.collect()` direct : `subject_default_incompatible_same_day` (constraints.rs)
    // est portée comme DEUX `IncrementalConstraint` Rust distincts partageant le MÊME `.named()`
    // — voir `score_course_placement` (klepsydrix_solver_py/src/course_placement.rs) pour
    // l'explication complète, identique ici.
    let mut breakdown: HashMap<String, (i64, i64, i64, usize)> = HashMap::new();
    for (name, _weight_multiplier, score, match_count) in director.constraint_match_totals() {
        let entry = breakdown.entry(name).or_insert((0, 0, 0, 0));
        entry.0 += score.hard();
        entry.1 += score.medium();
        entry.2 += score.soft();
        entry.3 += match_count;
    }
    breakdown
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
    let probe = apply_overrides(schedule, overrides);
    let course_idx = probe.courses.iter().position(|c| c.id == course_id);

    // Même construction que le code généré par `#[planning_solution(constraints = ...)]` pour
    // `analyze()` (`UnweightedMode`, descriptor/entity_count réels) — jamais réinventée : résultats
    // bit-à-bit identiques, voir le test différentiel `test_solverforge_heatmap_matches_timefold_
    // heatmap`, toujours vert après ce changement.
    let mut director = ScoreDirector::with_descriptor(
        probe,
        define_constraints(),
        Schedule::descriptor(),
        Schedule::entity_count,
    );
    director.calculate_score(); // init complet, UNE SEULE FOIS (pas 109 fois comme avec analyze()).

    let base_score = match course_idx {
        Some(idx) => director.do_change(COURSES_DESCRIPTOR_INDEX, idx, |s| s.courses[idx].timeslot_idx = None),
        None => director.get_score(),
    };
    let base_hard = base_score.hard();
    let base_medium = base_score.medium();
    let base_soft = base_score.soft();
    let base_breakdown = constraint_breakdown(&director);

    let timeslot_indices: Vec<usize> = director.working_solution().timeslots.iter().map(|ts| ts.index).collect();

    timeslot_indices
        .into_iter()
        .map(|timeslot_idx| {
            let cur_score = match course_idx {
                Some(idx) => director.do_change(COURSES_DESCRIPTOR_INDEX, idx, |s| {
                    s.courses[idx].timeslot_idx = Some(timeslot_idx)
                }),
                None => director.get_score(),
            };
            let delta_hard = cur_score.hard() - (base_hard + 1);
            let delta_medium = cur_score.medium() - base_medium;
            let delta_soft = cur_score.soft() - base_soft;

            let mut reasons = Vec::new();
            if delta_hard < 0 || delta_medium < 0 || delta_soft < 0 {
                // Recalcul complet (`constraint_match_totals()`) — seulement ici, pour les
                // candidats réellement en conflit, jamais pour les 109 à chaque fois.
                let cur_breakdown = constraint_breakdown(&director);
                for (name, (cur_h, cur_m, cur_s, _)) in &cur_breakdown {
                    let (base_h, base_m, base_s, _) = base_breakdown.get(name).copied().unwrap_or((0, 0, 0, 0));
                    let diff_hard = cur_h - base_h;
                    let diff_medium = cur_m - base_m;
                    let diff_soft = cur_s - base_s;
                    if diff_hard < 0 || diff_medium < 0 || diff_soft < 0 {
                        reasons.push(HeatmapReason {
                            name: name.clone(),
                            impact_hard: diff_hard,
                            impact_medium: diff_medium,
                            impact_soft: diff_soft,
                        });
                    }
                }
            }
            HeatmapEntry { timeslot_idx, hard: delta_hard, medium: delta_medium, soft: delta_soft, reasons }
        })
        .collect()
}
