// Boucle de paquets (plan_migration_multi_solver.md §2.3/§5.5, câblage navigateur réel §5.x) —
// issu du harnais de démo autonome du §2.3, supprimé depuis : chaque appel
// `solve_*_chunk` (Rust) reste SYNCHRONE (un seul thread WASM, pas de vrais threads) ; ce Worker
// boucle de petits paquets pour retrouver une fenêtre ENTRE deux paquets où publier la
// progression et vérifier une demande d'annulation — jamais pendant un paquet lui-même.
//
// En JS brut (pas .ts) comme son modèle : `self.postMessage`/`onmessage` dans un Worker exigent
// la lib TypeScript "webworker", qui entre en conflit avec "dom" (déjà posée pour le reste de
// l'appli, voir tsconfig.json) si les deux coexistent dans un seul projet tsc — pas de gain de
// typage qui justifie de router autour de ce conflit pour un protocole aussi simple (JSON brut).
import init, {
  solve_course_placement_chunk,
  solve_classroom_assignment_chunk,
  course_placement_schedule_from_raw,
  classroom_assignment_schedule_from_raw,
  course_placement_progress_metrics,
  classroom_assignment_progress_metrics,
} from '../wasm-solver/pkg/klepsydrix_solver_wasm.js';

const ready = init();
let cancelRequested = false;

self.onmessage = async (event) => {
  if (event.data.type === 'cancel') {
    cancelRequested = true;
    return;
  }

  const { domain, json, chunkSeconds } = event.data;
  cancelRequested = false;
  const solveChunk = domain === 'course_placement' ? solve_course_placement_chunk : solve_classroom_assignment_chunk;
  const fromRaw = domain === 'course_placement' ? course_placement_schedule_from_raw : classroom_assignment_schedule_from_raw;
  // Chiffres du suivi d'un calcul (architecture.md § 26.N) : la fonction Rust du serveur, mesurée
  // sur l'état de départ puis après chaque paquet. Une mesure en échec n'arrête pas le calcul.
  const progressMetrics = domain === 'course_placement' ? course_placement_progress_metrics : classroom_assignment_progress_metrics;
  const measure = (schedule) => {
    try {
      return JSON.parse(progressMetrics(schedule));
    } catch (error) {
      return null;
    }
  };

  const initial = JSON.parse(json);
  // `spent_limit_seconds` : le budget TOTAL déjà posé par le serveur (GET /api/solver/{kind}/
  // problem, settings.SOLVER_COURSE_PLACEMENT_CEILING_SECONDS ou SOLVER_TIME_LIMIT_SECONDS selon
  // le domaine) — jamais une constante de ce fichier, jamais redemandé à l'appelant : la même
  // valeur que le chemin serveur utiliserait pour la même action.
  const totalSeconds = initial.spent_limit_seconds;
  // Lu UNE fois sur le JSON initial : si `best_score_feasible` est actif (COURSE_PLACEMENT,
  // réglage réel de "Générer"), un paquet s'arrête de lui-même dès hard=0 (voir
  // course_placement_solver_config) — pas la peine de boucler plus loin dans ce cas. Sinon
  // (CLASSROOM_ASSIGNMENT), hard=0 peut survenir sans que le score soit stabilisé — tout le
  // budget doit alors être consommé.
  const bestScoreFeasible = initial.best_score_feasible === true;

  // `unimproved_spent_limit_seconds` (CLASSROOM_ASSIGNMENT, OPTIMIZE_COURSE_PLACEMENT — jamais
  // posé pour COURSE_PLACEMENT seul, qui n'a que `best_score_feasible`) : côté Rust
  // (`course_placement_solver_config`/`classroom_assignment_solver_config`), ce réglage termine la
  // phase LocalSearch d'UN SEUL appel `solve_with_config` — mais CE Worker fractionne la résolution
  // en paquets de `chunkSeconds` (5s), chacun une session LocalSearch INDÉPENDANTE qui repart de
  // zéro. Un seuil "sans amélioration" supérieur à `chunkSeconds` ne peut alors JAMAIS se
  // déclencher côté Rust (chaque paquet est coupé par le budget global du paquet avant d'avoir
  // tourné assez longtemps pour l'atteindre) — confirmé empiriquement : un score identique sur
  // plusieurs paquets consécutifs n'arrêtait pourtant jamais la boucle avant ce correctif, qui
  // suit donc CE critère ICI, à travers les paquets, plutôt que de compter sur le côté Rust pour
  // le faire (lui reste actif en complément, sans effet pratique vu ce qui précède, mais sans
  // mal non plus).
  const unimprovedLimit = initial.unimproved_spent_limit_seconds;
  // Ordre lexicographique standard (hard d'abord, medium si présent, soft en dernier départage) —
  // même convention que `course_placement_solver_config::best_score_limit` côté Rust. `domain`
  // décide de la forme réelle du score ici : COURSE_PLACEMENT est passé à `HardMediumSoftScore`
  // (plan_migration_multi_solver.md, annexe "stabilité comme pur départage" — `a.medium` présent),
  // CLASSROOM_ASSIGNMENT reste `HardSoftScore` (`a.medium` absent, `undefined`) — ce worker sert
  // les deux domaines (voir `solveChunk`/`fromRaw` ci-dessus), d'où le test de présence plutôt
  // qu'une comparaison inconditionnelle qui traiterait `undefined` comme `0` des deux côtés.
  function isBetter(a, b) {
    if (a.hard !== b.hard) return a.hard > b.hard;
    if (a.medium !== undefined && a.medium !== b.medium) return a.medium > b.medium;
    return a.soft > b.soft;
  }

  try {
    await ready;
    // `json` est encore la forme "brute" envoyée par le serveur — UNE conversion ici, avant la
    // boucle, jamais répétée à chaque paquet (voir course_placement_schedule_from_raw, lib.rs).
    let current = fromRaw(json);
    self.postMessage({ type: 'metrics', metrics: measure(current) });
    let elapsed = 0;
    let lastScore = null;
    let bestScore = null;
    let secondsSinceImprovement = 0;

    while (elapsed < totalSeconds && !cancelRequested) {
      const thisChunk = Math.min(chunkSeconds, totalSeconds - elapsed);
      current = solveChunk(current, thisChunk);
      elapsed += thisChunk;

      const parsed = JSON.parse(current);
      lastScore = parsed.score;
      if (lastScore) {
        if (bestScore === null || isBetter(lastScore, bestScore)) {
          bestScore = lastScore;
          secondsSinceImprovement = 0;
        } else {
          secondsSinceImprovement += thisChunk;
        }
      }
      self.postMessage({
        type: 'progress', elapsed, totalSeconds, score: lastScore, cancelled: cancelRequested,
        metrics: measure(current), sinceImprovement: secondsSinceImprovement,
      });

      if (bestScoreFeasible && lastScore && lastScore.hard >= 0) break;
      if (lastScore && unimprovedLimit != null && secondsSinceImprovement >= unimprovedLimit) break;

      // Sans ce point de cession explicite, solveChunk(...) étant synchrone, toute la boucle
      // s'exécute d'une seule traite sans jamais rendre la main à la boucle d'événements du
      // Worker — un message "cancel" reçu entre-temps resterait en file d'attente, jamais
      // traité, jusqu'à la fin naturelle de la boucle (confirmé empiriquement).
      await new Promise((resolve) => setTimeout(resolve, 0));
    }

    self.postMessage({ type: 'done', result: current, cancelled: cancelRequested, elapsed });
  } catch (error) {
    self.postMessage({ type: 'error', error: String(error && error.message ? error.message : error) });
  }
};
