//! Contraintes `solverforge` miroir de `timefold_engine/constraints.py`
//! (plan_migration_multi_solver.md §2.2) — portées une à une, vérifiées par paramétrisation des
//! tests Python existants (`test_solver.py`), jamais par un nouveau test Rust écrit pour
//! reproduire un scénario Python.
//!
//! Les 4 fonctions pures ci-dessous (zéro dépendance au domaine, zéro accès DB — voir le "cas
//! particulier" du §2.2 point 2) ont été portées en premier pour valider le pipeline Rust -> PyO3
//! -> callable Python de bout en bout. `teacher_conflict`, plus bas, est la première contrainte
//! RÉELLE portée (voir `domain.rs`), écrite avec le DSL `ConstraintFactory` du vrai crate
//! `solverforge` (voir §0 "Correction majeure" — ce n'est plus un DSL maison).

/// Miroir exact de `constraints.py::weeks_overlap`.
pub fn weeks_overlap(w1: &str, w2: &str) -> bool {
    if w1 == "W" || w2 == "W" {
        return true;
    }
    w1 == w2
}

/// Miroir exact de `constraints.py::periods_overlap`.
pub fn periods_overlap(mask_a: i64, mask_b: i64) -> bool {
    if mask_a == 0 || mask_b == 0 {
        return true;
    }
    (mask_a & mask_b) != 0
}

/// Miroir de `constraints.py::hierarchy_overlap` — signature à arguments scalaires (`id`/
/// `parent_id` de chaque cours) plutôt qu'à objets `PlanningCourse` complets : `domain.rs` est
/// encore vide à ce stade du portage (voir le "cas particulier" du §2.2 point 2).
pub fn hierarchy_overlap(c1_id: i64, c1_parent_id: Option<i64>, c2_id: i64, c2_parent_id: Option<i64>) -> bool {
    if let Some(p1) = c1_parent_id {
        if p1 == c2_id {
            return false;
        }
    }
    if let Some(p2) = c2_parent_id {
        if p2 == c1_id {
            return false;
        }
    }
    if let (Some(p1), Some(p2)) = (c1_parent_id, c2_parent_id) {
        if p1 == p2 {
            return false;
        }
    }
    true
}

/// Miroir de `constraints.py::_courses_overlap_in_time` — `c1_start`/`c2_start` correspondent à
/// `course.timeslot.minutes_from_midnight` (`None` si le cours n'a pas de créneau), même
/// signature scalaire que `hierarchy_overlap` ci-dessus.
pub fn courses_overlap_in_time(c1_start: Option<i64>, c1_duration: i64, c2_start: Option<i64>, c2_duration: i64) -> bool {
    let (Some(start1), Some(start2)) = (c1_start, c2_start) else {
        return false;
    };
    let end1 = start1 + c1_duration;
    let end2 = start2 + c2_duration;
    start1 < end2 && start2 < end1
}

/// Miroir exact de `constraints.py::time_to_minutes` — pas exposé via PyO3 (contrairement aux 4
/// fonctions pures ci-dessus) : jamais appelé directement par un test Python existant, seulement
/// en interne par `teacher_late_start_limit`/`teacher_early_end_limit` plus bas.
fn time_to_minutes(time_str: &str) -> i64 {
    let mut parts = time_str.split(':');
    let hours: i64 = parts.next().unwrap_or("0").parse().unwrap_or(0);
    let minutes: i64 = parts.next().unwrap_or("0").parse().unwrap_or(0);
    hours * 60 + minutes
}

/// Miroir exact de `constraints.py::_check_teacher_overlap`.
fn check_teacher_overlap(c1_teacher_ids: &[usize], c2_teacher_ids: &[usize]) -> bool {
    c1_teacher_ids.iter().any(|t1| c2_teacher_ids.contains(t1))
}

/// Miroir exact de `constraints.py::_check_non_teaching_staff_overlap` — fonction séparée de
/// `check_teacher_overlap` ci-dessus (identique en substance) pour la même raison que côté Python :
/// mirroir 1:1 de deux fonctions distinctes du fichier source, pas de généralisation Rust-side qui
/// s'écarterait de l'original.
fn check_non_teaching_staff_overlap(c1_staff_ids: &[usize], c2_staff_ids: &[usize]) -> bool {
    c1_staff_ids.iter().any(|s1| c2_staff_ids.contains(s1))
}

/// Miroir exact de `constraints.py::_check_detached_student_overlap` : même élève détaché dans
/// les deux cours, ET périodes de ses deux lignes qui se recouvrent — la seule condition propre à
/// cette ressource (spec.md, « Élèves détachés et aménagements d'emploi du temps »).
fn check_detached_student_overlap(c1: &[DetachedStudent], c2: &[DetachedStudent]) -> bool {
    c1.iter().any(|s1| {
        c2.iter().any(|s2| s1.student_id == s2.student_id && s1.begin_day <= s2.end_day && s2.begin_day <= s1.end_day)
    })
}

/// Miroir exact de `constraints.py::_check_division_overlap` — même remarque que
/// `check_non_teaching_staff_overlap` ci-dessus (duplication délibérée, fidèle à l'original).
fn check_division_overlap(c1_division_ids: &[usize], c2_division_ids: &[usize]) -> bool {
    c1_division_ids.iter().any(|d1| c2_division_ids.contains(d1))
}

/// Miroir exact de `constraints.py::_check_leaf_classroom_overlap` — même remarque.
fn check_leaf_classroom_overlap(c1_leaf_classroom_ids: &[usize], c2_leaf_classroom_ids: &[usize]) -> bool {
    c1_leaf_classroom_ids.iter().any(|i| c2_leaf_classroom_ids.contains(i))
}

/// Miroir exact de `constraints.py::_courses_share_teacher` — duplication délibérée de
/// `check_teacher_overlap` ci-dessus (même logique, mais c'est aussi le cas de l'original Python :
/// deux fonctions distinctes, pas une seule réutilisée).
fn courses_share_teacher(c1_teacher_ids: &[usize], c2_teacher_ids: &[usize]) -> bool {
    c1_teacher_ids.iter().any(|t1| c2_teacher_ids.contains(t1))
}

/// Miroir de `constraints.py::_is_preference_violated` — PAS les objets `course`/`pref` complets,
/// signature scalaire (mêmes raisons que `hierarchy_overlap` plus haut). La branche `"Classroom"`
/// retourne toujours `false` côté Python (absorbée par `leaf_classroom_unsuited`/
/// `classroom_group_capacity`, `classroom` n'étant plus une `PlanningVariable` de ce domaine) —
/// reproduite à l'identique, pas simplifiée/omise.
fn is_preference_violated(
    resource_type: &str,
    // `i64`, PAS `usize` depuis que `Preference.resource_id` l'est (voir domain.rs) — jamais
    // négatif en pratique pour les 3 appelants de cette fonction (`resource_preference_*`),
    // seule la préférence sentinelle de `classroom_group_capacity` (jamais passée ici) l'est.
    resource_id: i64,
    course_id: usize,
    course_teacher_ids: &[usize],
    course_division_ids: &[usize],
    course_non_teaching_staff_ids: &[usize],
) -> bool {
    let resource_id = resource_id as usize;
    match resource_type {
        "Teacher" => course_teacher_ids.contains(&resource_id),
        "Classroom" => false,
        "Division" => course_division_ids.contains(&resource_id),
        "Course" => course_id == resource_id,
        "NonTeachingStaff" => course_non_teaching_staff_ids.contains(&resource_id),
        _ => false,
    }
}

/// Miroir exact de `constraints.py::_courses_share_division` — porte sur `all_division_ids`, PAS
/// `division_ids` (champ distinct, voir domain.rs).
fn courses_share_division(c1_all_division_ids: &[usize], c2_all_division_ids: &[usize]) -> bool {
    c1_all_division_ids.iter().any(|d1| c2_all_division_ids.contains(d1))
}

/// Deux cours bout à bout le même jour : l'un finit quand l'autre commence, quel que soit celui
/// qui vient en premier dans la paire. Miroir de `constraints.py::_back_to_back`. (Comparer l'écart
/// des débuts à la durée du cours de GAUCHE ne marchait que pour deux cours de même durée.)
fn back_to_back(left_start: i64, left_duration: i64, right_start: i64, right_duration: i64) -> bool {
    left_start + left_duration == right_start || right_start + right_duration == left_start
}

/// Miroir exact de `constraints.py::_courses_match_rc_divisions` — famille `subject_*`
/// (`ResourceConstraint.division_ids` vide = "toutes classes", sinon intersection avec le
/// périmètre déclaré).
fn courses_match_rc_divisions(c1: &Course, c2: &Course, rc: &ResourceConstraint) -> bool {
    if rc.division_ids.is_empty() {
        return courses_share_division(&c1.all_division_ids, &c2.all_division_ids);
    }
    c1.all_division_ids
        .iter()
        .any(|d1| rc.division_ids.contains(d1) && c2.all_division_ids.contains(d1))
}

/// Miroir de `constraints.py::_course_overlaps_break_boundary` — signature scalaire (mêmes
/// raisons que `hierarchy_overlap`/`courses_overlap_in_time` ci-dessus) ; le `course.timeslot is
/// None` du Python est géré structurellement par la jointure contre `Schedule::timeslots()` (voir
/// `course_break_overlap` plus bas), pas répété ici.
fn course_overlaps_break_boundary(
    forbid_break_overlap: bool,
    start: i64,
    duration_minutes: i64,
    morning_break_minutes: Option<i64>,
    afternoon_break_minutes: Option<i64>,
) -> bool {
    if !forbid_break_overlap {
        return false;
    }
    let end = start + duration_minutes;
    if let Some(morning) = morning_break_minutes {
        if start < morning && morning < end {
            return true;
        }
    }
    if let Some(afternoon) = afternoon_break_minutes {
        if start < afternoon && afternoon < end {
            return true;
        }
    }
    false
}

use solverforge::prelude::*;
use solverforge::stream::collector::{collect_vec, count, sum, CollectedVec};
use solverforge::stream::joiner::{equal_bi, equal_on, filtering_on};
use solverforge::stream::relational::{operator::Pair, Leaf};

use crate::course_placement::domain::{
    ClassPartLink, Course, CourseToCourseConstraint, DetachedStudent, Division, GroupDemand, Preference,
    HalfBoardDay, HalfBoardProfile, HalfBoardWindow, ResourceConstraint, Schedule, SiteResource, SiteTravel, Teacher, Timeslot,
};

/// Miroir de `constraints.py::teacher_conflict` : auto-jointure de paire unique sur `Course`
/// (`left.id < right.id`, voir `doc/quick_start/schedule.rs::two_shifts_a_day` du crate
/// `solverforge`), PUIS résolution de `timeslot_idx` en `Timeslot` réel pour chaque côté (deux
/// jointures `equal_on` contre `Schedule::timeslots()`, motif "Keyed cross join of an entity
/// source with a fact source" de `tests/planning_id_constraint_analysis/roster.rs` du crate
/// `solverforge` — la jointure clé doit se faire ici via `equal_on`/une fonction de clé sur toute
/// la "row" accumulée, car au-delà du tout premier `.join()` une closure de prédicat brute à
/// arité aplatie n'est plus supportée : seule la famille `equal`/`filtering` "_on", qui prend la
/// row entière à gauche et l'entité neuve à droite, l'est). Un cours non placé (`timeslot_idx ==
/// None`) ne matche aucun `Timeslot` à ces étapes et sort donc naturellement du flux — pas besoin
/// de filtre explicite, comme côté Python où `_courses_overlap_in_time` renvoie `False` dès qu'un
/// des deux `timeslot` est `None`.
///
/// Mêmes 6 filtres que la version Python ensuite, dans le même ordre : jour, semaine, période,
/// hiérarchie, chevauchement horaire réel, puis partage de professeur. Toujours une jointure par
/// closure brute pour l'auto-jointure initiale (pas encore de joiner indexé comme le `Joiners.
/// equal` Python sur le jour) : cette première contrainte réelle valide la CORRECTION du portage,
/// pas encore sa performance — à revoir une fois plusieurs contraintes portées (voir §2.2 point 3,
/// test différentiel bout-en-bout).
pub fn teacher_conflict() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |left: &Course, right: &Course| left.id < right.id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|left: &Course, right: &Course, left_ts: &Timeslot, right_ts: &Timeslot| {
            left_ts.day_of_week == right_ts.day_of_week
                && weeks_overlap(left.week_type(), right.week_type())
                && periods_overlap(left.period_mask, right.period_mask)
                && hierarchy_overlap(
                    left.id as i64, left.parent_id.map(|p| p as i64),
                    right.id as i64, right.parent_id.map(|p| p as i64),
                )
                && courses_overlap_in_time(
                    Some(left_ts.minutes_from_midnight), left.duration_minutes,
                    Some(right_ts.minutes_from_midnight), right.duration_minutes,
                )
                && check_teacher_overlap(&left.teacher_ids, &right.teacher_ids)
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Teacher conflict")
}

/// Miroir de `constraints.py::non_teaching_staff_conflict` — copie structurelle exacte de
/// `teacher_conflict` ci-dessus (même jointure, mêmes 6 filtres), seul le dernier filtre change
/// (`check_non_teaching_staff_overlap` au lieu de `check_teacher_overlap`) — même duplication que
/// côté Python (les deux contraintes sont déjà, dans `constraints.py`, des quasi-copier-coller
/// l'une de l'autre).
pub fn non_teaching_staff_conflict() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |left: &Course, right: &Course| left.id < right.id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|left: &Course, right: &Course, left_ts: &Timeslot, right_ts: &Timeslot| {
            left_ts.day_of_week == right_ts.day_of_week
                && weeks_overlap(left.week_type(), right.week_type())
                && periods_overlap(left.period_mask, right.period_mask)
                && hierarchy_overlap(
                    left.id as i64, left.parent_id.map(|p| p as i64),
                    right.id as i64, right.parent_id.map(|p| p as i64),
                )
                && courses_overlap_in_time(
                    Some(left_ts.minutes_from_midnight), left.duration_minutes,
                    Some(right_ts.minutes_from_midnight), right.duration_minutes,
                )
                && check_non_teaching_staff_overlap(&left.non_teaching_staff_ids, &right.non_teaching_staff_ids)
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Non-teaching staff conflict")
}

/// Miroir de `constraints.py::detached_student_conflict` — copie structurelle exacte de
/// `non_teaching_staff_conflict` ci-dessus, dernier filtre seul changé
/// (`check_detached_student_overlap`). La règle de priorité reste hors du moteur : un cours où
/// l'élève est détaché n'est jamais comparé aux cours de sa classe.
pub fn detached_student_conflict() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |left: &Course, right: &Course| left.id < right.id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|left: &Course, right: &Course, left_ts: &Timeslot, right_ts: &Timeslot| {
            left_ts.day_of_week == right_ts.day_of_week
                && weeks_overlap(left.week_type(), right.week_type())
                && periods_overlap(left.period_mask, right.period_mask)
                && hierarchy_overlap(
                    left.id as i64, left.parent_id.map(|p| p as i64),
                    right.id as i64, right.parent_id.map(|p| p as i64),
                )
                && courses_overlap_in_time(
                    Some(left_ts.minutes_from_midnight), left.duration_minutes,
                    Some(right_ts.minutes_from_midnight), right.duration_minutes,
                )
                && check_detached_student_overlap(&left.detached_students, &right.detached_students)
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Detached student conflict")
}

/// Miroir de `constraints.py::division_conflict` — copie structurelle exacte de
/// `teacher_conflict`/`non_teaching_staff_conflict` ci-dessus, dernier filtre seul changé
/// (`check_division_overlap`), nouveau champ `Course::division_ids`.
pub fn division_conflict() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |left: &Course, right: &Course| left.id < right.id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|left: &Course, right: &Course, left_ts: &Timeslot, right_ts: &Timeslot| {
            left_ts.day_of_week == right_ts.day_of_week
                && weeks_overlap(left.week_type(), right.week_type())
                && periods_overlap(left.period_mask, right.period_mask)
                && hierarchy_overlap(
                    left.id as i64, left.parent_id.map(|p| p as i64),
                    right.id as i64, right.parent_id.map(|p| p as i64),
                )
                && courses_overlap_in_time(
                    Some(left_ts.minutes_from_midnight), left.duration_minutes,
                    Some(right_ts.minutes_from_midnight), right.duration_minutes,
                )
                && check_division_overlap(&left.division_ids, &right.division_ids)
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Division conflict")
}

/// Miroir de `constraints.py::leaf_classroom_conflict` — copie structurelle exacte de
/// `teacher_conflict`/`non_teaching_staff_conflict`/`division_conflict`, dernier filtre seul
/// changé (`check_leaf_classroom_overlap`), nouveau champ `Course::leaf_classroom_ids`.
pub fn leaf_classroom_conflict() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |left: &Course, right: &Course| left.id < right.id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|left: &Course, right: &Course, left_ts: &Timeslot, right_ts: &Timeslot| {
            left_ts.day_of_week == right_ts.day_of_week
                && weeks_overlap(left.week_type(), right.week_type())
                && periods_overlap(left.period_mask, right.period_mask)
                && hierarchy_overlap(
                    left.id as i64, left.parent_id.map(|p| p as i64),
                    right.id as i64, right.parent_id.map(|p| p as i64),
                )
                && courses_overlap_in_time(
                    Some(left_ts.minutes_from_midnight), left.duration_minutes,
                    Some(right_ts.minutes_from_midnight), right.duration_minutes,
                )
                && check_leaf_classroom_overlap(&left.leaf_classroom_ids, &right.leaf_classroom_ids)
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Leaf classroom conflict")
}

/// Miroir de `constraints.py::leaf_classroom_unsuited` — jointure Course→Timeslot (`equal_bi`,
/// premier `.join()` d'une chaîne) PUIS Timeslot→Preference (`equal_on`, deuxième join : clé sur
/// la row accumulée `Pair<Leaf<Course>, Leaf<Timeslot>>`, pas sur `Course` seul). Le
/// `course.timeslot is not None` du Python est géré structurellement par la première jointure.
pub fn leaf_classroom_unsuited() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|course: &Course| !course.leaf_classroom_ids.is_empty())
        .join((
            Schedule::timeslots(),
            equal_bi(|c: &Course| c.timeslot_idx, |ts: &Timeslot| Some(ts.index)),
        ))
        .join((
            Schedule::preferences(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Timeslot>>| row.right.entity.index,
                |pref: &Leaf<'_, Preference>| pref.entity.timeslot_idx,
            ),
        ))
        .filter(|course: &Course, _ts: &Timeslot, pref: &Preference| {
            pref.resource_type == "Classroom"
                && pref.preference_level == "Unsuited"
                && weeks_overlap(course.week_type(), &pref.week_type)
                && periods_overlap(course.period_mask, pref.period_mask)
        })
        .filter(|course: &Course, _ts: &Timeslot, pref: &Preference| {
            // `pref.resource_id: i64` depuis `classroom_group_capacity` (sentinelle `-1`, voir
            // domain.rs) — jamais négatif ici (`preference_level == "Unsuited"` filtré juste
            // au-dessus exclut la ligne sentinelle), cast sans risque.
            course.leaf_classroom_ids.contains(&(pref.resource_id as usize))
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Leaf classroom unsuited")
}

/// Miroir de `constraints.py::resource_preference_hard` — même squelette de jointure que
/// `leaf_classroom_unsuited` (Course→Timeslot via `equal_bi`, puis →Preference via `equal_on`),
/// sans le filtre initial `!leaf_classroom_ids.is_empty()` (`resource_preference_hard` porte sur
/// N'IMPORTE QUELLE ressource via `is_preference_violated`, pas spécifiquement la salle). Le
/// `course.timeslot is not None` du Python est géré structurellement par la première jointure.
pub fn resource_preference_hard() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .join((
            Schedule::timeslots(),
            equal_bi(|c: &Course| c.timeslot_idx, |ts: &Timeslot| Some(ts.index)),
        ))
        .join((
            Schedule::preferences(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Timeslot>>| row.right.entity.index,
                |pref: &Leaf<'_, Preference>| pref.entity.timeslot_idx,
            ),
        ))
        .filter(|course: &Course, _ts: &Timeslot, pref: &Preference| {
            pref.preference_level == "Unsuited"
                && weeks_overlap(course.week_type(), &pref.week_type)
                && periods_overlap(course.period_mask, pref.period_mask)
        })
        .filter(|course: &Course, _ts: &Timeslot, pref: &Preference| {
            is_preference_violated(
                &pref.resource_type, pref.resource_id, course.id,
                &course.teacher_ids, &course.division_ids, &course.non_teaching_staff_ids,
            )
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Resource unavailability (strict)")
}

/// Miroir de `constraints.py::resource_preference_soft_penalty` — copie structurelle exacte de
/// `resource_preference_hard` ci-dessus, `preference_level` et poids seuls changés.
pub fn resource_preference_soft_penalty() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .join((
            Schedule::timeslots(),
            equal_bi(|c: &Course| c.timeslot_idx, |ts: &Timeslot| Some(ts.index)),
        ))
        .join((
            Schedule::preferences(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Timeslot>>| row.right.entity.index,
                |pref: &Leaf<'_, Preference>| pref.entity.timeslot_idx,
            ),
        ))
        .filter(|course: &Course, _ts: &Timeslot, pref: &Preference| {
            pref.preference_level == "Undesirable"
                && weeks_overlap(course.week_type(), &pref.week_type)
                && periods_overlap(course.period_mask, pref.period_mask)
        })
        .filter(|course: &Course, _ts: &Timeslot, pref: &Preference| {
            is_preference_violated(
                &pref.resource_type, pref.resource_id, course.id,
                &course.teacher_ids, &course.division_ids, &course.non_teaching_staff_ids,
            )
        })
        .penalize(HardMediumSoftScore::of_medium(10))
        .named("Resource preference undesirable")
}

/// Miroir de `constraints.py::resource_preference_soft_reward` — copie structurelle exacte,
/// `preference_level` et `.reward()` au lieu de `.penalize()`.
pub fn resource_preference_soft_reward() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .join((
            Schedule::timeslots(),
            equal_bi(|c: &Course| c.timeslot_idx, |ts: &Timeslot| Some(ts.index)),
        ))
        .join((
            Schedule::preferences(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Timeslot>>| row.right.entity.index,
                |pref: &Leaf<'_, Preference>| pref.entity.timeslot_idx,
            ),
        ))
        .filter(|course: &Course, _ts: &Timeslot, pref: &Preference| {
            pref.preference_level == "Preferred"
                && weeks_overlap(course.week_type(), &pref.week_type)
                && periods_overlap(course.period_mask, pref.period_mask)
        })
        .filter(|course: &Course, _ts: &Timeslot, pref: &Preference| {
            is_preference_violated(
                &pref.resource_type, pref.resource_id, course.id,
                &course.teacher_ids, &course.division_ids, &course.non_teaching_staff_ids,
            )
        })
        .reward(HardMediumSoftScore::of_medium(10))
        .named("Resource preference preferred")
}

