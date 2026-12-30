//! Harnais de test runtime (plan_migration_multi_solver.md §2.3 point 1 / §5.5) — PAS le protocole
//! postMessage/Web Worker complet (voir le commentaire du `Cargo.toml` de ce crate).
//!
//! **VERDICT FINAL (tranché par ce harnais, dans un vrai navigateur, sur le jeu de démo réel)** :
//! OUI, un vrai solve s'exécute dans le navigateur, avec la MÊME qualité que le solve serveur —
//! mais PAS via `solverforge::SolverManager::solve`, bloqué sous `wasm32-unknown-unknown` : PAS à
//! cause de `rayon::spawn`/du pool global (dont le mode de repli mono-thread se comporte
//! correctement une fois qu'on ne le court-circuite pas, voir `klepsydrix_solver_core::
//! ensure_large_stack_rayon_pool`), mais parce que `receiver.blocking_recv()` appelle
//! `std::sync::Condvar::wait`, non implémenté sans vrais threads sur cette cible — panique
//! immédiate et systématique ("condvar wait not supported").
//!
//! **Contournement appliqué ici** : la macro `#[planning_solution]` génère, sur CHAQUE `Schedule`
//! (voir `course_placement::Schedule`/`classroom_assignment::Schedule`, `klepsydrix_solver_core`),
//! une méthode PUBLIQUE qui ne passe JAMAIS par `SolverManager` — `Schedule::solve_with_config`
//! (`solverforge-macros-0.32.0/src/planning_solution/runtime/solve.rs::generate_runtime_
//! solve_internal` : "Solves this solution on the calling thread ... nothing is published to a
//! SolverManager") : zéro canal, zéro `rayon::spawn`, zéro `blocking_recv` — un simple appel Rust
//! bloquant qui renvoie le `Schedule` résolu comme valeur de retour normale. C'est ce que les deux
//! fonctions `solve_*_chunk` ci-dessous appellent.
//!
//! **SECOND blocage, découvert UNE FOIS LE PREMIER contourné** (pas théorique — rencontré en
//! testant réellement dans le navigateur) : `solve_with_config` panique À SON TOUR, immédiatement
//! ("panicked at .../std/src/sys/time/unsupported.rs:13:9: time not implemented on this
//! platform") — `SolverStats::start()` (`solverforge-solver`) appelle `std::time::Instant::now()`
//! inconditionnellement au tout début de CHAQUE solve (simple comptabilité "depuis quand ce solve
//! tourne-t-il", rien à voir avec une limite de temps configurée), et `wasm32-unknown-unknown` n'a
//! PAS d'horloge dans sa std (confirmé en lisant la vraie source : `library/std/src/sys/time/
//! mod.rs` sélectionne le backend PAR `target_os`, jamais par `target_feature` — `+atomics` n'y
//! aurait rien changé). **Contourné par un fork local patché de `solverforge-solver`**
//! (`vendor/solverforge-solver-0.32.0-wasm-time-patch/`, branché via `[patch.crates-io]` dans le
//! `Cargo.toml` du workspace) : chaque usage direct de `std::time::Instant` y est remplacé par un
//! import conditionnel vers [`web-time`](https://github.com/daxpedda/web-time) (la solution
//! standard de l'écosystème pour ce problème précis, pas une astuce maison) UNIQUEMENT sous
//! `wasm32` — zéro changement de comportement natif (suite Rust + Python complètes vérifiées
//! après ce patch). Voir le commentaire du `Cargo.toml` de ce fork pour le détail complet.
//!
//! **Pourquoi un "chunk" (petit paquet de quelques secondes) et pas un seul appel au budget
//! complet** : un appel `solve_with_config` est un seul appel Rust SYNCHRONE — pendant qu'il
//! tourne, le Worker JS qui l'exécute ne peut RIEN envoyer ni recevoir (sa propre boucle
//! d'événements est bloquée, exactement comme le thread principal le serait). Ni progression en
//! direct, ni annulation réelle ne sont possibles avec UN seul appel au budget complet. En
//! répétant plusieurs appels COURTS (chacun reprenant le `Schedule` renvoyé par le précédent comme
//! point de départ — un cours déjà placé n'est jamais reconstruit depuis zéro, la recherche locale
//! continue simplement là où elle s'était arrêtée), le Worker retrouve une fenêtre entre deux
//! paquets pour publier le score courant (progression, au grain de la durée d'un paquet) et
//! vérifier si une annulation a été demandée (annulation réelle, granulée à cette même durée) —
//! c'est le Web Worker de l'IHM (`frontend/src/modules/timetable_solver/workers/solver.worker.js`) qui orchestre cette
//! boucle, PAS ce crate : chaque appel
//! ici ne fait qu'UN paquet, sans état entre deux appels (le `Schedule` JSON porte tout l'état).
//!
//! Alternative plus lourde, pas nécessaire ici : un vrai multithreading WASM (`wasm-bindgen-rayon`
//! + `SharedArrayBuffer` + en-têtes serveur `COOP`/`COEP`) ferait fonctionner le code `SolverManager`
//! d'origine tel quel (annulation/progression fines, pas au grain du paquet) — mais n'aurait PAS,
//! à elle seule, réglé le second blocage ci-dessus (`+atomics` ne change rien à la sélection du
//! backend `std::time`, qui se fait par `target_os`) : le fork `web-time` resterait nécessaire dans
//! tous les cas. Documentée dans le plan comme suite possible si le grain du paquet s'avère un jour
//! insuffisant.

