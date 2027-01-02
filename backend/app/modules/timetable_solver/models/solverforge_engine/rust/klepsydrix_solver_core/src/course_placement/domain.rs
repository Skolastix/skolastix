//! Structures de domaine miroir de `timefold_engine/constraints.py`
//! (plan_migration_multi_solver.md §2.2) — portées une à une, dans l'ordre où leurs contraintes
//! sont portées, en utilisant les macros du vrai crate `solverforge` (pas des structs maison —
//! voir §0 "Correction majeure").
//!
//! **Portage délibérément incomplet pour l'instant** : seuls les champs nécessaires aux
//! contraintes réelles déjà portées existent (voir constraints.rs).
//!
//! `Timeslot` est un `#[problem_fact]` séparé, référencé par `Course::timeslot_idx` (planning
//! variable dont la plage de valeurs est `Schedule::timeslots`, voir `#[planning_variable]`
//! ci-dessous) — comme la vraie `PlanningCourse.timeslot: PlanningTimeslot` côté Python
//! (`timefold_engine/constraints.py`). `Timeslot.index` doit rester égal à la position de
//! l'élément dans `Schedule::timeslots` : c'est ce que `value_range_provider` expose comme plage
//! de valeurs pour `timeslot_idx`, et c'est la clé utilisée par les contraintes pour résoudre
//! l'index en faits réels (`joiner::equal_bi`/`equal_on`, voir constraints.rs et
//! `tests/planning_id_constraint_analysis/roster.rs` du crate `solverforge`, motif "Keyed cross
//! join of an entity source with a fact source").
//!
//! `absolute_end_of_day`/`morning_break_minutes`/`afternoon_break_minutes` ajoutés à `Timeslot`
//! pour `course_day_overflow`/`course_break_overlap` ; `noon_boundary_minutes` ajouté pour
//! `teacher_max_hours_per_am/pm`.
//!
//! `Preference` est un second `#[problem_fact]` séparé, miroir de la vraie `PlanningPreference`
//! côté Python — `period_ids`/`id` de l'original restent absents (seul `period_mask` est
//! consommé par les contraintes, comme pour `Course`/`PlanningCourse` ; `id` n'est utilisé par
//! aucune contrainte, seul `#[planning_id]` compte ici). `timeslot_idx` y est un INDEX dans
//! `Schedule::timeslots` (même espace que `Course::timeslot_idx`/`Timeslot::index`), PAS le
//! `timeslot_id` (identifiant BDD réel) de l'original Python — cohérent avec le reste de ce
//! portage, où `Timeslot::index` tient déjà lieu d'identifiant partout, le vrai mapping id BDD ->
//! index restant un détail du futur `build_problem` réel (§2.1.b, pas encore écrit).

use solverforge::prelude::*;
use solverforge::SolverConfig;

use crate::course_placement::constraints::define_constraints;
use crate::course_placement::quality::QualityProfile;

#[derive(serde::Serialize, serde::Deserialize)]
#[problem_fact]
pub struct Timeslot {
    #[planning_id]
    pub index: usize,
    pub day_of_week: i64,
    pub minutes_from_midnight: i64,
    pub absolute_end_of_day: i64,
    // Ajouté pour `teacher_max_hours_per_am/pm` (et toute la famille `_is_morning`-dépendante à
    // venir) — miroir de `PlanningTimeslot.noon_boundary_minutes` côté Python, PAS une constante
    // 720 en dur : la frontière matin/après-midi est paramétrable par établissement.
    pub noon_boundary_minutes: i64,
    pub morning_break_minutes: Option<i64>,
    pub afternoon_break_minutes: Option<i64>,
}

/// Miroir de la vraie `PlanningClassPartLink` côté Python — SANS `id` dans l'original (juste
/// `class_part_a_id`/`class_part_b_id`), `id` ajouté ici uniquement parce que `#[problem_fact]`
/// exige un `#[planning_id]` (même situation que `Preference.id` plus bas, non consommé par les
/// contraintes elles-mêmes).
#[derive(serde::Serialize, serde::Deserialize)]
#[problem_fact]
pub struct ClassPartLink {
    #[planning_id]
    pub id: usize,
    pub class_part_a_id: usize,
    pub class_part_b_id: usize,
}

/// Miroir de la vraie `PlanningTeacher` côté Python — un simple `id`, le reste (nom/code...)
/// n'est consommé par aucune contrainte. Nécessaire pour `teacher_max_hours_per_day` (et toute
/// la famille `teacher_max_*`/`teacher_only_one_half_day_*`/`teacher_late_start_*` à venir) :
/// Python fait `for_each(PlanningTeacher).join(PlanningCourse, Joiners.filtering(_course_has_
/// teacher))`, un vrai problem fact séparé des cours, pas une liste d'ids dérivée des cours (les
/// deux sont équivalents en pratique — un professeur sans aucun cours ne peut jamais violer une
/// contrainte de volume horaire — mais autant mirroir le vrai domaine).
#[derive(serde::Serialize, serde::Deserialize)]
#[problem_fact]
pub struct Teacher {
    #[planning_id]
    pub id: usize,
    // Demi-pension (spec.md BR-006) : fenêtres des services qui accueillent les enseignants,
    // `(début, fin, masque des jours)` en minutes depuis minuit, `1 << jour` pour le jour (1 = lundi).
    // Vide si aucun service ou si l'enseignant est dispensé — la règle est alors sans effet.
    #[serde(default)]
    pub half_board_windows: Vec<HalfBoardWindow>,
    // Pas horaire de la grille : unité de la pénalité (1000 points par pas occupé).
    #[serde(default)]
    pub half_board_step_minutes: i64,
}

/// Fenêtre d'un service de demi-pension : `(début, fin, masque des jours)` — voir `Teacher`.
pub type HalfBoardWindow = (i64, i64, i64);

/// Sites distants (spec.md BR-007) : présence d'une ressource sur un site pendant un cours,
/// `(clé de ressource, décalage, durée, site)` en minutes relatives au début du cours placé ;
/// site `-1` : inconnu (interrompt l'enchaînement). Voir `sites_collection.py`.
pub type SiteSegment = (usize, i64, i64, i64);

/// Ligne de trajet entre deux sites, valable dans les deux sens : `(site a, site b, durée,
/// changement permis aux seules pauses)` — le dernier champ propre au public de la ressource.
pub type SiteTravel = (i64, i64, i64, bool);

/// Sites distants (spec.md BR-007) : une ressource évaluée — un enseignant, un personnel, ou une
/// unité de classe (la classe entière en mode « par classe », un profil d'élèves en mode « par
/// élèves »). `id` est une clé propre aux sites, portée par les segments des cours
/// (`Course::site_segments`). Porte les trajets vus par son public, les instants de pause, le pas
/// horaire et ses maximums de changements (règle 2, lot 4). Jamais construit sans donnée de site.
#[derive(serde::Serialize, serde::Deserialize)]
#[problem_fact]
pub struct SiteResource {
    #[planning_id]
    pub id: usize,
    pub travels: Vec<SiteTravel>,
    pub pauses: Vec<i64>,
    pub step_minutes: i64,
    pub max_changes_per_day: Option<i64>,
    pub max_changes_per_week: Option<i64>,
}

/// Demi-pension (spec.md BR-006) : un profil d'élèves d'une classe (la classe entière en mode
/// « par classe », un groupe d'élèves qui suivent les mêmes cours en mode « par élèves »), avec
/// les fenêtres des services qui accueillent les classes. Les cours qui le concernent portent son
/// id (`Course::half_board_profile_ids`). Construit par `impl From<ScheduleInput>` à partir de
/// `HalfBoardInput` ; jamais construit sans service.
/// Demi-pension, règle 2 et équilibrage (spec.md BR-006) : un jour de la semaine, ses services pour
/// les classes `(début, fin, capacité)` (capacité `-1` = illimitée) et les places des profils ce
/// jour-là `(profil, places)`. Les contraintes `half_board_capacity` et `half_board_balance`
/// regroupent les cours placés par jour ; `balance` = paramètre « équilibrer automatiquement ».
#[derive(serde::Serialize, serde::Deserialize)]
#[problem_fact]
pub struct HalfBoardDay {
    #[planning_id]
    pub id: usize,
    pub day: i64,
    pub windows: Vec<(i64, i64, i64)>,
    pub seats: Vec<(usize, i64)>,
    #[serde(default)]
    pub balance: bool,
}