/// Miroir de `constraints.py::stability_penalty` — unaire, `ONE_SOFT`. Le `course.timeslot is not
/// None` du Python est géré structurellement : `filter` sur `Option` directement (pas de jointure
/// nécessaire, aucun champ de `Timeslot` n'est consommé, seul l'INDEX est comparé).
pub fn stability_penalty() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|course: &Course| {
            course.original_timeslot_idx.is_some()
                && course.timeslot_idx.is_some()
                && course.original_timeslot_idx != course.timeslot_idx
        })
        .penalize(HardMediumSoftScore::ONE_SOFT)
        .named("Minimize timetable disruption")
}

/// Coût d'un déplacement de cours gelé souple, au niveau des objectifs — miroir de
/// `course_placement_common.py::SOFT_FREEZE_MOVE_PENALTY` (même valeur, même justification :
/// au-delà de tout gain d'objectif d'un seul déplacement, sous le niveau dur).
pub const SOFT_FREEZE_MOVE_PENALTY: i64 = 100_000;
/// Miroir de `course_placement_common.py::SOFT_FREEZE_UNPLACED_PENALTY` (niveau dur).
pub const SOFT_FREEZE_UNPLACED_PENALTY: i64 = 1_000_000;

/// Miroir de `constraints.py::frozen_course_unplaced` — gel souple : un cours `move_penalized` ne
/// finit jamais non placé (il part non placé, voir `PlacementScope` côté Python, et la
/// construction doit le remettre quelque part).
pub fn frozen_course_unplaced() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|course: &Course| course.move_penalized && course.timeslot_idx.is_none())
        .penalize(HardMediumSoftScore::of_hard(SOFT_FREEZE_UNPLACED_PENALTY))
        .named("Frozen course unplaced")
}

/// Miroir de `constraints.py::frozen_course_moved` — gel souple du placement d'une sélection : un
/// cours `move_penalized` qui quitte son créneau ou sa semaine d'origine coûte
/// `SOFT_FREEZE_MOVE_PENALTY` (medium). Le niveau dur domine toujours : déplacer des cours gelés
/// pour placer un cours de plus est accepté, les déplacer pour un objectif ne l'est jamais. Un
/// cours rendu non placé compte aussi comme déplacé (en plus de `penalize_unassigned_course`).
pub fn frozen_course_moved() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|course: &Course| {
            course.move_penalized
                && (course.timeslot_idx != course.original_timeslot_idx
                    || course.week_type_choice_idx != course.original_week_type_choice_idx)
        })
        .penalize(HardMediumSoftScore::of_medium(SOFT_FREEZE_MOVE_PENALTY))
        .named("Frozen course moved")
}

/// Miroir de `constraints.py::student_group_subject_variety` — auto-jointure de paire unique sur
/// `Course` (comme `teacher_conflict`), filtrée ensuite sur `subject_id` ET `day_of_week` (les
/// DEUX clés du `for_each_unique_pair(..., Joiners.equal(subject_id), Joiners.equal(day_of_week))`
/// Python, ici en filtres plutôt qu'en joiners indexés — même choix délibéré que `teacher_conflict`,
/// voir son docstring), puis "consécutif" (`abs(start1 - start2) == duration1`) et partage de
/// division (`courses_share_division`, PAS `check_division_overlap` — champ `all_division_ids`).
pub fn student_group_subject_variety() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |left: &Course, right: &Course| left.id < right.id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|left: &Course, right: &Course, left_ts: &Timeslot, right_ts: &Timeslot| {
            left.subject_id == right.subject_id
                && left_ts.day_of_week == right_ts.day_of_week
                && back_to_back(left_ts.minutes_from_midnight, left.duration_minutes, right_ts.minutes_from_midnight, right.duration_minutes)
                && courses_share_division(&left.all_division_ids, &right.all_division_ids)
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Student group subject variety")
}

/// Miroir de `constraints.py::teacher_time_efficiency` — même squelette que `teacher_conflict`
/// (auto-jointure + résolution des deux `Timeslot`), filtre "consécutif" plutôt que
/// "chevauchement", `courses_share_teacher` plutôt que `check_teacher_overlap`, et `.reward()`
/// plutôt que `.penalize()` (SolverForge : même méthode `ConstraintFactory`, voir
/// `doc/quick_start/schedule.rs`/`tests/model_sources.rs` qui utilisent déjà `.reward()`
/// ailleurs dans ce crate).
pub fn teacher_time_efficiency() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |left: &Course, right: &Course| left.id < right.id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|left: &Course, right: &Course, left_ts: &Timeslot, right_ts: &Timeslot| {
            left_ts.day_of_week == right_ts.day_of_week
                && back_to_back(left_ts.minutes_from_midnight, left.duration_minutes, right_ts.minutes_from_midnight, right.duration_minutes)
                && courses_share_teacher(&left.teacher_ids, &right.teacher_ids)
        })
        .reward(HardMediumSoftScore::ONE_MEDIUM)
        .named("Teacher time efficiency")
}

/// Miroir de `constraints.py::division_time_efficiency` — copie structurelle exacte de
/// `teacher_time_efficiency` ci-dessus, dernier filtre seul changé (`courses_share_division`,
/// champ `all_division_ids`).
pub fn division_time_efficiency() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |left: &Course, right: &Course| left.id < right.id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|left: &Course, right: &Course, left_ts: &Timeslot, right_ts: &Timeslot| {
            left_ts.day_of_week == right_ts.day_of_week
                && back_to_back(left_ts.minutes_from_midnight, left.duration_minutes, right_ts.minutes_from_midnight, right.duration_minutes)
                && courses_share_division(&left.all_division_ids, &right.all_division_ids)
        })
        .reward(HardMediumSoftScore::ONE_MEDIUM)
        .named("Division time efficiency")
}

/// Miroir de `constraints.py::course_day_overflow` — jointure unique Course→Timeslot (premier
/// `.join()` d'une chaîne, donc closure de prédicat brute possible via `equal_bi`, pas besoin de
/// `equal_on`/`Pair` ici). Le `course.timeslot is not None` du Python est géré structurellement
/// par la jointure (un cours non placé ne matche aucun `Timeslot`).
pub fn course_day_overflow() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .join((
            Schedule::timeslots(),
            equal_bi(|c: &Course| c.timeslot_idx, |ts: &Timeslot| Some(ts.index)),
        ))
        .filter(|course: &Course, ts: &Timeslot| {
            ts.minutes_from_midnight + course.duration_minutes > ts.absolute_end_of_day
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Course day overflow")
}

/// Miroir de `constraints.py::course_break_overlap` — même jointure unique que
/// `course_day_overflow` ci-dessus.
pub fn course_break_overlap() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .join((
            Schedule::timeslots(),
            equal_bi(|c: &Course| c.timeslot_idx, |ts: &Timeslot| Some(ts.index)),
        ))
        .filter(|course: &Course, ts: &Timeslot| {
            course_overlaps_break_boundary(
                course.forbid_break_overlap,
                ts.minutes_from_midnight,
                course.duration_minutes,
                ts.morning_break_minutes,
                ts.afternoon_break_minutes,
            )
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Course break overlap")
}

/// Miroir de `constraints.py::penalize_unassigned_course` (Overconstrained Planning) — `ONE_HARD`,
/// jamais bumpée (voir la note de politique de poids du fichier Python : le non-assigné doit
/// toujours rester l'option la moins coûteuse face aux autres contraintes dures, toutes à
/// `of_hard(1000)`). `for_each` inclut déjà les entités à variable de planification non assignée
/// (`timeslot_idx: None`) sans configuration particulière côté `solverforge` — vérifié sur
/// l'exemple `doc/quick_start/schedule.rs::unassigned` du crate, qui utilise le même motif
/// (`for_each` + `filter(.is_none())`) sans `for_each_including_unassigned` dédié.
pub fn penalize_unassigned_course() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|course: &Course| course.timeslot_idx.is_none())
        .penalize(HardMediumSoftScore::ONE_HARD)
        .named("Pénaliser les cours non assignés (Overconstrained Planning)")
}

/// Miroir de `constraints.py::group_link_conflict` — première contrainte de ce portage à
/// introduire un `#[problem_fact]` (`ClassPartLink`) joint à `Course` par un prédicat `filtering`
/// (PAS une égalité), plus un second `Course` joint par ÉGALITÉ sur le créneau ET par un second
/// prédicat `filtering` combinés (`.and(...)`, voir `EqualJoiner::and`/`FilteringJoiner::and` du
/// crate `solverforge` — Python compose aussi `Joiners.equal(...)`/`Joiners.filtering(...)`
/// séparément dans le même `.join()`). La clé d'égalité réplique EXACTEMENT les sentinelles
/// Python `-1`/`-2` (côté `course1`/`course2` respectivement) : un cours non placé ne doit jamais
/// matcher par coïncidence un AUTRE cours non placé (`None == None` serait vrai sur un simple
/// `Option<usize>`, mais le Python utilise délibérément deux sentinelles DIFFÉRENTES pour
/// l'exclure).
pub fn group_link_conflict() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::class_part_links())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |link: &ClassPartLink, course: &Course| {
                course.class_part_ids.contains(&link.class_part_a_id)
                    || course.class_part_ids.contains(&link.class_part_b_id)
            },
        ))
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            equal_on(
                |row: &Pair<Leaf<'_, ClassPartLink>, Leaf<'_, Course>>| {
                    row.right.entity.timeslot_idx.map(|i| i as i64).unwrap_or(-1)
                },
                |course2: &Leaf<'_, Course>| course2.entity.timeslot_idx.map(|i| i as i64).unwrap_or(-2),
            )
            .and(filtering_on(
                // row.left = ClassPartLink (le lien), row.right = course1 (premier Course déjà
                // joint) — PAS l'inverse : `course1.id < course2.id`, puis le MÊME test que le
                // premier join mais sur `course2`, reproduisant exactement
                // `course1.id < course2.id and (link.class_part_a_id in course2.class_part_ids
                // or link.class_part_b_id in course2.class_part_ids)` de constraints.py.
                |row: &Pair<Leaf<'_, ClassPartLink>, Leaf<'_, Course>>, course2: &Leaf<'_, Course>| {
                    row.right.entity.id < course2.entity.id
                        && (course2.entity.class_part_ids.contains(&row.left.entity.class_part_a_id)
                            || course2.entity.class_part_ids.contains(&row.left.entity.class_part_b_id))
                },
            )),
        ))
        .filter(|_link: &ClassPartLink, course1: &Course, course2: &Course| {
            weeks_overlap(course1.week_type(), course2.week_type())
                && periods_overlap(course1.period_mask, course2.period_mask)
                && hierarchy_overlap(
                    course1.id as i64, course1.parent_id.map(|p| p as i64),
                    course2.id as i64, course2.parent_id.map(|p| p as i64),
                )
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Group link conflict")
}

/// Miroir de `constraints.py::teacher_max_hours_per_day` — PREMIÈRE contrainte de ce portage à
/// utiliser `group_by` (voir `~/.cargo/.../solverforge-scoring-0.32.0/src/stream/group_by_quad.rs`
/// — `group_by` prend une SEULE fonction de clé à arité aplatie `Fn(&A,&B,&C,&D) -> GK`, pas deux
/// fonctions séparées comme `constraint_factory.group_by(key1_fn, key2_fn, collector)` côté
/// Python ; la clé composite `(teacher_id, day, rc.max_hours_per_day)` remplace les deux lambdas
/// Python). **Découverte de contrainte d'API** : `JoinedGroupedStream` (le type retourné par
/// `group_by`) n'expose QUE `.penalize()`/`.reward()`/`.named()` — ni `.filter()` ni `.join()`
/// après un `group_by` (vérifié en lisant `joined_grouped_stream.rs` du crate : aucune autre
/// méthode). Impossible donc de reproduire tel quel l'enchaînement Python `group_by(...).join(
/// PlanningResourceConstraint, ...).filter(...).penalize(...)` — obligé de résoudre
/// `ResourceConstraint` **avant** le `group_by` (4ᵉ entité jointe, via `filtering_on` — une seule
/// condition combinée `resource_type == "Teacher" && resource_id == teacher.id`, pas besoin de
/// `.and(equal_on(...))` ici puisque `resource_type` est une constante littérale, pas une vraie
/// clé d'égalité à indexer), et d'embarquer `max_hours_per_day` DANS la
/// clé de regroupement elle-même (tous les cours d'un même groupe partagent le même professeur,
/// donc la même `ResourceConstraint`) ; le filtre "`count > max_hours_per_day`" devient alors un
/// `match` dans la fonction de poids de `.penalize()` (qui renvoie directement le `HardMediumSoftScore`
/// — `JoinedGroupedStream::penalize` prend UNE SEULE fonction `Fn(&K, &R) -> Score`, pas un couple
/// poids-de-base/multiplicateur comme les `.penalize(base, multiplicateur)` d'un
/// `IncrementalConstraint` ordinaire) plutôt qu'un `.filter()` séparé — équivalent pour le
/// SCORE (`of_hard(0)` quand non violé), mais `match_count` (3ᵉ élément du triplet retourné par
/// `analyze()`) compte alors tous
/// les groupes (professeur, jour) ayant une `ResourceConstraint` avec `max_hours_per_day` défini,
/// PAS seulement ceux en violation — divergence connue et délibérée, documentée ici plutôt que
/// cachée, sans incidence sur les tests différentiels (qui ne lisent que `(hard, soft)`, jamais
/// le compte).
pub fn teacher_max_hours_per_day() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Teacher" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, ts: &Timeslot, rc: &ResourceConstraint| {
                (teacher.id, ts.day_of_week, rc.max_hours_per_day)
            },
            count(),
        )
        .penalize(|key: &(usize, i64, Option<i64>), count: &usize| match key.2 {
            // Miroir de `.penalize(HardMediumSoftScore.of_hard(1000), lambda ...: int((count -
            // rc.max_hours_per_day) * 10))` côté Python : le poids de base `of_hard(1000)` est
            // MULTIPLIÉ par l'entier retourné par la lambda, pas additionné — `* 1000` explicite
            // ici puisque `JoinedGroupedStream::penalize` ne prend qu'une seule fonction de poids
            // qui renvoie directement le `Score` final (voir le docstring de la fonction).
            Some(max) if (*count as i64) > max => HardMediumSoftScore::of_hard((*count as i64 - max) * 10 * 1000),
            _ => HardMediumSoftScore::of_hard(0),
        })
        .named("Teacher max hours per day")
}

/// Miroir de `constraints.py::teacher_max_hours_per_am` — même squelette que
/// `teacher_max_hours_per_day`, avec un `.filter()` supplémentaire sur `_is_morning(ts)` (inline
/// `ts.minutes_from_midnight < ts.noon_boundary_minutes`, comme le fait l'original Python — voir
/// le commentaire sur `_is_morning` dans `constraints.py` : piège JPype documenté qui force cette
/// comparaison inline plutôt qu'un appel de fonction depuis une comprehension) AVANT le group_by,
/// et `rc.max_hours_per_am` (pas `max_hours_per_day`) dans la clé de groupe/le filtre.
pub fn teacher_max_hours_per_am() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|_teacher: &Teacher, _course: &Course, ts: &Timeslot| {
            ts.minutes_from_midnight < ts.noon_boundary_minutes
        })
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Teacher" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, ts: &Timeslot, rc: &ResourceConstraint| {
                (teacher.id, ts.day_of_week, rc.max_hours_per_am)
            },
            count(),
        )
        .penalize(|key: &(usize, i64, Option<i64>), count: &usize| match key.2 {
            Some(max) if (*count as i64) > max => HardMediumSoftScore::of_hard((*count as i64 - max) * 10 * 1000),
            _ => HardMediumSoftScore::of_hard(0),
        })
        .named("Teacher max hours per morning")
}

/// Miroir de `constraints.py::teacher_max_hours_per_pm` — identique à `teacher_max_hours_per_am`
/// sauf la condition de `.filter()` inversée (`!_is_morning(ts)`) et `rc.max_hours_per_pm`.
pub fn teacher_max_hours_per_pm() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|_teacher: &Teacher, _course: &Course, ts: &Timeslot| {
            ts.minutes_from_midnight >= ts.noon_boundary_minutes
        })
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Teacher" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, ts: &Timeslot, rc: &ResourceConstraint| {
                (teacher.id, ts.day_of_week, rc.max_hours_per_pm)
            },
            count(),
        )
        .penalize(|key: &(usize, i64, Option<i64>), count: &usize| match key.2 {
            Some(max) if (*count as i64) > max => HardMediumSoftScore::of_hard((*count as i64 - max) * 10 * 1000),
            _ => HardMediumSoftScore::of_hard(0),
        })
        .named("Teacher max hours per afternoon")
}

/// Miroir de `constraints.py::teacher_only_one_half_day_per_day` — PREMIÈRE contrainte de ce
/// portage à utiliser `ConstraintCollectors.to_set()`. Le crate `solverforge` n'a pas d'équivalent
/// "set" direct (`src/stream/collector/collect_vec.rs` du crate : seul `collect_vec` existe, un
/// SAC ordonné par insertion, AUTORISANT les doublons) — mais inutile d'en écrire un : chaque
/// contrainte de cette famille ne consomme le "set" Python QUE via `any(...)` ou en re-dérivant un
/// second set Python (`{ts.day_of_week for ts in timeslots_set if ...}`), deux opérations
/// idempotentes aux doublons. `collect_vec` suffit donc à reproduire exactement le même résultat
/// qu'un vrai `to_set`, sans avoir à écrire/maintenir un collecteur dédié.
/// Python : `group_by(teacher.id, course.timeslot.day_of_week, to_set(timeslot)).filter(any(AM)
/// and any(PM)).join(ResourceConstraint, equal(...)).filter(rc.only_one_half_day_per_day).
/// penalize(of_hard(1000))`. `JoinedGroupedStream` n'exposant ni `.filter()` ni `.join()` (voir
/// `teacher_max_hours_per_day` plus haut), `ResourceConstraint` est résolu AVANT le `group_by`
/// (comme d'habitude) et les deux `.filter()` Python deviennent un seul test dans la fonction de
/// poids de `.penalize()` — qui renvoie le `Score` final directement.
/// Piège d'arité rencontré en écrivant ceci : le mapper de `collect_vec` (comme le `Collector`
/// qu'il implémente, `group_by_quad.rs::Collector<(&A,&B,&C,&D)>`) prend un SEUL tuple en
/// argument (`|(_teacher, _course, ts, rc)| ...`), contrairement à `group_by`'s propre closure de
/// clé et à `.filter()`/`.penalize()` qui prennent des arguments APLATIS un par entité — les deux
/// styles coexistent dans ce même appel.
pub fn teacher_only_one_half_day_per_day() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Teacher" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, ts: &Timeslot, _rc: &ResourceConstraint| {
                (teacher.id, ts.day_of_week)
            },
            collect_vec(|(_teacher, _course, ts, rc): (&Teacher, &Course, &Timeslot, &ResourceConstraint)| {
                (ts.minutes_from_midnight < ts.noon_boundary_minutes, rc.only_one_half_day_per_day)
            }),
        )
        .penalize(|_key: &(usize, i64), rows: &CollectedVec<(bool, bool)>| {
            let only_one_half = rows.iter().next().map(|(_, flag)| *flag).unwrap_or(false);
            if !only_one_half {
                return HardMediumSoftScore::of_hard(0);
            }
            let has_am = rows.iter().any(|(is_am, _)| *is_am);
            let has_pm = rows.iter().any(|(is_am, _)| !*is_am);
            if has_am && has_pm {
                HardMediumSoftScore::of_hard(1000)
            } else {
                HardMediumSoftScore::of_hard(0)
            }
        })
        .named("Teacher only one half day per day")
}

/// Une seule vue "semaine réelle" (voir `weekly_gap_minutes_of_with_half_board` ci-dessous) :
/// `rows` = (day_of_week, minutes_from_midnight, duration_minutes), déjà filtrés sur une seule
/// semaine. Pour chaque jour, le "trou" = temps non couvert entre le début du premier cours occupé
/// et la fin du dernier cours occupé (jamais les bords de journée), sommé sur la semaine — repas
/// déduit (spec.md BR-003, note « Demi-pension ») : parmi les services ouverts ce jour-là
/// (`windows`), entièrement libres et situés entre le premier et le dernier cours, la durée du plus
/// long est retirée du trou. Sans fenêtre (aucun service, ressource dispensée), résultat inchangé.
fn gap_minutes_for_single_week_view_with_half_board(rows: &[(i64, i64, i64)], windows: &[HalfBoardWindow]) -> i64 {
    use std::collections::HashMap;
    let mut by_day: HashMap<i64, Vec<(i64, i64)>> = HashMap::new();
    for (day, start, duration) in rows.iter() {
        by_day.entry(*day).or_default().push((*start, *start + *duration));
    }
    let mut total = 0i64;
    for (day, intervals) in by_day.iter_mut() {
        intervals.sort();
        let mut merged: Vec<(i64, i64)> = Vec::new();
        for &(start, end) in intervals.iter() {
            if let Some(last) = merged.last_mut() {
                if start <= last.1 {
                    last.1 = last.1.max(end);
                    continue;
                }
            }
            merged.push((start, end));
        }
        if let (Some(first), Some(last)) = (merged.first(), merged.last()) {
            let occupied: i64 = merged.iter().map(|(s, e)| e - s).sum();
            let gap = (last.1 - first.0) - occupied;
            let meal = windows
                .iter()
                .filter(|w| w.2 & (1i64 << day) != 0 && w.0 >= first.0 && w.1 <= last.1)
                .filter(|w| merged.iter().all(|(s, e)| *e <= w.0 || *s >= w.1))
                .map(|w| w.1 - w.0)
                .max()
                .unwrap_or(0);
            total += (gap - meal).max(0);
        }
    }
    total
}

/// Miroir de `constraints.py::_weekly_gap_minutes` — `rows` = (day_of_week, minutes_from_midnight,
/// duration_minutes, week_type) pour tous les cours occupés d'une ressource. Un cours "W" vit dans
/// les deux semaines réelles (A et B, voir `weeks_overlap`) ; un cours "A"/"B" ne vit QUE dans la
/// sienne — mélanger aveuglément les deux créerait un trou fictif (ou une fausse incitation à
/// regrouper sur le même créneau deux cours qui ne coexistent JAMAIS en réalité, piège rencontré
/// avec `test_solver_respects_week_specific_preferences` côté Python). Calcul séparé par semaine
/// réelle, puis on retient la PIRE des deux. Si rien n'alterne (tout en "W", cas courant), les deux
/// vues sont identiques — aucun changement de comportement.
fn weekly_gap_minutes_with_half_board(rows: &CollectedVec<(i64, i64, i64, String)>, windows: &[HalfBoardWindow]) -> i64 {
    weekly_gap_minutes_of_with_half_board(rows.iter(), windows)
}


