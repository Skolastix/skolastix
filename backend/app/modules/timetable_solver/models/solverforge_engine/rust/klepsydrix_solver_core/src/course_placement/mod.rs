//! Domaine COURSE_PLACEMENT — miroir de `timefold_engine/constraints.py`
//! (plan_migration_multi_solver.md §2.2). `planning_model!` (requis par le crate `solverforge` —
//! voir son `lib.rs`, section "Quick Start" : il génère l'implémentation de
//! `PlanningModelSupport` qui relie `domain`/`constraints` entre eux) remplace la simple
//! déclaration `pub mod domain; pub mod constraints;` d'avant la dépendance au vrai crate.

solverforge::planning_model! {
    root = "src/course_placement";

    mod constraints;
    mod domain;

    pub use constraints::{
        classroom_group_capacity,
        course_break_overlap, course_day_overflow, course_to_course_forbid_consecutive_mandatory,
        course_to_course_forbid_consecutive_optional, course_to_course_forbid_same_scope_mandatory,
        course_to_course_forbid_same_scope_optional, course_to_course_force_same_scope_mandatory,
        course_to_course_force_same_scope_optional, course_to_course_order_mandatory,
        course_to_course_order_optional, courses_overlap_in_time, class_part_conflict, detached_student_conflict, division_conflict,
        division_half_board, half_board_balance, half_board_balance_penalty, half_board_capacity, half_board_capacity_penalty,
        half_board_penalty, teacher_half_board, HALF_BOARD_BALANCE_WEIGHT,
        site_chain_penalties, site_change_moment, site_max_changes, site_max_changes_penalty, site_travel_time, SiteRow,
        division_max_hours_per_am, division_max_hours_per_day, division_max_hours_per_pm,
        division_max_pedagogic_weight_per_am, division_max_pedagogic_weight_per_day,
        division_max_pedagogic_weight_per_pm, division_time_efficiency, group_link_conflict,
        hierarchy_overlap, leaf_classroom_conflict, leaf_classroom_unsuited,
        non_teaching_staff_conflict, penalize_unassigned_course, periods_overlap,
        resource_preference_hard, resource_preference_soft_penalty,
        resource_preference_soft_reward, stability_penalty, student_group_subject_variety,
        teacher_conflict, teacher_early_end_limit, teacher_late_start_limit,
        teacher_max_hours_per_am, teacher_max_hours_per_day, teacher_max_hours_per_pm,
        teacher_max_presence_days, teacher_max_worked_am, teacher_max_worked_pm,
        teacher_min_free_days, teacher_only_one_half_day_per_day, teacher_time_efficiency,
        subject_group_course_order_group_after_mandatory,
        subject_group_course_order_group_after_optional,
        subject_group_course_order_group_before_mandatory,
        subject_group_course_order_group_before_optional,
        subject_group_course_order_group_before_or_after_mandatory,
        subject_group_course_order_group_before_or_after_optional,
        subject_group_course_order_group_before_or_after_fortnight_mandatory,
        subject_group_course_order_group_before_or_after_fortnight_optional,
        subject_default_incompatible_same_day_base,
        subject_default_incompatible_same_day_override_cancel,
        subject_incompatible_same_day_mandatory, subject_incompatible_same_day_optional,
        subject_incompatible_same_half_day_mandatory, subject_incompatible_same_half_day_optional,
        subject_incompatible_two_consecutive_days_mandatory,
        subject_incompatible_two_consecutive_days_optional,
        subject_max_separation_successive_days_mandatory,
        subject_max_separation_successive_days_optional, subject_prevent_consecutive_mandatory,
        subject_prevent_consecutive_optional, subject_weekly_order_mandatory,
        subject_weekly_order_optional,
        weeks_overlap,
    };
    pub use domain::{
        course_placement_solver_config, AudienceSegment, ClassPartLink, Course, CourseToCourseConstraint, DetachedStudent, Division,
        GroupDemand, HalfBoardDay, HalfBoardProfile, HalfBoardWindow, Preference, ResourceConstraint, Schedule, SiteResource, SiteSegment, SiteTravel, Teacher, TeacherSegment, Timeslot,
        // Frontière JSON/serde (plan_migration_multi_solver.md §5.2, annexe) — voir le
        // commentaire de module dans domain.rs juste avant `TimeslotInput`.
        ClassPartLinkInput, CourseInput, CourseToCourseConstraintInput, DivisionInput,
        GroupDemandInput, HalfBoardInput, HalfBoardProfileInput, HalfBoardServiceInput, PreferenceInput,
        OccupancySegmentInput, ResourceConstraintInput, ScheduleInput, SiteResourceInput, SiteSegmentInput, SiteTravelInput, SitesInput, TimeslotInput,
    };
}

/// Gestionnaire de résolutions retenues (plan_migration_multi_solver.md §2.1.b) — `&'static self`
/// exigé par `SolverManager::solve` (voir son commentaire : « solve methods take `&'static self` »),
/// d'où un `static` plutôt qu'une valeur possédée par l'appelant, même motif que l'exemple
/// "Quick Start" du crate `solverforge` (`static MANAGER: SolverManager<Schedule> = SolverManager::
/// new();`). Vit dans `klepsydrix_solver_core` (pas `klepsydrix_solver_py`) : `SolverManager` n'a
/// rien de spécifique à PyO3, et le futur `klepsydrix_solver_wasm` en aura besoin de la même façon
/// (voir le commentaire du `[dependencies]` de ce crate). 16 jobs concurrents au maximum (`MAX_JOBS`
/// du crate) — largement suffisant, une seule école résout à la fois côté Skolastix (voir
/// solver_orchestration.py, `_SOLVE_SEMAPHORE`).
pub static MANAGER: solverforge::SolverManager<Schedule> = solverforge::SolverManager::new();

// Hors de `planning_model!` ci-dessus (pas de domaine/contrainte, juste une opération de lecture
// sur `Schedule` déjà construit) — voir heatmap.rs pour le détail, plan_migration_multi_solver.md
// §5.4.
pub mod heatmap;

// Score détaillé (total et détail par règle), partagé par le serveur et le navigateur — voir
// score.rs (audit d'architecture, BACK-1).
pub mod score;

// Mesures de l'emploi du temps en base pour le tableau de bord (trous, violations par cours) —
// lecture seule, comme heatmap.rs ; voir quality.rs et architecture.md § 28.Q.
pub mod quality;

#[cfg(test)]
mod solve_tests;
