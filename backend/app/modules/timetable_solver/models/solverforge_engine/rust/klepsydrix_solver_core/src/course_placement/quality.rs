//! Mesures de l'emploi du temps EN BASE, pour le tableau de bord (architecture.md § 28.Q) — une
//! lecture du `Schedule`, jamais une résolution.
//!
//! - `timetable_quality` : minutes de trou hebdomadaire de chaque enseignant et de chaque PROFIL
//!   d'élèves (une classe + un ensemble de parties de classe, partagé par plusieurs élèves). Le trou
//!   est calculé par `constraints::weekly_gap_minutes_of_with_half_board`, la fonction même que pénalisent les
//!   contraintes `Teacher/Division gap minimization` : jour par jour, entre le premier et le dernier
//!   cours, pire des semaines A et B. Le tableau de bord mesure donc exactement ce que le solveur
//!   cherche à réduire.
//! - `placement_issues` : les cours placés qui enfreignent une règle stricte, et lesquelles. Même
//!   machinerie incrémentale que `heatmap.rs` (un seul `ScoreDirector`) : pour chaque cours placé, on
//!   le retire et on regarde si le score hard S'AMÉLIORE — retirer un cours coûte 1 point
//!   (`penalize_unassigned_course`), toute autre règle stricte en coûte 1000 : un gain signifie que
//!   le cours participait à une violation. Le détail par contrainte (recalcul complet) n'est fait que
//!   pour ces cours-là.
//! - `progress_metrics` : les chiffres du suivi d'un calcul (architecture.md § 26.N) — cours placés,
//!   en conflit, non placés, trous moyens, cours sur un créneau à éviter —, sur une solution en
//!   cours de résolution ou sur l'état de départ.

use std::collections::HashMap;

use solverforge::{ConstraintSet, HardMediumSoftScore, ScoreDirector};

use super::constraints::{audience_gap_rows, define_constraints, teacher_gap_rows, weekly_gap_minutes_of_with_half_board, GapRow, GapRows};
use super::domain::{Course, HalfBoardWindow, Schedule, Timeslot};

const COURSES_DESCRIPTOR_INDEX: usize = 0;

/// Un profil d'élèves : tous les élèves d'une même classe qui suivent les mêmes parties de classe,
/// avec les mêmes aménagements, ont le même emploi du temps. `id` est libre (choisi par
/// l'appelant). `added_course_ids` : cours (de premier niveau) où ces élèves sont détachés ;
/// `removed_course_ids` : cours de leur structure qu'ils ne suivent pas (spec.md, « Élèves
/// détachés et aménagements d'emploi du temps »). La règle de priorité n'a pas à être appliquée
/// ici : le trou ne dépend que de la réunion des heures occupées, et un cours où l'élève est
/// détaché couvre de toute façon la plage commune.
/// `student_count` : effectif du profil, poids de la moyenne par élève de `progress_metrics`
/// (1 par défaut ; le tableau de bord pondère de son côté).
#[derive(Clone, Debug, serde::Serialize, serde::Deserialize)]
pub struct QualityProfile {
    pub id: usize,
    pub division_id: usize,
    pub class_part_ids: Vec<usize>,
    #[serde(default)]
    pub added_course_ids: Vec<usize>,
    #[serde(default)]
    pub removed_course_ids: Vec<usize>,
    #[serde(default = "one")]
    pub student_count: usize,
}

fn one() -> usize {
    1
}

#[derive(Debug, Default, serde::Serialize)]
pub struct QualityReport {
    /// (teacher_id, minutes de trou hebdomadaire) — tout enseignant qui a au moins un cours, placé
    /// ou non (un enseignant sans cours placé a un trou nul).
    pub teachers: Vec<(usize, i64)>,
    /// (profile_id, minutes de trou hebdomadaire), dans l'ordre des profils reçus.
    pub profiles: Vec<(usize, i64)>,
}