/// Corps de `weekly_gap_minutes`, sur n'importe quelle suite de lignes (day_of_week,
/// minutes_from_midnight, duration_minutes, week_type) — partagé avec `quality.rs`
/// (`timetable_quality`, tableau de bord, architecture.md § 28.Q) pour qu'un trou n'ait qu'UNE
/// définition : celle que les contraintes `Teacher/Division gap minimization` pénalisent.

/// Trou hebdomadaire d'une ressource : un cours "W" vit dans les deux semaines réelles, un cours
/// "A"/"B" dans la sienne seulement ; on calcule chaque semaine séparément et on retient la pire,
/// repas déduit de chaque journée (voir `gap_minutes_for_single_week_view_with_half_board`) —
/// partagée par les contraintes de trous et par le tableau de bord (quality.rs).
pub fn weekly_gap_minutes_of_with_half_board<'a, I>(rows: I, windows: &[HalfBoardWindow]) -> i64
where
    I: IntoIterator<Item = &'a (i64, i64, i64, String)>,
{
    let rows: Vec<&'a (i64, i64, i64, String)> = rows.into_iter().collect();
    let view_a: Vec<(i64, i64, i64)> = rows.iter().copied()
        .filter(|(_, _, _, wt)| weeks_overlap(wt, "A"))
        .map(|(day, start, duration, _)| (*day, *start, *duration))
        .collect();
    let view_b: Vec<(i64, i64, i64)> = rows.iter().copied()
        .filter(|(_, _, _, wt)| weeks_overlap(wt, "B"))
        .map(|(day, start, duration, _)| (*day, *start, *duration))
        .collect();
    gap_minutes_for_single_week_view_with_half_board(&view_a, windows)
        .max(gap_minutes_for_single_week_view_with_half_board(&view_b, windows))
}

/// Miroir de `constraints.py::division_gap_minimization` — pression continue (toujours active,
/// même sous le seuil `max_gap_hours_per_week`, voir `division_gap_tolerance` plus bas) : chaque
/// minute de trou hebdomadaire coûte 1 point medium.
pub fn division_gap_minimization() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::divisions())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |division: &Division, course: &Course| course.division_ids.contains(&division.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Division>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .group_by(
            |division: &Division, _course: &Course, _ts: &Timeslot| (division.id, division.half_board_windows.clone()),
            collect_vec(|(_division, course, ts): (&Division, &Course, &Timeslot)| {
                (ts.day_of_week, ts.minutes_from_midnight, course.duration_minutes, course.week_type().to_string())
            }),
        )
        .penalize(|key: &(usize, Vec<HalfBoardWindow>), rows: &CollectedVec<(i64, i64, i64, String)>| {
            HardMediumSoftScore::of_medium(weekly_gap_minutes_with_half_board(rows, &key.1))
        })
        .named("Division gap minimization")
}

/// Miroir de `constraints.py::division_gap_tolerance` — pénalité renforcée, uniquement sur la part
/// du trou hebdomadaire qui dépasse `max_gap_hours_per_week` (en heures) de cette division. `rc`
/// résolu AVANT le `group_by` (même contrainte d'API que `division_max_hours_per_day` ci-dessus),
/// donc `max_gap_hours_per_week` embarqué dans la clé de regroupement.
pub fn division_gap_tolerance() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::divisions())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |division: &Division, course: &Course| course.division_ids.contains(&division.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Division>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Division>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Division" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |division: &Division, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (division.id, rc.max_gap_hours_per_week, division.half_board_windows.clone())
            },
            collect_vec(|(_division, course, ts, _rc): (&Division, &Course, &Timeslot, &ResourceConstraint)| {
                (ts.day_of_week, ts.minutes_from_midnight, course.duration_minutes, course.week_type().to_string())
            }),
        )
        .penalize(|key: &(usize, i64, Vec<HalfBoardWindow>), rows: &CollectedVec<(i64, i64, i64, String)>| {
            let excess = weekly_gap_minutes_with_half_board(rows, &key.2) - key.1 * 60;
            if excess > 0 {
                HardMediumSoftScore::of_medium(excess * 10)
            } else {
                HardMediumSoftScore::of_medium(0)
            }
        })
        .named("Division gap tolerance")
}

/// Miroir de `constraints.py::teacher_gap_minimization` — même squelette que
/// `division_gap_minimization`, `Division`/`division_ids` remplacés par `Teacher`/`teacher_ids`.
pub fn teacher_gap_minimization() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, _ts: &Timeslot| (teacher.id, teacher.half_board_windows.clone()),
            collect_vec(|(_teacher, course, ts): (&Teacher, &Course, &Timeslot)| {
                (ts.day_of_week, ts.minutes_from_midnight, course.duration_minutes, course.week_type().to_string())
            }),
        )
        .penalize(|key: &(usize, Vec<HalfBoardWindow>), rows: &CollectedVec<(i64, i64, i64, String)>| {
            HardMediumSoftScore::of_medium(weekly_gap_minutes_with_half_board(rows, &key.1))
        })
        .named("Teacher gap minimization")
}

/// Miroir de `constraints.py::teacher_gap_tolerance` — même squelette que
/// `division_gap_tolerance`, `Division`/`division_ids` remplacés par `Teacher`/`teacher_ids`.
pub fn teacher_gap_tolerance() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Teacher" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (teacher.id, rc.max_gap_hours_per_week, teacher.half_board_windows.clone())
            },
            collect_vec(|(_teacher, course, ts, _rc): (&Teacher, &Course, &Timeslot, &ResourceConstraint)| {
                (ts.day_of_week, ts.minutes_from_midnight, course.duration_minutes, course.week_type().to_string())
            }),
        )
        .penalize(|key: &(usize, i64, Vec<HalfBoardWindow>), rows: &CollectedVec<(i64, i64, i64, String)>| {
            let excess = weekly_gap_minutes_with_half_board(rows, &key.2) - key.1 * 60;
            if excess > 0 {
                HardMediumSoftScore::of_medium(excess * 10)
            } else {
                HardMediumSoftScore::of_medium(0)
            }
        })
        .named("Teacher gap tolerance")
}

/// Minutes d'une plage `[start, end)` couvertes par des cours (intervalles fusionnés).
fn occupied_minutes_in(intervals: &[(i64, i64)], start: i64, end: i64) -> i64 {
    let mut clipped: Vec<(i64, i64)> = intervals
        .iter()
        .map(|(s, e)| ((*s).max(start), (*e).min(end)))
        .filter(|(s, e)| s < e)
        .collect();
    clipped.sort();
    let mut total = 0;
    let mut cursor = i64::MIN;
    for (s, e) in clipped {
        let from = s.max(cursor);
        if e > from {
            total += e - from;
        }
        cursor = cursor.max(e);
    }
    total
}

/// Pénalité de la règle 1 de la demi-pension (spec.md BR-006) pour UNE ressource — un enseignant
/// ou un profil d'élèves —, en points hard. `rows` : ses cours placés, `(jour, début, durée,
/// semaine, masque de périodes)`. Pour chaque jour qui a au moins un service la concernant
/// (`windows`, `(début, fin, masque des jours)`), et pour chaque tranche de calendrier et chaque
/// semaine réelle (A, B), on mesure le temps occupé dans chaque service et on retient le service le
/// moins occupé ; on garde la pire tranche et la pire semaine, arrondies au pas horaire supérieur :
/// 1000 points par pas occupé. Somme sur les jours. Sans fenêtre (aucun service, ressource
/// dispensée), zéro.
pub fn half_board_penalty(rows: &[(i64, i64, i64, String, i64)], windows: &[HalfBoardWindow], step_minutes: i64) -> i64 {
    if windows.is_empty() || rows.is_empty() {
        return 0;
    }
    let step = step_minutes.max(1);
    // Tranches de calendrier : les bits portés par les cours (un masque nul vaut toute l'année).
    let mut bits: Vec<i64> = Vec::new();
    for row in rows {
        let mask = row.4;
        if mask != 0 {
            for b in 0..63 {
                if mask & (1i64 << b) != 0 && !bits.contains(&b) {
                    bits.push(b);
                }
            }
        }
    }
    let slices: Vec<Option<i64>> = if bits.is_empty() { vec![None] } else { bits.into_iter().map(Some).collect() };
    let mut total = 0;
    for day in 1..=7i64 {
        let day_windows: Vec<&HalfBoardWindow> = windows.iter().filter(|w| w.2 & (1i64 << day) != 0).collect();
        if day_windows.is_empty() {
            continue;
        }
        let mut worst = 0;
        for week in ["A", "B"] {
            for slice in &slices {
                let present: Vec<(i64, i64)> = rows
                    .iter()
                    .filter(|r| r.0 == day && weeks_overlap(&r.3, week))
                    .filter(|r| slice.map_or(true, |b| r.4 == 0 || r.4 & (1i64 << b) != 0))
                    .map(|r| (r.1, r.1 + r.2))
                    .collect();
                let least = day_windows.iter().map(|w| occupied_minutes_in(&present, w.0, w.1)).min().unwrap_or(0);
                worst = worst.max(least);
            }
        }
        total += ((worst + step - 1) / step) * 1000;
    }
    total
}

/// Demi-pension, règle 1, pour les classes (spec.md BR-006, nom technique `division_half_board`) :
/// chaque profil d'élèves (la classe entière ou un groupe d'élèves qui suivent les mêmes cours)
/// doit avoir, chaque jour, un service libre. Miroir de `constraints.py::division_half_board`.
pub fn division_half_board() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::half_board_profiles())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |profile: &HalfBoardProfile, course: &Course| course.half_board_profile_ids.contains(&profile.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, HalfBoardProfile>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .group_by(
            |profile: &HalfBoardProfile, _course: &Course, _ts: &Timeslot| {
                (profile.id, profile.half_board_windows.clone(), profile.half_board_step_minutes)
            },
            collect_vec(|(_profile, course, ts): (&HalfBoardProfile, &Course, &Timeslot)| {
                (ts.day_of_week, ts.minutes_from_midnight, course.duration_minutes, course.week_type().to_string(), course.period_mask)
            }),
        )
        .penalize(|key: &(usize, Vec<HalfBoardWindow>, i64), rows: &CollectedVec<(i64, i64, i64, String, i64)>| {
            let rows: Vec<(i64, i64, i64, String, i64)> = rows.iter().cloned().collect();
            HardMediumSoftScore::of_hard(half_board_penalty(&rows, &key.1, key.2))
        })
        .named("Division half board")
}

/// Demi-pension, règle 1, pour les enseignants (nom technique `teacher_half_board`) : même règle,
/// sur les cours de l'enseignant et les services qui accueillent les enseignants. Miroir de
/// `constraints.py::teacher_half_board`.
pub fn teacher_half_board() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| !teacher.half_board_windows.is_empty() && course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, _ts: &Timeslot| {
                (teacher.id, teacher.half_board_windows.clone(), teacher.half_board_step_minutes)
            },
            collect_vec(|(_teacher, course, ts): (&Teacher, &Course, &Timeslot)| {
                (ts.day_of_week, ts.minutes_from_midnight, course.duration_minutes, course.week_type().to_string(), course.period_mask)
            }),
        )
        .penalize(|key: &(usize, Vec<HalfBoardWindow>, i64), rows: &CollectedVec<(i64, i64, i64, String, i64)>| {
            let rows: Vec<(i64, i64, i64, String, i64)> = rows.iter().cloned().collect();
            HardMediumSoftScore::of_hard(half_board_penalty(&rows, &key.1, key.2))
        })
        .named("Teacher half board")
}

/// Ligne de cours collectée pour une ressource de site : `(jour, début du cours, segments de la
/// ressource dans ce cours (décalage, durée, site ou -1), semaine, masque de périodes)`.
pub type SiteRow = (i64, i64, Vec<(i64, i64, i64)>, String, i64);

/// Ligne de trajet entre deux sites, dans un sens ou dans l'autre ; sans ligne : durée nulle,
/// changement permis à tout moment (spec.md BR-007, règle 1).
fn site_travel_between(travels: &[SiteTravel], x: i64, y: i64) -> (i64, bool) {
    let (a, b) = (x.min(y), x.max(y));
    travels.iter().find(|t| t.0 == a && t.1 == b).map(|t| (t.2, t.3)).unwrap_or((0, false))
}

/// Règle 1 de BR-007 pour UNE journée réelle d'une ressource (un jour, une semaine, une tranche) :
/// `sessions` = (début, fin, site). Un cours C2 suit C1 quand il commence à la fin de C1 ou après,
/// et qu'aucun autre cours ne commence entre la fin de C1 et le début de C2 (plusieurs C2 possibles
/// s'ils commencent ensemble). Retourne (points de délai, points de moment, changements de site).
fn site_chain_day(sessions: &[(i64, i64, i64)], travels: &[SiteTravel], pauses: &[i64], step: i64) -> (i64, i64, i64) {
    let (mut delay, mut moment, mut changes) = (0, 0, 0);
    for c1 in sessions {
        let next_start = sessions.iter().filter(|s| s.0 >= c1.1).map(|s| s.0).min();
        let Some(next_start) = next_start else { continue };
        for c2 in sessions.iter().filter(|s| s.0 == next_start) {
            if c1.2 < 0 || c2.2 < 0 || c1.2 == c2.2 {
                continue;
            }
            changes += 1;
            let (duration, breaks_only) = site_travel_between(travels, c1.2, c2.2);
            let gap = c2.0 - c1.1;
            if gap < duration {
                delay += ((duration - gap + step - 1) / step) * 1000;
            }
            if breaks_only && !pauses.iter().any(|p| c1.1 <= *p && *p <= c2.0) {
                moment += 1000;
            }
        }
    }
    (delay, moment, changes)
}

/// Règle 1 de BR-007 (délai de trajet et moment du changement) pour UNE ressource, en points hard :
/// `(délai, moment)`. Pour chaque jour, chaque semaine réelle (A, B) et chaque tranche de calendrier,
/// les cours présents sont enchaînés (`site_chain_day`) ; on retient la pire semaine et la pire
/// tranche du jour, puis on additionne sur les jours. Délai : 1000 points par pas horaire manquant,
/// arrondi au pas supérieur ; moment : 1000 points par changement hors pause. Miroir de
/// `_site_chain_penalties` (timefold_engine/constraints.py).
pub fn site_chain_penalties(rows: &[SiteRow], travels: &[SiteTravel], pauses: &[i64], step_minutes: i64) -> (i64, i64) {
    if rows.is_empty() {
        return (0, 0);
    }
    let step = step_minutes.max(1);
    let mut bits: Vec<i64> = Vec::new();
    for row in rows {
        if row.4 != 0 {
            for b in 0..63 {
                if row.4 & (1i64 << b) != 0 && !bits.contains(&b) {
                    bits.push(b);
                }
            }
        }
    }
    let slices: Vec<Option<i64>> = if bits.is_empty() { vec![None] } else { bits.into_iter().map(Some).collect() };
    let (mut total_delay, mut total_moment) = (0, 0);
    for day in 1..=7i64 {
        if !rows.iter().any(|r| r.0 == day) {
            continue;
        }
        let (mut worst_delay, mut worst_moment) = (0, 0);
        for week in ["A", "B"] {
            for slice in &slices {
                let sessions: Vec<(i64, i64, i64)> = rows
                    .iter()
                    .filter(|r| r.0 == day && weeks_overlap(&r.3, week))
                    .filter(|r| slice.map_or(true, |b| r.4 == 0 || r.4 & (1i64 << b) != 0))
                    .flat_map(|r| r.2.iter().map(move |s| (r.1 + s.0, r.1 + s.0 + s.1, s.2)))
                    .collect();
                let (delay, moment, _) = site_chain_day(&sessions, travels, pauses, step);
                worst_delay = worst_delay.max(delay);
                worst_moment = worst_moment.max(moment);
            }
        }
        total_delay += worst_delay;
        total_moment += worst_moment;
    }
    (total_delay, total_moment)
}

/// Règle 2 de BR-007 (nombre de changements de site) pour UNE ressource, en points hard. Pour
/// chaque semaine réelle (A, B) et chaque tranche de calendrier, on compte les changements de site
/// de chaque jour (`site_chain_day`). Maximum par jour : pour chaque jour, le pire dépassement
/// (semaine, tranche), additionné sur les jours ; maximum par semaine : le pire dépassement du total
/// de la semaine. 1000 points par changement au-delà. Sans maximum, zéro. Miroir de
/// `_site_max_changes_penalty` (timefold_engine/constraints.py).
pub fn site_max_changes_penalty(rows: &[SiteRow], max_per_day: Option<i64>, max_per_week: Option<i64>) -> i64 {
    if rows.is_empty() || (max_per_day.is_none() && max_per_week.is_none()) {
        return 0;
    }
    let mut bits: Vec<i64> = Vec::new();
    for row in rows {
        if row.4 != 0 {
            for b in 0..63 {
                if row.4 & (1i64 << b) != 0 && !bits.contains(&b) {
                    bits.push(b);
                }
            }
        }
    }
    let slices: Vec<Option<i64>> = if bits.is_empty() { vec![None] } else { bits.into_iter().map(Some).collect() };
    let mut worst_by_day = [0i64; 8];
    let mut worst_week = 0i64;
    for week in ["A", "B"] {
        for slice in &slices {
            let mut week_total = 0;
            for day in 1..=7i64 {
                let sessions: Vec<(i64, i64, i64)> = rows
                    .iter()
                    .filter(|r| r.0 == day && weeks_overlap(&r.3, week))
                    .filter(|r| slice.map_or(true, |b| r.4 == 0 || r.4 & (1i64 << b) != 0))
                    .flat_map(|r| r.2.iter().map(move |s| (r.1 + s.0, r.1 + s.0 + s.1, s.2)))
                    .collect();
                let (_, _, changes) = site_chain_day(&sessions, &[], &[], 1);
                week_total += changes;
                if let Some(max) = max_per_day {
                    worst_by_day[day as usize] = worst_by_day[day as usize].max(changes - max);
                }
            }
            if let Some(max) = max_per_week {
                worst_week = worst_week.max(week_total - max);
            }
        }
    }
    (worst_by_day.iter().sum::<i64>() + worst_week) * 1000
}

/// Lignes de cours d'une ressource de site : seuls ses segments dans le cours.
fn site_rows_of(resource: &SiteResource, course: &Course, ts: &Timeslot) -> SiteRow {
    let segments = course.site_segments.iter().filter(|s| s.0 == resource.id).map(|s| (s.1, s.2, s.3)).collect();
    (ts.day_of_week, ts.minutes_from_midnight, segments, course.week_type().to_string(), course.period_mask)
}

/// Sites distants, règle 1, délai (spec.md BR-007, nom technique `site_travel_time`) : entre deux
/// cours qui se suivent sur deux sites, au moins le temps de trajet. Miroir de
/// `constraints.py::site_travel_time`.
pub fn site_travel_time() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::site_resources())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |resource: &SiteResource, course: &Course| course.site_segments.iter().any(|s| s.0 == resource.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, SiteResource>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .group_by(
            |resource: &SiteResource, _course: &Course, _ts: &Timeslot| {
                (resource.id, resource.travels.clone(), resource.pauses.clone(), resource.step_minutes)
            },
            collect_vec(|(resource, course, ts): (&SiteResource, &Course, &Timeslot)| site_rows_of(resource, course, ts)),
        )
        .penalize(|key: &(usize, Vec<SiteTravel>, Vec<i64>, i64), rows: &CollectedVec<SiteRow>| {
            let rows: Vec<SiteRow> = rows.iter().cloned().collect();
            HardMediumSoftScore::of_hard(site_chain_penalties(&rows, &key.1, &key.2, key.3).0)
        })
        .named("Site travel time")
}

/// Sites distants, règle 1, moment (nom technique `site_change_moment`) : un changement de site
/// permis « aux pauses » seulement exige qu'une pause tombe entre les deux cours. Miroir de
/// `constraints.py::site_change_moment`.
pub fn site_change_moment() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::site_resources())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |resource: &SiteResource, course: &Course| {
                resource.travels.iter().any(|t| t.3) && course.site_segments.iter().any(|s| s.0 == resource.id)
            },
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, SiteResource>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .group_by(
            |resource: &SiteResource, _course: &Course, _ts: &Timeslot| {
                (resource.id, resource.travels.clone(), resource.pauses.clone(), resource.step_minutes)
            },
            collect_vec(|(resource, course, ts): (&SiteResource, &Course, &Timeslot)| site_rows_of(resource, course, ts)),
        )
        .penalize(|key: &(usize, Vec<SiteTravel>, Vec<i64>, i64), rows: &CollectedVec<SiteRow>| {
            let rows: Vec<SiteRow> = rows.iter().cloned().collect();
            HardMediumSoftScore::of_hard(site_chain_penalties(&rows, &key.1, &key.2, key.3).1)
        })
        .named("Site change moment")
}

/// Sites distants, règle 2 (spec.md BR-007, nom technique `site_max_changes`) : le nombre de
/// changements de site d'une ressource ne dépasse ni son maximum par jour, ni son maximum par
/// semaine. Miroir de `constraints.py::site_max_changes`.
pub fn site_max_changes() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::site_resources())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |resource: &SiteResource, course: &Course| {
                (resource.max_changes_per_day.is_some() || resource.max_changes_per_week.is_some())
                    && course.site_segments.iter().any(|s| s.0 == resource.id)
            },
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, SiteResource>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .group_by(
            |resource: &SiteResource, _course: &Course, _ts: &Timeslot| {
                (resource.id, resource.max_changes_per_day, resource.max_changes_per_week)
            },
            collect_vec(|(resource, course, ts): (&SiteResource, &Course, &Timeslot)| site_rows_of(resource, course, ts)),
        )
        .penalize(|key: &(usize, Option<i64>, Option<i64>), rows: &CollectedVec<SiteRow>| {
            let rows: Vec<SiteRow> = rows.iter().cloned().collect();
            HardMediumSoftScore::of_hard(site_max_changes_penalty(&rows, key.1, key.2))
        })
        .named("Site max changes")
}

/// Élèves qui ne trouvent pas de place, pour une semaine et une tranche données : répartition
/// exacte des unités (profils) entre les services où elles sont libres, sans dépasser les
/// capacités. Flot maximal d'un graphe biparti (unités → services) aux arêtes centrales infinies :
/// par le théorème flot maximal / coupe minimale, il vaut le minimum, sur les ensembles X de
/// services, de « capacité de X + places des unités qui ont un service libre hors de X ». Avec
/// quelques services par jour, on énumère les 2^K ensembles (K limité à 16). Une unité sans aucun
/// service libre n'est pas comptée : c'est le rôle de la règle 1.
fn half_board_unplaced(units: &[(i64, u32)], capacities: &[i64]) -> i64 {
    let k = capacities.len().min(16);
    let total: i64 = units.iter().filter(|(_, free)| *free != 0).map(|(seats, _)| *seats).sum();
    let mut best = total;
    for subset in 0u32..(1u32 << k) {
        let mut cut = 0i64;
        for (i, cap) in capacities.iter().enumerate().take(k) {
            if subset & (1u32 << i) != 0 {
                cut += if *cap < 0 { i64::MAX / 4 } else { *cap };
            }
        }
        for (seats, free) in units {
            if *free != 0 && free & !subset != 0 {
                cut += seats;
            }
        }
        best = best.min(cut);
    }
    total - best
}

