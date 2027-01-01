//! `#[pyfunction]` appelées par `solverforge_engine/course_placement_adapter.py` (futur) et, pour
//! l'instant, directement par les tests paramétrés de `test_solver.py` (plan_migration_multi_solver.md
//! §2.2 point 2, "cas particulier" des fonctions pures sans DB) — zéro logique ici, relais direct
//! vers `klepsydrix_solver_core::course_placement`.

use std::collections::HashMap;

use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;

use klepsydrix_solver_core::course_placement::{
    ClassPartLinkInput, CourseInput, CourseToCourseConstraintInput, DivisionInput, GroupDemandInput,
    DetachedStudent, HalfBoardInput, HalfBoardProfileInput, HalfBoardServiceInput, PreferenceInput,
    OccupancySegmentInput, ResourceConstraintInput, Schedule, ScheduleInput, SiteResourceInput, SiteSegmentInput, SiteTravelInput, SitesInput,
    TimeslotInput, MANAGER,
};
use klepsydrix_solver_core::course_placement::quality::{placement_issues, progress_metrics, timetable_quality, QualityProfile};
use klepsydrix_solver_core::course_placement::score::score_detail;
use solverforge::SolverEvent;

/// Miroirs PyO3 de `TimeslotInput`/`PreferenceInput`/`CourseInput`/... (`klepsydrix_solver_core::
/// course_placement`, voir le commentaire de module juste avant `TimeslotInput` dans `domain.rs`)
/// — mêmes champs, mêmes noms, mêmes types : `#[derive(FromPyObject)]` les extrait PAR ATTRIBUT
/// (comportement par défaut, pas de `#[pyo3(item)]`), donc l'objet Python appelant doit exposer
/// chaque champ comme ATTRIBUT (ex: `types.SimpleNamespace`), pas comme clé de dict. Chaque `impl
/// From<PyXxx> for XxxInput` ci-dessous est une COPIE MÉCANIQUE, champ à champ, zéro règle
/// métier : la VRAIE conversion (`week_type_choice_idx` calculé, `*_x10` arrondi, `type` ->
/// `kind`) vit maintenant UNE SEULE FOIS, dans `impl From<XxxInput> for Xxx` (`domain.rs`,
/// partagée avec `klepsydrix_solver_wasm`) — ce fichier ne la duplique plus (plan_migration_
/// multi_solver.md §5.2, annexe).
#[derive(FromPyObject)]
struct PyTimeslot {
    index: usize,
    day_of_week: i64,
    minutes_from_midnight: i64,
    absolute_end_of_day: i64,
    noon_boundary_minutes: i64,
    morning_break_minutes: Option<i64>,
    afternoon_break_minutes: Option<i64>,
}

impl From<PyTimeslot> for TimeslotInput {
    fn from(ts: PyTimeslot) -> Self {
        TimeslotInput {
            index: ts.index,
            day_of_week: ts.day_of_week,
            minutes_from_midnight: ts.minutes_from_midnight,
            absolute_end_of_day: ts.absolute_end_of_day,
            noon_boundary_minutes: ts.noon_boundary_minutes,
            morning_break_minutes: ts.morning_break_minutes,
            afternoon_break_minutes: ts.afternoon_break_minutes,
        }
    }
}

