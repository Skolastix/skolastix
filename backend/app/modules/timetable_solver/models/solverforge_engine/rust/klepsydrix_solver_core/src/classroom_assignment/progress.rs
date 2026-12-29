//! Chiffres du suivi d'un calcul d'attribution des salles (architecture.md § 26.N) — miroir de
//! `course_placement::quality::progress_metrics`, même structure : cours à pourvoir en salle,
//! pourvus, en conflit (retirer leur salle améliore le score dur), sans salle. Pas de trous ni de
//! créneaux à éviter ici : l'emploi du temps ne bouge pas pendant ce calcul.

use solverforge::ScoreDirector;

use super::constraints::define_room_constraints;
use super::domain::Schedule;
use crate::course_placement::quality::ProgressMetrics;

const ASSIGNMENTS_DESCRIPTOR_INDEX: usize = 0;

pub fn progress_metrics(schedule: &Schedule) -> ProgressMetrics {
    let mut metrics = ProgressMetrics { to_place: schedule.assignments.len(), ..ProgressMetrics::default() };
    let placed: Vec<(usize, usize)> = schedule
        .assignments
        .iter()
        .enumerate()
        .filter_map(|(idx, a)| a.classroom_idx.map(|room| (idx, room)))
        .collect();
    metrics.placed = placed.len();

    let mut director = ScoreDirector::with_descriptor(
        schedule.clone(),
        define_room_constraints(),
        Schedule::descriptor(),
        Schedule::entity_count,
    );
    let base = director.calculate_score();
    // Une salle manquante coûte 1 point dur, toute autre règle stricte 1000 : un score dur qui ne
    // compte que les salles manquantes n'a aucun conflit à chercher.
    let unassigned = (schedule.assignments.len() - placed.len()) as i64;
    if base.hard() < -unassigned {
        for (idx, room) in placed {
            let without = director.do_change(ASSIGNMENTS_DESCRIPTOR_INDEX, idx, |s| s.assignments[idx].classroom_idx = None);
            if without.hard() > base.hard() {
                metrics.conflicting += 1;
            }
            director.do_change(ASSIGNMENTS_DESCRIPTOR_INDEX, idx, |s| s.assignments[idx].classroom_idx = Some(room));
        }
    }
    metrics
}