/// Unités (places, masque des services libres) de chaque semaine réelle et de chaque tranche de
/// calendrier d'UN jour, communes à la règle 2 et à l'équilibrage : `rows` = (profils du cours,
/// début, durée, semaine, masque de périodes) des cours placés ce jour-là ; `windows` = services du
/// jour `(début, fin, capacité ou -1)` ; `seats` = places des profils ce jour-là.
fn half_board_day_units(rows: &[(Vec<usize>, i64, i64, String, i64)], windows: &[(i64, i64, i64)], seats: &[(usize, i64)]) -> Vec<Vec<(i64, u32)>> {
    let mut bits: Vec<i64> = Vec::new();
    for row in rows {
        if row.4 != 0 {
            for b in 0..63 {
                if row.4 & (1i64 << b) != 0 && !bits.contains(&b) {
                    bits.push(b);
                }
            }
        }
    }
    let slices: Vec<Option<i64>> = if bits.is_empty() { vec![None] } else { bits.into_iter().map(Some).collect() };
    let mut all = Vec::new();
    for week in ["A", "B"] {
        for slice in &slices {
            let present: Vec<&(Vec<usize>, i64, i64, String, i64)> = rows
                .iter()
                .filter(|r| weeks_overlap(&r.3, week))
                .filter(|r| slice.map_or(true, |b| r.4 == 0 || r.4 & (1i64 << b) != 0))
                .collect();
            let units: Vec<(i64, u32)> = seats
                .iter()
                .map(|(profile_id, n)| {
                    let mut free = 0u32;
                    for (i, w) in windows.iter().enumerate().take(16) {
                        let busy = present
                            .iter()
                            .any(|r| r.0.contains(profile_id) && r.1 < w.1 && w.0 < r.1 + r.2);
                        if !busy {
                            free |= 1u32 << i;
                        }
                    }
                    (*n, free)
                })
                .collect();
            all.push(units);
        }
    }
    all
}

/// Pénalité de la règle 2 de la demi-pension (spec.md BR-006, capacité) pour UN jour, en points
/// hard (voir `half_board_day_units` pour les arguments). Pour chaque semaine réelle et chaque
/// tranche de calendrier, on répartit les profils entre les services où ils sont libres
/// (`half_board_unplaced`) ; on garde la pire, 1000 points par élève sans place. Sans capacité
/// limitée, zéro.
pub fn half_board_capacity_penalty(rows: &[(Vec<usize>, i64, i64, String, i64)], windows: &[(i64, i64, i64)], seats: &[(usize, i64)]) -> i64 {
    if windows.iter().all(|w| w.2 < 0) || seats.is_empty() {
        return 0;
    }
    let capacities: Vec<i64> = windows.iter().map(|w| w.2).collect();
    let worst = half_board_day_units(rows, windows, seats)
        .iter()
        .map(|units| half_board_unplaced(units, &capacities))
        .max()
        .unwrap_or(0);
    worst * 1000
}

/// Plus petite charge maximale `c` d'un service telle que plafonner chaque service à `c` (sans
/// dépasser sa capacité) ne laisse pas plus d'élèves sans place que la règle 2 seule : la charge du
/// service le plus rempli dans la répartition la plus égale possible. Recherche dichotomique sur
/// `half_board_unplaced`, entre `low` et le total des places.
fn half_board_min_max_load(units: &[(i64, u32)], capacities: &[i64], low: i64) -> i64 {
    let total: i64 = units.iter().filter(|(_, free)| *free != 0).map(|(seats, _)| *seats).sum();
    let base = half_board_unplaced(units, capacities);
    let capped = |c: i64| -> Vec<i64> { capacities.iter().map(|cap| if *cap < 0 { c } else { (*cap).min(c) }).collect() };
    let (mut lo, mut hi) = (low.min(total), total);
    while lo < hi {
        let mid = lo + (hi - lo) / 2;
        if half_board_unplaced(units, &capped(mid)) <= base {
            hi = mid;
        } else {
            lo = mid + 1;
        }
    }
    lo
}

/// Écart à l'équilibre d'UNE semaine et d'une tranche : charge maximale atteignable avec les
/// services libres de chacun, moins celle qu'on atteindrait si tous les élèves étaient libres à
/// tous les services (l'équilibre idéal compte tenu des capacités). Jamais négatif.
fn half_board_balance_excess(units: &[(i64, u32)], capacities: &[i64]) -> i64 {
    let k = capacities.len().min(16);
    let total: i64 = units.iter().filter(|(_, free)| *free != 0).map(|(seats, _)| *seats).sum();
    if k < 2 || total == 0 {
        return 0;
    }
    let all_free = (1u32 << k) - 1;
    let ideal_units: Vec<(i64, u32)> = units.iter().map(|(seats, free)| (*seats, if *free != 0 { all_free } else { 0 })).collect();
    let even = (total + k as i64 - 1) / k as i64;
    let ideal = half_board_min_max_load(&ideal_units, capacities, even);
    let reached = half_board_min_max_load(units, capacities, even);
    (reached - ideal).max(0)
}

/// Poids de l'équilibrage des services, en points medium par élève au-delà de l'équilibre : une
/// classe de 30 entièrement mal placée coûte à peu près une heure de trou.
pub const HALF_BOARD_BALANCE_WEIGHT: i64 = 2;

/// Pénalité de l'équilibrage des services (spec.md BR-006, paramètre HALF_BOARD_BALANCE) pour UN
/// jour, en points medium : pour chaque semaine réelle et chaque tranche, l'écart à l'équilibre
/// (`half_board_balance_excess`) ; on garde le pire, `HALF_BOARD_BALANCE_WEIGHT` points par élève.
pub fn half_board_balance_penalty(rows: &[(Vec<usize>, i64, i64, String, i64)], windows: &[(i64, i64, i64)], seats: &[(usize, i64)]) -> i64 {
    if windows.len() < 2 || seats.is_empty() {
        return 0;
    }
    let capacities: Vec<i64> = windows.iter().map(|w| w.2).collect();
    let worst = half_board_day_units(rows, windows, seats)
        .iter()
        .map(|units| half_board_balance_excess(units, &capacities))
        .max()
        .unwrap_or(0);
    worst * HALF_BOARD_BALANCE_WEIGHT
}

/// Demi-pension, règle 2 (spec.md BR-006, nom technique `half_board_capacity`) : chaque jour, les
/// élèves qui déjeunent doivent pouvoir se répartir entre les services sans dépasser les places.
/// Regroupée PAR JOUR : un déplacement ne recalcule que la journée quittée et la journée d'arrivée.
/// Miroir de `constraints.py::half_board_capacity`.
pub fn half_board_capacity() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::half_board_days())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |_day: &HalfBoardDay, course: &Course| !course.half_board_profile_ids.is_empty(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, HalfBoardDay>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|day: &HalfBoardDay, _course: &Course, ts: &Timeslot| ts.day_of_week == day.day)
        .group_by(
            |day: &HalfBoardDay, _course: &Course, _ts: &Timeslot| (day.day, day.windows.clone(), day.seats.clone()),
            collect_vec(|(_day, course, ts): (&HalfBoardDay, &Course, &Timeslot)| {
                (course.half_board_profile_ids.clone(), ts.minutes_from_midnight, course.duration_minutes, course.week_type().to_string(), course.period_mask)
            }),
        )
        .penalize(|key: &(i64, Vec<(i64, i64, i64)>, Vec<(usize, i64)>), rows: &CollectedVec<(Vec<usize>, i64, i64, String, i64)>| {
            let rows: Vec<(Vec<usize>, i64, i64, String, i64)> = rows.iter().cloned().collect();
            HardMediumSoftScore::of_hard(half_board_capacity_penalty(&rows, &key.1, &key.2))
        })
        .named("Half board capacity")
}

/// Demi-pension, équilibrage des services (spec.md BR-006, paramètre HALF_BOARD_BALANCE, nom
/// technique `half_board_balance`) : préférence souple, chaque jour, pour une répartition des élèves
/// aussi égale que possible entre les services. Même flux que `half_board_capacity`, limité aux
/// jours où l'équilibrage est activé. Miroir de `constraints.py::half_board_balance`.
pub fn half_board_balance() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::half_board_days())
        .filter(|day: &HalfBoardDay| day.balance)
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |_day: &HalfBoardDay, course: &Course| !course.half_board_profile_ids.is_empty(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, HalfBoardDay>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|day: &HalfBoardDay, _course: &Course, ts: &Timeslot| ts.day_of_week == day.day)
        .group_by(
            |day: &HalfBoardDay, _course: &Course, _ts: &Timeslot| (day.day, day.windows.clone(), day.seats.clone()),
            collect_vec(|(_day, course, ts): (&HalfBoardDay, &Course, &Timeslot)| {
                (course.half_board_profile_ids.clone(), ts.minutes_from_midnight, course.duration_minutes, course.week_type().to_string(), course.period_mask)
            }),
        )
        .penalize(|key: &(i64, Vec<(i64, i64, i64)>, Vec<(usize, i64)>), rows: &CollectedVec<(Vec<usize>, i64, i64, String, i64)>| {
            let rows: Vec<(Vec<usize>, i64, i64, String, i64)> = rows.iter().cloned().collect();
            HardMediumSoftScore::of_medium(half_board_balance_penalty(&rows, &key.1, &key.2))
        })
        .named("Half board balance")
}

/// Miroir de `constraints.py::teacher_late_start_limit` — DEUXIÈME contrainte `to_set`, mais cette
/// fois groupée par `teacher.id` SEUL (pas par jour : `to_set` collecte les créneaux de la semaine
/// ENTIÈRE pour ce professeur). Python : `group_by(teacher.id, to_set(timeslot)).join(
/// PlanningResourceConstraint, equal(teacher_id)).filter(late_start_time/days_per_week not None).
/// filter(len({day for ts if ts.minutes < time_to_minutes(late_start_time)}) > 5 -
/// late_start_days_per_week).penalize(...)`.
///
/// Divergence déjà acceptée pour `teacher_max_hours_per_day` (voir plus haut) et reproduite ici à
/// l'identique : `ResourceConstraint` étant résolu AVANT le `group_by` (contrainte d'API de
/// `JoinedGroupedStream`, toujours la même), les champs `late_start_time`/`late_start_days_per_
/// week` sont embarqués DANS la clé de regroupement plutôt que découverts après coup via un vrai
/// second `.join()` — correct tant qu'un professeur n'a qu'une seule `ResourceConstraint` "Teacher"
/// active (le modèle de données réel), sans incidence sur aucun test actuel.
pub fn teacher_late_start_limit() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Teacher" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (teacher.id, rc.late_start_time.clone(), rc.late_start_days_per_week)
            },
            collect_vec(|(_teacher, _course, ts, _rc): (&Teacher, &Course, &Timeslot, &ResourceConstraint)| {
                (ts.day_of_week, ts.minutes_from_midnight)
            }),
        )
        .penalize(|key: &(usize, Option<String>, Option<i64>), rows: &CollectedVec<(i64, i64)>| {
            let (late_start_time, late_start_days_per_week) = match (&key.1, key.2) {
                (Some(t), Some(d)) => (t, d),
                _ => return HardMediumSoftScore::of_hard(0),
            };
            let threshold = time_to_minutes(late_start_time);
            let late_days: std::collections::HashSet<i64> = rows
                .iter()
                .filter(|(_, minutes)| *minutes < threshold)
                .map(|(day, _)| *day)
                .collect();
            let excess = late_days.len() as i64 - (5 - late_start_days_per_week);
            if excess > 0 {
                HardMediumSoftScore::of_hard(excess * 10 * 1000)
            } else {
                HardMediumSoftScore::of_hard(0)
            }
        })
        .named("Teacher late start limit")
}

/// Miroir de `constraints.py::teacher_early_end_limit` — symétrique de `teacher_late_start_limit`
/// (seuil INVERSÉ : `minutes_from_midnight >= time_to_minutes(early_end_time)`).
pub fn teacher_early_end_limit() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Teacher" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (teacher.id, rc.early_end_time.clone(), rc.early_end_days_per_week)
            },
            collect_vec(|(_teacher, _course, ts, _rc): (&Teacher, &Course, &Timeslot, &ResourceConstraint)| {
                (ts.day_of_week, ts.minutes_from_midnight)
            }),
        )
        .penalize(|key: &(usize, Option<String>, Option<i64>), rows: &CollectedVec<(i64, i64)>| {
            let (early_end_time, early_end_days_per_week) = match (&key.1, key.2) {
                (Some(t), Some(d)) => (t, d),
                _ => return HardMediumSoftScore::of_hard(0),
            };
            let threshold = time_to_minutes(early_end_time);
            let early_days: std::collections::HashSet<i64> = rows
                .iter()
                .filter(|(_, minutes)| *minutes >= threshold)
                .map(|(day, _)| *day)
                .collect();
            let excess = early_days.len() as i64 - (5 - early_end_days_per_week);
            if excess > 0 {
                HardMediumSoftScore::of_hard(excess * 10 * 1000)
            } else {
                HardMediumSoftScore::of_hard(0)
            }
        })
        .named("Teacher early end limit")
}

/// Miroir de `constraints.py::teacher_max_presence_days` — même squelette `to_set`/`teacher.id`
/// seul que `teacher_late_start_limit`, sans seuil horaire : compte simplement les jours DISTINCTS
/// avec au moins un cours (`len({ts.day_of_week for ts in timeslots_set})`).
pub fn teacher_max_presence_days() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Teacher" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (teacher.id, rc.max_presence_days_per_week)
            },
            collect_vec(|(_teacher, _course, ts, _rc): (&Teacher, &Course, &Timeslot, &ResourceConstraint)| {
                ts.day_of_week
            }),
        )
        .penalize(|key: &(usize, Option<i64>), rows: &CollectedVec<i64>| {
            let Some(max_days) = key.1 else {
                return HardMediumSoftScore::of_hard(0);
            };
            let days: std::collections::HashSet<i64> = rows.iter().copied().collect();
            let excess = days.len() as i64 - max_days;
            if excess > 0 {
                HardMediumSoftScore::of_hard(excess * 10 * 1000)
            } else {
                HardMediumSoftScore::of_hard(0)
            }
        })
        .named("Teacher max presence days per week")
}

/// Miroir de `constraints.py::teacher_min_free_days` — même squelette que
/// `teacher_max_presence_days`, seuil `5 - rc.min_free_days_per_week` (jours de présence max
/// AUTORISÉS) plutôt que `rc.max_presence_days_per_week` directement.
pub fn teacher_min_free_days() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Teacher" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (teacher.id, rc.min_free_days_per_week)
            },
            collect_vec(|(_teacher, _course, ts, _rc): (&Teacher, &Course, &Timeslot, &ResourceConstraint)| {
                ts.day_of_week
            }),
        )
        .penalize(|key: &(usize, Option<i64>), rows: &CollectedVec<i64>| {
            let Some(min_free) = key.1 else {
                return HardMediumSoftScore::of_hard(0);
            };
            let days: std::collections::HashSet<i64> = rows.iter().copied().collect();
            let excess = days.len() as i64 - (5 - min_free);
            if excess > 0 {
                HardMediumSoftScore::of_hard(excess * 10 * 1000)
            } else {
                HardMediumSoftScore::of_hard(0)
            }
        })
        .named("Teacher min free days per week")
}

/// Miroir de `constraints.py::teacher_max_worked_am` — même squelette `to_set`/`teacher.id` seul
/// que `teacher_max_presence_days`, mais ne compte que les jours où le professeur a un cours LE
/// MATIN (`ts.minutes_from_midnight < ts.noon_boundary_minutes`, comme `teacher_max_hours_per_am`
/// plus haut). `noon_boundary_minutes` n'est PAS une constante : embarqué dans le `collect_vec`
/// avec le reste du créneau.
pub fn teacher_max_worked_am() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Teacher" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (teacher.id, rc.max_worked_am_per_week)
            },
            collect_vec(|(_teacher, _course, ts, _rc): (&Teacher, &Course, &Timeslot, &ResourceConstraint)| {
                (ts.day_of_week, ts.minutes_from_midnight < ts.noon_boundary_minutes)
            }),
        )
        .penalize(|key: &(usize, Option<i64>), rows: &CollectedVec<(i64, bool)>| {
            let Some(max_am) = key.1 else {
                return HardMediumSoftScore::of_hard(0);
            };
            let am_days: std::collections::HashSet<i64> = rows
                .iter()
                .filter(|(_, is_am)| *is_am)
                .map(|(day, _)| *day)
                .collect();
            let excess = am_days.len() as i64 - max_am;
            if excess > 0 {
                HardMediumSoftScore::of_hard(excess * 10 * 1000)
            } else {
                HardMediumSoftScore::of_hard(0)
            }
        })
        .named("Teacher max worked mornings per week")
}

/// Miroir de `constraints.py::teacher_max_worked_pm` — symétrique de `teacher_max_worked_am`
/// (`>= noon_boundary_minutes` plutôt que `<`).
pub fn teacher_max_worked_pm() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Teacher" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (teacher.id, rc.max_worked_pm_per_week)
            },
            collect_vec(|(_teacher, _course, ts, _rc): (&Teacher, &Course, &Timeslot, &ResourceConstraint)| {
                (ts.day_of_week, ts.minutes_from_midnight >= ts.noon_boundary_minutes)
            }),
        )
        .penalize(|key: &(usize, Option<i64>), rows: &CollectedVec<(i64, bool)>| {
            let Some(max_pm) = key.1 else {
                return HardMediumSoftScore::of_hard(0);
            };
            let pm_days: std::collections::HashSet<i64> = rows
                .iter()
                .filter(|(_, is_pm)| *is_pm)
                .map(|(day, _)| *day)
                .collect();
            let excess = pm_days.len() as i64 - max_pm;
            if excess > 0 {
                HardMediumSoftScore::of_hard(excess * 10 * 1000)
            } else {
                HardMediumSoftScore::of_hard(0)
            }
        })
        .named("Teacher max worked afternoons per week")
}

/// Miroir de `constraints.py::division_max_hours_per_day` — copie structurelle exacte de
/// `teacher_max_hours_per_day` (même découverte d'API `group_by`/`ResourceConstraint` résolue
/// avant regroupement, voir son docstring), `Teacher`/`teacher_ids` remplacés par
/// `Division`/`division_ids` et `resource_type == "Division"`.
pub fn division_max_hours_per_day() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::divisions())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |division: &Division, course: &Course| course.division_ids.contains(&division.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Division>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Division>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Division" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |division: &Division, _course: &Course, ts: &Timeslot, rc: &ResourceConstraint| {
                (division.id, ts.day_of_week, rc.max_hours_per_day)
            },
            count(),
        )
        .penalize(|key: &(usize, i64, Option<i64>), count: &usize| match key.2 {
            Some(max) if (*count as i64) > max => HardMediumSoftScore::of_hard((*count as i64 - max) * 10 * 1000),
            _ => HardMediumSoftScore::of_hard(0),
        })
        .named("Division max hours per day")
}

/// Miroir de `constraints.py::division_max_hours_per_am` — même squelette que
/// `division_max_hours_per_day`, `.filter()` supplémentaire sur `_is_morning(ts)` AVANT le join
/// vers `ResourceConstraint` (même ordre que `teacher_max_hours_per_am`).
pub fn division_max_hours_per_am() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::divisions())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |division: &Division, course: &Course| course.division_ids.contains(&division.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Division>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|_division: &Division, _course: &Course, ts: &Timeslot| {
            ts.minutes_from_midnight < ts.noon_boundary_minutes
        })
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Division>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Division" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |division: &Division, _course: &Course, ts: &Timeslot, rc: &ResourceConstraint| {
                (division.id, ts.day_of_week, rc.max_hours_per_am)
            },
            count(),
        )
        .penalize(|key: &(usize, i64, Option<i64>), count: &usize| match key.2 {
            Some(max) if (*count as i64) > max => HardMediumSoftScore::of_hard((*count as i64 - max) * 10 * 1000),
            _ => HardMediumSoftScore::of_hard(0),
        })
        .named("Division max hours per morning")
}

/// Miroir de `constraints.py::division_max_hours_per_pm` — identique à `division_max_hours_per_am`
/// sauf la condition de `.filter()` inversée et `rc.max_hours_per_pm`.
pub fn division_max_hours_per_pm() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::divisions())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |division: &Division, course: &Course| course.division_ids.contains(&division.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Division>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|_division: &Division, _course: &Course, ts: &Timeslot| {
            ts.minutes_from_midnight >= ts.noon_boundary_minutes
        })
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Division>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Division" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |division: &Division, _course: &Course, ts: &Timeslot, rc: &ResourceConstraint| {
                (division.id, ts.day_of_week, rc.max_hours_per_pm)
            },
            count(),
        )
        .penalize(|key: &(usize, i64, Option<i64>), count: &usize| match key.2 {
            Some(max) if (*count as i64) > max => HardMediumSoftScore::of_hard((*count as i64 - max) * 10 * 1000),
            _ => HardMediumSoftScore::of_hard(0),
        })
        .named("Division max hours per afternoon")
}