/// Un profil suit un cours qui vise sa classe entière (`division_ids`) ou l'une de ses parties de
/// classe (`class_part_ids`, qui comprend celles des groupes du cours — voir
/// `course_placement_common.py`).
pub fn profile_attends(profile: &QualityProfile, course: &Course) -> bool {
    if profile.added_course_ids.contains(&course.id) {
        return true;
    }
    if profile.removed_course_ids.contains(&course.id) {
        return false;
    }
    course.division_ids.contains(&profile.division_id)
        || course.class_part_ids.iter().any(|cp| profile.class_part_ids.contains(cp))
}

fn timeslot_of<'a>(course: &Course, timeslots: &HashMap<usize, &'a Timeslot>) -> Option<&'a Timeslot> {
    timeslots.get(&course.timeslot_idx?).copied()
}

/// Lignes d'un profil dans un cours qu'il suit : les séances de sa classe entière ou de l'une de ses
/// parties (calcul par séance, étape 1 : `Course::audience_segments`), sinon le bloc entier — en
/// particulier pour un cours où il est détaché.
fn profile_gap_rows(profile: &QualityProfile, course: &Course, ts: &Timeslot) -> GapRows {
    if profile.added_course_ids.contains(&course.id) {
        return audience_gap_rows(course, ts, |_| false);
    }
    audience_gap_rows(course, ts, |segment| {
        segment.direct_division_ids.contains(&profile.division_id)
            || segment.class_part_ids.iter().any(|cp| profile.class_part_ids.contains(cp))
    })
}

pub fn timetable_quality(schedule: &Schedule, profiles: &[QualityProfile]) -> QualityReport {
    let timeslots: HashMap<usize, &Timeslot> = schedule.timeslots.iter().map(|ts| (ts.index, ts)).collect();

    let mut teacher_rows: HashMap<usize, Vec<GapRow>> = HashMap::new();
    for course in &schedule.courses {
        for teacher_id in &course.teacher_ids {
            let rows = teacher_rows.entry(*teacher_id).or_default();
            if let Some(ts) = timeslot_of(course, &timeslots) {
                rows.extend(teacher_gap_rows(course, ts, *teacher_id).rows().cloned());
            }
        }
    }
    // Demi-pension (BR-003, note « Demi-pension ») : le repas est déduit du trou, avec les fenêtres
    // de services de l'enseignant ou de la classe du profil (vides sans service ou si dispensé).
    let teacher_windows: HashMap<usize, &Vec<HalfBoardWindow>> = schedule.teachers.iter().map(|t| (t.id, &t.half_board_windows)).collect();
    let division_windows: HashMap<usize, &Vec<HalfBoardWindow>> = schedule.divisions.iter().map(|d| (d.id, &d.half_board_windows)).collect();
    let no_window: Vec<HalfBoardWindow> = Vec::new();
    let mut teachers: Vec<(usize, i64)> = teacher_rows
        .iter()
        .map(|(id, rows)| (*id, weekly_gap_minutes_of_with_half_board(rows.iter(), teacher_windows.get(id).copied().unwrap_or(&no_window))))
        .collect();
    teachers.sort();

    let profiles = profiles
        .iter()
        .map(|profile| {
            let rows: Vec<GapRow> = schedule
                .courses
                .iter()
                .filter(|course| profile_attends(profile, course))
                .filter_map(|course| timeslot_of(course, &timeslots).map(|ts| profile_gap_rows(profile, course, ts)))
                .flat_map(|rows| rows.rows().cloned().collect::<Vec<GapRow>>())
                .collect();
            let windows = division_windows.get(&profile.division_id).copied().unwrap_or(&no_window);
            (profile.id, weekly_gap_minutes_of_with_half_board(rows.iter(), windows))
        })
        .collect();

    QualityReport { teachers, profiles }
}

#[derive(Debug, serde::Serialize)]
pub struct PlacementIssue {
    pub course_id: usize,
    /// (nom de la contrainte stricte, impact hard que retirer le cours ferait disparaître).
    pub constraints: Vec<(String, i64)>,
}