use wasm_bindgen::prelude::*;

/// Sans ça, un panic Rust ne devient qu'un trap WASM générique (`unreachable`, sans message) côté
/// JS — appelé au début de chaque fonction exportée, idempotent (`set_once`).
fn install_panic_hook() {
    console_error_panic_hook::set_once();
}

/// Convertit le JSON "brut" envoyé par le serveur (`GET /api/solver/COURSE_PLACEMENT/problem` —
/// même forme que ce qui est déjà passé à `score_course_placement`/`solve_course_placement` côté
/// serveur, PAS encore la forme interne du `Schedule` Rust) en JSON de `Schedule`, prêt pour
/// `solve_course_placement_chunk` ci-dessous — appelée UNE SEULE FOIS par le Worker, avant la
/// boucle de paquets (plan_migration_multi_solver.md §5.2, annexe point 22 : élimine le
/// sérialiseur Python qui mirrorait cette conversion à la main). Désérialise un `ScheduleInput`
/// (`klepsydrix_solver_core::course_placement`) et délègue à l'UNIQUE `impl From<ScheduleInput>
/// for Schedule` (domain.rs) — la même conversion que `klepsydrix_solver_py` utilise pour le
/// chemin serveur, jamais réécrite ici.
#[wasm_bindgen]
pub fn course_placement_schedule_from_raw(json: &str) -> Result<String, JsValue> {
    install_panic_hook();
    use klepsydrix_solver_core::course_placement::{Schedule, ScheduleInput};

    let input: ScheduleInput = serde_json::from_str(json)
        .map_err(|error| JsValue::from_str(&format!("JSON brut invalide : {error}")))?;
    let schedule: Schedule = input.into();

    serde_json::to_string(&schedule)
        .map_err(|error| JsValue::from_str(&format!("échec de sérialisation du Schedule : {error}")))
}

/// `chunk_seconds` REMPLACE `spent_limit_seconds` porté par le JSON d'entrée (qui reste le budget
/// TOTAL visé par l'appelant, géré par sa propre boucle de paquets) ; `best_score_feasible`/
/// `unimproved_spent_limit_seconds` restent ceux du JSON, inchangés — `best_score_feasible=true`
/// (COURSE_PLACEMENT, réglage réel de "Générer") permet donc à un paquet de s'arrêter plus tôt que
/// `chunk_seconds` dès que `hard=0`, exactement comme en production. Prend un JSON de `Schedule`
/// DÉJÀ converti (voir `course_placement_schedule_from_raw` ci-dessus pour le tout premier appel,
/// ou le `Schedule` renvoyé par le paquet précédent) — jamais le JSON brut.
#[wasm_bindgen]
pub fn solve_course_placement_chunk(json: &str, chunk_seconds: u32) -> Result<String, JsValue> {
    install_panic_hook();
    use klepsydrix_solver_core::course_placement::{course_placement_solver_config, Schedule};

    let mut schedule: Schedule = serde_json::from_str(json)
        .map_err(|error| JsValue::from_str(&format!("JSON d'entrée invalide : {error}")))?;
    schedule.spent_limit_seconds = chunk_seconds as u64;
    let config = course_placement_solver_config(&schedule, solverforge::SolverConfig::default());

    let solved = schedule
        .solve_with_config(config)
        .map_err(|error| JsValue::from_str(&format!("la résolution a échoué : {error}")))?;

    serde_json::to_string(&solved)
        .map_err(|error| JsValue::from_str(&format!("échec de sérialisation du résultat : {error}")))
}