/// Miroir de `constraints.py::division_max_pedagogic_weight_per_day` — PREMIÈRE contrainte de ce
/// portage à utiliser `ConstraintCollectors.sum()`. Chaîne à seulement 3 entités (`Division`,
/// `Course`, `Timeslot` — PAS de `ResourceConstraint` ici, `max_pedagogic_weight_per_day` vit sur
/// `Division` elle-même, voir domain.rs) : `group_by` à arité "tri" (`group_by_tri.rs` du crate),
/// clé toujours à arité APLATIE (`Fn(&A,&B,&C) -> GK`), mais le mapper du collecteur `sum()` (comme
/// `collect_vec` dans `teacher_only_one_half_day_per_day`) prend un SEUL tuple `(&A,&B,&C)` —
/// même piège d'arité, vérifié avant même de compiler plutôt que redécouvert. **Découverte
/// supplémentaire, propre à `f64`** : les deux valeurs `float` de l'original
/// (`division.max_pedagogic_weight_per_day`, `course.pedagogic_weight_total`) ne peuvent être
/// stockées telles quelles sur `Division`/`Course` — `#[problem_fact]`/`#[planning_entity]`
/// dérivent `Eq` sur tout le struct (requis pour servir de clé de `group_by`/`#[planning_id]`),
/// que `f64` n'implémente pas (confirmé par le compilateur : `E0277` à la première tentative).
/// Converties en entier "x10" une seule fois côté binding PyO3
/// (`max_pedagogic_weight_per_day_x10`/`pedagogic_weight_total_x10`, voir domain.rs et
/// `course_placement.rs`), exactement comme `int(x * 10)` côté Python mais appliqué en amont
/// plutôt qu'au point d'usage.
pub fn division_max_pedagogic_weight_per_day() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::divisions())
        .filter(|division: &Division| division.max_pedagogic_weight_per_day_x10.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |division: &Division, course: &Course| course.division_ids.contains(&division.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Division>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .group_by(
            |division: &Division, _course: &Course, ts: &Timeslot| {
                (division.id, ts.day_of_week, division.max_pedagogic_weight_per_day_x10)
            },
            sum(|(_division, course, _ts): (&Division, &Course, &Timeslot)| {
                course.pedagogic_weight_total_x10
            }),
        )
        .penalize(|key: &(usize, i64, Option<i64>), total_weight_x10: &i64| match key.2 {
            // Miroir de `.penalize(HardMediumSoftScore.of_hard(1000), lambda ...: total_weight_int -
            // int(limit * 10))` côté Python : `of_hard(1000)` MULTIPLIÉ par l'excédent, pas
            // ajouté — oubli corrigé après un premier essai sans `* 1000` (résultat observé par
            // le test différentiel : `-10` au lieu de `-10000`, piège identique à celui déjà
            // documenté pour `teacher_max_hours_per_day`, mais raté une première fois ici faute
            // d'avoir relu ce docstring avant d'écrire cette fonction).
            Some(limit) if *total_weight_x10 > limit => HardMediumSoftScore::of_hard((*total_weight_x10 - limit) * 1000),
            _ => HardMediumSoftScore::of_hard(0),
        })
        .named("Division max pedagogic weight per day")
}

/// Miroir de `constraints.py::division_max_pedagogic_weight_per_am` — même squelette que
/// `division_max_pedagogic_weight_per_day`, filtré sur `division.max_pedagogic_weight_per_morning`
/// et `.filter()` supplémentaire sur `_is_morning(ts)` AVANT le `group_by`.
pub fn division_max_pedagogic_weight_per_am() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::divisions())
        .filter(|division: &Division| division.max_pedagogic_weight_per_morning_x10.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |division: &Division, course: &Course| course.division_ids.contains(&division.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Division>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|_division: &Division, _course: &Course, ts: &Timeslot| {
            ts.minutes_from_midnight < ts.noon_boundary_minutes
        })
        .group_by(
            |division: &Division, _course: &Course, ts: &Timeslot| {
                (division.id, ts.day_of_week, division.max_pedagogic_weight_per_morning_x10)
            },
            sum(|(_division, course, _ts): (&Division, &Course, &Timeslot)| {
                course.pedagogic_weight_total_x10
            }),
        )
        .penalize(|key: &(usize, i64, Option<i64>), total_weight_x10: &i64| match key.2 {
            // Miroir de `.penalize(HardMediumSoftScore.of_hard(1000), lambda ...: total_weight_int -
            // int(limit * 10))` côté Python : `of_hard(1000)` MULTIPLIÉ par l'excédent, pas
            // ajouté — oubli corrigé après un premier essai sans `* 1000` (résultat observé par
            // le test différentiel : `-10` au lieu de `-10000`, piège identique à celui déjà
            // documenté pour `teacher_max_hours_per_day`, mais raté une première fois ici faute
            // d'avoir relu ce docstring avant d'écrire cette fonction).
            Some(limit) if *total_weight_x10 > limit => HardMediumSoftScore::of_hard((*total_weight_x10 - limit) * 1000),
            _ => HardMediumSoftScore::of_hard(0),
        })
        .named("Division max pedagogic weight per morning")
}

/// Miroir de `constraints.py::division_max_pedagogic_weight_per_pm` — identique à `division_max_
/// pedagogic_weight_per_am` sauf `max_pedagogic_weight_per_afternoon` et `.filter()` inversé.
pub fn division_max_pedagogic_weight_per_pm() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::divisions())
        .filter(|division: &Division| division.max_pedagogic_weight_per_afternoon_x10.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |division: &Division, course: &Course| course.division_ids.contains(&division.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Division>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|_division: &Division, _course: &Course, ts: &Timeslot| {
            ts.minutes_from_midnight >= ts.noon_boundary_minutes
        })
        .group_by(
            |division: &Division, _course: &Course, ts: &Timeslot| {
                (division.id, ts.day_of_week, division.max_pedagogic_weight_per_afternoon_x10)
            },
            sum(|(_division, course, _ts): (&Division, &Course, &Timeslot)| {
                course.pedagogic_weight_total_x10
            }),
        )
        .penalize(|key: &(usize, i64, Option<i64>), total_weight_x10: &i64| match key.2 {
            // Miroir de `.penalize(HardMediumSoftScore.of_hard(1000), lambda ...: total_weight_int -
            // int(limit * 10))` côté Python : `of_hard(1000)` MULTIPLIÉ par l'excédent, pas
            // ajouté — oubli corrigé après un premier essai sans `* 1000` (résultat observé par
            // le test différentiel : `-10` au lieu de `-10000`, piège identique à celui déjà
            // documenté pour `teacher_max_hours_per_day`, mais raté une première fois ici faute
            // d'avoir relu ce docstring avant d'écrire cette fonction).
            Some(limit) if *total_weight_x10 > limit => HardMediumSoftScore::of_hard((*total_weight_x10 - limit) * 1000),
            _ => HardMediumSoftScore::of_hard(0),
        })
        .named("Division max pedagogic weight per afternoon")
}

/// Miroir de `constraints.py::_is_not_chronologically_before` — signature à `&Timeslot` déjà
/// RÉSOLUS (jamais `Option`) : chaque appelant de cette famille filtre d'abord `timeslot_idx.
/// is_some()` dans ses jointures `Course`, puis résout le vrai `Timeslot` via `equal_on` AVANT
/// d'appeler ce helper — le `if c1.timeslot is None or c2.timeslot is None: return False` de
/// l'original n'a donc plus lieu d'être ici (toujours faux au point d'appel).
fn is_not_chronologically_before(t1: &Timeslot, t2: &Timeslot) -> bool {
    if t1.day_of_week > t2.day_of_week {
        return true;
    }
    if t1.day_of_week == t2.day_of_week {
        return t1.minutes_from_midnight >= t2.minutes_from_midnight;
    }
    false
}

/// Miroir de `constraints.py::_are_consecutive` — même remarque que `is_not_chronologically_
/// before` ci-dessus sur l'absence du garde `timeslot is None` (déjà garanti par les jointures
/// amont de tous les appelants).
fn are_consecutive(c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot) -> bool {
    if t1.day_of_week != t2.day_of_week {
        return false;
    }
    if !weeks_overlap(c1.week_type(), c2.week_type()) {
        return false;
    }
    let m1 = t1.minutes_from_midnight;
    let m2 = t2.minutes_from_midnight;
    m1 + c1.duration_minutes == m2 || m2 + c2.duration_minutes == m1
}

/// Miroir de `constraints.py::_half_day_index` — `Timeslot::index` (pas de vrai `id` BDD dans ce
/// portage, voir le docstring de `domain.rs`) ne joue ici AUCUN rôle : seul `day_of_week`/
/// `noon_boundary_minutes` comptent, exactement comme côté Python.
fn half_day_index(ts: &Timeslot) -> i64 {
    (ts.day_of_week - 1) * 2 + if ts.minutes_from_midnight < ts.noon_boundary_minutes { 0 } else { 1 }
}

/// Miroir de `constraints.py::_share_reference_period` — `t1.index == t2.index` (branche `SLOT`)
/// reproduit `c1.timeslot.id == c2.timeslot.id` : `Timeslot::index` tient lieu d'identifiant
/// partout dans ce portage (voir `domain.rs`), pas un raccourci propre à cette fonction.
fn share_reference_period(
    c1: &Course,
    c2: &Course,
    t1: &Timeslot,
    t2: &Timeslot,
    scope: &str,
    custom_half_days: Option<i64>,
) -> bool {
    if scope == "QUINZAINE" {
        return c1.week_type() == c2.week_type() || c1.week_type() == "W" || c2.week_type() == "W";
    }
    if !weeks_overlap(c1.week_type(), c2.week_type()) {
        return false;
    }
    if !periods_overlap(c1.period_mask, c2.period_mask) {
        return false;
    }
    match scope {
        "SLOT" => t1.index == t2.index,
        "DAY" => t1.day_of_week == t2.day_of_week,
        "HALF_DAY" => {
            let c1_am = t1.minutes_from_midnight < t1.noon_boundary_minutes;
            let c2_am = t2.minutes_from_midnight < t2.noon_boundary_minutes;
            t1.day_of_week == t2.day_of_week && c1_am == c2_am
        }
        "CUSTOM_HALF_DAYS" => {
            let n = custom_half_days.filter(|n| *n > 0).unwrap_or(1);
            half_day_index(t1) / n == half_day_index(t2) / n
        }
        _ => false,
    }
}

/// Miroir de `constraints.py::course_to_course_force_same_scope_mandatory` — PREMIÈRE contrainte
/// de la famille `course_to_course_*` (`for_each(PlanningCourseToCourseConstraint)`, voir
/// `domain.rs::CourseToCourseConstraint`). Enchaînement à 5 entités (`CourseToCourseConstraint`,
/// `c1`, `c2`, `t1`, `t2`) — nécessite le flux "penta" du crate (`solverforge-scoring::stream::
/// penta_stream`, vérifié dans le crate téléchargé avant d'écrire cette fonction : `.filter()`/
/// `.penalize()` y acceptent bien une closure à arité aplatie à 5 arguments, comme `quad_stream`
/// pour 4). Les deux premiers `.join()` (vers `c1` puis `c2`) répliquent EXACTEMENT les deux
/// `Joiners.filtering(...)` Python (`c.id in ctc.course_ids and c.timeslot is not None`, puis
/// `c2.id in ctc.course_ids and c1.id < c2.id and c2.timeslot is not None`) ; les deux derniers
/// résolvent `c1.timeslot_idx`/`c2.timeslot_idx` en vrais `Timeslot` via `equal_on` (même motif
/// que `teacher_conflict`), AVANT que `share_reference_period` (ci-dessus) ne puisse être appelé
/// avec des `&Timeslot` déjà résolus plutôt que des index.
pub fn course_to_course_force_same_scope_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::course_to_course_constraints())
        .filter(|ctc: &CourseToCourseConstraint| ctc.kind == "FORCE_SAME_SCOPE" && !ctc.is_optional)
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |ctc: &CourseToCourseConstraint, c: &Course| {
                ctc.course_ids.contains(&c.id) && c.timeslot_idx.is_some()
            },
        ))
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            filtering_on(
                |row: &Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, c2: &Leaf<'_, Course>| {
                    row.left.entity.course_ids.contains(&c2.entity.id)
                        && row.right.entity.id < c2.entity.id
                        && c2.entity.timeslot_idx.is_some()
                },
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>,
                    Leaf<'_, Timeslot>,
                >| row.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|ctc: &CourseToCourseConstraint, c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot| {
            !share_reference_period(c1, c2, t1, t2, ctc.scope.as_deref().unwrap_or(""), ctc.custom_half_days)
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Course-to-course force same scope mandatory")
}

/// Miroir de `constraints.py::course_to_course_force_same_scope_optional` — identique à
/// `course_to_course_force_same_scope_mandatory` sauf `ctc.is_optional` et `ONE_MEDIUM`.
pub fn course_to_course_force_same_scope_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::course_to_course_constraints())
        .filter(|ctc: &CourseToCourseConstraint| ctc.kind == "FORCE_SAME_SCOPE" && ctc.is_optional)
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |ctc: &CourseToCourseConstraint, c: &Course| {
                ctc.course_ids.contains(&c.id) && c.timeslot_idx.is_some()
            },
        ))
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            filtering_on(
                |row: &Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, c2: &Leaf<'_, Course>| {
                    row.left.entity.course_ids.contains(&c2.entity.id)
                        && row.right.entity.id < c2.entity.id
                        && c2.entity.timeslot_idx.is_some()
                },
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>,
                    Leaf<'_, Timeslot>,
                >| row.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|ctc: &CourseToCourseConstraint, c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot| {
            !share_reference_period(c1, c2, t1, t2, ctc.scope.as_deref().unwrap_or(""), ctc.custom_half_days)
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Course-to-course force same scope optional")
}

/// Miroir de `constraints.py::course_to_course_forbid_same_scope_mandatory` — même squelette que
/// `course_to_course_force_same_scope_mandatory`, `.filter()` final NON inversé (`share_reference_
/// period` directement, pas sa négation).
pub fn course_to_course_forbid_same_scope_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::course_to_course_constraints())
        .filter(|ctc: &CourseToCourseConstraint| ctc.kind == "FORBID_SAME_SCOPE" && !ctc.is_optional)
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |ctc: &CourseToCourseConstraint, c: &Course| {
                ctc.course_ids.contains(&c.id) && c.timeslot_idx.is_some()
            },
        ))
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            filtering_on(
                |row: &Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, c2: &Leaf<'_, Course>| {
                    row.left.entity.course_ids.contains(&c2.entity.id)
                        && row.right.entity.id < c2.entity.id
                        && c2.entity.timeslot_idx.is_some()
                },
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>,
                    Leaf<'_, Timeslot>,
                >| row.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|ctc: &CourseToCourseConstraint, c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot| {
            share_reference_period(c1, c2, t1, t2, ctc.scope.as_deref().unwrap_or(""), ctc.custom_half_days)
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Course-to-course forbid same scope mandatory")
}

/// Miroir de `constraints.py::course_to_course_forbid_same_scope_optional` — identique à
/// `course_to_course_forbid_same_scope_mandatory` sauf `ctc.is_optional` et `ONE_MEDIUM`.
pub fn course_to_course_forbid_same_scope_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::course_to_course_constraints())
        .filter(|ctc: &CourseToCourseConstraint| ctc.kind == "FORBID_SAME_SCOPE" && ctc.is_optional)
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |ctc: &CourseToCourseConstraint, c: &Course| {
                ctc.course_ids.contains(&c.id) && c.timeslot_idx.is_some()
            },
        ))
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            filtering_on(
                |row: &Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, c2: &Leaf<'_, Course>| {
                    row.left.entity.course_ids.contains(&c2.entity.id)
                        && row.right.entity.id < c2.entity.id
                        && c2.entity.timeslot_idx.is_some()
                },
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>,
                    Leaf<'_, Timeslot>,
                >| row.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|ctc: &CourseToCourseConstraint, c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot| {
            share_reference_period(c1, c2, t1, t2, ctc.scope.as_deref().unwrap_or(""), ctc.custom_half_days)
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Course-to-course forbid same scope optional")
}

/// Miroir de `constraints.py::course_to_course_order_mandatory` — même squelette à 5 entités que
/// `course_to_course_force_same_scope_mandatory`, mais le second `.join()` (vers `c2`) N'IMPOSE
/// PAS `c1.id < c2.id` (Python ne l'a pas non plus ici : l'ordre entre `c1`/`c2` est déterminé
/// par leur position dans `ctc.course_ids`, pas par leur `id`, voir le `.filter()` final).
/// `ctc.course_ids.index(x)` (Python, `list.index`) devient `.iter().position(...)`.
pub fn course_to_course_order_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::course_to_course_constraints())
        .filter(|ctc: &CourseToCourseConstraint| ctc.kind == "ORDER" && !ctc.is_optional)
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |ctc: &CourseToCourseConstraint, c: &Course| {
                ctc.course_ids.contains(&c.id) && c.timeslot_idx.is_some()
            },
        ))
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            filtering_on(
                |row: &Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, c2: &Leaf<'_, Course>| {
                    row.left.entity.course_ids.contains(&c2.entity.id) && c2.entity.timeslot_idx.is_some()
                },
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>,
                    Leaf<'_, Timeslot>,
                >| row.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|ctc: &CourseToCourseConstraint, c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot| {
            let pos1 = ctc.course_ids.iter().position(|&id| id == c1.id);
            let pos2 = ctc.course_ids.iter().position(|&id| id == c2.id);
            pos1 < pos2 && is_not_chronologically_before(t1, t2)
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Course-to-course order mandatory")
}

/// Miroir de `constraints.py::course_to_course_order_optional` — identique à
/// `course_to_course_order_mandatory` sauf `ctc.is_optional` et `ONE_MEDIUM`.
pub fn course_to_course_order_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::course_to_course_constraints())
        .filter(|ctc: &CourseToCourseConstraint| ctc.kind == "ORDER" && ctc.is_optional)
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |ctc: &CourseToCourseConstraint, c: &Course| {
                ctc.course_ids.contains(&c.id) && c.timeslot_idx.is_some()
            },
        ))
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            filtering_on(
                |row: &Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, c2: &Leaf<'_, Course>| {
                    row.left.entity.course_ids.contains(&c2.entity.id) && c2.entity.timeslot_idx.is_some()
                },
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>,
                    Leaf<'_, Timeslot>,
                >| row.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|ctc: &CourseToCourseConstraint, c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot| {
            let pos1 = ctc.course_ids.iter().position(|&id| id == c1.id);
            let pos2 = ctc.course_ids.iter().position(|&id| id == c2.id);
            pos1 < pos2 && is_not_chronologically_before(t1, t2)
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Course-to-course order optional")
}

/// Miroir de `constraints.py::course_to_course_forbid_consecutive_mandatory` — même squelette à 5
/// entités que `course_to_course_force_same_scope_mandatory` (même second `.join()`, avec `c1.id <
/// c2.id`), `.filter()` final `are_consecutive` plutôt que `share_reference_period`.
pub fn course_to_course_forbid_consecutive_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::course_to_course_constraints())
        .filter(|ctc: &CourseToCourseConstraint| ctc.kind == "FORBID_CONSECUTIVE" && !ctc.is_optional)
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |ctc: &CourseToCourseConstraint, c: &Course| {
                ctc.course_ids.contains(&c.id) && c.timeslot_idx.is_some()
            },
        ))
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            filtering_on(
                |row: &Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, c2: &Leaf<'_, Course>| {
                    row.left.entity.course_ids.contains(&c2.entity.id)
                        && row.right.entity.id < c2.entity.id
                        && c2.entity.timeslot_idx.is_some()
                },
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>,
                    Leaf<'_, Timeslot>,
                >| row.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|_ctc: &CourseToCourseConstraint, c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot| {
            are_consecutive(c1, c2, t1, t2)
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Course-to-course forbid consecutive mandatory")
}

/// Miroir de `constraints.py::course_to_course_forbid_consecutive_optional` — identique à
/// `course_to_course_forbid_consecutive_mandatory` sauf `ctc.is_optional` et `ONE_MEDIUM`.
pub fn course_to_course_forbid_consecutive_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::course_to_course_constraints())
        .filter(|ctc: &CourseToCourseConstraint| ctc.kind == "FORBID_CONSECUTIVE" && ctc.is_optional)
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |ctc: &CourseToCourseConstraint, c: &Course| {
                ctc.course_ids.contains(&c.id) && c.timeslot_idx.is_some()
            },
        ))
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            filtering_on(
                |row: &Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, c2: &Leaf<'_, Course>| {
                    row.left.entity.course_ids.contains(&c2.entity.id)
                        && row.right.entity.id < c2.entity.id
                        && c2.entity.timeslot_idx.is_some()
                },
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, CourseToCourseConstraint>, Leaf<'_, Course>>, Leaf<'_, Course>>,
                    Leaf<'_, Timeslot>,
                >| row.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|_ctc: &CourseToCourseConstraint, c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot| {
            are_consecutive(c1, c2, t1, t2)
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Course-to-course forbid consecutive optional")
}

/// Miroir de `constraints.py::subject_incompatible_same_half_day_mandatory` — PREMIÈRE contrainte
/// de la famille `subject_*` (`ResourceConstraint.resource_type == "Subject"`, alimentée depuis
/// `SubjectToSubjectConstraint` côté `gather_course_placement_data`, PAS un nouveau problem fact —
/// voir le commentaire de `ResourceConstraint` dans `domain.rs`). Enchaînement à 5 entités (`c1`,
/// `c2`, `t1`, `t2`, `rc`), même motif "penta" que `course_to_course_*`. Les deux `Timeslot` sont
/// résolus via deux `equal_on` successifs (comme d'habitude) ; un cours non assigné (`c2.
/// timeslot_idx == None`) sort structurellement du flux à ce moment-là (aucune ligne ne matche un
/// `Timeslot` réel), donc PAS besoin de répéter le `c2.timeslot is not None` explicite de Python —
/// seul `c1.id < c2.id` doit rester un filtre explicite (anti-doublon de paire, jamais garanti par
/// une jointure). Le join vers `ResourceConstraint` est un simple `filtering_on` sur la constante
/// `"Subject"` (comme `division_max_hours_per_day` vers `"Division"`), la correspondance de sujet
/// réelle (`c1.subject_id == rc.resource_id` ou l'inverse) n'étant vérifiée que dans le `.filter()`
/// final à 5 arguments — jamais besoin d'`equal_on` indexé ici, contrairement à `teacher_conflict`.
pub fn subject_incompatible_same_half_day_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |_row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| rc.entity.resource_type == "Subject",
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id < c2.id
                && share_reference_period(c1, c2, t1, t2, "HALF_DAY", None)
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.incompatible_same_half_day
                && !rc.is_optional
                && ((c1.subject_id == Some(rc.resource_id) && c2.subject_id == rc.target_subject_b_id)
                    || (c2.subject_id == Some(rc.resource_id) && c1.subject_id == rc.target_subject_b_id))
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Subject Incompatible Same Half Day Mandatory")
}

/// Miroir de `constraints.py::subject_incompatible_same_half_day_optional` — identique à
/// `subject_incompatible_same_half_day_mandatory` sauf `rc.is_optional` et `ONE_MEDIUM`.
pub fn subject_incompatible_same_half_day_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |_row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| rc.entity.resource_type == "Subject",
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id < c2.id
                && share_reference_period(c1, c2, t1, t2, "HALF_DAY", None)
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.incompatible_same_half_day
                && rc.is_optional
                && ((c1.subject_id == Some(rc.resource_id) && c2.subject_id == rc.target_subject_b_id)
                    || (c2.subject_id == Some(rc.resource_id) && c1.subject_id == rc.target_subject_b_id))
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Subject Incompatible Same Half Day Optional")
}

/// Miroir de `constraints.py::subject_incompatible_same_day_mandatory` — même squelette que
/// `subject_incompatible_same_half_day_mandatory`, scope `"DAY"` plutôt que `"HALF_DAY"` et
/// `rc.incompatible_same_day` plutôt que `rc.incompatible_same_half_day`.
pub fn subject_incompatible_same_day_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |_row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| rc.entity.resource_type == "Subject",
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id < c2.id
                && share_reference_period(c1, c2, t1, t2, "DAY", None)
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.incompatible_same_day
                && !rc.is_optional
                && ((c1.subject_id == Some(rc.resource_id) && c2.subject_id == rc.target_subject_b_id)
                    || (c2.subject_id == Some(rc.resource_id) && c1.subject_id == rc.target_subject_b_id))
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Subject Incompatible Same Day Mandatory")
}