fn hard_breakdown<C>(director: &ScoreDirector<Schedule, C>) -> HashMap<String, i64>
where
    C: ConstraintSet<Schedule, HardMediumSoftScore>,
{
    let mut breakdown: HashMap<String, i64> = HashMap::new();
    for (name, _weight, score, _count) in director.constraint_match_totals() {
        *breakdown.entry(name).or_insert(0) += score.hard();
    }
    breakdown
}

pub fn placement_issues(schedule: &Schedule) -> Vec<PlacementIssue> {
    let placed: Vec<(usize, usize, usize)> = schedule
        .courses
        .iter()
        .enumerate()
        .filter_map(|(idx, course)| course.timeslot_idx.map(|ts| (idx, course.id, ts)))
        .collect();
    let mut director = ScoreDirector::with_descriptor(
        schedule.clone(),
        define_constraints(),
        Schedule::descriptor(),
        Schedule::entity_count,
    );
    let base = director.calculate_score();
    if base.hard() >= 0 {
        return Vec::new(); // aucune règle stricte enfreinte (ni cours non placé) : rien à chercher
    }
    let mut base_breakdown: Option<HashMap<String, i64>> = None;
    let mut issues = Vec::new();
    for (idx, course_id, timeslot_idx) in placed {
        let without = director.do_change(COURSES_DESCRIPTOR_INDEX, idx, |s| s.courses[idx].timeslot_idx = None);
        if without.hard() > base.hard() {
            let base_values = base_breakdown.get_or_insert_with(|| {
                // État de référence (cours remis en place) : calculé une seule fois, au premier besoin.
                director.do_change(COURSES_DESCRIPTOR_INDEX, idx, |s| s.courses[idx].timeslot_idx = Some(timeslot_idx));
                let values = hard_breakdown(&director);
                director.do_change(COURSES_DESCRIPTOR_INDEX, idx, |s| s.courses[idx].timeslot_idx = None);
                values
            }).clone();
            let mut constraints: Vec<(String, i64)> = hard_breakdown(&director)
                .into_iter()
                .filter_map(|(name, hard)| {
                    let gained = hard - base_values.get(&name).copied().unwrap_or(0);
                    (gained > 0).then_some((name, gained))
                })
                .collect();
            constraints.sort();
            issues.push(PlacementIssue { course_id, constraints });
        }
        director.do_change(COURSES_DESCRIPTOR_INDEX, idx, |s| s.courses[idx].timeslot_idx = Some(timeslot_idx));
    }
    issues
}

/// Chiffres du suivi d'un calcul (architecture.md § 26.N), sérialisés tels quels vers l'interface.
/// Les comptes de cours portent sur les cours que le calcul peut bouger (`to_place`, non épinglés) ;
/// `pinned` compte les cours figés.
#[derive(Clone, Debug, Default, PartialEq, serde::Serialize)]
pub struct ProgressMetrics {
    pub to_place: usize,
    pub pinned: usize,
    pub placed: usize,
    pub conflicting: usize,
    /// Cours placés sur un créneau qu'une ressource préfère éviter (`Resource preference undesirable`).
    pub avoided_slots: usize,
    /// Trous hebdomadaires moyens, en minutes, par enseignant (qui a au moins un cours) et par élève
    /// (moyenne des profils pondérée par leur effectif) ; `None` sans enseignant ou sans profil.
    pub teacher_gap_minutes: Option<i64>,
    pub student_gap_minutes: Option<i64>,
}

const AVOIDED_SLOT_CONSTRAINT: &str = "Resource preference undesirable";