#[derive(serde::Serialize, serde::Deserialize)]
#[problem_fact]
pub struct HalfBoardProfile {
    #[planning_id]
    pub id: usize,
    pub division_id: usize,
    pub half_board_windows: Vec<HalfBoardWindow>,
    pub half_board_step_minutes: i64,
    // Places occupées chaque jour (indice = jour, 1 à 7 ; 0 inutilisé) — règle 2, capacité.
    pub seats_by_day: Vec<i64>,
}

/// Miroir PARTIEL de la vraie `PlanningResourceConstraint` côté Python — `max_hours_per_day/am/pm`
/// existent (famille `teacher_max_hours_per_day/am/pm`) ; `only_one_half_day_per_day`/
/// `late_start_time`/`late_start_days_per_week`/`early_end_time`/`early_end_days_per_week`/...
/// restent absents, à ajouter au fil des prochaines contraintes de cette famille qui en ont
/// besoin (même discipline que partout ailleurs dans ce portage).
#[derive(serde::Serialize, serde::Deserialize)]
#[problem_fact]
pub struct ResourceConstraint {
    // `i64`, PAS `usize` : `id` sert UNIQUEMENT de `#[planning_id]` (égalité/hachage pour
    // `group_by` — jamais lu par aucune contrainte, confirmé par `grep` dans constraints.rs),
    // donc aucune raison métier de l'exiger non-négatif. `course_placement_common.
    // gather_course_placement_data` donne délibérément un id NÉGATIF (`-rc.id`) aux lignes
    // synthétisées depuis `SubjectToSubjectConstraint` (resource_type="Subject") pour qu'elles ne
    // collisionnent jamais avec un vrai `ResourceConstraint.id` BDD (toujours positif,
    // auto-incrémenté) — les deux familles partagent une seule liste Python, jamais désambiguïsée
    // autrement. `usize` ici faisait planter `solve_course_placement`/`score_course_placement`
    // (PyO3 : "can't convert negative int to unsigned") dès qu'une vraie contrainte `Subject`
    // traverse cette frontière — jamais détecté avant (aucun test différentiel ni comparaison
    // n'avait encore exercé ce chemin avec des données réelles contenant une telle contrainte).
    #[planning_id]
    pub id: i64,
    pub resource_type: String,
    pub resource_id: usize,
    pub max_hours_per_day: Option<i64>,
    pub max_hours_per_am: Option<i64>,
    pub max_hours_per_pm: Option<i64>,
    pub only_one_half_day_per_day: bool,
    // "HH:MM", miroir du champ string de la vraie `PlanningResourceConstraint` — converti en
    // minutes via `time_to_minutes` (constraints.rs), jamais stocké pré-converti : la vraie BDD
    // (`backend/app/models/constraint.py`) garde ce format string, autant mirroiter le domaine
    // à l'identique plutôt que déplacer la conversion côté PyO3/Python.
    pub late_start_time: Option<String>,
    pub late_start_days_per_week: Option<i64>,
    pub early_end_time: Option<String>,
    pub early_end_days_per_week: Option<i64>,
    pub max_presence_days_per_week: Option<i64>,
    pub min_free_days_per_week: Option<i64>,
    pub max_worked_am_per_week: Option<i64>,
    pub max_worked_pm_per_week: Option<i64>,
    // "Heures de trou tolérées par semaine" (Division/Teacher, voir division.py:97/teacher.py:286)
    // — pour la contrainte gap_tolerance (constraints.rs). Toujours présent (pas Option), même
    // convention que côté Python (ResourceConstraintData.max_gap_hours_per_week: int = 2).
    pub max_gap_hours_per_week: i64,
    // Champs ajoutés pour la famille `subject_*` — une ligne `SubjectToSubjectConstraint` (BDD,
    // `backend/app/models/constraint.py`) devient une `ResourceConstraint` (`resource_type=
    // "Subject"`, `resource_id=target_subject_a_id`) côté `gather_course_placement_data`
    // (`backend/app/modules/timetable_solver/models/course_placement_common.py`), exactement comme `Teacher`/`Division`
    // réutilisent déjà ce même struct — AUCUN nouveau problem fact nécessaire pour cette famille.
    pub target_subject_b_id: Option<usize>,
    pub incompatible_same_half_day: bool,
    pub incompatible_same_day: bool,
    pub incompatible_two_consecutive_days: bool,
    pub prevent_consecutive_a_then_b: bool,
    pub prevent_consecutive_b_then_a: bool,
    pub weekly_order: String,
    pub group_course_order: String,
    pub max_separation: String,
    pub division_ids: Vec<usize>,
    pub is_optional: bool,
    // Règles longtemps ignorées par les deux moteurs (backend/tests/test_unenforced_constraints.py).
    // Les seuils horaires sont convertis en MINUTES (`round(h * 60)`, comme le Python) : ils servent
    // de clé de `group_by`, qui exige `Eq + Hash` — un `f64` ne l'est pas.
    // Teacher : amplitude de présence quotidienne maximale (fin du dernier cours - début du premier).
    pub max_presence_minutes_per_day: Option<i64>,
    // Teacher : demi-journées sans cours minimales sur la semaine (2 par jour de grille).
    pub min_free_half_days_per_week: Option<i64>,
    // Subject : demi-journées libres minimales entre un cours de A et un cours de B.
    pub min_free_half_days_between: Option<i64>,
    // Subject : volume maximal des matières A et B, par jour / par demi-journée, pour une classe.
    // Distincts de `max_hours_per_day` (arrondi aux heures, compté en COURS par les règles
    // Teacher/Division) : ces deux-là comptent de vraies minutes.
    pub max_minutes_per_day: Option<i64>,
    pub max_minutes_per_half_day: Option<i64>,
    // Nombre de jours de la grille, recopié sur chaque contrainte (voir
    // `course_placement_common.ResourceConstraintData.grid_day_count`).
    #[serde(default = "default_grid_day_count")]
    pub grid_day_count: i64,
}

fn default_grid_day_count() -> i64 {
    5
}

fn hours_to_minutes(hours: Option<f64>) -> Option<i64> {
    hours.map(|h| (h * 60.0).round() as i64)
}

/// Miroir de la vraie `PlanningDivision` côté Python — nécessaire pour `division_max_pedagogic_
/// weight_per_day/am/pm` (`for_each(PlanningDivision)`, PAS dérivé de `Course::division_ids`, même
/// raisonnement que `Teacher` ci-dessus). Le champ réel (`max_pedagogic_weight_per_day/morning/
/// afternoon`) est un `float` côté Python — en réalité une limite au niveau ÉTABLISSEMENT
/// (`School.max_pedagogic_weight_per_day`, recopiée identique sur chaque `DivisionData` par
/// `course_placement_common.gather_course_placement_data`, PAS un champ propre à `Division` côté
/// BDD, voir `backend/app/models/school.py`) — mais `#[problem_fact]` dérive `Eq`/`Hash` sur TOUT
/// le struct (nécessaire pour servir de clé de `group_by`), que `f64` n'implémente pas. Stocké ici
/// PRÉ-CONVERTI en entier "x10" (`max_pedagogic_weight_per_day_x10`, conversion faite une seule
/// fois côté binding PyO3 — voir `course_placement.rs` — plutôt que côté Rust à chaque usage),
/// comme `constraints.py` le fait via `int(x * 10)`. `max_hours_per_day/am/pm` d'une division
/// (contrainte `division_max_hours_per_day/am/pm`) ne sont PAS ici : comme pour `Teacher`, ils
/// vivent sur la vraie `PlanningResourceConstraint` (`resource_type="Division"`), déjà portée
/// (`ResourceConstraint` ci-dessus) — aucun nouveau champ nécessaire pour cette moitié de la
/// famille.
#[derive(serde::Serialize, serde::Deserialize)]
#[problem_fact]
pub struct Division {
    #[planning_id]
    pub id: usize,
    pub max_pedagogic_weight_per_day_x10: Option<i64>,
    pub max_pedagogic_weight_per_morning_x10: Option<i64>,
    pub max_pedagogic_weight_per_afternoon_x10: Option<i64>,
    // Demi-pension : fenêtres des services qui accueillent les classes, pour déduire le repas du
    // trou de la journée (BR-003) — vide si la classe est dispensée ou sans service.
    #[serde(default)]
    pub half_board_windows: Vec<HalfBoardWindow>,
}