/// Heatmap locale d'un cours (plan_migration_multi_solver.md §5.4) — relais direct vers
/// `klepsydrix_solver_core::course_placement::heatmap::heatmap_for_course`, LA MÊME fonction que
/// le binding PyO3 serveur (`klepsydrix_solver_py::score_course_placement_heatmap`) : zéro
/// algorithme de scoring dupliqué entre les deux chemins. `json` : un `Schedule` DÉJÀ converti
/// (voir `course_placement_schedule_from_raw` ci-dessus) — mis en cache côté navigateur, jamais
/// re-fetché à chaque appel. `overrides_json` : tableau JSON de `CourseOverride` (éditions locales
/// confirmées par le serveur mais pas encore reflétées dans le `Schedule` mis en cache — un
/// déplacement manuel typiquement, voir `useLocalHeatmap.ts`), `"[]"` si aucune.
#[wasm_bindgen]
pub fn course_placement_heatmap(json: &str, course_id: usize, overrides_json: &str) -> Result<String, JsValue> {
    install_panic_hook();
    use klepsydrix_solver_core::course_placement::{heatmap::{heatmap_for_course, CourseOverride}, Schedule};

    let schedule: Schedule = serde_json::from_str(json)
        .map_err(|error| JsValue::from_str(&format!("JSON d'entrée invalide : {error}")))?;
    let overrides: Vec<CourseOverride> = serde_json::from_str(overrides_json)
        .map_err(|error| JsValue::from_str(&format!("overrides JSON invalide : {error}")))?;

    let heatmap = heatmap_for_course(&schedule, course_id, &overrides);

    serde_json::to_string(&heatmap)
        .map_err(|error| JsValue::from_str(&format!("échec de sérialisation de la heatmap : {error}")))
}

/// Score détaillé de l'emploi du temps (mode client, audit d'architecture BACK-1 ; architecture.md
/// § 26.I) — relais direct vers `klepsydrix_solver_core::course_placement::score::score_detail`, LA
/// MÊME fonction que le binding PyO3 serveur (`klepsydrix_solver_py::score_course_placement`, route
/// `GET /api/timetable/score`) : le score affiché est identique par construction. `json` et
/// `overrides_json` : exactement ceux de `course_placement_heatmap` ci-dessus (le `Schedule` mis en
/// cache par le Worker, et les déplacements confirmés depuis), appliqués par la même fonction
/// (`heatmap::apply_overrides`). Renvoie le JSON de `ScoreDetail` : total, puis détail de chaque
/// règle (`name`, `hard`, `medium`, `soft`, `count`), déclenchée ou non, triée par nom — le tri du
/// plus grave au moins grave et le résumé sont faits par l'appelant (`localScore.ts`).
#[wasm_bindgen]
pub fn course_placement_score(json: &str, overrides_json: &str) -> Result<String, JsValue> {
    install_panic_hook();
    use klepsydrix_solver_core::course_placement::{heatmap::{apply_overrides, CourseOverride}, score::score_detail, Schedule};

    let schedule: Schedule = serde_json::from_str(json)
        .map_err(|error| JsValue::from_str(&format!("JSON d'entrée invalide : {error}")))?;
    let overrides: Vec<CourseOverride> = serde_json::from_str(overrides_json)
        .map_err(|error| JsValue::from_str(&format!("overrides JSON invalide : {error}")))?;

    let detail = score_detail(&apply_overrides(&schedule, &overrides));

    serde_json::to_string(&detail)
        .map_err(|error| JsValue::from_str(&format!("échec de sérialisation du score : {error}")))
}