pub fn progress_metrics(schedule: &Schedule) -> ProgressMetrics {
    let mut metrics = ProgressMetrics::default();
    let mut movable_placed: Vec<(usize, usize)> = Vec::new();
    for (idx, course) in schedule.courses.iter().enumerate() {
        if course.is_pinned {
            metrics.pinned += 1;
            continue;
        }
        metrics.to_place += 1;
        if let Some(ts) = course.timeslot_idx {
            metrics.placed += 1;
            movable_placed.push((idx, ts));
        }
    }

    let mut director = ScoreDirector::with_descriptor(
        schedule.clone(),
        define_constraints(),
        Schedule::descriptor(),
        Schedule::entity_count,
    );
    let base = director.calculate_score();
    metrics.avoided_slots = director
        .constraint_match_totals()
        .into_iter()
        .filter(|(name, _weight, _score, _count)| name == AVOIDED_SLOT_CONSTRAINT)
        .map(|(_name, _weight, _score, count)| count)
        .sum();
    // Le score dur ne compte que les cours non placés (1 point chacun, toute autre règle stricte en
    // coûte 1000) : aucun conflit possible, la recherche cours par cours est inutile.
    let unassigned = schedule.courses.iter().filter(|c| c.timeslot_idx.is_none()).count() as i64;
    if base.hard() < -unassigned {
        for (idx, timeslot_idx) in movable_placed {
            let without = director.do_change(COURSES_DESCRIPTOR_INDEX, idx, |s| s.courses[idx].timeslot_idx = None);
            if without.hard() > base.hard() {
                metrics.conflicting += 1;
            }
            director.do_change(COURSES_DESCRIPTOR_INDEX, idx, |s| s.courses[idx].timeslot_idx = Some(timeslot_idx));
        }
    }

    let report = timetable_quality(schedule, &schedule.quality_profiles);
    if !report.teachers.is_empty() {
        let total: i64 = report.teachers.iter().map(|(_id, minutes)| minutes).sum();
        metrics.teacher_gap_minutes = Some((total as f64 / report.teachers.len() as f64).round() as i64);
    }
    let weights: HashMap<usize, usize> = schedule.quality_profiles.iter().map(|p| (p.id, p.student_count)).collect();
    let students: usize = report.profiles.iter().map(|(id, _m)| weights.get(id).copied().unwrap_or(1)).sum();
    if students > 0 {
        let total: i64 = report.profiles.iter().map(|(id, minutes)| minutes * weights.get(id).copied().unwrap_or(1) as i64).sum();
        metrics.student_gap_minutes = Some((total as f64 / students as f64).round() as i64);
    }
    metrics
}

/// Profil d'élèves aménagé (spec.md, « Élèves détachés ») : un cours ajouté est suivi même hors de
/// la structure, un cours retiré ne l'est plus même s'il vise la classe.
#[cfg(test)]
mod tests {
    use super::{profile_attends, QualityProfile};
    use crate::course_placement::domain::Course;

    fn course(id: usize, division_ids: Vec<usize>) -> Course {
        Course {
            id, parent_id: None, subject_id: None, duration_minutes: 60, period_mask: 0,
            week_type_range: vec!["W".to_string()], week_type_choices: vec![0], week_type_choice_idx: Some(0),
            teacher_ids: vec![], non_teaching_staff_ids: vec![], detached_students: vec![], half_board_profile_ids: vec![], site_segments: vec![], teacher_segments: vec![], audience_segments: vec![],
            division_ids, all_division_ids: vec![], leaf_classroom_ids: vec![],
            class_part_ids: vec![], is_full_class: false, forbid_break_overlap: false,
            pedagogic_weight_total_x10: 0, original_timeslot_idx: None, is_pinned: false,
            move_penalized: false, original_week_type_choice_idx: Some(0),
            timeslot_idx: None,
        }
    }

    fn profile(added: Vec<usize>, removed: Vec<usize>) -> QualityProfile {
        QualityProfile { id: 1, division_id: 7, class_part_ids: vec![], added_course_ids: added, removed_course_ids: removed, student_count: 1 }
    }

    #[test]
    fn structure_only_without_adjustments() {
        assert!(profile_attends(&profile(vec![], vec![]), &course(1, vec![7])));
        assert!(!profile_attends(&profile(vec![], vec![]), &course(2, vec![8])));
    }

    #[test]
    fn added_course_is_attended_outside_the_structure() {
        assert!(profile_attends(&profile(vec![2], vec![]), &course(2, vec![8])));
    }

    #[test]
    fn removed_course_is_no_longer_attended() {
        assert!(!profile_attends(&profile(vec![], vec![1]), &course(1, vec![7])));
    }
}