/// Miroir de la vraie `PlanningCourseToCourseConstraint` côté Python — nécessaire pour toute la
/// famille `course_to_course_*` (`for_each(PlanningCourseToCourseConstraint)`, jamais dérivé des
/// cours eux-mêmes). `type` est un mot-clé réservé en Rust : renommé `kind` ici, remappé côté
/// binding PyO3 (`course_placement.rs`, `#[pyo3(attribute("type"))]`) plutôt que porté tel quel.
#[derive(serde::Serialize, serde::Deserialize)]
#[problem_fact]
pub struct CourseToCourseConstraint {
    #[planning_id]
    pub id: usize,
    pub kind: String,
    // `Option`, PAS `String` : la vraie `PlanningCourseToCourseConstraint.scope` côté Python
    // est `None` pour les types `ORDER`/`FORBID_CONSECUTIVE` (voir `CourseToCourseConstraint.
    // _apply_business_rules`, backend/app/models/constraint.py — "le périmètre est interdit pour
    // ce type de contrainte") ; un premier essai en `String` non optionnel a fait planter
    // `#[derive(FromPyObject)]` côté binding PyO3 (`failed to extract field ... scope`, l'objet
    // Python passant bien `scope=None`), confirmé par les tests différentiels `order_*`/
    // `forbid_consecutive_*` avant d'être corrigé ici.
    pub scope: Option<String>,
    pub custom_half_days: Option<i64>,
    pub course_ids: Vec<usize>,
    pub is_optional: bool,
}

#[derive(serde::Serialize, serde::Deserialize)]
#[problem_fact]
pub struct Preference {
    #[planning_id]
    pub id: usize,
    pub resource_type: String,
    // `i64`, PAS `usize` : miroir exact de la vraie `PlanningPreference.resource_id: int` côté
    // Python, qui n'est pas bornée à des entiers positifs — `classroom_group_capacity`
    // (constraints.rs) en a besoin pour la préférence SENTINELLE injectée par `_build_course_
    // placement_problem` (`resource_id=-1`, jamais une vraie ressource), que `usize` ne pourrait
    // pas représenter. Les 3 contraintes `resource_preference_*` qui consomment déjà ce champ
    // (jamais de sentinelle dans leur cas) font le cast `as usize` au point d'usage
    // (`is_preference_violated`), sans risque : un `resource_id` négatif ne matche alors jamais
    // aucun id réel (`usize::MAX` ou proche, par wraparound), exactement comme côté Python où
    // `-1 in [liste d'ids réels]` est toujours `False`.
    pub resource_id: i64,
    pub timeslot_idx: usize,
    pub preference_level: String,
    pub week_type: String,
    pub period_mask: i64,
}

/// Miroir de la vraie `PlanningGroupDemand` côté Python — SANS `id` dans l'original (comme
/// `ClassPartLink`), `id` ajouté ici uniquement parce que `#[problem_fact]` l'exige. Nécessaire
/// pour `classroom_group_capacity` (constraints.rs).
#[derive(serde::Serialize, serde::Deserialize)]
#[problem_fact]
pub struct GroupDemand {
    #[planning_id]
    pub id: usize,
    pub course_id: usize,
    pub demand_key: String,
    pub group_id: usize,
    pub needed_count: i64,
    pub group_leaf_ids: Vec<usize>,
}

/// Élève détaché dans un cours (spec.md, « Élèves détachés et aménagements d'emploi du temps »),
/// avec la période de sa ligne en jours ordinaux — miroir de `PlanningDetachedStudent`
/// (timefold_engine/constraints.py) et de `DetachedStudentData` (course_placement_common.py).
#[derive(Clone, Debug, PartialEq, Eq, Hash, serde::Serialize, serde::Deserialize)]
pub struct DetachedStudent {
    pub student_id: usize,
    pub begin_day: i64,
    pub end_day: i64,
}

/// Calcul par séance, étape 1 (proposition_decomposition_cours.md, lot 3 bis) : plage d'un
/// enseignant dans un cours composé, `(enseignant, décalage, durée, semaine)` en minutes relatives au
/// début du cours placé ; semaine `""` : celle du cours (`Course::week_type`), sinon `"A"`/`"B"`.
/// Lue par les règles de trous et les statistiques seulement. Voir `occupancy_collection.py`.
pub type TeacherSegment = (usize, i64, i64, String);

/// Plage d'une séance et de son public dans un cours composé (même principe que `TeacherSegment`) :
/// `division_ids` toutes les classes touchées, `direct_division_ids` les classes entières,
/// `class_part_ids` les parties (calcul de `Course::class_part_ids`).
#[derive(Clone, Debug, PartialEq, Eq, Hash, serde::Serialize, serde::Deserialize)]
pub struct AudienceSegment {
    pub offset_minutes: i64,
    pub duration_minutes: i64,
    pub week_type: String,
    pub division_ids: Vec<usize>,
    pub direct_division_ids: Vec<usize>,
    pub class_part_ids: Vec<usize>,
}