/// Voir `course_placement_schedule_from_raw` ci-dessus pour le rôle exact (même principe, domaine
/// CLASSROOM_ASSIGNMENT).
#[wasm_bindgen]
pub fn classroom_assignment_schedule_from_raw(json: &str) -> Result<String, JsValue> {
    install_panic_hook();
    use klepsydrix_solver_core::classroom_assignment::{Schedule, ScheduleInput};

    let input: ScheduleInput = serde_json::from_str(json)
        .map_err(|error| JsValue::from_str(&format!("JSON brut invalide : {error}")))?;
    let schedule: Schedule = input.into();

    serde_json::to_string(&schedule)
        .map_err(|error| JsValue::from_str(&format!("échec de sérialisation du Schedule : {error}")))
}

#[wasm_bindgen]
pub fn solve_classroom_assignment_chunk(json: &str, chunk_seconds: u32) -> Result<String, JsValue> {
    install_panic_hook();
    use klepsydrix_solver_core::classroom_assignment::{classroom_assignment_solver_config, Schedule};

    let mut schedule: Schedule = serde_json::from_str(json)
        .map_err(|error| JsValue::from_str(&format!("JSON d'entrée invalide : {error}")))?;
    schedule.spent_limit_seconds = chunk_seconds as u64;
    let config = classroom_assignment_solver_config(&schedule, solverforge::SolverConfig::default());

    let solved = schedule
        .solve_with_config(config)
        .map_err(|error| JsValue::from_str(&format!("la résolution a échoué : {error}")))?;

    serde_json::to_string(&solved)
        .map_err(|error| JsValue::from_str(&format!("échec de sérialisation du résultat : {error}")))
}

/// Chiffres du suivi d'un calcul (architecture.md § 26.N) d'un `Schedule` DÉJÀ converti — la même
/// fonction que le serveur (`klepsydrix_solver_py`, rappel `on_metrics`). Appelée par le Worker
/// avant le premier paquet puis après chaque paquet ; renvoie le JSON de `ProgressMetrics`.
#[wasm_bindgen]
pub fn course_placement_progress_metrics(json: &str) -> Result<String, JsValue> {
    install_panic_hook();
    use klepsydrix_solver_core::course_placement::{quality::progress_metrics, Schedule};

    let schedule: Schedule = serde_json::from_str(json)
        .map_err(|error| JsValue::from_str(&format!("JSON d'entrée invalide : {error}")))?;
    serde_json::to_string(&progress_metrics(&schedule))
        .map_err(|error| JsValue::from_str(&format!("échec de sérialisation des chiffres : {error}")))
}

/// Voir `course_placement_progress_metrics` ci-dessus (domaine CLASSROOM_ASSIGNMENT).
#[wasm_bindgen]
pub fn classroom_assignment_progress_metrics(json: &str) -> Result<String, JsValue> {
    install_panic_hook();
    use klepsydrix_solver_core::classroom_assignment::{progress::progress_metrics, Schedule};

    let schedule: Schedule = serde_json::from_str(json)
        .map_err(|error| JsValue::from_str(&format!("JSON d'entrée invalide : {error}")))?;
    serde_json::to_string(&progress_metrics(&schedule))
        .map_err(|error| JsValue::from_str(&format!("échec de sérialisation des chiffres : {error}")))
}

/// Version des règles du moteur (`klepsydrix_solver_core::RULES_VERSION`), envoyée au serveur à la
/// prise du verrou et avec le résultat : un onglet resté sur un ancien moteur est refusé avant de
/// calculer (audit d'architecture SEP-1 point 2).
#[wasm_bindgen]
pub fn rules_version() -> String {
    klepsydrix_solver_core::RULES_VERSION.to_string()
}

#[wasm_bindgen]
pub fn ping() -> String {
    "klepsydrix_solver_wasm: prêt (solve_course_placement_chunk/solve_classroom_assignment_chunk)".to_string()
}