/// Miroir de `constraints.py::subject_incompatible_same_day_optional` — identique à
/// `subject_incompatible_same_day_mandatory` sauf `rc.is_optional` et `ONE_MEDIUM`.
pub fn subject_incompatible_same_day_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |_row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| rc.entity.resource_type == "Subject",
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id < c2.id
                && share_reference_period(c1, c2, t1, t2, "DAY", None)
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.incompatible_same_day
                && rc.is_optional
                && ((c1.subject_id == Some(rc.resource_id) && c2.subject_id == rc.target_subject_b_id)
                    || (c2.subject_id == Some(rc.resource_id) && c1.subject_id == rc.target_subject_b_id))
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Subject Incompatible Same Day Optional")
}

/// Miroir de `constraints.py::subject_incompatible_two_consecutive_days_mandatory` — même
/// squelette, mais pas de `share_reference_period` : condition directe `abs(day1 - day2) <= 1`
/// sur les deux `Timeslot` résolus, et `rc.incompatible_two_consecutive_days`.
pub fn subject_incompatible_two_consecutive_days_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |_row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| rc.entity.resource_type == "Subject",
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id < c2.id
                && (t1.day_of_week - t2.day_of_week).abs() <= 1
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.incompatible_two_consecutive_days
                && !rc.is_optional
                && ((c1.subject_id == Some(rc.resource_id) && c2.subject_id == rc.target_subject_b_id)
                    || (c2.subject_id == Some(rc.resource_id) && c1.subject_id == rc.target_subject_b_id))
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Subject Incompatible Two Consecutive Days Mandatory")
}

/// Miroir de `constraints.py::subject_incompatible_two_consecutive_days_optional` — identique à
/// `subject_incompatible_two_consecutive_days_mandatory` sauf `rc.is_optional` et `ONE_MEDIUM`.
pub fn subject_incompatible_two_consecutive_days_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |_row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| rc.entity.resource_type == "Subject",
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id < c2.id
                && (t1.day_of_week - t2.day_of_week).abs() <= 1
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.incompatible_two_consecutive_days
                && rc.is_optional
                && ((c1.subject_id == Some(rc.resource_id) && c2.subject_id == rc.target_subject_b_id)
                    || (c2.subject_id == Some(rc.resource_id) && c1.subject_id == rc.target_subject_b_id))
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Subject Incompatible Two Consecutive Days Optional")
}

/// Miroir de `constraints.py::subject_prevent_consecutive_mandatory` — même squelette, mais
/// `c1.id != c2.id` (PAS `c1.id < c2.id` : la relation A-puis-B n'est pas symétrique, il faut
/// considérer les deux ordres), `are_consecutive(c1,c2,t1,t2)` comme condition de créneau, et un
/// `.filter()` final à deux branches directionnelles (`prevent_consecutive_a_then_b`/`_b_then_a`).
pub fn subject_prevent_consecutive_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |_row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| rc.entity.resource_type == "Subject",
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id != c2.id
                && are_consecutive(c1, c2, t1, t2)
                && courses_match_rc_divisions(c1, c2, rc)
                && !rc.is_optional
                && ((rc.prevent_consecutive_a_then_b
                    && c1.subject_id == Some(rc.resource_id)
                    && c2.subject_id == rc.target_subject_b_id)
                    || (rc.prevent_consecutive_b_then_a
                        && c1.subject_id == rc.target_subject_b_id
                        && c2.subject_id == Some(rc.resource_id)))
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Subject Prevent Consecutive A then B or B then A Mandatory")
}

/// Miroir de `constraints.py::subject_prevent_consecutive_optional` — identique à
/// `subject_prevent_consecutive_mandatory` sauf `rc.is_optional` et `ONE_MEDIUM`.
pub fn subject_prevent_consecutive_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |_row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| rc.entity.resource_type == "Subject",
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id != c2.id
                && are_consecutive(c1, c2, t1, t2)
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.is_optional
                && ((rc.prevent_consecutive_a_then_b
                    && c1.subject_id == Some(rc.resource_id)
                    && c2.subject_id == rc.target_subject_b_id)
                    || (rc.prevent_consecutive_b_then_a
                        && c1.subject_id == rc.target_subject_b_id
                        && c2.subject_id == Some(rc.resource_id)))
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Subject Prevent Consecutive A then B or B then A Optional")
}

/// Miroir de `constraints.py::subject_weekly_order_mandatory` — même squelette que
/// `subject_prevent_consecutive_mandatory` (`c1.id != c2.id`), mais condition de créneau
/// `!is_not_chronologically_before(c1,c2)` (càd `c1` chronologiquement avant `c2`, "même sens" que
/// Python `not _is_not_chronologically_before`) et `rc.weekly_order` à la place des flags
/// `prevent_consecutive_*`.
pub fn subject_weekly_order_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |_row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| rc.entity.resource_type == "Subject",
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id != c2.id
                && !is_not_chronologically_before(t1, t2)
                && courses_match_rc_divisions(c1, c2, rc)
                && !rc.is_optional
                && ((rc.weekly_order == "B_BEFORE_A"
                    && c1.subject_id == Some(rc.resource_id)
                    && c2.subject_id == rc.target_subject_b_id)
                    || (rc.weekly_order == "A_BEFORE_B"
                        && c1.subject_id == rc.target_subject_b_id
                        && c2.subject_id == Some(rc.resource_id)))
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Subject Weekly Order Mandatory")
}

/// Miroir de `constraints.py::subject_weekly_order_optional` — identique à
/// `subject_weekly_order_mandatory` sauf `rc.is_optional` et `ONE_MEDIUM`.
pub fn subject_weekly_order_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |_row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| rc.entity.resource_type == "Subject",
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id != c2.id
                && !is_not_chronologically_before(t1, t2)
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.is_optional
                && ((rc.weekly_order == "B_BEFORE_A"
                    && c1.subject_id == Some(rc.resource_id)
                    && c2.subject_id == rc.target_subject_b_id)
                    || (rc.weekly_order == "A_BEFORE_B"
                        && c1.subject_id == rc.target_subject_b_id
                        && c2.subject_id == Some(rc.resource_id)))
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Subject Weekly Order Optional")
}

/// Miroir de `constraints.py::subject_max_separation_successive_days_mandatory` — PREMIÈRE
/// contrainte `subject_*` dont le premier `.join()` exige en plus `c1.subject_id == c2.subject_id`
/// (MÊME sujet, pas deux sujets différents comme les groupes précédents) ; le `.filter()` final
/// vérifie donc `rc.resource_id == rc.target_subject_b_id` (ligne "auto-paire", voir le commentaire
/// `_onchange_consecutive`/`_apply_business_rules` de `SubjectToSubjectConstraint`,
/// `backend/app/models/constraint.py`) plutôt qu'une correspondance croisée A/B.
pub fn subject_max_separation_successive_days_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type() && c1.subject_id == c2.subject_id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Subject"
                        && row.left.left.left.entity.subject_id == Some(rc.entity.resource_id)
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id < c2.id
                && Some(rc.resource_id) == rc.target_subject_b_id
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.max_separation == "SUCCESSIVE_DAYS"
                && !rc.is_optional
                && (t1.day_of_week - t2.day_of_week).abs() > 1
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Subject Max Separation Successive Days Mandatory")
}

/// Miroir de `constraints.py::subject_max_separation_successive_days_optional` — identique à
/// `subject_max_separation_successive_days_mandatory` sauf `rc.is_optional` et `ONE_MEDIUM`.
pub fn subject_max_separation_successive_days_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type() && c1.subject_id == c2.subject_id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Subject"
                        && row.left.left.left.entity.subject_id == Some(rc.entity.resource_id)
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id < c2.id
                && Some(rc.resource_id) == rc.target_subject_b_id
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.max_separation == "SUCCESSIVE_DAYS"
                && rc.is_optional
                && (t1.day_of_week - t2.day_of_week).abs() > 1
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Subject Max Separation Successive Days Optional")
}

/// Miroir de `constraints.py::subject_group_course_order_group_before_mandatory` — même squelette
/// que `subject_max_separation_successive_days_mandatory` (même sujet, même jointure `rc.
/// resource_id == c1.subject_id`), avec un filtre additionnel dès le `for_each` initial (`len(c1.
/// class_part_ids) > 0`, càd `c1` est une PARTIE de classe, pas la classe entière) et `c2.
/// is_full_class && !c1.is_full_class` au second join — `Course::is_full_class`, nouveau champ
/// (voir `domain.rs`). Violation = `is_not_chronologically_before(c1, c2)` (c1 doit précéder c2 ;
/// le nom de la fonction porte directement le sens de la violation, pas son inverse).
pub fn subject_group_course_order_group_before_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some() && !c.class_part_ids.is_empty())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type() && c1.subject_id == c2.subject_id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Subject"
                        && row.left.left.left.entity.subject_id == Some(rc.entity.resource_id)
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c2.is_full_class
                && !c1.is_full_class
                && Some(rc.resource_id) == rc.target_subject_b_id
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.group_course_order == "GROUP_BEFORE"
                && !rc.is_optional
                && is_not_chronologically_before(t1, t2)
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Subject Group Course Order Group Before Mandatory")
}

/// Miroir de `constraints.py::subject_group_course_order_group_before_optional` — identique à
/// `subject_group_course_order_group_before_mandatory` sauf `rc.is_optional` et `ONE_MEDIUM`.
pub fn subject_group_course_order_group_before_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some() && !c.class_part_ids.is_empty())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type() && c1.subject_id == c2.subject_id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Subject"
                        && row.left.left.left.entity.subject_id == Some(rc.entity.resource_id)
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c2.is_full_class
                && !c1.is_full_class
                && Some(rc.resource_id) == rc.target_subject_b_id
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.group_course_order == "GROUP_BEFORE"
                && rc.is_optional
                && is_not_chronologically_before(t1, t2)
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Subject Group Course Order Group Before Optional")
}

/// Miroir de `constraints.py::subject_group_course_order_group_after_mandatory` — identique à
/// `subject_group_course_order_group_before_mandatory` sauf `rc.group_course_order ==
/// "GROUP_AFTER"` et le sens de la violation inversé (`is_not_chronologically_before(c2, c1)` :
/// c'est `c2`, le groupe entier, qui doit précéder `c1`, la partie).
pub fn subject_group_course_order_group_after_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some() && !c.class_part_ids.is_empty())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type() && c1.subject_id == c2.subject_id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Subject"
                        && row.left.left.left.entity.subject_id == Some(rc.entity.resource_id)
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c2.is_full_class
                && !c1.is_full_class
                && Some(rc.resource_id) == rc.target_subject_b_id
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.group_course_order == "GROUP_AFTER"
                && !rc.is_optional
                && is_not_chronologically_before(t2, t1)
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Subject Group Course Order Group After Mandatory")
}

/// Miroir de `constraints.py::subject_group_course_order_group_after_optional` — identique à
/// `subject_group_course_order_group_after_mandatory` sauf `rc.is_optional` et `ONE_MEDIUM`.
pub fn subject_group_course_order_group_after_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some() && !c.class_part_ids.is_empty())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type() && c1.subject_id == c2.subject_id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Subject"
                        && row.left.left.left.entity.subject_id == Some(rc.entity.resource_id)
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c2.is_full_class
                && !c1.is_full_class
                && Some(rc.resource_id) == rc.target_subject_b_id
                && courses_match_rc_divisions(c1, c2, rc)
                && rc.group_course_order == "GROUP_AFTER"
                && rc.is_optional
                && is_not_chronologically_before(t2, t1)
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Subject Group Course Order Group After Optional")
}

/// Miroir de `constraints.py::subject_default_incompatible_same_day` — PAS un anti-join direct :
/// `if_exists`/`if_not_exists` n'existe QUE sur `UniConstraintStream` (1 entité, construit par
/// `for_each`) dans `solverforge-scoring` 0.32.0 (`existence_target.rs`, vérifié exhaustivement :
/// la clé droite ne peut être qu'un `CollectionExtract` statique sur `Schedule`, jamais le résultat
/// d'un `.join()` ; `BiConstraintStream::project()` matérialise bien une paire en une ligne
/// synthétique mais UNIQUEMENT pour un self-join ultérieur via `ProjectedJoinTarget`, pas pour
/// réintégrer le système `for_each`/`if_exists` de `UniConstraintStream`). Décomposé ici en DEUX
/// `IncrementalConstraint` partageant le MÊME `.named()` :
/// 1. `_base` : pénalise TOUTE paire (c1, c2) de même sujet/semaine/jour partageant une division,
///    EN IGNORANT l'existence d'un override (`_courses_share_division`/`_share_reference_period`,
///    sans jointure vers `ResourceConstraint` du tout).
/// 2. `_override_cancel` : RÉCOMPENSE (`*.reward()`) d'un montant ÉGAL ET OPPOSÉ chaque paire qui, en
///    plus, a un override correspondant (même jointure que `subject_incompatible_same_day_*` vers
///    `ResourceConstraint`), annulant exactement la pénalité de base pour ces paires-là.
/// Mathématiquement équivalent à l'anti-join Python SEULEMENT parce que `SubjectToSubjectConstraint`
/// porte un `UniqueConstraint('target_subject_a_id', 'target_subject_b_id')` (`backend/app/core/models/
/// constraint.py`) : pour un sujet A auto-pairé (A==B, seul cas pertinent ici puisque `c1.subject_id
/// == c2.subject_id` est déjà imposé par le premier `.join()`), il existe AU PLUS UNE ligne
/// d'override — `_override_cancel` ne peut donc jamais récompenser DEUX FOIS la même paire (ce qui
/// casserait l'équivalence avec un vrai anti-join, dont la sémantique booléenne ignore le nombre de
/// matches). `score_course_placement` (`klepsydrix_solver_py/src/course_placement.rs`) a dû
/// sommer les scores par nom plutôt que `.collect()` naïvement dans un `HashMap` (qui aurait
/// silencieusement écrasé l'une des deux entrées) — voir son commentaire.
pub fn subject_default_incompatible_same_day_base() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some() && c.subject_id.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type() && c1.subject_id == c2.subject_id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot| {
            c1.id < c2.id
                && courses_share_division(&c1.all_division_ids, &c2.all_division_ids)
                && share_reference_period(c1, c2, t1, t2, "DAY", None)
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Subject Default Incompatible Same Day")
}

/// Voir `subject_default_incompatible_same_day_base` ci-dessus pour la justification complète —
/// annule ("récompense") la pénalité de base pour les paires qui ont un override correspondant.
pub fn subject_default_incompatible_same_day_override_cancel() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some() && c.subject_id.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type() && c1.subject_id == c2.subject_id,
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |_row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| rc.entity.resource_type == "Subject",
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id < c2.id
                && courses_share_division(&c1.all_division_ids, &c2.all_division_ids)
                && share_reference_period(c1, c2, t1, t2, "DAY", None)
                && courses_match_rc_divisions(c1, c2, rc)
                && c1.subject_id == Some(rc.resource_id)
                && c2.subject_id == rc.target_subject_b_id
        })
        .reward(HardMediumSoftScore::of_hard(1000))
        .named("Subject Default Incompatible Same Day")
}

/// Une ligne de `rows` (groupe de `classroom_group_capacity` ci-dessous) — valeurs SCALAIRES
/// projetées depuis `(GroupDemand, Course, Timeslot, Preference)`, jamais les entités elles-mêmes
/// (même discipline que `collect_vec` partout ailleurs : un `Collector` ne peut pas retourner de
/// référence à vie liée à l'itération). `demand_key`/`group_leaf_ids` sont dupliqués sur CHAQUE
/// ligne d'une même demande (une ligne par `Preference` jointe, voir le docstring de
/// `classroom_group_capacity`) — `cluster_group_capacity_excess` les dé-duplique par
/// `demand_key`, exactement comme `by_demand_key` côté Python.
struct GroupCapacityRow {
    demand_key: String,
    needed_count: i64,
    group_leaf_ids: Vec<usize>,
    day_of_week: i64,
    week_type: String,
    period_mask: i64,
    minutes_from_midnight: i64,
    duration_minutes: i64,
    // `None` pour la ligne sentinelle (`Preference.resource_id == -1`), `Some(leaf_id)` pour une
    // vraie préférence Unsuited applicable.
    unsuited_leaf_id: Option<usize>,
}

/// Miroir de `constraints.py::_cluster_group_capacity_excess` — union-find pur, zéro dépendance
/// au crate `solverforge` (aucune ligne ici n'est un "constraint stream", juste de l'algo). Le
/// commentaire du Python documente déjà l'algorithme en détail (spikes `spike_group_capacity.py`/
/// `spike_group_capacity_unsuited_3way.py`) — reproduit tel quel, structure par structure :
/// `by_demand_key` (dé-duplication par ligne-préférence), `entries`/`parent` (union-find),
/// `overlap` (même 4 conditions que `_courses_overlap_in_time` + jour/semaine/période), `clusters`
/// (somme des `needed_count`, union des salles exclues), puis l'excès par cluster.
fn cluster_group_capacity_excess(rows: &CollectedVec<GroupCapacityRow>) -> i64 {
    let Some(first) = rows.iter().next() else {
        return 0;
    };
    let total_leaf_rooms = first.group_leaf_ids.len() as i64;

    struct Entry {
        needed_count: i64,
        day_of_week: i64,
        week_type: String,
        period_mask: i64,
        minutes_from_midnight: i64,
        duration_minutes: i64,
        unsuited: std::collections::HashSet<usize>,
    }

    let mut by_demand_key: std::collections::HashMap<&str, Entry> = std::collections::HashMap::new();
    for row in rows.iter() {
        let entry = by_demand_key.entry(row.demand_key.as_str()).or_insert_with(|| Entry {
            needed_count: row.needed_count,
            day_of_week: row.day_of_week,
            week_type: row.week_type.clone(),
            period_mask: row.period_mask,
            minutes_from_midnight: row.minutes_from_midnight,
            duration_minutes: row.duration_minutes,
            unsuited: std::collections::HashSet::new(),
        });
        if let Some(leaf_id) = row.unsuited_leaf_id {
            entry.unsuited.insert(leaf_id);
        }
    }

    let entries: Vec<Entry> = by_demand_key.into_values().collect();
    let n = entries.len();
    let mut parent: Vec<usize> = (0..n).collect();

    fn find(parent: &mut [usize], x: usize) -> usize {
        let mut x = x;
        while parent[x] != x {
            parent[x] = parent[parent[x]];
            x = parent[x];
        }
        x
    }

    let overlap = |a: &Entry, b: &Entry| -> bool {
        if a.day_of_week != b.day_of_week {
            return false;
        }
        if !weeks_overlap(&a.week_type, &b.week_type) {
            return false;
        }
        if !periods_overlap(a.period_mask, b.period_mask) {
            return false;
        }
        courses_overlap_in_time(
            Some(a.minutes_from_midnight), a.duration_minutes,
            Some(b.minutes_from_midnight), b.duration_minutes,
        )
    };

    for i in 0..n {
        for j in (i + 1)..n {
            if overlap(&entries[i], &entries[j]) {
                let ri = find(&mut parent, i);
                let rj = find(&mut parent, j);
                if ri != rj {
                    parent[ri] = rj;
                }
            }
        }
    }

    let mut clusters: std::collections::HashMap<usize, (i64, std::collections::HashSet<usize>)> =
        std::collections::HashMap::new();
    for i in 0..n {
        let root = find(&mut parent, i);
        let cluster = clusters.entry(root).or_insert_with(|| (0, std::collections::HashSet::new()));
        cluster.0 += entries[i].needed_count;
        for &u in entries[i].unsuited.iter() {
            cluster.1.insert(u);
        }
    }

    let mut excess = 0i64;
    for (needed, unsuited) in clusters.values() {
        let available = total_leaf_rooms - unsuited.len() as i64;
        if *needed > available {
            excess += 1;
        }
    }
    excess
}

/// Miroir de `constraints.py::classroom_group_capacity` — jointure à 4 entités (`GroupDemand`,
/// `Course`, `Timeslot`, `Preference`) avant le `group_by`. `p.timeslot_id == c.timeslot.id`
/// (Python) devient `c.timeslot_idx == Some(p.timeslot_idx)` directement sur les deux INDEX déjà
/// disponibles (`Timeslot::index` n'est pas nécessaire ici, juste `t.day_of_week`/`t.minutes_
/// from_midnight` pour peupler `GroupCapacityRow`, utilisés plus tard par `cluster_group_
/// capacity_excess` — PAS pour la comparaison d'égalité elle-même, structurellement déjà garantie
/// par l'`equal_on` qui résout `t` depuis `c.timeslot_idx`). La préférence SENTINELLE (`resource_id
/// == -1`, voir `domain.rs::Preference::resource_id`) est incluse dans le `filtering_on` EXACTEMENT
/// comme le `Joiners.filtering` Python (`p.resource_id == -1 or (...)`) — sans elle, une demande
/// sans aucune préférence Unsuited applicable disparaîtrait de la jointure (jointure interne
/// classique = perte de lignes), cassant le calcul de `needed_count`/`cluster` pour ce groupe.
pub fn classroom_group_capacity() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::group_demands())
        .join((
            Schedule::courses(),
            equal_bi(|d: &GroupDemand| d.course_id, |c: &Course| c.id),
        ))
        .filter(|_d: &GroupDemand, c: &Course| c.timeslot_idx.is_some())
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, GroupDemand>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::preferences(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, GroupDemand>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 p: &Leaf<'_, Preference>| {
                    p.entity.resource_id == -1
                        || (p.entity.resource_type == "Classroom"
                            && p.entity.preference_level == "Unsuited"
                            && row.left.left.entity.group_leaf_ids.contains(&(p.entity.resource_id as usize))
                            && row.left.right.entity.timeslot_idx == Some(p.entity.timeslot_idx)
                            && weeks_overlap(row.left.right.entity.week_type(), &p.entity.week_type)
                            && periods_overlap(row.left.right.entity.period_mask, p.entity.period_mask))
                },
            ),
        ))
        .group_by(
            |d: &GroupDemand, _c: &Course, _ts: &Timeslot, _p: &Preference| d.group_id,
            collect_vec(|(d, c, ts, p): (&GroupDemand, &Course, &Timeslot, &Preference)| GroupCapacityRow {
                demand_key: d.demand_key.clone(),
                needed_count: d.needed_count,
                group_leaf_ids: d.group_leaf_ids.clone(),
                day_of_week: ts.day_of_week,
                week_type: c.week_type().to_string(),
                period_mask: c.period_mask,
                minutes_from_midnight: ts.minutes_from_midnight,
                duration_minutes: c.duration_minutes,
                unsuited_leaf_id: if p.resource_id == -1 { None } else { Some(p.resource_id as usize) },
            }),
        )
        .penalize(|_group_id: &usize, rows: &CollectedVec<GroupCapacityRow>| {
            let excess = cluster_group_capacity_excess(rows);
            // Miroir de `.penalize(HardMediumSoftScore.of_hard(1000), lambda ...: excess)` — MULTIPLIE,
            // ne s'ajoute pas (même convention que partout ailleurs dans ce portage).
            HardMediumSoftScore::of_hard(excess * 1000)
        })
        .named("Classroom group capacity")
}