#[derive(serde::Serialize, serde::Deserialize)]
#[planning_entity]
pub struct Course {
    #[planning_id]
    pub id: usize,
    pub parent_id: Option<usize>,
    pub subject_id: Option<usize>,
    pub duration_minutes: i64,
    pub period_mask: i64,
    // `week_type` est une VRAIE variable de décision côté Python (`PlanningCourse.week_type:
    // Annotated[Optional[str], PlanningVariable(value_range_provider_refs=['weekTypeRange'])]` —
    // un cours "Q" (quinzaine) n'a pas de week_type fixe, le solveur DOIT choisir A ou B ; "W" n'a
    // qu'une seule option légale, `week_type_range = ["W"]`), PAS une donnée fixe — découvert
    // manquant ici en préparant §2.1.b (run_solve réel) : les 62 tests différentiels ne l'auraient
    // jamais révélé, chacun fournissant un `week_type` déjà fixé pour son scénario, jamais une
    // vraie résolution. `#[planning_variable]` scalaire n'existe qu'en index `usize` côté
    // `solverforge` (jamais une `String` directement, voir `classroom_assignment::RoomAssignment::
    // classroom_idx` pour le même motif) : `week_type_range` ci-dessous mirrors `PlanningCourse.
    // week_type_range` (liste PROPRE À CHAQUE COURS, PAS `Schedule::timeslots()` — même "plage de
    // valeurs propre à l'entité" déjà établie pour `classroom_idx`) ; `week_type_choices` est le
    // champ `Vec<usize>` que le crate exige littéralement comme `value_range_provider` (juste
    // `0..week_type_range.len()`, calculé une fois côté binding PyO3) ; `week_type_choice_idx` est
    // la VRAIE variable. `week_type()` plus bas résout l'index en `&str` pour les ~60 sites de
    // `constraints.rs` qui le lisaient directement avant ce changement.
    pub week_type_range: Vec<String>,
    pub week_type_choices: Vec<usize>,
    pub teacher_ids: Vec<usize>,
    pub non_teaching_staff_ids: Vec<usize>,
    // Élèves détachés du cours et de ses enfants : une ressource comme une autre, voir
    // `constraints.rs::detached_student_conflict`.
    pub detached_students: Vec<DetachedStudent>,
    // Demi-pension (BR-006) : profils (`HalfBoardProfile::id`) que ce cours concerne — renseigné
    // par `impl From<ScheduleInput>` à partir des profils, vide sans demi-pension.
    #[serde(default)]
    pub half_board_profile_ids: Vec<usize>,
    // Sites distants (BR-007) : présences des ressources du cours sur un site — renseigné par
    // `impl From<ScheduleInput>` à partir de `SitesInput`, vide sans donnée de site.
    #[serde(default)]
    pub site_segments: Vec<SiteSegment>,
    // Calcul par séance, étape 1 : plages réelles des enseignants et du public d'un cours composé
    // dont les séances n'occupent pas tout le bloc — renseigné par `impl From<ScheduleInput>` à
    // partir de `occupancy`, vide pour tout autre cours (le bloc entier fait foi).
    #[serde(default)]
    pub teacher_segments: Vec<TeacherSegment>,
    #[serde(default)]
    pub audience_segments: Vec<AudienceSegment>,
    pub division_ids: Vec<usize>,
    // Champ DISTINCT de `division_ids` ci-dessus (comme `all_division_ids`/`divisions` le sont
    // déjà côté Python — deux champs séparés sur `PlanningCourse`, pas un raccourci de portage) :
    // `division_ids` miroir `course.divisions` (division_conflict), `all_division_ids` miroir
    // `course.all_division_ids` (student_group_subject_variety/division_time_efficiency,
    // constraints.rs), un agrégat distinct côté hiérarchie — à ne jamais confondre.
    pub all_division_ids: Vec<usize>,
    pub leaf_classroom_ids: Vec<usize>,
    pub class_part_ids: Vec<usize>,
    // Nécessaire pour `subject_group_course_order_*` (famille `subject_*`) — miroir exact de
    // `PlanningCourse.is_full_class` côté Python, jamais consommé avant cette famille.
    pub is_full_class: bool,
    pub forbid_break_overlap: bool,
    // `f64` côté Python (`pedagogic_weight_total: float`), impossible ici pour la même raison que
    // `Division::max_pedagogic_weight_per_day_x10` ci-dessus (`#[planning_entity]` dérive `Eq` sur
    // tout `Course`, requis pour `#[planning_id]`/comparaisons internes du crate, non implémenté
    // par `f64`) — pré-converti en entier "x10" côté binding PyO3, consommé par
    // `division_max_pedagogic_weight_per_day/am/pm` (constraints.rs).
    pub pedagogic_weight_total_x10: i64,
    // INDEX dans `Schedule::timeslots` (même convention que `timeslot_idx`/`Preference::
    // timeslot_idx`), PAS le `original_timeslot_id` BDD réel de l'original Python — même
    // raisonnement que `Preference::timeslot_idx` (voir plus haut) : le mapping id BDD -> index
    // reste un détail du futur `build_problem` réel (§2.1.b, pas encore écrit).
    pub original_timeslot_idx: Option<usize>,
    // Gel souple (placement d'une sélection, `course_placement_common.py::PlacementScope.
    // soft_freeze`) : un cours hors sélection, non épinglé, qui coûte `SOFT_FREEZE_MOVE_PENALTY`
    // s'il quitte son créneau ou sa semaine d'origine (`frozen_course_moved`, constraints.rs).
    // `original_week_type_choice_idx` : la semaine de départ, figée à la conversion depuis
    // l'entrée (`impl From<CourseInput> for Course`), jamais fournie par l'appelant.
    pub move_penalized: bool,
    pub original_week_type_choice_idx: Option<usize>,
    // Verrouillage (plan_migration_multi_solver.md, annexe) — `#[planning_pin]` EST un mécanisme
    // natif de `solverforge`, exactement l'équivalent du `@PlanningPin` de Timefold : un champ
    // ainsi marqué gèle TOUTES les variables de planification de l'entité (ici `timeslot_idx` ET
    // `week_type_choice_idx`), structurellement — aucun sélecteur de mouvement ne génère jamais de
    // coup touchant une entité "pinned" (`solverforge-solver/src/pinning.rs::move_changes_pinned`,
    // câblé par la macro via `EntityDescriptor::with_pin_predicate`, `solverforge-macros/src/
    // planning_entity/expand/derive.rs:417-424`). Une première lecture rapide du crate (recherche
    // de `#[planning_pin]` au niveau STRUCT plutôt que CHAMP) avait conclu à tort que rien
    // n'existait — corrigé après relecture du code vendored, PAS une contrainte dure inventée ici.
    // Absent de ce portage jusqu'ici : `is_pinned` n'était simplement jamais transmis par
    // l'adaptateur Python — gap réel, resté invisible 4 jours faute d'un test dédié (voir
    // test_solverforge_adapter_transmits_is_pinned/test_solverforge_never_moves_a_pinned_course_
    // under_conflict_pressure, test_solver.py).
    #[planning_pin]
    pub is_pinned: bool,

    #[planning_variable(value_range_provider = "timeslots", allows_unassigned = true)]
    pub timeslot_idx: Option<usize>,

    // `allows_unassigned = true` (plan_migration_multi_solver.md §3.1, "Diagnostic approfondi") :
    // pour un cours "Q" sans conflit actif, A et B scorent à égalité avec "non assigné", donc sous
    // `ConstructionObligation::PreserveUnassigned` (défaut du crate) la construction peut
    // légitimement se terminer sans jamais toucher cette variable — et `best_score_feasible` (qui
    // traduit `TerminationPolicy.best_score_feasible` en `best_score_limit`, voir plus bas) peut
    // alors arrêter la construction avant que ça n'arrive, laissant la variable non assignée. SANS
    // `allows_unassigned`, le solveur exige un état final résolu et panique («mandatory planning
    // work incomplete»). Avec `allows_unassigned`, `None` en sortie est légal, et `week_type()`
    // ci-dessous lui substitue un repli sûr (`week_type_range[0]`, jamais une valeur fixe) — même
    // convention que `is_pinned` côté `course_placement_common.py` (~ligne 429).
    #[planning_variable(value_range_provider = "week_type_choices", allows_unassigned = true)]
    pub week_type_choice_idx: Option<usize>,
}

impl Course {
    /// Résout `week_type_choice_idx` en la vraie valeur `&str` ("W"/"A"/"B") — voir le commentaire
    /// sur `week_type_range`/`week_type_choices` ci-dessus. Repli sur `week_type_range[0]` (JAMAIS
    /// une valeur fixe type `"W"` : pour un cours "Q", `week_type_range = ["A","B"]`, `"W"` n'y
    /// figure même pas — un ancien repli `"W"` codé en dur ici changeait silencieusement la
    /// périodicité d'un cours "Q" non résolu) pour un index `None`, que ce soit l'état transitoire
    /// avant construction ou — depuis `allows_unassigned` ci-dessus — un état final légitimement
    /// resté non assigné. `"W"` en toute dernière extrémité seulement, si `week_type_range` est
    /// vide (ne devrait jamais arriver, chaque cours a au moins une valeur légale).
    pub fn week_type(&self) -> &str {
        self.week_type_choice_idx
            .and_then(|idx| self.week_type_range.get(idx))
            .or_else(|| self.week_type_range.first())
            .map(String::as_str)
            .unwrap_or("W")
    }
}

// §2.1.b (plan_migration_multi_solver.md) : `run_solve` a besoin d'une vraie résolution, pas
// seulement de `analyze()` (score pur, utilisé jusqu'ici). `config = "course_placement_solver_
// config"` ci-dessous est la traduction dynamique de `engine_protocol.TerminationPolicy` ->
// `SolverConfig` annoncée dans le commentaire précédent de ce fichier (motif du dépôt `solverforge`
// lui-même, voir `tests/readme_examples/nurses/schedule.rs` : `spent_limit_seconds`/`best_score_
// feasible`/`unimproved_spent_limit_seconds` vivent directement sur la solution, PAS dans un
// fichier `solver.toml` figé — le budget de résolution n'est pas une constante de compilation.
#[derive(serde::Serialize, serde::Deserialize)]
#[planning_solution(constraints = "define_constraints", config = "course_placement_solver_config")]
pub struct Schedule {
    #[problem_fact_collection]
    pub timeslots: Vec<Timeslot>,

    #[problem_fact_collection]
    pub preferences: Vec<Preference>,

    #[problem_fact_collection]
    pub class_part_links: Vec<ClassPartLink>,

    #[problem_fact_collection]
    pub teachers: Vec<Teacher>,

    #[problem_fact_collection]
    pub divisions: Vec<Division>,

    #[problem_fact_collection]
    pub resource_constraints: Vec<ResourceConstraint>,

    #[problem_fact_collection]
    pub course_to_course_constraints: Vec<CourseToCourseConstraint>,

    #[problem_fact_collection]
    pub group_demands: Vec<GroupDemand>,

    #[problem_fact_collection]
    #[serde(default)]
    pub half_board_profiles: Vec<HalfBoardProfile>,

    // Sites distants (BR-007) : ressources évaluées, vide sans donnée de site (règles sans effet).
    #[problem_fact_collection]
    #[serde(default)]
    pub site_resources: Vec<SiteResource>,

    #[planning_entity_collection]
    pub courses: Vec<Course>,

    // Demi-pension : pas horaire de la grille, unité de la pénalité « aucun service libre »
    // (1000 points par pas occupé) — sans effet sans profil.
    #[serde(default)]
    pub half_board_step_minutes: i64,