#[derive(FromPyObject)]
struct PyPreference {
    id: usize,
    resource_type: String,
    // `i64`, PAS `usize` — voir le commentaire de `Preference::resource_id` dans `domain.rs`
    // (sentinelle `-1` de `classroom_group_capacity`).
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

/// Miroir PyO3 de la vraie `PlanningGroupDemand` — voir `domain.rs::GroupDemandInput`.
#[derive(FromPyObject)]
struct PyGroupDemand {
    id: usize,
    course_id: usize,
    demand_key: String,
    group_id: usize,
    needed_count: i64,
    group_leaf_ids: Vec<usize>,
}

impl From<PyGroupDemand> for GroupDemandInput {
    fn from(d: PyGroupDemand) -> Self {
        GroupDemandInput {
            id: d.id,
            course_id: d.course_id,
            demand_key: d.demand_key,
            group_id: d.group_id,
            needed_count: d.needed_count,
            group_leaf_ids: d.group_leaf_ids,
        }
    }
}

#[derive(FromPyObject)]
struct PyCourse {
    id: usize,
    parent_id: Option<usize>,
    subject_id: Option<usize>,
    duration_minutes: i64,
    period_mask: i64,
    // `week_type` : la valeur de DÉPART (`None` pour un cours "Q" pas encore résolu — voir le
    // commentaire de `domain.rs::Course::week_type_range`) ; `week_type_range` : la plage légale
    // (`["W"]` ou `["A","B"]`, miroir de `PlanningCourse.week_type_range` côté Python). Toujours
    // fournis explicitement par l'appelant Python (test ou futur adaptateur), comme
    // `pedagogic_weight_total` ci-dessous — aucun défaut implicite possible à cette frontière
    // PyO3 (voir son commentaire).
    week_type: Option<String>,
    week_type_range: Vec<String>,
    teacher_ids: Vec<usize>,
    non_teaching_staff_ids: Vec<usize>,
    // `[(student_id, begin_day, end_day)]` — toujours fourni par l'appelant Python (pas de
    // défaut à cette frontière PyO3, voir `pedagogic_weight_total` plus bas).
    detached_students: Vec<(usize, i64, i64)>,
    division_ids: Vec<usize>,
    all_division_ids: Vec<usize>,
    leaf_classroom_ids: Vec<usize>,
    class_part_ids: Vec<usize>,
    is_full_class: bool,
    forbid_break_overlap: bool,
    original_timeslot_idx: Option<usize>,
    is_pinned: bool,
    // Gel souple (voir `domain.rs::Course::move_penalized`) — toujours fourni par l'appelant
    // Python, pas de défaut à cette frontière PyO3 (voir `pedagogic_weight_total` plus bas).
    move_penalized: bool,
    timeslot_idx: Option<usize>,
    // `float` côté Python (`pedagogic_weight_total`) — PAS converti ici, voir `domain.rs::
    // CourseInput`/`impl From<CourseInput> for Course` pour la conversion "x10" elle-même. Cette
    // version de `#[derive(FromPyObject)]` (pyo3 0.22.6, `frompyobject.rs` vérifié dans le crate
    // téléchargé) n'a PAS d'attribut `default` — contrairement au défaut Python `PlanningCourse.
    // pedagogic_weight_total: float = 0.0`, l'attribut DOIT être présent sur l'objet passé par
    // `score_course_placement` ; `_rust_course` (test_solver.py) lui donne un défaut Python
    // explicite `0.0` pour ne pas casser les appels existants.
    pedagogic_weight_total: f64,
}

impl From<PyCourse> for CourseInput {
    fn from(c: PyCourse) -> Self {
        CourseInput {
            id: c.id,
            parent_id: c.parent_id,
            subject_id: c.subject_id,
            duration_minutes: c.duration_minutes,
            period_mask: c.period_mask,
            week_type: c.week_type,
            week_type_range: c.week_type_range,
            teacher_ids: c.teacher_ids,
            non_teaching_staff_ids: c.non_teaching_staff_ids,
            detached_students: c
                .detached_students
                .into_iter()
                .map(|(student_id, begin_day, end_day)| DetachedStudent { student_id, begin_day, end_day })
                .collect(),
            division_ids: c.division_ids,
            all_division_ids: c.all_division_ids,
            leaf_classroom_ids: c.leaf_classroom_ids,
            class_part_ids: c.class_part_ids,
            is_full_class: c.is_full_class,
            forbid_break_overlap: c.forbid_break_overlap,
            original_timeslot_idx: c.original_timeslot_idx,
            is_pinned: c.is_pinned,
            move_penalized: c.move_penalized,
            timeslot_idx: c.timeslot_idx,
            pedagogic_weight_total: c.pedagogic_weight_total,
        }
    }
}

#[derive(FromPyObject)]
struct PyClassPartLink {
    id: usize,
    class_part_a_id: usize,
    class_part_b_id: usize,
}

impl From<PyClassPartLink> for ClassPartLinkInput {
    fn from(l: PyClassPartLink) -> Self {
        ClassPartLinkInput {
            id: l.id,
            class_part_a_id: l.class_part_a_id,
            class_part_b_id: l.class_part_b_id,
        }
    }
}

/// `Teacher` n'a qu'un `id` (voir domain.rs) — pas de struct `PyTeacher` dédiée, `teacher_ids:
/// Vec<usize>` du côté Python se transforme directement en `Vec<Teacher>`.
#[derive(FromPyObject)]
struct PyResourceConstraint {
    // `i64`, PAS `usize` — voir le commentaire de `domain.rs::ResourceConstraint::id` (ids
    // NÉGATIFS délibérés pour les lignes synthétisées depuis `SubjectToSubjectConstraint`).
    id: i64,
    resource_type: String,
    resource_id: usize,
    // `f64`, PAS `i64` : la colonne BDD (`ResourceConstraint.max_hours_per_day/am/pm`,
    // `backend/app/models/constraint.py`) est un vrai `Float` SQLAlchemy — `#[derive(FromPyObject)]`
    // en `i64` rejette STRICTEMENT tout `float` Python, même une valeur entière comme `2.0`
    // (pyo3 ne coerce jamais implicitement). Jamais détecté avant que ce champ traverse cette
    // frontière avec une VRAIE valeur issue de la colonne Float (tous les tests différentiels
    // passent un `int` littéral codé en dur, `max_hours_per_day=2`, jamais un `float`) — converti
    // en `i64` dans `impl From<ResourceConstraintInput> for ResourceConstraint` (domain.rs),
    // même convention que `PyDivision` plus bas pour ses propres champs `float`.
    max_hours_per_day: Option<f64>,
    max_hours_per_am: Option<f64>,
    max_hours_per_pm: Option<f64>,
    only_one_half_day_per_day: bool,
    late_start_time: Option<String>,
    late_start_days_per_week: Option<i64>,
    early_end_time: Option<String>,
    early_end_days_per_week: Option<i64>,
    max_presence_days_per_week: Option<i64>,
    min_free_days_per_week: Option<i64>,
    max_worked_am_per_week: Option<i64>,
    max_worked_pm_per_week: Option<i64>,
    max_gap_hours_per_week: i64,
    target_subject_b_id: Option<usize>,
    incompatible_same_half_day: bool,
    incompatible_same_day: bool,
    incompatible_two_consecutive_days: bool,
    prevent_consecutive_a_then_b: bool,
    prevent_consecutive_b_then_a: bool,
    weekly_order: String,
    group_course_order: String,
    max_separation: String,
    division_ids: Vec<usize>,
    is_optional: bool,
    max_presence_hours_per_day: Option<f64>,
    min_free_half_days_per_week: Option<i64>,
    min_free_half_days_between: Option<i64>,
    max_hours_per_half_day: Option<f64>,
    grid_day_count: i64,
}

impl From<PyResourceConstraint> for ResourceConstraintInput {
    fn from(rc: PyResourceConstraint) -> Self {
        ResourceConstraintInput {
            id: rc.id,
            resource_type: rc.resource_type,
            resource_id: rc.resource_id,
            max_hours_per_day: rc.max_hours_per_day,
            max_hours_per_am: rc.max_hours_per_am,
            max_hours_per_pm: rc.max_hours_per_pm,
            only_one_half_day_per_day: rc.only_one_half_day_per_day,
            late_start_time: rc.late_start_time,
            late_start_days_per_week: rc.late_start_days_per_week,
            early_end_time: rc.early_end_time,
            early_end_days_per_week: rc.early_end_days_per_week,
            max_presence_days_per_week: rc.max_presence_days_per_week,
            min_free_days_per_week: rc.min_free_days_per_week,
            max_worked_am_per_week: rc.max_worked_am_per_week,
            max_worked_pm_per_week: rc.max_worked_pm_per_week,
            max_gap_hours_per_week: rc.max_gap_hours_per_week,
            target_subject_b_id: rc.target_subject_b_id,
            incompatible_same_half_day: rc.incompatible_same_half_day,
            incompatible_same_day: rc.incompatible_same_day,
            incompatible_two_consecutive_days: rc.incompatible_two_consecutive_days,
            prevent_consecutive_a_then_b: rc.prevent_consecutive_a_then_b,
            prevent_consecutive_b_then_a: rc.prevent_consecutive_b_then_a,
            weekly_order: rc.weekly_order,
            group_course_order: rc.group_course_order,
            max_separation: rc.max_separation,
            division_ids: rc.division_ids,
            is_optional: rc.is_optional,
            max_presence_hours_per_day: rc.max_presence_hours_per_day,
            min_free_half_days_per_week: rc.min_free_half_days_per_week,
            min_free_half_days_between: rc.min_free_half_days_between,
            max_hours_per_half_day: rc.max_hours_per_half_day,
            grid_day_count: rc.grid_day_count,
        }
    }
}

/// Miroir PyO3 de la vraie `PlanningDivision` — `max_pedagogic_weight_per_day/morning/afternoon`
/// restent des `float` Python ici (comme l'original) ; conversion en entier "x10" dans `impl
/// From<DivisionInput> for Division` (domain.rs : le struct Rust les stocke PRÉ-CONVERTIS, `f64`
/// n'implémentant pas `Eq`), pas ici.
#[derive(FromPyObject)]
struct PyDivision {
    id: usize,
    max_pedagogic_weight_per_day: Option<f64>,
    max_pedagogic_weight_per_morning: Option<f64>,
    max_pedagogic_weight_per_afternoon: Option<f64>,
}

impl From<PyDivision> for DivisionInput {
    fn from(d: PyDivision) -> Self {
        DivisionInput {
            id: d.id,
            max_pedagogic_weight_per_day: d.max_pedagogic_weight_per_day,
            max_pedagogic_weight_per_morning: d.max_pedagogic_weight_per_morning,
            max_pedagogic_weight_per_afternoon: d.max_pedagogic_weight_per_afternoon,
        }
    }
}

/// Miroir PyO3 de la vraie `PlanningCourseToCourseConstraint` — `type` est un mot-clé réservé en
/// Rust : le champ Python `type` est remappé vers le champ Rust `kind` via `#[pyo3(attribute(
/// "type"))]` (seule forme d'attribut supportée par `#[derive(FromPyObject)]` en pyo3 0.22.6,
/// voir `frompyobject.rs` du crate téléchargé — pas de renommage implicite sans elle ; même
/// renommage, via `#[serde(rename = "type")]` cette fois, sur `CourseToCourseConstraintInput`,
/// domain.rs).
#[derive(FromPyObject)]
struct PyCourseToCourseConstraint {
    id: usize,
    #[pyo3(attribute("type"))]
    kind: String,
    // `Option`, pas `String` — voir le commentaire de `CourseToCourseConstraint::scope` dans
    // `domain.rs` (None pour ORDER/FORBID_CONSECUTIVE).
    scope: Option<String>,
    custom_half_days: Option<i64>,
    course_ids: Vec<usize>,
    is_optional: bool,
}

impl From<PyCourseToCourseConstraint> for CourseToCourseConstraintInput {
    fn from(c: PyCourseToCourseConstraint) -> Self {
        CourseToCourseConstraintInput {
            id: c.id,
            kind: c.kind,
            scope: c.scope,
            custom_half_days: c.custom_half_days,
            course_ids: c.course_ids,
            is_optional: c.is_optional,
        }
    }
}

/// Demi-pension (spec.md BR-006) : miroirs PyO3 de `HalfBoardInput`, lus par attribut comme les
/// autres (`half_board_collection.py` côté Python). Paramètre `half_board` facultatif de chaque
/// fonction : absent (`None`), la demi-pension est sans effet — appels directs des tests.
#[derive(FromPyObject)]
struct PyHalfBoardService {
    start_minutes: i64,
    end_minutes: i64,
    days: Vec<i64>,
    for_divisions: bool,
    for_teachers: bool,
    capacity: Option<i64>,
}

#[derive(FromPyObject)]
struct PyHalfBoardProfile {
    id: usize,
    division_id: usize,
    seats_by_day: Vec<i64>,
    course_ids: Vec<usize>,
}

#[derive(FromPyObject)]
struct PyHalfBoard {
    step_minutes: i64,
    services: Vec<PyHalfBoardService>,
    profiles: Vec<PyHalfBoardProfile>,
    exempt_teacher_ids: Vec<usize>,
    exempt_division_ids: Vec<usize>,
    // Paramètre HALF_BOARD_BALANCE (équilibrage des services).
    balance: bool,
}

impl From<PyHalfBoard> for HalfBoardInput {
    fn from(h: PyHalfBoard) -> Self {
        HalfBoardInput {
            step_minutes: h.step_minutes,
            services: h
                .services
                .into_iter()
                .map(|s| HalfBoardServiceInput {
                    start_minutes: s.start_minutes,
                    end_minutes: s.end_minutes,
                    days: s.days,
                    for_divisions: s.for_divisions,
                    for_teachers: s.for_teachers,
                    capacity: s.capacity,
                })
                .collect(),
            profiles: h
                .profiles
                .into_iter()
                .map(|p| HalfBoardProfileInput { id: p.id, division_id: p.division_id, seats_by_day: p.seats_by_day, course_ids: p.course_ids })
                .collect(),
            exempt_teacher_ids: h.exempt_teacher_ids,
            exempt_division_ids: h.exempt_division_ids,
            balance: h.balance,
        }
    }
}

/// Sites distants (spec.md BR-007) : miroirs PyO3 de `SitesInput`, lus par attribut
/// (`sites_collection.py`, mis en forme par l'adaptateur SolverForge). Paramètre `sites` facultatif
/// de chaque fonction : absent (`None`), les règles de site sont sans effet.
#[derive(FromPyObject)]
struct PySiteTravel {
    site_a_id: i64,
    site_b_id: i64,
    duration_minutes: i64,
    teacher_breaks_only: bool,
    division_breaks_only: bool,
}

#[derive(FromPyObject)]
struct PySiteResource {
    id: usize,
    audience: String,
    max_changes_per_day: Option<i64>,
    max_changes_per_week: Option<i64>,
}

#[derive(FromPyObject)]
struct PySiteSegment {
    course_id: usize,
    resource_id: usize,
    offset_minutes: i64,
    duration_minutes: i64,
    site_id: Option<i64>,
}

#[derive(FromPyObject)]
struct PySites {
    step_minutes: i64,
    pause_minutes: Vec<i64>,
    travels: Vec<PySiteTravel>,
    resources: Vec<PySiteResource>,
    segments: Vec<PySiteSegment>,
}

impl From<PySites> for SitesInput {
    fn from(s: PySites) -> Self {
        SitesInput {
            step_minutes: s.step_minutes,
            pause_minutes: s.pause_minutes,
            travels: s
                .travels
                .into_iter()
                .map(|t| SiteTravelInput {
                    site_a_id: t.site_a_id,
                    site_b_id: t.site_b_id,
                    duration_minutes: t.duration_minutes,
                    teacher_breaks_only: t.teacher_breaks_only,
                    division_breaks_only: t.division_breaks_only,
                })
                .collect(),
            resources: s
                .resources
                .into_iter()
                .map(|r| SiteResourceInput { id: r.id, audience: r.audience, max_changes_per_day: r.max_changes_per_day, max_changes_per_week: r.max_changes_per_week })
                .collect(),
            segments: s
                .segments
                .into_iter()
                .map(|g| SiteSegmentInput {
                    course_id: g.course_id,
                    resource_id: g.resource_id,
                    offset_minutes: g.offset_minutes,
                    duration_minutes: g.duration_minutes,
                    site_id: g.site_id,
                })
                .collect(),
        }
    }
}

/// Calcul par séance, étape 1 (proposition_decomposition_cours.md, lot 3 bis) : miroir PyO3 de
/// `OccupancySegmentInput`, lu par attribut (`occupancy_collection.py`, mis à plat par l'adaptateur
/// SolverForge). Paramètre `occupancy` facultatif de chaque fonction : vide, le bloc entier de chaque
/// cours fait foi pour les trous, comme avant.
#[derive(FromPyObject)]
struct PyOccupancySegment {
    course_id: usize,
    kind: String,
    resource_id: usize,
    offset_minutes: i64,
    duration_minutes: i64,
    week_type: String,
    division_ids: Vec<usize>,
    direct_division_ids: Vec<usize>,
    class_part_ids: Vec<usize>,
}

impl From<PyOccupancySegment> for OccupancySegmentInput {
    fn from(o: PyOccupancySegment) -> Self {
        OccupancySegmentInput {
            course_id: o.course_id,
            kind: o.kind,
            resource_id: o.resource_id,
            offset_minutes: o.offset_minutes,
            duration_minutes: o.duration_minutes,
            week_type: o.week_type,
            division_ids: o.division_ids,
            direct_division_ids: o.direct_division_ids,
            class_part_ids: o.class_part_ids,
        }
    }
}

/// Score un `Schedule` (toutes les contraintes réelles portées à date, voir
/// `klepsydrix_solver_core::course_placement::define_constraints`) à partir de tuples scalaires
/// `Timeslot`/`Course` — PAS encore le vrai `build_problem` (celui-ci viendra une fois
/// `course_placement_common.gather_course_placement_data` câblé sur ce crate, §2.1.b). Appelée
/// pour l'instant directement par les tests différentiels de `test_solver.py` (plan_migration_
/// multi_solver.md §2.2 point 2/3), qui comparent chaque contrainte au score Timefold équivalent
/// (`calculate_course_heatmap`/`explain_timetable_score`).
///
/// Retourne `(hard_total, soft_total, par_contrainte)`, `par_contrainte` étant un dict Python
/// `{nom_contrainte: (hard, soft, nombre_de_matches)}` — même structure que les `reasons`/
/// `matches` déjà exposés côté Python (`calculate_course_heatmap`/`explain_timetable_score`), pour
/// qu'un test puisse aller chercher directement la contrainte qu'il vérifie sans que les autres
/// contraintes actives n'interfèrent dans l'assertion.
///
/// `timeslots`/`courses`/`preferences` sont des objets Python quelconques à attributs nommés
/// (`types.SimpleNamespace` côté test, voir `_rust_ts`/`_rust_course`/`_rust_pref` de
/// `test_solver.py`) extraits via `#[derive(FromPyObject)]` PAR ATTRIBUT (`obj.getattr(nom_du_
/// champ)`, voir `PyCourse`/`PyTimeslot`/`PyPreference` plus bas) — PAS des tuples positionnels
/// comme l'ancienne version de cette fonction (`score_teacher_conflict`) : `pyo3` 0.22 plafonne
/// les tuples à 12 éléments (`src/types/tuple.rs::tuple_conversion!`, vérifié directement dans le
/// crate téléchargé), et `Course` en a déjà dépassé largement ce nombre. Une struct nommée n'a pas
/// cette limite et reste lisible/maintenable au fil des contraintes futures (chaque nouveau champ
/// = un ajout nommé, jamais un décalage de position à répercuter partout).
/// Construit un `Schedule` à partir des mêmes `PyXxx` que `score_course_placement`/
/// `solve_course_placement`, traduits en `XxxInput` (`klepsydrix_solver_core`, copie mécanique)
/// puis assemblés par l'unique `impl From<ScheduleInput> for Schedule` (domain.rs) — factorisé
/// ici pour ne pas dupliquer cette traduction entre les deux fonctions, qui ne diffèrent qu'après
/// (scorer vs résoudre), et partagé avec `klepsydrix_solver_wasm` pour la VRAIE conversion.
#[allow(clippy::too_many_arguments)]
fn build_schedule(
    timeslots: Vec<PyTimeslot>,
    courses: Vec<PyCourse>,
    preferences: Vec<PyPreference>,
    class_part_links: Vec<PyClassPartLink>,
    teacher_ids: Vec<usize>,
    resource_constraints: Vec<PyResourceConstraint>,
    divisions: Vec<PyDivision>,
    course_to_course_constraints: Vec<PyCourseToCourseConstraint>,
    group_demands: Vec<PyGroupDemand>,
    half_board: Option<PyHalfBoard>,
    sites: Option<PySites>,
    occupancy: Vec<PyOccupancySegment>,
    spent_limit_seconds: u64,
    best_score_feasible: bool,
    unimproved_spent_limit_seconds: Option<u64>,
) -> Schedule {
    ScheduleInput {
        timeslots: timeslots.into_iter().map(TimeslotInput::from).collect(),
        courses: courses.into_iter().map(CourseInput::from).collect(),
        preferences: preferences.into_iter().map(PreferenceInput::from).collect(),
        class_part_links: class_part_links.into_iter().map(ClassPartLinkInput::from).collect(),
        teacher_ids,
        resource_constraints: resource_constraints.into_iter().map(ResourceConstraintInput::from).collect(),
        divisions: divisions.into_iter().map(DivisionInput::from).collect(),
        course_to_course_constraints: course_to_course_constraints
            .into_iter()
            .map(CourseToCourseConstraintInput::from)
            .collect(),
        group_demands: group_demands.into_iter().map(GroupDemandInput::from).collect(),
        spent_limit_seconds,
        best_score_feasible,
        unimproved_spent_limit_seconds,
        half_board: half_board.map(HalfBoardInput::from),
        sites: sites.map(SitesInput::from),
        occupancy: occupancy.into_iter().map(OccupancySegmentInput::from).collect(),
        quality_profiles: Vec::new(),
    }
    .into()
}

#[pyfunction]
#[pyo3(signature = (timeslots, courses, preferences=Vec::new(), class_part_links=Vec::new(), teacher_ids=Vec::new(), resource_constraints=Vec::new(), divisions=Vec::new(), course_to_course_constraints=Vec::new(), group_demands=Vec::new(), half_board=None, sites=None, occupancy=Vec::new()))]
fn score_course_placement(
    timeslots: Vec<PyTimeslot>,
    courses: Vec<PyCourse>,
    preferences: Vec<PyPreference>,
    class_part_links: Vec<PyClassPartLink>,
    teacher_ids: Vec<usize>,
    resource_constraints: Vec<PyResourceConstraint>,
    divisions: Vec<PyDivision>,
    course_to_course_constraints: Vec<PyCourseToCourseConstraint>,
    group_demands: Vec<PyGroupDemand>,
    half_board: Option<PyHalfBoard>,
    sites: Option<PySites>,
    occupancy: Vec<PyOccupancySegment>,
) -> (i64, i64, i64, HashMap<String, (i64, i64, i64, usize)>) {
    // `analyze()` (scoring pur, ci-dessous) ne regarde jamais `config` — les 3 derniers paramètres
    // de `build_schedule` n'existent sur `Schedule` que pour `solve_course_placement` (véhicule de
    // `course_placement_solver_config`, voir domain.rs) ; des valeurs quelconques suffisent ici.
    let schedule = build_schedule(
        timeslots, courses, preferences, class_part_links, teacher_ids, resource_constraints,
        divisions, course_to_course_constraints, group_demands, half_board, sites, occupancy, 0, false, None,
    );
    // Même calcul que le navigateur (`klepsydrix_solver_wasm::course_placement_score`) : un seul
    // code, `score::score_detail` (un `analyze()` agrégé par nom de règle, doublons de nom sommés —
    // voir son commentaire), pour que le score du mode client soit identique à celui du serveur.
    let detail = score_detail(&schedule);
    let breakdown: HashMap<String, (i64, i64, i64, usize)> = detail
        .constraints
        .into_iter()
        .map(|c| (c.name, (c.hard, c.medium, c.soft, c.count)))
        .collect();
    (detail.hard, detail.medium, detail.soft, breakdown)
}

/// Trous hebdomadaires de l'emploi du temps en base (tableau de bord, architecture.md § 28.Q) —
/// relais direct vers `klepsydrix_solver_core::course_placement::quality::timetable_quality`.
/// `profiles` : liste de tuples `(id, division_id, [class_part_id, ...])`. Retourne
/// `([(teacher_id, minutes)], [(profile_id, minutes)])`.
#[pyfunction]
#[pyo3(signature = (timeslots, courses, profiles, preferences=Vec::new(), class_part_links=Vec::new(), teacher_ids=Vec::new(), resource_constraints=Vec::new(), divisions=Vec::new(), course_to_course_constraints=Vec::new(), group_demands=Vec::new(), half_board=None, sites=None, occupancy=Vec::new()))]
#[allow(clippy::too_many_arguments)]
fn course_placement_quality(
    timeslots: Vec<PyTimeslot>,
    courses: Vec<PyCourse>,
    profiles: Vec<(usize, usize, Vec<usize>, Vec<usize>, Vec<usize>)>,
    preferences: Vec<PyPreference>,
    class_part_links: Vec<PyClassPartLink>,
    teacher_ids: Vec<usize>,
    resource_constraints: Vec<PyResourceConstraint>,
    divisions: Vec<PyDivision>,
    course_to_course_constraints: Vec<PyCourseToCourseConstraint>,
    group_demands: Vec<PyGroupDemand>,
    half_board: Option<PyHalfBoard>,
    sites: Option<PySites>,
    occupancy: Vec<PyOccupancySegment>,
) -> (Vec<(usize, i64)>, Vec<(usize, i64)>) {
    let schedule = build_schedule(
        timeslots, courses, preferences, class_part_links, teacher_ids, resource_constraints,
        divisions, course_to_course_constraints, group_demands, half_board, sites, occupancy, 0, false, None,
    );
    let profiles: Vec<QualityProfile> = profiles
        .into_iter()
        .map(|(id, division_id, class_part_ids, added_course_ids, removed_course_ids)| QualityProfile {
            id, division_id, class_part_ids, added_course_ids, removed_course_ids, student_count: 1,
        })
        .collect();
    let report = timetable_quality(&schedule, &profiles);
    (report.teachers, report.profiles)
}

/// Cours placés qui enfreignent une règle stricte, et lesquelles (tableau de bord, architecture.md
/// § 28.Q) — relais vers `quality::placement_issues`. Retourne `[(course_id, [(contrainte,
/// impact_hard), ...])]`.
#[pyfunction]
#[pyo3(signature = (timeslots, courses, preferences=Vec::new(), class_part_links=Vec::new(), teacher_ids=Vec::new(), resource_constraints=Vec::new(), divisions=Vec::new(), course_to_course_constraints=Vec::new(), group_demands=Vec::new(), half_board=None, sites=None, occupancy=Vec::new()))]
#[allow(clippy::too_many_arguments)]
fn course_placement_issues(
    timeslots: Vec<PyTimeslot>,
    courses: Vec<PyCourse>,
    preferences: Vec<PyPreference>,
    class_part_links: Vec<PyClassPartLink>,
    teacher_ids: Vec<usize>,
    resource_constraints: Vec<PyResourceConstraint>,
    divisions: Vec<PyDivision>,
    course_to_course_constraints: Vec<PyCourseToCourseConstraint>,
    group_demands: Vec<PyGroupDemand>,
    half_board: Option<PyHalfBoard>,
    sites: Option<PySites>,
    occupancy: Vec<PyOccupancySegment>,
) -> Vec<(usize, Vec<(String, i64)>)> {
    let schedule = build_schedule(
        timeslots, courses, preferences, class_part_links, teacher_ids, resource_constraints,
        divisions, course_to_course_constraints, group_demands, half_board, sites, occupancy, 0, false, None,
    );
    placement_issues(&schedule)
        .into_iter()
        .map(|issue| (issue.course_id, issue.constraints))
        .collect()
}

/// Heatmap d'un cours (plan_migration_multi_solver.md §5.4) — relais direct vers
/// `klepsydrix_solver_core::course_placement::heatmap::heatmap_for_course`, réutilisée TEL QUEL
/// par `klepsydrix_solver_wasm` (navigateur) : zéro algorithme de scoring dupliqué entre les deux
/// chemins. Remplace l'ancienne boucle Python (`course_placement_adapter.py::_calculate_course_
/// heatmap_solverforge`, qui reconstruisait un `Schedule` complet par créneau candidat via CE
/// MÊME binding, en boucle côté Python) — ici la boucle tourne entièrement côté Rust, un seul
/// appel PyO3.
///
/// `overrides` : toujours vide côté serveur (voir docstring de `CourseOverride`,
/// `klepsydrix_solver_core`) — présent uniquement pour partager EXACTEMENT la même signature que
/// le futur export `klepsydrix_solver_wasm::course_placement_heatmap`.
///
/// Retourne `{timeslot_idx: (delta_hard, delta_medium, delta_soft, [(nom_contrainte, impact_hard,
/// impact_medium, impact_soft)])}` — PAS de traduction vers un `timeslot_id` BDD réel ici : comme pour
/// `solve_course_placement` (voir son docstring), cette traduction reste un détail de l'appelant
/// Python (`problem.timeslot_id_by_index`), jamais de ce binding.
#[pyfunction]
#[pyo3(signature = (timeslots, courses, course_id, preferences=Vec::new(), class_part_links=Vec::new(), teacher_ids=Vec::new(), resource_constraints=Vec::new(), divisions=Vec::new(), course_to_course_constraints=Vec::new(), group_demands=Vec::new(), half_board=None, sites=None, occupancy=Vec::new()))]
#[allow(clippy::too_many_arguments)]
fn score_course_placement_heatmap(
    timeslots: Vec<PyTimeslot>,
    courses: Vec<PyCourse>,
    course_id: usize,
    preferences: Vec<PyPreference>,
    class_part_links: Vec<PyClassPartLink>,
    teacher_ids: Vec<usize>,
    resource_constraints: Vec<PyResourceConstraint>,
    divisions: Vec<PyDivision>,
    course_to_course_constraints: Vec<PyCourseToCourseConstraint>,
    group_demands: Vec<PyGroupDemand>,
    half_board: Option<PyHalfBoard>,
    sites: Option<PySites>,
    occupancy: Vec<PyOccupancySegment>,
) -> HashMap<usize, (i64, i64, i64, Vec<(String, i64, i64, i64)>)> {
    let schedule = build_schedule(
        timeslots, courses, preferences, class_part_links, teacher_ids, resource_constraints,
        divisions, course_to_course_constraints, group_demands, half_board, sites, occupancy, 0, false, None,
    );
    klepsydrix_solver_core::course_placement::heatmap::heatmap_for_course(&schedule, course_id, &[])
        .into_iter()
        .map(|entry| {
            let reasons = entry
                .reasons
                .into_iter()
                .map(|r| (r.name, r.impact_hard, r.impact_medium, r.impact_soft))
                .collect();
            (entry.timeslot_idx, (entry.hard, entry.medium, entry.soft, reasons))
        })
        .collect()
}

/// Handle annulable remonté à `on_started` (plan_migration_multi_solver.md §2.1.b,
/// `engine_protocol.SolverEngine.run_solve` : « `on_started(handle)` ... `handle` doit exposer une
/// méthode `terminate_early()` » — même convention que le `Solver` Timefold remonté tel quel par
/// `course_placement_adapter.py::_run_solve`). `terminate_early` avale toute erreur de `MANAGER.
/// cancel` (job déjà terminal, le plus souvent) : côté Timefold, `Solver.terminate_early()` est
/// déjà un no-op silencieux dans ce cas, pas une raison de lever côté Python.
#[pyclass]
struct SolveHandle {
    job_id: usize,
}

#[pymethods]
impl SolveHandle {
    fn terminate_early(&self) {
        let _ = MANAGER.cancel(self.job_id);
    }
}

/// Résout RÉELLEMENT un `Schedule` COURSE_PLACEMENT (`solverforge::SolverManager`, PREMIÈRE vraie
/// résolution de tout ce portage — `score_course_placement` ci-dessus ne fait qu'`analyze()`, un
/// calcul de score ponctuel) — implémentation de `engine_protocol.SolverEngine.run_solve` côté
/// SolverForge (plan_migration_multi_solver.md §2.1.b).
///
/// `on_progress`/`on_started` sont de simples `PyObject` appelables (`None` accepté, pour les
/// appels directs hors adaptateur — tests, `klepsydrix_solver_core::course_placement::solve_tests`
/// pour l'équivalent sans PyO3) : `on_started(handle)` est appelé une seule fois, juste après le
/// démarrage du job et AVANT le blocage (même contrat que `_run_solve` côté Timefold) ;
/// `on_progress(hard, medium, soft)` à chaque nouvelle meilleure solution (`SolverEvent::
/// BestSolution`).
///
/// Retourne `(hard, medium, soft, {course_id: (timeslot_idx, week_type)})` — PAS le `Schedule` entier
/// réassemblé : les seules données que l'appelant Python n'a pas déjà (il a construit
/// `timeslots`/`courses` lui-même) sont les DEUX variables de décision que le solveur a choisies
/// pour chaque cours — `timeslot_idx` (index dans la liste `timeslots` d'origine, même espace que
/// `PyCourse.timeslot_idx`, `None` si resté non placé) et `week_type` (toujours une `String`, PAS
/// un `Option` — voir `domain.rs::Course::week_type_choice_idx`/`week_type()` : la variable de
/// décision peut rester légitimement non assignée depuis `allows_unassigned`, mais `week_type()`
/// lui substitue alors un repli sûr côté Rust, donc l'appelant Python ne voit jamais `None` ici,
/// contrairement à `timeslot_idx`).
///
/// `py.allow_threads` libère le GIL pendant `blocking_recv()` (le job tourne sur un thread `rayon`
/// séparé, voir `SolverManager::submit`) — sans ça, tout appel Python concurrent (y compris
/// `SolverState.stop_solving` qui doit pouvoir appeler `handle.terminate_early()` PENDANT que ce
/// thread bloque ici) resterait figé derrière le GIL jusqu'à la fin de cette résolution.
#[pyfunction]
#[pyo3(signature = (
    timeslots, courses, spent_limit_seconds, best_score_feasible=false, unimproved_spent_limit_seconds=None,
    preferences=Vec::new(), class_part_links=Vec::new(), teacher_ids=Vec::new(),
    resource_constraints=Vec::new(), divisions=Vec::new(), course_to_course_constraints=Vec::new(),
    group_demands=Vec::new(), half_board=None, sites=None, occupancy=Vec::new(), on_progress=None, on_started=None,
    quality_profiles=Vec::new(), on_metrics=None,
))]
#[allow(clippy::too_many_arguments)]
fn solve_course_placement(
    py: Python<'_>,
    timeslots: Vec<PyTimeslot>,
    courses: Vec<PyCourse>,
    spent_limit_seconds: u64,
    best_score_feasible: bool,
    unimproved_spent_limit_seconds: Option<u64>,
    preferences: Vec<PyPreference>,
    class_part_links: Vec<PyClassPartLink>,
    teacher_ids: Vec<usize>,
    resource_constraints: Vec<PyResourceConstraint>,
    divisions: Vec<PyDivision>,
    course_to_course_constraints: Vec<PyCourseToCourseConstraint>,
    group_demands: Vec<PyGroupDemand>,
    half_board: Option<PyHalfBoard>,
    sites: Option<PySites>,
    occupancy: Vec<PyOccupancySegment>,
    on_progress: Option<PyObject>,
    on_started: Option<PyObject>,
    quality_profiles: Vec<(usize, usize, Vec<usize>, Vec<usize>, Vec<usize>, usize)>,
    on_metrics: Option<PyObject>,
) -> PyResult<(i64, i64, i64, HashMap<usize, (Option<usize>, String)>)> {
    // Avant TOUT `MANAGER.solve(...)` — voir son commentaire (plan_migration_multi_solver.md
    // §2.1.b) : crash en stack overflow confirmé sous résolution incrémentale réelle pour la
    // famille `teacher_max_hours_*`/`teacher_*_limit` avec la pile par défaut du pool `rayon`
    // global, même en `--release`.
    klepsydrix_solver_core::ensure_large_stack_rayon_pool();

    let mut schedule = build_schedule(
        timeslots, courses, preferences, class_part_links, teacher_ids, resource_constraints,
        divisions, course_to_course_constraints, group_demands, half_board, sites, occupancy,
        spent_limit_seconds, best_score_feasible, unimproved_spent_limit_seconds,
    );
    // Profils d'élèves du suivi d'un calcul (architecture.md § 26.N) : `(id, division_id,
    // [class_part_id], [cours ajoutés], [cours retirés], effectif)`.
    schedule.quality_profiles = quality_profiles
        .into_iter()
        .map(|(id, division_id, class_part_ids, added_course_ids, removed_course_ids, student_count)| QualityProfile {
            id, division_id, class_part_ids, added_course_ids, removed_course_ids, student_count,
        })
        .collect();
    // Mesure de l'état de départ AVANT le lancement (le `Schedule` part au solveur), remise à
    // l'appelant APRÈS `on_started`, qui ouvre la phase côté Python (`SolverState.set_solving`).
    let mut metrics = crate::MetricsReporter::new(on_metrics);
    let initial = metrics.measure(py, &schedule, progress_metrics);

    let (job_id, mut receiver) = MANAGER
        .solve(schedule)
        .map_err(|e| PyRuntimeError::new_err(e.to_string()))?;

    if let Some(on_started) = &on_started {
        on_started.call1(py, (SolveHandle { job_id },))?;
    }
    metrics.send(py, initial)?;

    let mut last_best: Option<Schedule> = None;
    let solution = loop {
        let event = py.allow_threads(|| receiver.blocking_recv());
        match event {
            Some(SolverEvent::BestSolution { metadata, solution }) => {
                if let Some(on_progress) = &on_progress {
                    let score = metadata.best_score.unwrap_or(solverforge::HardMediumSoftScore::ZERO);
                    on_progress.call1(py, (score.hard(), score.medium(), score.soft()))?;
                }
                metrics.report(py, &solution, progress_metrics, false)?;
                last_best = Some(solution);
            }
            Some(SolverEvent::Completed { solution, .. }) => break solution,
            // Annulée/en échec SANS solution portée par l'événement (voir `SolverEvent` du crate) :
            // on retombe sur la dernière meilleure solution connue — même comportement que Timefold
            // (`solver.solve()` renvoie toujours la meilleure solution trouvée, même interrompue).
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

    let assignments = solution.courses.into_iter()
        .map(|c| (c.id, (c.timeslot_idx, c.week_type().to_string())))
        .collect();
    let score = solution.score.unwrap_or(solverforge::HardMediumSoftScore::ZERO);
    Ok((score.hard(), score.medium(), score.soft(), assignments))
}

#[pyfunction]
fn weeks_overlap(w1: &str, w2: &str) -> bool {
    klepsydrix_solver_core::course_placement::weeks_overlap(w1, w2)
}

#[pyfunction]
fn periods_overlap(mask_a: i64, mask_b: i64) -> bool {
    klepsydrix_solver_core::course_placement::periods_overlap(mask_a, mask_b)
}

#[pyfunction]
#[pyo3(signature = (c1_id, c1_parent_id, c2_id, c2_parent_id))]
fn hierarchy_overlap(c1_id: i64, c1_parent_id: Option<i64>, c2_id: i64, c2_parent_id: Option<i64>) -> bool {
    klepsydrix_solver_core::course_placement::hierarchy_overlap(c1_id, c1_parent_id, c2_id, c2_parent_id)
}

#[pyfunction]
#[pyo3(signature = (c1_start, c1_duration, c2_start, c2_duration))]
fn courses_overlap_in_time(c1_start: Option<i64>, c1_duration: i64, c2_start: Option<i64>, c2_duration: i64) -> bool {
    klepsydrix_solver_core::course_placement::courses_overlap_in_time(c1_start, c1_duration, c2_start, c2_duration)
}

pub fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(weeks_overlap, m)?)?;
    m.add_function(wrap_pyfunction!(periods_overlap, m)?)?;
    m.add_function(wrap_pyfunction!(hierarchy_overlap, m)?)?;
    m.add_function(wrap_pyfunction!(courses_overlap_in_time, m)?)?;
    m.add_function(wrap_pyfunction!(score_course_placement, m)?)?;
    m.add_function(wrap_pyfunction!(score_course_placement_heatmap, m)?)?;
    m.add_function(wrap_pyfunction!(course_placement_quality, m)?)?;
    m.add_function(wrap_pyfunction!(course_placement_issues, m)?)?;
    m.add_function(wrap_pyfunction!(solve_course_placement, m)?)?;
    m.add_class::<SolveHandle>()?;
    Ok(())
}