/// Miroir de `constraints.py::subject_group_course_order_group_before_or_after_mandatory` —
/// 7 entités (`c1`/`c2`/`c3`/`rc`/`t1`/`t2`/`t3`), initialement cru impossible ("penta" plafonne à
/// 5) jusqu'à la relecture du guide `docs/constraints.md` du dépôt `solverforge` (section
/// "Arity") : **il n'y a PAS de plafond d'arité** — `Bi`/`Tri`/`Quad`/`Penta` ne sont que des
/// "adaptateurs ergonomiques" à accesseurs écrits à la main ; au-delà, `Penta::join()` (PAS
/// `BiConstraintStream::project()`, piste explorée et écartée au cycle précédent) continue la
/// chaîne dans un `Chain` "arity-free" (`stream::chain_stream`) dont `.join()` imbrique autant de
/// `JoinNode` que nécessaire. **Changement de forme des closures** passé ce point : `Chain::
/// filter`/`penalize` ne prennent plus des arguments APLATIS (un par entité, comme `Bi`..`Penta`)
/// mais la ROW ENTIÈRE déjà accumulée en UN seul paramètre (`Fn(&S, &O::View<'_>) -> _`,
/// `FilterPredicate`/le type du poids l'exigent) — accès aux champs via `.left`/`.right.entity`,
/// même logique que les clés `equal_on` déjà utilisées partout dans ce fichier pour les jointures
/// au-delà de la première, juste étendue à TOUTE la ligne plutôt qu'à une seule clé. Stratégie
/// adoptée ici : rester en closures APLATIES tant que l'arité le permet (`c1`→`c2`→`c3`→`rc` =
/// Quad, où TOUT le filtrage qui ne dépend pas d'un `Timeslot` est fait — `rc.resource_id ==
/// rc.target_subject_b_id`, `courses_match_rc_divisions` ×2, `group_course_order`, `is_optional`)
/// avant d'entrer dans `t1`→`t2`→`t3` (Penta puis Chain), où le SEUL filtre restant
/// (`is_not_chronologically_before` sur les 3 `Timeslot`, PAS besoin de `c1`/`c2`/`c3`/`rc` à ce
/// stade) n'a besoin d'extraire que `t1`/`t2`/`t3` de la row — bien plus simple que de déplier les
/// 7 entités d'un coup.
pub fn subject_group_course_order_group_before_or_after_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some() && !c.class_part_ids.is_empty())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.subject_id == c2.subject_id,
        ))
        .filter(|c1: &Course, c2: &Course| {
            c1.id < c2.id && c2.timeslot_idx.is_some() && !c2.class_part_ids.is_empty()
        })
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            filtering_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>, c3: &Leaf<'_, Course>| {
                    row.left.entity.subject_id == c3.entity.subject_id
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, c3: &Course| {
            c3.timeslot_idx.is_some() && c3.is_full_class && !c1.is_full_class && !c2.is_full_class
        })
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Subject"
                        && row.left.left.entity.subject_id == Some(rc.entity.resource_id)
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, c3: &Course, rc: &ResourceConstraint| {
            Some(rc.resource_id) == rc.target_subject_b_id
                && courses_match_rc_divisions(c1, c3, rc)
                && courses_match_rc_divisions(c2, c3, rc)
                && rc.group_course_order == "GROUP_BEFORE_OR_AFTER"
                && !rc.is_optional
        })
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>| {
                    row.left.left.left.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>,
                    Leaf<'_, Timeslot>,
                >| row.left.left.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<
                        Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>,
                        Leaf<'_, Timeslot>,
                    >,
                    Leaf<'_, Timeslot>,
                >| row.left.left.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|_schedule: &Schedule, row: &Pair<
            Pair<
                Pair<
                    Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>,
                    Leaf<'_, Timeslot>,
                >,
                Leaf<'_, Timeslot>,
            >,
            Leaf<'_, Timeslot>,
        >| {
            let t1 = row.left.left.right.entity;
            let t2 = row.left.right.entity;
            let t3 = row.right.entity;
            (!is_not_chronologically_before(t1, t3) && !is_not_chronologically_before(t3, t2))
                || (!is_not_chronologically_before(t2, t3) && !is_not_chronologically_before(t3, t1))
        })
        .penalize(|_schedule: &Schedule, _row: &_| HardMediumSoftScore::of_hard(1000))
        .named("Subject Group Course Order Group Before Or After Mandatory")
}

/// Miroir de `constraints.py::subject_group_course_order_group_before_or_after_optional` —
/// identique à `subject_group_course_order_group_before_or_after_mandatory` sauf `rc.is_optional`
/// et `ONE_MEDIUM`.
pub fn subject_group_course_order_group_before_or_after_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some() && !c.class_part_ids.is_empty())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.subject_id == c2.subject_id,
        ))
        .filter(|c1: &Course, c2: &Course| {
            c1.id < c2.id && c2.timeslot_idx.is_some() && !c2.class_part_ids.is_empty()
        })
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            filtering_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>, c3: &Leaf<'_, Course>| {
                    row.left.entity.subject_id == c3.entity.subject_id
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, c3: &Course| {
            c3.timeslot_idx.is_some() && c3.is_full_class && !c1.is_full_class && !c2.is_full_class
        })
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Subject"
                        && row.left.left.entity.subject_id == Some(rc.entity.resource_id)
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, c3: &Course, rc: &ResourceConstraint| {
            Some(rc.resource_id) == rc.target_subject_b_id
                && courses_match_rc_divisions(c1, c3, rc)
                && courses_match_rc_divisions(c2, c3, rc)
                && rc.group_course_order == "GROUP_BEFORE_OR_AFTER"
                && rc.is_optional
        })
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>| {
                    row.left.left.left.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>,
                    Leaf<'_, Timeslot>,
                >| row.left.left.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<
                        Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>,
                        Leaf<'_, Timeslot>,
                    >,
                    Leaf<'_, Timeslot>,
                >| row.left.left.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|_schedule: &Schedule, row: &Pair<
            Pair<
                Pair<
                    Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>,
                    Leaf<'_, Timeslot>,
                >,
                Leaf<'_, Timeslot>,
            >,
            Leaf<'_, Timeslot>,
        >| {
            let t1 = row.left.left.right.entity;
            let t2 = row.left.right.entity;
            let t3 = row.right.entity;
            (!is_not_chronologically_before(t1, t3) && !is_not_chronologically_before(t3, t2))
                || (!is_not_chronologically_before(t2, t3) && !is_not_chronologically_before(t3, t1))
        })
        .penalize(|_schedule: &Schedule, _row: &_| HardMediumSoftScore::ONE_MEDIUM)
        .named("Subject Group Course Order Group Before Or After Optional")
}

/// Miroir de `constraints.py::subject_group_course_order_group_before_or_after_fortnight_
/// mandatory` — même squelette à 7 entités que `subject_group_course_order_group_before_or_
/// after_mandatory`, seul le `.filter()` final change (`group_course_order ==
/// "GROUP_BEFORE_OR_AFTER_FORTNIGHT"`, et les paires comparées dans la disjonction finale sont
/// `(c1,c3)+(c2,c3)` / `(c3,c1)+(c3,c2)`, PAS `(c1,c3)+(c3,c2)` / `(c2,c3)+(c3,c1)`).
pub fn subject_group_course_order_group_before_or_after_fortnight_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some() && !c.class_part_ids.is_empty())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.subject_id == c2.subject_id,
        ))
        .filter(|c1: &Course, c2: &Course| {
            c1.id < c2.id && c2.timeslot_idx.is_some() && !c2.class_part_ids.is_empty()
        })
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            filtering_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>, c3: &Leaf<'_, Course>| {
                    row.left.entity.subject_id == c3.entity.subject_id
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, c3: &Course| {
            c3.timeslot_idx.is_some() && c3.is_full_class && !c1.is_full_class && !c2.is_full_class
        })
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Subject"
                        && row.left.left.entity.subject_id == Some(rc.entity.resource_id)
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, c3: &Course, rc: &ResourceConstraint| {
            Some(rc.resource_id) == rc.target_subject_b_id
                && courses_match_rc_divisions(c1, c3, rc)
                && courses_match_rc_divisions(c2, c3, rc)
                && rc.group_course_order == "GROUP_BEFORE_OR_AFTER_FORTNIGHT"
                && !rc.is_optional
        })
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>| {
                    row.left.left.left.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>,
                    Leaf<'_, Timeslot>,
                >| row.left.left.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<
                        Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>,
                        Leaf<'_, Timeslot>,
                    >,
                    Leaf<'_, Timeslot>,
                >| row.left.left.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|_schedule: &Schedule, row: &Pair<
            Pair<
                Pair<
                    Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>,
                    Leaf<'_, Timeslot>,
                >,
                Leaf<'_, Timeslot>,
            >,
            Leaf<'_, Timeslot>,
        >| {
            let t1 = row.left.left.right.entity;
            let t2 = row.left.right.entity;
            let t3 = row.right.entity;
            (!is_not_chronologically_before(t1, t3) && !is_not_chronologically_before(t2, t3))
                || (!is_not_chronologically_before(t3, t1) && !is_not_chronologically_before(t3, t2))
        })
        .penalize(|_schedule: &Schedule, _row: &_| HardMediumSoftScore::of_hard(1000))
        .named("Subject Group Course Order Group Before Or After Fortnight Mandatory")
}

/// Miroir de `constraints.py::subject_group_course_order_group_before_or_after_fortnight_
/// optional` — identique à `subject_group_course_order_group_before_or_after_fortnight_mandatory`
/// sauf `rc.is_optional` et `ONE_MEDIUM`.
pub fn subject_group_course_order_group_before_or_after_fortnight_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some() && !c.class_part_ids.is_empty())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.subject_id == c2.subject_id,
        ))
        .filter(|c1: &Course, c2: &Course| {
            c1.id < c2.id && c2.timeslot_idx.is_some() && !c2.class_part_ids.is_empty()
        })
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            filtering_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>, c3: &Leaf<'_, Course>| {
                    row.left.entity.subject_id == c3.entity.subject_id
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, c3: &Course| {
            c3.timeslot_idx.is_some() && c3.is_full_class && !c1.is_full_class && !c2.is_full_class
        })
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Subject"
                        && row.left.left.entity.subject_id == Some(rc.entity.resource_id)
                },
            ),
        ))
        .filter(|c1: &Course, c2: &Course, c3: &Course, rc: &ResourceConstraint| {
            Some(rc.resource_id) == rc.target_subject_b_id
                && courses_match_rc_divisions(c1, c3, rc)
                && courses_match_rc_divisions(c2, c3, rc)
                && rc.group_course_order == "GROUP_BEFORE_OR_AFTER_FORTNIGHT"
                && rc.is_optional
        })
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>| {
                    row.left.left.left.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>,
                    Leaf<'_, Timeslot>,
                >| row.left.left.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<
                    Pair<
                        Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>,
                        Leaf<'_, Timeslot>,
                    >,
                    Leaf<'_, Timeslot>,
                >| row.left.left.left.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .filter(|_schedule: &Schedule, row: &Pair<
            Pair<
                Pair<
                    Pair<Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Course>>, Leaf<'_, ResourceConstraint>>,
                    Leaf<'_, Timeslot>,
                >,
                Leaf<'_, Timeslot>,
            >,
            Leaf<'_, Timeslot>,
        >| {
            let t1 = row.left.left.right.entity;
            let t2 = row.left.right.entity;
            let t3 = row.right.entity;
            (!is_not_chronologically_before(t1, t3) && !is_not_chronologically_before(t2, t3))
                || (!is_not_chronologically_before(t3, t1) && !is_not_chronologically_before(t3, t2))
        })
        .penalize(|_schedule: &Schedule, _row: &_| HardMediumSoftScore::ONE_MEDIUM)
        .named("Subject Group Course Order Group Before Or After Fortnight Optional")
}
// --- Règles saisissables longtemps ignorées par les deux moteurs (tests :
// backend/tests/test_unenforced_constraints.py). Miroirs de `constraints.py` : une ligne
// `HalfDayRow` = (jour, début, durée, semaine, césure midi) ; chaque semaine réelle (A, B) est
// évaluée séparément et la pire est retenue, comme `weekly_gap_minutes`.

type HalfDayRow = (i64, i64, i64, String, i64);

fn half_day_row(course: &Course, ts: &Timeslot) -> HalfDayRow {
    (
        ts.day_of_week,
        ts.minutes_from_midnight,
        course.duration_minutes,
        course.week_type().to_string(),
        ts.noon_boundary_minutes,
    )
}

fn rows_for_week<'a>(rows: &'a CollectedVec<HalfDayRow>, week: &'a str) -> impl Iterator<Item = &'a HalfDayRow> {
    rows.iter().filter(move |row| weeks_overlap(&row.3, week))
}

/// Miroir de `constraints.py::_presence_excess_minutes`.
fn presence_excess_minutes(rows: &CollectedVec<HalfDayRow>, limit: i64) -> i64 {
    let mut worst = 0;
    for week in ["A", "B"] {
        let mut bounds: std::collections::HashMap<i64, (i64, i64)> = std::collections::HashMap::new();
        for (day, start, duration, _, _) in rows_for_week(rows, week) {
            let entry = bounds.entry(*day).or_insert((*start, start + duration));
            entry.0 = entry.0.min(*start);
            entry.1 = entry.1.max(start + duration);
        }
        let excess: i64 = bounds.values().map(|(low, high)| (high - low - limit).max(0)).sum();
        worst = worst.max(excess);
    }
    worst
}

/// Miroir de `constraints.py::_missing_free_half_days`.
fn missing_free_half_days(rows: &CollectedVec<HalfDayRow>, min_free: i64, grid_day_count: i64) -> i64 {
    let mut worst = 0;
    for week in ["A", "B"] {
        let worked: std::collections::HashSet<(i64, bool)> = rows_for_week(rows, week)
            .map(|(day, start, _, _, noon)| (*day, start < noon))
            .collect();
        worst = worst.max(min_free - (2 * grid_day_count - worked.len() as i64));
    }
    worst
}

/// Miroir de `constraints.py::_subject_minutes_excess`.
fn subject_minutes_excess(rows: &CollectedVec<HalfDayRow>, limit: i64, per_half_day: bool) -> i64 {
    let mut worst = 0;
    for week in ["A", "B"] {
        let mut totals: std::collections::HashMap<(i64, bool), i64> = std::collections::HashMap::new();
        for (day, start, duration, _, noon) in rows_for_week(rows, week) {
            let key = if per_half_day { (*day, start < noon) } else { (*day, true) };
            *totals.entry(key).or_insert(0) += duration;
        }
        let excess: i64 = totals.values().map(|total| (total - limit).max(0)).sum();
        worst = worst.max(excess);
    }
    worst
}

/// Miroir de `constraints.py::_subject_rc_applies`.
fn subject_rc_applies(division_id: usize, course: &Course, rc: &ResourceConstraint) -> bool {
    rc.resource_type == "Subject"
        && course.subject_id.is_some()
        && (course.subject_id == Some(rc.resource_id) || course.subject_id == rc.target_subject_b_id)
        && (rc.division_ids.is_empty() || rc.division_ids.contains(&division_id))
}

/// Miroir de `constraints.py::teacher_max_presence_hours_per_day` — pénalité en minutes de
/// dépassement de l'amplitude quotidienne, cumulées sur les jours.
pub fn teacher_max_presence_hours_per_day() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Teacher" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (teacher.id, rc.max_presence_minutes_per_day)
            },
            collect_vec(|(_teacher, course, ts, _rc): (&Teacher, &Course, &Timeslot, &ResourceConstraint)| {
                half_day_row(course, ts)
            }),
        )
        .penalize(|key: &(usize, Option<i64>), rows: &CollectedVec<HalfDayRow>| {
            let excess = key.1.map_or(0, |limit| presence_excess_minutes(rows, limit));
            HardMediumSoftScore::of_hard(excess * 1000)
        })
        .named("Teacher max presence hours per day")
}

/// Miroir de `constraints.py::teacher_min_free_half_days_per_week` — la semaine compte 2
/// demi-journées par jour de grille (`grid_day_count`), pas 5 jours supposés.
pub fn teacher_min_free_half_days_per_week() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::teachers())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |teacher: &Teacher, course: &Course| course.teacher_ids.contains(&teacher.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Teacher>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.resource_type == "Teacher" && rc.entity.resource_id == row.left.left.entity.id
                },
            ),
        ))
        .group_by(
            |teacher: &Teacher, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (teacher.id, rc.min_free_half_days_per_week, rc.grid_day_count)
            },
            collect_vec(|(_teacher, course, ts, _rc): (&Teacher, &Course, &Timeslot, &ResourceConstraint)| {
                half_day_row(course, ts)
            }),
        )
        .penalize(|key: &(usize, Option<i64>, i64), rows: &CollectedVec<HalfDayRow>| {
            let missing = key.1.map_or(0, |min_free| missing_free_half_days(rows, min_free, key.2));
            HardMediumSoftScore::of_hard(missing * 10 * 1000)
        })
        .named("Teacher min free half days per week")
}

/// Miroir de `constraints.py::subject_min_free_half_days_between_mandatory` — squelette de
/// `subject_incompatible_two_consecutive_days_*` : violée dès que l'écart d'index de demi-journée
/// (`half_day_index`) entre un cours de A et un cours de B de la même classe est ≤ au minimum.
pub fn subject_min_free_half_days_between_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |_row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| rc.entity.resource_type == "Subject",
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id < c2.id
                && !rc.is_optional
                && rc
                    .min_free_half_days_between
                    .is_some_and(|min_free| (half_day_index(t1) - half_day_index(t2)).abs() <= min_free)
                && courses_match_rc_divisions(c1, c2, rc)
                && ((c1.subject_id == Some(rc.resource_id) && c2.subject_id == rc.target_subject_b_id)
                    || (c2.subject_id == Some(rc.resource_id) && c1.subject_id == rc.target_subject_b_id))
        })
        .penalize(HardMediumSoftScore::of_hard(1000))
        .named("Subject Min Free Half Days Between Mandatory")
}

/// Miroir de `constraints.py::subject_min_free_half_days_between_optional` — squelette de
/// `subject_incompatible_two_consecutive_days_*` : violée dès que l'écart d'index de demi-journée
/// (`half_day_index`) entre un cours de A et un cours de B de la même classe est ≤ au minimum.
pub fn subject_min_free_half_days_between_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::courses())
        .filter(|c: &Course| c.timeslot_idx.is_some())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |c1: &Course, c2: &Course| c1.week_type() == c2.week_type(),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Course>, Leaf<'_, Course>>| row.left.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>| {
                    row.left.right.entity.timeslot_idx
                },
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |_row: &Pair<
                    Pair<Pair<Leaf<'_, Course>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                    Leaf<'_, Timeslot>,
                >,
                 rc: &Leaf<'_, ResourceConstraint>| rc.entity.resource_type == "Subject",
            ),
        ))
        .filter(|c1: &Course, c2: &Course, t1: &Timeslot, t2: &Timeslot, rc: &ResourceConstraint| {
            c1.id < c2.id
                && rc.is_optional
                && rc
                    .min_free_half_days_between
                    .is_some_and(|min_free| (half_day_index(t1) - half_day_index(t2)).abs() <= min_free)
                && courses_match_rc_divisions(c1, c2, rc)
                && ((c1.subject_id == Some(rc.resource_id) && c2.subject_id == rc.target_subject_b_id)
                    || (c2.subject_id == Some(rc.resource_id) && c1.subject_id == rc.target_subject_b_id))
        })
        .penalize(HardMediumSoftScore::ONE_MEDIUM)
        .named("Subject Min Free Half Days Between Optional")
}

/// Miroir de `constraints.py::subject_max_hours_per_day_mandatory` (via `_subject_max_hours`) :
/// minutes des matières A et B d'une classe, cumulées par jour,
/// au-delà de `max_minutes_per_day`.
pub fn subject_max_hours_per_day_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::divisions())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |division: &Division, course: &Course| course.division_ids.contains(&division.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Division>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Division>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.max_minutes_per_day.is_some()
                        && !rc.entity.is_optional
                        && subject_rc_applies(row.left.left.entity.id, row.left.right.entity, rc.entity)
                },
            ),
        ))
        .group_by(
            |division: &Division, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (division.id, rc.id, rc.max_minutes_per_day)
            },
            collect_vec(|(_division, course, ts, _rc): (&Division, &Course, &Timeslot, &ResourceConstraint)| {
                half_day_row(course, ts)
            }),
        )
        .penalize(|key: &(usize, i64, Option<i64>), rows: &CollectedVec<HalfDayRow>| {
            let excess = key.2.map_or(0, |limit| subject_minutes_excess(rows, limit, false));
            HardMediumSoftScore::of_hard(excess * 1000)
        })
        .named("Subject Max Hours Per Day Mandatory")
}

/// Miroir de `constraints.py::subject_max_hours_per_day_optional` (via `_subject_max_hours`) :
/// minutes des matières A et B d'une classe, cumulées par jour,
/// au-delà de `max_minutes_per_day`.
pub fn subject_max_hours_per_day_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::divisions())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |division: &Division, course: &Course| course.division_ids.contains(&division.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Division>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Division>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.max_minutes_per_day.is_some()
                        && rc.entity.is_optional
                        && subject_rc_applies(row.left.left.entity.id, row.left.right.entity, rc.entity)
                },
            ),
        ))
        .group_by(
            |division: &Division, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (division.id, rc.id, rc.max_minutes_per_day)
            },
            collect_vec(|(_division, course, ts, _rc): (&Division, &Course, &Timeslot, &ResourceConstraint)| {
                half_day_row(course, ts)
            }),
        )
        .penalize(|key: &(usize, i64, Option<i64>), rows: &CollectedVec<HalfDayRow>| {
            let excess = key.2.map_or(0, |limit| subject_minutes_excess(rows, limit, false));
            HardMediumSoftScore::of_medium(excess)
        })
        .named("Subject Max Hours Per Day Optional")
}

/// Miroir de `constraints.py::subject_max_hours_per_half_day_mandatory` (via `_subject_max_hours`) :
/// minutes des matières A et B d'une classe, cumulées par demi-journée,
/// au-delà de `max_minutes_per_half_day`.
pub fn subject_max_hours_per_half_day_mandatory() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::divisions())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |division: &Division, course: &Course| course.division_ids.contains(&division.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Division>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Division>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.max_minutes_per_half_day.is_some()
                        && !rc.entity.is_optional
                        && subject_rc_applies(row.left.left.entity.id, row.left.right.entity, rc.entity)
                },
            ),
        ))
        .group_by(
            |division: &Division, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (division.id, rc.id, rc.max_minutes_per_half_day)
            },
            collect_vec(|(_division, course, ts, _rc): (&Division, &Course, &Timeslot, &ResourceConstraint)| {
                half_day_row(course, ts)
            }),
        )
        .penalize(|key: &(usize, i64, Option<i64>), rows: &CollectedVec<HalfDayRow>| {
            let excess = key.2.map_or(0, |limit| subject_minutes_excess(rows, limit, true));
            HardMediumSoftScore::of_hard(excess * 1000)
        })
        .named("Subject Max Hours Per Half Day Mandatory")
}