    // Demi-pension, règle 2 (capacité) : un fait par jour qui a un service pour les classes, quand
    // au moins un service a une capacité. Vide sinon : la règle est alors sans effet.
    #[problem_fact_collection]
    #[serde(default)]
    pub half_board_days: Vec<HalfBoardDay>,

    /// Profils d'élèves, pour les trous moyens par élève du suivi d'un calcul (architecture.md
    /// § 26.N) : une mesure, jamais une contrainte — vide, le score n'en dépend pas.
    #[serde(default)]
    pub quality_profiles: Vec<QualityProfile>,

    // Les 3 champs de `engine_protocol.TerminationPolicy` (Python), MÉCANIQUEMENT recopiés sur la
    // solution par le binding PyO3 (`klepsydrix_solver_py/src/course_placement.rs`) — zéro rapport
    // avec le domaine métier COURSE_PLACEMENT, juste le véhicule que `solverforge` impose pour
    // configurer dynamiquement la terminaison (voir `course_placement_solver_config` ci-dessous).
    // Non consommés par `score_course_placement` (scoring pur, `analyze()` ne regarde jamais
    // `config`) — `0`/`false`/`None` y suffisent, voir son commentaire dans `course_placement.rs`.
    pub spent_limit_seconds: u64,
    pub best_score_feasible: bool,
    pub unimproved_spent_limit_seconds: Option<u64>,

    #[planning_score]
    pub score: Option<HardMediumSoftScore>,
}

/// Recherche locale de COURSE_PLACEMENT (architecture.md § 26.M) : acceptation tardive (400), comme
/// le réglage par défaut de Timefold, chaque pas retenant le meilleur de 4 coups acceptés, et trois
/// sortes de coups — déplacer un cours, échanger les créneaux de deux cours, changer la semaine
/// d'un cours de quinzaine. **Pas** la recherche locale par défaut de SolverForge (recuit simulé,
/// échanges de semaine, toutes les familles) : mesurée le 2026-12-28, elle n'améliorait RIEN
/// (0 / -2486 sur 126 cours placés) — elle passait ses pas en coups de semaine sans effet, acceptés
/// comme neutres. « Meilleur de 4 » plutôt que le premier coup accepté : sinon des changements de
/// semaine neutres (cours de quinzaine pas encore placé) occupent tous les pas et le coup qui place
/// le cours n'est jamais retenu ; plutôt qu'un balayage complet du voisinage à chaque pas, 4 fois
/// moins de pas sur un grand problème (mesures, § 26.M).
/// En TOML (format `SolverConfig::from_toml_str` du crate) pour rester lisible ; la terminaison de
/// la phase est ajoutée ensuite, selon `unimproved_spent_limit_seconds`.
const COURSE_PLACEMENT_LOCAL_SEARCH_TOML: &str = r#"
[[phases]]
type = "local_search"
[phases.acceptor]
type = "late_acceptance"
late_acceptance_size = 400
[phases.forager]
type = "accepted_count"
limit = 4
[phases.move_selector]
type = "union_move_selector"
[[phases.move_selector.selectors]]
type = "change_move_selector"
variable_name = "timeslot_idx"
[[phases.move_selector.selectors]]
type = "swap_move_selector"
variable_name = "timeslot_idx"
[[phases.move_selector.selectors]]
type = "change_move_selector"
variable_name = "week_type_choice_idx"
"#;

/// Traduit les 3 champs ci-dessus en `TerminationConfig` — attribut `config` de `#[planning_
/// solution]`, résolu par le crate EXACTEMENT comme `constraints = "define_constraints"`
/// (`tests/readme_examples/nurses/schedule.rs` : `fn(solution: &Schedule, config: SolverConfig) ->
/// SolverConfig`, appelé à chaque solve, PAS une seule fois à la compilation). `best_score_feasible`
/// miroir du booléen Python — PAS un wildcard `"0hard/*medium/*soft"` (pas supporté :
/// `impl_score_parse!` dans `solverforge-core` parse chaque niveau comme un `i64` strict, aucune
/// syntaxe wildcard) : `i64::MIN` aux niveaux medium ET soft produit le MÊME effet par
/// construction, puisque la comparaison d'arrêt (`scope_termination.rs::inphase_best_score_limit_
/// reached`, `best >= target`) compare `HardMediumSoftScore` lexicographiquement (hard d'abord) —
/// `best.hard >= 0` suffit alors à satisfaire la cible dès que le hard atteint 0, quels que soient
/// medium/soft (toujours `>= i64::MIN`).
///
/// `unimproved_spent_limit_seconds` — même constat que `classroom_assignment_solver_config`
/// (plan_migration_multi_solver.md §3.1) : posé sur `config.termination` (solveur-global), il est
/// ignoré par `lower_default_runtime` (`lowering.rs`) tant que `config.phases` reste vide (le
/// profil "model-aware" par défaut). CETTE fonction avait été initialement laissée INTACTE sur ce
/// point, car COURSE_PLACEMENT a DEUX variables scalaires (`timeslot_idx` puis
/// `week_type_choice_idx`, dans l'ordre de déclaration du struct `Course` ci-dessus — c'est aussi
/// l'ordre que `model.variables()` expose, voir `defaults.rs::compile_default_runtime_bindings`)
/// que le profil par défaut résout en DEUX étapes `ScalarFirstFit` séparées (`stages.rs::
/// scalar_first_fit_step`, une par variable NON couverte par un groupe d'affectation) — une
/// construction explicite À UNE SEULE étape (comme pour CLASSROOM_ASSIGNMENT) avait déjà, plus
/// haut dans cette session, mesuré une régression de convergence (les deux variables résolues
/// ensemble par cours plutôt qu'en deux passes successives sur tous les cours).
///
/// Correctif : reproduire fidèlement les DEUX étapes séparées, chacune explicitement CIBLÉE sur
/// sa variable (`ConstructionHeuristicConfig.target`, exactement ce que fait
/// `stages.rs::scalar_first_fit_config` en interne), dans le MÊME ordre (`timeslot_idx` avant
/// `week_type_choice_idx`), puis une phase de recherche locale explicite
/// (`COURSE_PLACEMENT_LOCAL_SEARCH_TOML`). Depuis le 2026-12-28, les deux étapes sont en
/// `CheapestInsertion` (et non plus `FirstFit`, la valeur par défaut) et la recherche locale est
/// toujours explicite, avec ou sans arrêt « sans amélioration » (architecture.md § 26.K et § 26.M).
/// `entity_class: None` (plutôt que `Some("Course")`) : suffisant et plus sûr, `variable_name`
/// seul désambiguïse déjà (aucune autre entité du modèle ne déclare `timeslot_idx`/
/// `week_type_choice_idx`), sans dépendre du format exact que la macro `#[planning_entity]` donne
/// au nom de classe en interne. Validé par `solve_tests::solve_resolves_a_course_placement_
/// problem_without_a_quality_regression_from_explicit_construction_staging` (ci-dessous) ET par
/// une comparaison empirique (script `verify_unimproved_course_placement_quality.py`, scratchpad) :
/// score moyen inchangé entre l'ancien profil implicite et ce profil explicite sur un jeu
/// représentatif, à plusieurs budgets.
pub fn course_placement_solver_config(solution: &Schedule, mut config: SolverConfig) -> SolverConfig {
    config.termination = Some(solverforge::config::TerminationConfig {
        seconds_spent_limit: Some(solution.spent_limit_seconds),
        best_score_limit: solution
            .best_score_feasible
            .then(|| format!("0hard/{}medium/{}soft", i64::MIN, i64::MIN)),
        ..Default::default()
    });
    // `CheapestInsertion` (meilleur créneau de chaque cours), pas `FirstFit` (premier créneau
    // meilleur que « non placé », sans regarder les trous) : même méthode que la construction de
    // Timefold, dont elle reproduit le score au point près sur les jeux de mesure, 30 à 70 fois
    // plus vite ; la première solution faisable du « Placement automatique » a trois fois moins de
    // trous, pour 1 à 3 s de construction au lieu de 0,5 à 1 s (architecture.md § 26.K, 2026-12-28).
    let staged_scalar = |variable_name: &str| solverforge::config::ConstructionHeuristicConfig {
        construction_heuristic_type: solverforge::config::ConstructionHeuristicType::CheapestInsertion,
        target: solverforge::config::VariableTargetConfig {
            entity_class: None,
            variable_name: Some(variable_name.to_string()),
        },
        ..Default::default()
    };
    // Toujours des phases explicites (avant le 2026-12-28 : seulement avec un arrêt « sans
    // amélioration », le reste du temps le profil par défaut du crate, dont la recherche locale
    // ne progressait pas — voir `COURSE_PLACEMENT_LOCAL_SEARCH_TOML`).
    let mut local_search = SolverConfig::from_toml_str(COURSE_PLACEMENT_LOCAL_SEARCH_TOML)
        .expect("COURSE_PLACEMENT_LOCAL_SEARCH_TOML est une constante valide")
        .phases;
    if let Some(solverforge::config::PhaseConfig::LocalSearch(phase)) = local_search.first_mut() {
        if let Some(unimproved_seconds) = solution.unimproved_spent_limit_seconds {
            phase.termination = Some(solverforge::config::TerminationConfig {
                unimproved_seconds_spent_limit: Some(unimproved_seconds),
                ..Default::default()
            });
        }
        // Passe souple du gel (des cours portent `move_penalized`) : placer la sélection exige
        // souvent d'abord un pas qui DÉGRADE le score (déplacer un cours gelé, pénalité medium),
        // que l'acceptation tardive refuse sur un palier ; le recuit simulé (acceptation par
        // défaut du crate) l'accepte. Mesuré : 5 réussites sur 5 contre 0 (test_placement_scope.py).
        if solution.courses.iter().any(|course| course.move_penalized) {
            phase.acceptor = None;
        }
    }
    config.phases = vec![
        solverforge::config::PhaseConfig::ConstructionHeuristic(staged_scalar("timeslot_idx")),
        solverforge::config::PhaseConfig::ConstructionHeuristic(staged_scalar("week_type_choice_idx")),
    ];
    config.phases.extend(local_search);
    config
}

// ---------------------------------------------------------------------------------------------
// `*Input` — frontière JSON/serde (plan_migration_multi_solver.md §5.2, point ouvert sur le
// risque de divergence silencieuse). Miroirs EXACTS des `Py*` (`klepsydrix_solver_py/src/
// course_placement.rs`) — mêmes champs, mêmes `impl From<...> for ...` (`week_type_choice_idx`
// calculé, `*_x10` arrondi, `type` -> `kind`) — mais `#[derive(serde::Deserialize)]` plutôt que
// `#[derive(FromPyObject)]` : ce module (`klepsydrix_solver_core`) n'a et n'aura jamais de
// dépendance PyO3 (voir le `Cargo.toml` du crate), ces deux derives ne peuvent donc pas cohabiter
// sur un seul struct ici. CES `impl From` SONT la conversion canonique — `klepsydrix_solver_py`
// ne la refait plus lui-même : il convertit son `PyXxx` (extraction PyO3) vers le `XxxInput`
// correspondant (copie mécanique, champ à champ, zéro logique) puis délègue ici. Le futur
// `klepsydrix_solver_wasm` désérialise directement un `ScheduleInput` (JSON envoyé par le
// serveur, construit côté Python par un simple `vars()` sur les mêmes objets déjà construits pour
// l'appel PyO3 — voir `solverforge_engine/course_placement_adapter.py::course_placement_problem_
// to_json`) et appelle le MÊME `From<ScheduleInput> for Schedule` — plus aucune conversion
// mentionnée nulle part d'autre.
#[derive(serde::Deserialize)]
pub struct TimeslotInput {
    pub index: usize,
    pub day_of_week: i64,
    pub minutes_from_midnight: i64,
    pub absolute_end_of_day: i64,
    pub noon_boundary_minutes: i64,
    pub morning_break_minutes: Option<i64>,
    pub afternoon_break_minutes: Option<i64>,
}