/// Miroir de `constraints.py::subject_max_hours_per_half_day_optional` (via `_subject_max_hours`) :
/// minutes des matières A et B d'une classe, cumulées par demi-journée,
/// au-delà de `max_minutes_per_half_day`.
pub fn subject_max_hours_per_half_day_optional() -> impl IncrementalConstraint<Schedule, HardMediumSoftScore> {
    ConstraintFactory::<Schedule, HardMediumSoftScore>::new()
        .for_each(Schedule::divisions())
        .join((
            ConstraintFactory::<Schedule, HardMediumSoftScore>::new().for_each(Schedule::courses()),
            |division: &Division, course: &Course| course.division_ids.contains(&division.id),
        ))
        .join((
            Schedule::timeslots(),
            equal_on(
                |row: &Pair<Leaf<'_, Division>, Leaf<'_, Course>>| row.right.entity.timeslot_idx,
                |ts: &Leaf<'_, Timeslot>| Some(ts.entity.index),
            ),
        ))
        .join((
            Schedule::resource_constraints(),
            filtering_on(
                |row: &Pair<Pair<Leaf<'_, Division>, Leaf<'_, Course>>, Leaf<'_, Timeslot>>,
                 rc: &Leaf<'_, ResourceConstraint>| {
                    rc.entity.max_minutes_per_half_day.is_some()
                        && rc.entity.is_optional
                        && subject_rc_applies(row.left.left.entity.id, row.left.right.entity, rc.entity)
                },
            ),
        ))
        .group_by(
            |division: &Division, _course: &Course, _ts: &Timeslot, rc: &ResourceConstraint| {
                (division.id, rc.id, rc.max_minutes_per_half_day)
            },
            collect_vec(|(_division, course, ts, _rc): (&Division, &Course, &Timeslot, &ResourceConstraint)| {
                half_day_row(course, ts)
            }),
        )
        .penalize(|key: &(usize, i64, Option<i64>), rows: &CollectedVec<HalfDayRow>| {
            let excess = key.2.map_or(0, |limit| subject_minutes_excess(rows, limit, true));
            HardMediumSoftScore::of_medium(excess)
        })
        .named("Subject Max Hours Per Half Day Optional")
}

/// `impl_constraint_set_for_tuple!` (crate `solverforge-scoring`, `api/constraint_set/tuple.rs`)
/// n'est instancié QUE pour des tuples de taille 1 à 32 (`C0`..`C31`) — dépassé pour la première
/// fois par cette famille (32 contraintes avant `course_to_course_*`, + 8 ici = 40). Un tuple de
/// 40 échoue donc la résolution de trait (`E0277`, confirmé en compilant une première fois tel
/// quel). Fix : un tuple DE DEUX tuples plutôt qu'un tuple plat — `ConstraintSet` est aussi
/// implémenté pour toute paire `(A, B)` où `A`/`B` l'implémentent chacun (même macro, arité 2),
/// et chaque tuple interne (32 puis 8 éléments) reste sous la limite. Aucune limite de
/// profondeur documentée au-delà : cette structure pourra se répéter (ajouter un 3ᵉ groupe) au
/// fil des familles futures plutôt que de re-aplatir.
#[solverforge_constraints]
pub fn define_constraints() -> impl ConstraintSet<Schedule, HardMediumSoftScore> {
    (
        (
            penalize_unassigned_course(),
            teacher_conflict(),
            non_teaching_staff_conflict(),
            division_conflict(),
            leaf_classroom_conflict(),
            leaf_classroom_unsuited(),
            course_day_overflow(),
            course_break_overlap(),
            stability_penalty(),
            student_group_subject_variety(),
            teacher_time_efficiency(),
            division_time_efficiency(),
            resource_preference_hard(),
            resource_preference_soft_penalty(),
            resource_preference_soft_reward(),
            group_link_conflict(),
            teacher_max_hours_per_day(),
            teacher_max_hours_per_am(),
            teacher_max_hours_per_pm(),
            teacher_only_one_half_day_per_day(),
            teacher_late_start_limit(),
            teacher_early_end_limit(),
            teacher_max_presence_days(),
            teacher_min_free_days(),
            teacher_max_worked_am(),
            teacher_max_worked_pm(),
            division_max_hours_per_day(),
            division_max_hours_per_am(),
            division_max_hours_per_pm(),
            division_max_pedagogic_weight_per_day(),
            division_max_pedagogic_weight_per_am(),
            division_max_pedagogic_weight_per_pm(),
        ),
        (
            course_to_course_force_same_scope_mandatory(),
            course_to_course_force_same_scope_optional(),
            course_to_course_forbid_same_scope_mandatory(),
            course_to_course_forbid_same_scope_optional(),
            course_to_course_order_mandatory(),
            course_to_course_order_optional(),
            course_to_course_forbid_consecutive_mandatory(),
            course_to_course_forbid_consecutive_optional(),
            subject_incompatible_same_half_day_mandatory(),
            subject_incompatible_same_half_day_optional(),
            subject_incompatible_same_day_mandatory(),
            subject_incompatible_same_day_optional(),
            subject_incompatible_two_consecutive_days_mandatory(),
            subject_incompatible_two_consecutive_days_optional(),
            subject_prevent_consecutive_mandatory(),
            subject_prevent_consecutive_optional(),
            subject_weekly_order_mandatory(),
            subject_weekly_order_optional(),
            subject_max_separation_successive_days_mandatory(),
            subject_max_separation_successive_days_optional(),
            subject_group_course_order_group_before_mandatory(),
            subject_group_course_order_group_before_optional(),
            subject_group_course_order_group_after_mandatory(),
            subject_group_course_order_group_after_optional(),
            subject_default_incompatible_same_day_base(),
            subject_default_incompatible_same_day_override_cancel(),
            classroom_group_capacity(),
            subject_group_course_order_group_before_or_after_mandatory(),
            subject_group_course_order_group_before_or_after_optional(),
            subject_group_course_order_group_before_or_after_fortnight_mandatory(),
            subject_group_course_order_group_before_or_after_fortnight_optional(),
        ),
        (
            division_gap_minimization(),
            division_gap_tolerance(),
            teacher_gap_minimization(),
            teacher_gap_tolerance(),
            teacher_max_presence_hours_per_day(),
            teacher_min_free_half_days_per_week(),
            subject_min_free_half_days_between_mandatory(),
            subject_min_free_half_days_between_optional(),
            subject_max_hours_per_day_mandatory(),
            subject_max_hours_per_day_optional(),
            subject_max_hours_per_half_day_mandatory(),
            subject_max_hours_per_half_day_optional(),
            // Ici plutôt qu'à côté de `non_teaching_staff_conflict` : le premier groupe est plein
            // (32 éléments, limite de `impl_constraint_set_for_tuple!`, voir ci-dessus).
            detached_student_conflict(),
            // Demi-pension (spec.md BR-006), règle 1.
            division_half_board(),
            teacher_half_board(),
            half_board_capacity(),
            half_board_balance(),
            // Sites distants (spec.md BR-007), règle 1.
            site_travel_time(),
            site_change_moment(),
            // Règle 2.
            site_max_changes(),
            // Gel souple du placement d'une sélection (spec.md, « Placer une sélection de cours »).
            frozen_course_moved(),
            frozen_course_unplaced(),
        ),
    )
}

/// Condition propre à `detached_student_conflict` (spec.md, « Élèves détachés ») : même élève ET
/// périodes des deux lignes qui se recouvrent. Le reste de la règle (jour, semaine, période du
/// cours, hiérarchie, chevauchement horaire) est partagé avec les autres conflits de ressources et
/// déjà couvert ; la parité avec Timefold est vérifiée par `test_solver.py`.
#[cfg(test)]
mod detached_student_tests {
    use super::check_detached_student_overlap;
    use crate::course_placement::domain::DetachedStudent;

    fn line(student_id: usize, begin_day: i64, end_day: i64) -> DetachedStudent {
        DetachedStudent { student_id, begin_day, end_day }
    }

    #[test]
    fn same_student_with_overlapping_lines_conflicts() {
        assert!(check_detached_student_overlap(&[line(1, 0, 99_999_999)], &[line(1, 0, 99_999_999)]));
        assert!(check_detached_student_overlap(&[line(1, 10, 20)], &[line(1, 20, 30)]));
    }

    #[test]
    fn disjoint_line_periods_do_not_conflict() {
        // Septembre à février dans un cours, mars à juin dans un autre au même créneau.
        assert!(!check_detached_student_overlap(&[line(1, 10, 19)], &[line(1, 20, 30)]));
    }

    #[test]
    fn different_students_or_no_student_do_not_conflict() {
        assert!(!check_detached_student_overlap(&[line(1, 0, 99)], &[line(2, 0, 99)]));
        assert!(!check_detached_student_overlap(&[], &[line(2, 0, 99)]));
    }
}

/// Demi-pension (spec.md BR-006) : scénarios d'acceptation de la règle 1 et déduction du repas dans
/// le trou, sur les deux fonctions pures partagées par les contraintes et le tableau de bord.
/// Services : 11h30-12h30 et 12h30-13h30, du lundi au vendredi, pas de 30 minutes.
#[cfg(test)]
mod half_board_tests {
    use super::{gap_minutes_for_single_week_view_with_half_board, half_board_penalty, HALF_BOARD_BALANCE_WEIGHT};

    const MON: i64 = 1;
    const WED: i64 = 3;

    fn weekdays_mask(days: &[i64]) -> i64 {
        days.iter().fold(0, |m, d| m | (1i64 << d))
    }

    fn services() -> Vec<(i64, i64, i64)> {
        let mask = weekdays_mask(&[1, 2, 3, 4, 5]);
        vec![(690, 750, mask), (750, 810, mask)]
    }

    fn row(day: i64, start: i64, end: i64, week: &str, mask: i64) -> (i64, i64, i64, String, i64) {
        (day, start, end - start, week.to_string(), mask)
    }

    #[test]
    fn scenario_1_un_service_libre_aucune_penalite() {
        let rows = vec![row(MON, 480, 750, "W", 0), row(MON, 810, 1020, "W", 0)];
        assert_eq!(half_board_penalty(&rows, &services(), 30), 0);
    }

    #[test]
    fn scenario_2_une_heure_libre_a_cheval_coute_un_pas() {
        let rows = vec![row(MON, 480, 720, "W", 0), row(MON, 780, 1020, "W", 0)];
        assert_eq!(half_board_penalty(&rows, &services(), 30), 1000);
    }

    #[test]
    fn service_entierement_occupe_coute_deux_pas() {
        let rows = vec![row(MON, 480, 1020, "W", 0)];
        assert_eq!(half_board_penalty(&rows, &services(), 30), 2000);
    }

    #[test]
    fn scenario_5_jour_sans_service_ignore() {
        let monday_only = vec![(690, 750, weekdays_mask(&[1])), (750, 810, weekdays_mask(&[1]))];
        let rows = vec![row(WED, 480, 840, "W", 0)];
        assert_eq!(half_board_penalty(&rows, &monday_only, 30), 0);
    }

    #[test]
    fn scenario_7_semaines_a_et_b_evaluees_separement() {
        let rows = vec![row(MON, 690, 750, "A", 0), row(MON, 750, 810, "B", 0)];
        assert_eq!(half_board_penalty(&rows, &services(), 30), 0);
    }

    #[test]
    fn scenario_10_tranches_de_calendrier() {
        // Bits : 1 = semestre 1, 2 = semestre 2 ; trimestre 1 = bit 1 aussi (même tranche que S1).
        let s1_s2 = vec![row(MON, 690, 750, "W", 0b01), row(MON, 750, 810, "W", 0b10)];
        assert_eq!(half_board_penalty(&s1_s2, &services(), 30), 0);
        let s1_t1 = vec![row(MON, 690, 750, "W", 0b01), row(MON, 750, 810, "W", 0b01)];
        assert_eq!(half_board_penalty(&s1_t1, &services(), 30), 2000);
    }

    #[test]
    fn scenario_11_un_cours_annuel_est_present_dans_chaque_tranche() {
        let rows = vec![row(MON, 690, 750, "W", 0), row(MON, 750, 810, "W", 0b10)];
        assert_eq!(half_board_penalty(&rows, &services(), 30), 2000);
    }

    #[test]
    fn sans_service_aucune_penalite() {
        let rows = vec![row(MON, 480, 1020, "W", 0)];
        assert_eq!(half_board_penalty(&rows, &[], 30), 0);
    }

    #[test]
    fn scenario_12_capacite_depassee_puis_respectee() {
        use super::half_board_capacity_penalty;
        // Deux services de 100 places ; deux classes (profils 1 et 2) de 60 élèves.
        let windows = vec![(690, 750, 100), (750, 810, 100)];
        let seats = vec![(1usize, 60i64), (2usize, 60i64)];
        // Toutes deux en cours pendant le 2e service : 120 élèves pour 100 places au 1er.
        let busy_second = vec![(vec![1usize, 2usize], 750, 60, "W".to_string(), 0i64)];
        assert_eq!(half_board_capacity_penalty(&busy_second, &windows, &seats), 20_000);
        // La classe 2 est libre aux deux services : une classe à chaque service.
        let only_first_busy = vec![(vec![1usize], 750, 60, "W".to_string(), 0i64)];
        assert_eq!(half_board_capacity_penalty(&only_first_busy, &windows, &seats), 0);
    }

    #[test]
    fn capacite_illimitee_ou_unite_sans_service_libre_non_comptee() {
        use super::half_board_capacity_penalty;
        let unlimited = vec![(690, 750, -1), (750, 810, -1)];
        let seats = vec![(1usize, 500i64)];
        assert_eq!(half_board_capacity_penalty(&[], &unlimited, &seats), 0);
        // Profil occupé aux deux services : relève de la règle 1, pas de la capacité.
        let windows = vec![(690, 750, 10), (750, 810, 10)];
        let busy_both = vec![(vec![1usize], 690, 120, "W".to_string(), 0i64)];
        assert_eq!(half_board_capacity_penalty(&busy_both, &windows, &seats), 0);
    }

    #[test]
    fn scenario_14_un_profil_peut_se_repartir_entre_services() {
        use super::half_board_capacity_penalty;
        // G1 (12) libre au 2e service seulement, G2 (13) au 1er seulement, 15 places chacun.
        let windows = vec![(690, 750, 15), (750, 810, 15)];
        let seats = vec![(1usize, 12i64), (2usize, 13i64)];
        let rows = vec![(vec![1usize], 690, 60, "W".to_string(), 0i64), (vec![2usize], 750, 60, "W".to_string(), 0i64)];
        assert_eq!(half_board_capacity_penalty(&rows, &windows, &seats), 0);
        // Un seul service de 20 places : 5 élèves de trop.
        let small = vec![(690, 750, 20)];
        assert_eq!(half_board_capacity_penalty(&[], &small, &seats), 5_000);
    }

    #[test]
    fn equilibrage_sans_ecart_quand_chacun_est_libre_partout() {
        use super::half_board_balance_penalty;
        // Deux services, deux classes de 60 libres aux deux : une classe par service.
        let windows = vec![(690, 750, -1), (750, 810, -1)];
        let seats = vec![(1usize, 60i64), (2usize, 60i64)];
        assert_eq!(half_board_balance_penalty(&[], &windows, &seats), 0);
        // Un seul service ce jour-là : rien à équilibrer.
        assert_eq!(half_board_balance_penalty(&[], &windows[..1], &seats), 0);
    }

    #[test]
    fn equilibrage_toutes_les_classes_au_meme_service() {
        use super::half_board_balance_penalty;
        let windows = vec![(690, 750, -1), (750, 810, -1)];
        let seats = vec![(1usize, 60i64), (2usize, 60i64)];
        // Les deux classes en cours pendant le 2e service : 120 au 1er, idéal 60 → 60 élèves d'écart.
        let busy_second = vec![(vec![1usize, 2usize], 750, 60, "W".to_string(), 0i64)];
        assert_eq!(half_board_balance_penalty(&busy_second, &windows, &seats), 60 * HALF_BOARD_BALANCE_WEIGHT);
    }

    #[test]
    fn equilibrage_classes_entieres_25_26_27() {
        use super::half_board_balance_penalty;
        // Trois classes en un seul bloc chacune (une seule fenêtre libre chacune) : la meilleure
        // répartition fait 51 / 27 ; si tous étaient libres partout, 39 / 39 → 12 élèves d'écart.
        let windows = vec![(690, 750, -1), (750, 810, -1)];
        let seats = vec![(1usize, 25i64), (2usize, 26i64), (3usize, 27i64)];
        let rows = vec![
            (vec![1usize], 750, 60, "W".to_string(), 0i64), // 25 : 1er service seulement
            (vec![2usize], 750, 60, "W".to_string(), 0i64), // 26 : 1er service seulement
            (vec![3usize], 690, 60, "W".to_string(), 0i64), // 27 : 2e service seulement
        ];
        assert_eq!(half_board_balance_penalty(&rows, &windows, &seats), 12 * HALF_BOARD_BALANCE_WEIGHT);
    }

    #[test]
    fn equilibrage_tient_compte_des_capacites() {
        use super::half_board_balance_penalty;
        // 100 et 300 places pour 400 élèves libres partout : 100 / 300 est le mieux possible.
        let windows = vec![(690, 750, 100), (750, 810, 300)];
        let seats = vec![(1usize, 200i64), (2usize, 200i64)];
        assert_eq!(half_board_balance_penalty(&[], &windows, &seats), 0);
    }

    #[test]
    fn le_repas_est_deduit_du_trou() {
        // 8h-12h30 puis 13h30-17h : 1h de trou, entièrement le 2e service → 0.
        let rows = vec![(MON, 480, 270), (MON, 810, 210)];
        assert_eq!(gap_minutes_for_single_week_view_with_half_board(&rows, &services()), 0);
        assert_eq!(gap_minutes_for_single_week_view_with_half_board(&rows, &[]), 60);
        // 8h-11h30 puis 13h30-17h : 2h de trou, un service d'une heure déduit → 1h.
        let rows = vec![(MON, 480, 210), (MON, 810, 210)];
        assert_eq!(gap_minutes_for_single_week_view_with_half_board(&rows, &services()), 60);
        // 8h-12h puis 13h-17h : aucun service entièrement libre → le trou reste entier.
        let rows = vec![(MON, 480, 240), (MON, 780, 240)];
        assert_eq!(gap_minutes_for_single_week_view_with_half_board(&rows, &services()), 60);
    }
}

/// Règle 1 des sites distants (spec.md BR-007, scénarios d'acceptation) sur la fonction de
/// pénalité seule ; la parité avec Timefold et le passage par les contraintes sont vérifiés par
/// `test_sites_engines.py`. Sites : 1 = Principal, 2 = Annexe ; pas de 30 minutes.
#[cfg(test)]
mod site_tests {
    use super::{site_chain_penalties, SiteRow};

    const MAIN: i64 = 1;
    const ANNEX: i64 = 2;

    fn row(day: i64, start: i64, duration: i64, site: i64, week: &str) -> SiteRow {
        (day, start, vec![(0, duration, site)], week.to_string(), 0)
    }

    #[test]
    fn trajet_trop_court_puis_suffisant() {
        let travels = [(MAIN, ANNEX, 30, false)];
        let tight = [row(1, 540, 60, MAIN, "W"), row(1, 600, 60, ANNEX, "W")];
        assert_eq!(site_chain_penalties(&tight, &travels, &[], 30), (1000, 0));
        let ok = [row(1, 540, 60, MAIN, "W"), row(1, 630, 60, ANNEX, "W")];
        assert_eq!(site_chain_penalties(&ok, &travels, &[], 30), (0, 0));
    }

    #[test]
    fn trajet_de_45_minutes_deux_pas_manquants() {
        let travels = [(MAIN, ANNEX, 45, false)];
        let rows = [row(1, 540, 60, MAIN, "W"), row(1, 600, 60, ANNEX, "W")];
        assert_eq!(site_chain_penalties(&rows, &travels, &[], 30).0, 2000);
    }

    #[test]
    fn changement_aux_pauses() {
        let travels = [(MAIN, ANNEX, 30, true)];
        let without_pause = [row(1, 480, 60, MAIN, "W"), row(1, 570, 60, ANNEX, "W")];
        assert_eq!(site_chain_penalties(&without_pause, &travels, &[600], 30), (0, 1000));
        let across_break = [row(1, 540, 60, MAIN, "W"), row(1, 630, 60, ANNEX, "W")];
        assert_eq!(site_chain_penalties(&across_break, &travels, &[600], 30), (0, 0));
    }

    #[test]
    fn site_inconnu_interrompt_l_enchainement() {
        let travels = [(MAIN, ANNEX, 30, false)];
        let rows = [row(1, 480, 60, MAIN, "W"), row(1, 540, 60, -1, "W"), row(1, 600, 60, ANNEX, "W")];
        assert_eq!(site_chain_penalties(&rows, &travels, &[], 30), (0, 0));
    }

    #[test]
    fn pire_semaine_retenue() {
        let travels = [(MAIN, ANNEX, 30, false)];
        let rows = [row(1, 540, 60, MAIN, "W"), row(1, 600, 60, ANNEX, "A"), row(1, 600, 60, MAIN, "B")];
        assert_eq!(site_chain_penalties(&rows, &travels, &[], 30), (1000, 0));
    }

    #[test]
    fn maximum_par_jour() {
        use super::site_max_changes_penalty;
        let rows = [row(1, 480, 60, MAIN, "W"), row(1, 600, 60, ANNEX, "W"), row(1, 720, 60, MAIN, "W")];
        assert_eq!(site_max_changes_penalty(&rows, Some(1), None), 1000);
        assert_eq!(site_max_changes_penalty(&rows, Some(2), None), 0);
        assert_eq!(site_max_changes_penalty(&rows, None, None), 0);
        assert_eq!(site_max_changes_penalty(&rows, Some(0), None), 2000);
    }

    #[test]
    fn maximum_par_semaine_additionne_les_jours() {
        use super::site_max_changes_penalty;
        let rows = [row(1, 480, 60, MAIN, "W"), row(1, 600, 60, ANNEX, "W"), row(2, 480, 60, MAIN, "W"), row(2, 600, 60, ANNEX, "W")];
        assert_eq!(site_max_changes_penalty(&rows, None, Some(1)), 1000);
        assert_eq!(site_max_changes_penalty(&rows, Some(1), Some(2)), 0);
    }

    #[test]
    fn maximum_pire_semaine() {
        use super::site_max_changes_penalty;
        let rows = [row(1, 480, 60, MAIN, "W"), row(1, 600, 60, ANNEX, "A"), row(1, 600, 60, MAIN, "B")];
        assert_eq!(site_max_changes_penalty(&rows, Some(0), None), 1000);
    }

    #[test]
    fn sans_ligne_de_trajet_ni_pause_aucune_penalite() {
        let rows = [row(1, 540, 60, MAIN, "W"), row(1, 600, 60, ANNEX, "W")];
        assert_eq!(site_chain_penalties(&rows, &[], &[], 30), (0, 0));
    }
}