impl From<TimeslotInput> for Timeslot {
    fn from(ts: TimeslotInput) -> Self {
        Timeslot {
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

#[derive(serde::Deserialize)]
pub struct ClassPartLinkInput {
    pub id: usize,
    pub class_part_a_id: usize,
    pub class_part_b_id: usize,
}

impl From<ClassPartLinkInput> for ClassPartLink {
    fn from(l: ClassPartLinkInput) -> Self {
        ClassPartLink { id: l.id, class_part_a_id: l.class_part_a_id, class_part_b_id: l.class_part_b_id }
    }
}

#[derive(serde::Deserialize)]
pub struct PreferenceInput {
    pub id: usize,
    pub resource_type: String,
    pub resource_id: i64,
    pub timeslot_idx: usize,
    pub preference_level: String,
    pub week_type: String,
    pub period_mask: i64,
}

impl From<PreferenceInput> for Preference {
    fn from(p: PreferenceInput) -> Self {
        Preference {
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

#[derive(serde::Deserialize)]
pub struct GroupDemandInput {
    pub id: usize,
    pub course_id: usize,
    pub demand_key: String,
    pub group_id: usize,
    pub needed_count: i64,
    pub group_leaf_ids: Vec<usize>,
}

impl From<GroupDemandInput> for GroupDemand {
    fn from(d: GroupDemandInput) -> Self {
        GroupDemand {
            id: d.id,
            course_id: d.course_id,
            demand_key: d.demand_key,
            group_id: d.group_id,
            needed_count: d.needed_count,
            group_leaf_ids: d.group_leaf_ids,
        }
    }
}

#[derive(serde::Deserialize)]
pub struct ResourceConstraintInput {
    pub id: i64,
    pub resource_type: String,
    pub resource_id: usize,
    pub max_hours_per_day: Option<f64>,
    pub max_hours_per_am: Option<f64>,
    pub max_hours_per_pm: Option<f64>,
    pub only_one_half_day_per_day: bool,
    pub late_start_time: Option<String>,
    pub late_start_days_per_week: Option<i64>,
    pub early_end_time: Option<String>,
    pub early_end_days_per_week: Option<i64>,
    pub max_presence_days_per_week: Option<i64>,
    pub min_free_days_per_week: Option<i64>,
    pub max_worked_am_per_week: Option<i64>,
    pub max_worked_pm_per_week: Option<i64>,
    pub max_gap_hours_per_week: i64,
    pub target_subject_b_id: Option<usize>,
    pub incompatible_same_half_day: bool,
    pub incompatible_same_day: bool,
    pub incompatible_two_consecutive_days: bool,
    pub prevent_consecutive_a_then_b: bool,
    pub prevent_consecutive_b_then_a: bool,
    pub weekly_order: String,
    pub group_course_order: String,
    pub max_separation: String,
    pub division_ids: Vec<usize>,
    pub is_optional: bool,
    // Champs absents des anciens JSON : `Option` vaut alors `None`, `grid_day_count` 5.
    pub max_presence_hours_per_day: Option<f64>,
    pub min_free_half_days_per_week: Option<i64>,
    pub min_free_half_days_between: Option<i64>,
    pub max_hours_per_half_day: Option<f64>,
    #[serde(default = "default_grid_day_count")]
    pub grid_day_count: i64,
}

impl From<ResourceConstraintInput> for ResourceConstraint {
    fn from(rc: ResourceConstraintInput) -> Self {
        ResourceConstraint {
            id: rc.id,
            resource_type: rc.resource_type,
            resource_id: rc.resource_id,
            max_hours_per_day: rc.max_hours_per_day.map(|v| v.round() as i64),
            max_minutes_per_day: hours_to_minutes(rc.max_hours_per_day),
            max_minutes_per_half_day: hours_to_minutes(rc.max_hours_per_half_day),
            max_presence_minutes_per_day: hours_to_minutes(rc.max_presence_hours_per_day),
            min_free_half_days_per_week: rc.min_free_half_days_per_week,
            min_free_half_days_between: rc.min_free_half_days_between,
            grid_day_count: rc.grid_day_count,
            max_hours_per_am: rc.max_hours_per_am.map(|v| v.round() as i64),
            max_hours_per_pm: rc.max_hours_per_pm.map(|v| v.round() as i64),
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
        }
    }
}

#[derive(serde::Deserialize)]
pub struct DivisionInput {
    pub id: usize,
    pub max_pedagogic_weight_per_day: Option<f64>,
    pub max_pedagogic_weight_per_morning: Option<f64>,
    pub max_pedagogic_weight_per_afternoon: Option<f64>,
}

impl From<DivisionInput> for Division {
    fn from(d: DivisionInput) -> Self {
        Division {
            id: d.id,
            max_pedagogic_weight_per_day_x10: d.max_pedagogic_weight_per_day.map(|w| (w * 10.0).round() as i64),
            max_pedagogic_weight_per_morning_x10: d.max_pedagogic_weight_per_morning.map(|w| (w * 10.0).round() as i64),
            max_pedagogic_weight_per_afternoon_x10: d.max_pedagogic_weight_per_afternoon.map(|w| (w * 10.0).round() as i64),
            half_board_windows: Vec::new(),
        }
    }
}

#[derive(serde::Deserialize)]
pub struct CourseToCourseConstraintInput {
    pub id: usize,
    // `type` est un mot-clé réservé en Rust — `#[serde(rename = "type")]` fait le même travail
    // que `#[pyo3(attribute("type"))]` côté `PyCourseToCourseConstraint` : le JSON porte "type"
    // (nom Python/métier), ce struct lit "kind" en interne.
    #[serde(rename = "type")]
    pub kind: String,
    pub scope: Option<String>,
    pub custom_half_days: Option<i64>,
    pub course_ids: Vec<usize>,
    pub is_optional: bool,
}

impl From<CourseToCourseConstraintInput> for CourseToCourseConstraint {
    fn from(c: CourseToCourseConstraintInput) -> Self {
        CourseToCourseConstraint {
            id: c.id,
            kind: c.kind,
            scope: c.scope,
            custom_half_days: c.custom_half_days,
            course_ids: c.course_ids,
            is_optional: c.is_optional,
        }
    }
}

#[derive(serde::Deserialize)]
pub struct CourseInput {
    pub id: usize,
    pub parent_id: Option<usize>,
    pub subject_id: Option<usize>,
    pub duration_minutes: i64,
    pub period_mask: i64,
    pub week_type: Option<String>,
    pub week_type_range: Vec<String>,
    pub teacher_ids: Vec<usize>,
    pub non_teaching_staff_ids: Vec<usize>,
    // Absent d'un ancien bundle JSON : aucun élève détaché.
    #[serde(default)]
    pub detached_students: Vec<DetachedStudent>,
    pub division_ids: Vec<usize>,
    pub all_division_ids: Vec<usize>,
    pub leaf_classroom_ids: Vec<usize>,
    pub class_part_ids: Vec<usize>,
    pub is_full_class: bool,
    pub forbid_break_overlap: bool,
    pub original_timeslot_idx: Option<usize>,
    pub is_pinned: bool,
    // Absent d'un ancien bundle JSON : pas de gel souple.
    #[serde(default)]
    pub move_penalized: bool,
    pub timeslot_idx: Option<usize>,
    pub pedagogic_weight_total: f64,
}

impl From<CourseInput> for Course {
    fn from(c: CourseInput) -> Self {
        // Voir `Course::week_type_range`/`week_type_choices` plus haut — même calcul qu'`impl
        // From<PyCourse> for Course` (klepsydrix_solver_py), à dessein : c'est la MÊME règle,
        // juste appliquée à une entrée JSON plutôt qu'à un objet Python.
        // Un cours à semaine unique (« W », ou « A »/« B » imposée) n'a AUCUN choix à faire : plage
        // vide et variable laissée à `None`, que `week_type()` résout déjà en `week_type_range[0]`.
        // Sans cela, la recherche locale lui proposait « W » ↔ « non choisi » (la variable admet
        // `None`), deux états de même score qu'elle acceptait comme pas neutres, sans fin — elle
        // n'améliorait plus rien (architecture.md § 26.M). Seuls les cours de quinzaine gardent un
        // choix.
        let has_week_choice = c.week_type_range.len() > 1;
        let week_type_choices: Vec<usize> =
            if has_week_choice { (0..c.week_type_range.len()).collect() } else { Vec::new() };
        let week_type_choice_idx = if has_week_choice {
            c.week_type.as_ref().and_then(|wt| c.week_type_range.iter().position(|r| r == wt))
        } else {
            None
        };
        Course {
            id: c.id,
            parent_id: c.parent_id,
            subject_id: c.subject_id,
            duration_minutes: c.duration_minutes,
            period_mask: c.period_mask,
            week_type_range: c.week_type_range,
            week_type_choices,
            teacher_ids: c.teacher_ids,
            non_teaching_staff_ids: c.non_teaching_staff_ids,
            detached_students: c.detached_students,
            division_ids: c.division_ids,
            all_division_ids: c.all_division_ids,
            leaf_classroom_ids: c.leaf_classroom_ids,
            class_part_ids: c.class_part_ids,
            is_full_class: c.is_full_class,
            forbid_break_overlap: c.forbid_break_overlap,
            original_timeslot_idx: c.original_timeslot_idx,
            move_penalized: c.move_penalized,
            original_week_type_choice_idx: week_type_choice_idx,
            is_pinned: c.is_pinned,
            timeslot_idx: c.timeslot_idx,
            pedagogic_weight_total_x10: (c.pedagogic_weight_total * 10.0).round() as i64,
            week_type_choice_idx,
            half_board_profile_ids: Vec::new(),
            site_segments: Vec::new(),
            teacher_segments: Vec::new(),
            audience_segments: Vec::new(),
        }
    }
}

/// Bundle JSON complet d'un problème COURSE_PLACEMENT — ce que le serveur envoie (`GET /api/
/// solver/COURSE_PLACEMENT/problem`) et ce que `klepsydrix_solver_wasm` désérialise pour
/// construire le premier `Schedule` avant la boucle de paquets (`solve_course_placement_chunk`
/// continue ensuite de désérialiser directement un `Schedule`, jamais un `ScheduleInput` — seul
/// le JSON INITIAL, envoyé par le serveur, a besoin de cette conversion).
#[derive(serde::Deserialize)]
pub struct ScheduleInput {
    pub timeslots: Vec<TimeslotInput>,
    pub courses: Vec<CourseInput>,
    pub preferences: Vec<PreferenceInput>,
    pub class_part_links: Vec<ClassPartLinkInput>,
    pub teacher_ids: Vec<usize>,
    pub resource_constraints: Vec<ResourceConstraintInput>,
    pub divisions: Vec<DivisionInput>,
    pub course_to_course_constraints: Vec<CourseToCourseConstraintInput>,
    pub group_demands: Vec<GroupDemandInput>,
    pub spent_limit_seconds: u64,
    pub best_score_feasible: bool,
    pub unimproved_spent_limit_seconds: Option<u64>,
    // Absent d'un ancien bundle JSON, ou sans service : demi-pension sans effet.
    #[serde(default)]
    pub half_board: Option<HalfBoardInput>,
    // Sites distants (BR-007) : absent, ou sans donnée de site, règles sans effet.
    #[serde(default)]
    pub sites: Option<SitesInput>,
    // Calcul par séance, étape 1 : absent (ancien bundle), aucune plage — le bloc entier fait foi.
    #[serde(default)]
    pub occupancy: Vec<OccupancySegmentInput>,
    // Profils d'élèves du suivi d'un calcul (§ 26.N) : absent, pas de trous par élève.
    #[serde(default)]
    pub quality_profiles: Vec<QualityProfile>,
}

/// Plage telle que l'envoie la collecte (`occupancy_collection.py`) : `kind` « teacher » (avec
/// `resource_id`) ou « audience » (avec les classes et parties de la séance).
#[derive(serde::Deserialize, Clone)]
pub struct OccupancySegmentInput {
    pub course_id: usize,
    pub kind: String,
    #[serde(default)]
    pub resource_id: usize,
    pub offset_minutes: i64,
    pub duration_minutes: i64,
    #[serde(default)]
    pub week_type: String,
    #[serde(default)]
    pub division_ids: Vec<usize>,
    #[serde(default)]
    pub direct_division_ids: Vec<usize>,
    #[serde(default)]
    pub class_part_ids: Vec<usize>,
}

/// Ligne de trajet telle que l'envoie la collecte (`sites_collection.py`).
#[derive(serde::Deserialize, Clone)]
pub struct SiteTravelInput {
    pub site_a_id: i64,
    pub site_b_id: i64,
    pub duration_minutes: i64,
    pub teacher_breaks_only: bool,
    pub division_breaks_only: bool,
}

/// Ressource évaluée : `audience` « teacher » (enseignants et personnels) ou « division » (unités
/// de classe), qui choisit les moments de changement des trajets.
#[derive(serde::Deserialize, Clone)]
pub struct SiteResourceInput {
    pub id: usize,
    pub audience: String,
    pub max_changes_per_day: Option<i64>,
    pub max_changes_per_week: Option<i64>,
}

/// Segment tel que l'envoie la collecte : le cours de premier niveau, la clé de ressource, le
/// décalage et la durée relatifs au début du cours, le site (`None` : inconnu).
#[derive(serde::Deserialize, Clone)]
pub struct SiteSegmentInput {
    pub course_id: usize,
    pub resource_id: usize,
    pub offset_minutes: i64,
    pub duration_minutes: i64,
    pub site_id: Option<i64>,
}

/// Données de sites d'un problème (spec.md BR-007), converties en faits `SiteResource` et en
/// segments sur les cours par `impl From<ScheduleInput> for Schedule`.
#[derive(serde::Deserialize, Clone, Default)]
pub struct SitesInput {
    pub step_minutes: i64,
    pub pause_minutes: Vec<i64>,
    pub travels: Vec<SiteTravelInput>,
    pub resources: Vec<SiteResourceInput>,
    pub segments: Vec<SiteSegmentInput>,
}

/// Service de demi-pension tel que l'envoie la collecte (`half_board_collection.py`).
#[derive(serde::Deserialize, Clone)]
pub struct HalfBoardServiceInput {
    pub start_minutes: i64,
    pub end_minutes: i64,
    pub days: Vec<i64>,
    pub for_divisions: bool,
    pub for_teachers: bool,
    pub capacity: Option<i64>,
}

/// Profil d'élèves tel que l'envoie la collecte : sa classe, ses places par jour (indices 0 à 7)
/// et les cours de premier niveau qui le concernent.
#[derive(serde::Deserialize, Clone)]
pub struct HalfBoardProfileInput {
    pub id: usize,
    pub division_id: usize,
    pub seats_by_day: Vec<i64>,
    pub course_ids: Vec<usize>,
}

/// Données de demi-pension d'un problème (spec.md BR-006) — converties en fenêtres sur les
/// enseignants, les classes et les profils par `impl From<ScheduleInput> for Schedule`.
#[derive(serde::Deserialize, Clone, Default)]
pub struct HalfBoardInput {
    pub step_minutes: i64,
    pub services: Vec<HalfBoardServiceInput>,
    pub profiles: Vec<HalfBoardProfileInput>,
    pub exempt_teacher_ids: Vec<usize>,
    pub exempt_division_ids: Vec<usize>,
    /// Paramètre HALF_BOARD_BALANCE : répartir les élèves également entre les services du jour.
    #[serde(default)]
    pub balance: bool,
}


fn half_board_windows(services: &[HalfBoardServiceInput], for_teachers: bool) -> Vec<HalfBoardWindow> {
    services
        .iter()
        .filter(|s| if for_teachers { s.for_teachers } else { s.for_divisions })
        .map(|s| (s.start_minutes, s.end_minutes, s.days.iter().fold(0i64, |mask, d| mask | (1i64 << d))))
        .collect()
}

impl From<ScheduleInput> for Schedule {
    fn from(input: ScheduleInput) -> Self {
        let half_board = input.half_board.unwrap_or_default();
        let teacher_windows = half_board_windows(&half_board.services, true);
        let division_windows = half_board_windows(&half_board.services, false);
        let mut courses: Vec<Course> = input.courses.into_iter().map(Course::from).collect();
        let sites = input.sites.unwrap_or_default();
        for segment in &input.occupancy {
            if let Some(course) = courses.iter_mut().find(|c| c.id == segment.course_id) {
                if segment.kind == "teacher" {
                    course.teacher_segments.push((segment.resource_id, segment.offset_minutes, segment.duration_minutes, segment.week_type.clone()));
                } else {
                    course.audience_segments.push(AudienceSegment {
                        offset_minutes: segment.offset_minutes,
                        duration_minutes: segment.duration_minutes,
                        week_type: segment.week_type.clone(),
                        division_ids: segment.division_ids.clone(),
                        direct_division_ids: segment.direct_division_ids.clone(),
                        class_part_ids: segment.class_part_ids.clone(),
                    });
                }
            }
        }
        for segment in &sites.segments {
            if let Some(course) = courses.iter_mut().find(|c| c.id == segment.course_id) {
                course.site_segments.push((segment.resource_id, segment.offset_minutes, segment.duration_minutes, segment.site_id.unwrap_or(-1)));
            }
        }
        let site_resources: Vec<SiteResource> = sites
            .resources
            .iter()
            .map(|r| SiteResource {
                id: r.id,
                travels: sites
                    .travels
                    .iter()
                    .map(|t| (t.site_a_id, t.site_b_id, t.duration_minutes, if r.audience == "division" { t.division_breaks_only } else { t.teacher_breaks_only }))
                    .collect(),
                pauses: sites.pause_minutes.clone(),
                step_minutes: sites.step_minutes,
                max_changes_per_day: r.max_changes_per_day,
                max_changes_per_week: r.max_changes_per_week,
            })
            .collect();
        for profile in &half_board.profiles {
            for course in courses.iter_mut().filter(|c| profile.course_ids.contains(&c.id)) {
                course.half_board_profile_ids.push(profile.id);
            }
        }
        let half_board_profiles = half_board
            .profiles
            .iter()
            .map(|p| HalfBoardProfile {
                id: p.id,
                division_id: p.division_id,
                half_board_windows: division_windows.clone(),
                half_board_step_minutes: half_board.step_minutes,
                seats_by_day: p.seats_by_day.clone(),
            })
            .collect();
        // Règle 2 et équilibrage : sans capacité renseignée ni équilibrage, aucun jour n'est produit
        // (règles sans effet).
        let mut half_board_days = Vec::new();
        if half_board.balance || half_board.services.iter().any(|s| s.for_divisions && s.capacity.is_some()) {
            for day in 1..=7i64 {
                let windows: Vec<(i64, i64, i64)> = half_board
                    .services
                    .iter()
                    .filter(|s| s.for_divisions && s.days.contains(&day))
                    .map(|s| (s.start_minutes, s.end_minutes, s.capacity.unwrap_or(-1)))
                    .collect();
                let seats: Vec<(usize, i64)> = half_board
                    .profiles
                    .iter()
                    .map(|p| (p.id, p.seats_by_day.get(day as usize).copied().unwrap_or(0)))
                    .filter(|(_, n)| *n > 0)
                    .collect();
                if !windows.is_empty() && !seats.is_empty() {
                    half_board_days.push(HalfBoardDay { id: day as usize, day, windows, seats, balance: half_board.balance });
                }
            }
        }
        Schedule {
            timeslots: input.timeslots.into_iter().map(Timeslot::from).collect(),
            preferences: input.preferences.into_iter().map(Preference::from).collect(),
            class_part_links: input.class_part_links.into_iter().map(ClassPartLink::from).collect(),
            teachers: input
                .teacher_ids
                .into_iter()
                .map(|id| Teacher {
                    id,
                    half_board_windows: if half_board.exempt_teacher_ids.contains(&id) { Vec::new() } else { teacher_windows.clone() },
                    half_board_step_minutes: half_board.step_minutes,
                })
                .collect(),
            resource_constraints: input.resource_constraints.into_iter().map(ResourceConstraint::from).collect(),
            divisions: input
                .divisions
                .into_iter()
                .map(Division::from)
                .map(|mut d| {
                    if !half_board.exempt_division_ids.contains(&d.id) {
                        d.half_board_windows = division_windows.clone();
                    }
                    d
                })
                .collect(),
            course_to_course_constraints: input
                .course_to_course_constraints
                .into_iter()
                .map(CourseToCourseConstraint::from)
                .collect(),
            group_demands: input.group_demands.into_iter().map(GroupDemand::from).collect(),
            half_board_profiles,
            site_resources,
            courses,
            half_board_step_minutes: half_board.step_minutes,
            half_board_days,
            quality_profiles: input.quality_profiles,
            spent_limit_seconds: input.spent_limit_seconds,
            best_score_feasible: input.best_score_feasible,
            unimproved_spent_limit_seconds: input.unimproved_spent_limit_seconds,
            score: None,
        }
    }
}
