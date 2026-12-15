// Boucle de paquets (plan_migration_multi_solver.md §2.3/§5.5, câblage navigateur réel §5.x) —
// port direct du harnais de démo (klepsydrix_solver_wasm/demo/worker.js) : chaque appel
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

  try {
    await ready;
    // `json` est encore la forme "brute" envoyée par le serveur — UNE conversion ici, avant la
    // boucle, jamais répétée à chaque paquet (voir course_placement_schedule_from_raw, lib.rs).
    let current = fromRaw(json);
    let elapsed = 0;
    let lastScore = null;

    while (elapsed < totalSeconds && !cancelRequested) {
      const thisChunk = Math.min(chunkSeconds, totalSeconds - elapsed);
      current = solveChunk(current, thisChunk);
      elapsed += thisChunk;

      const parsed = JSON.parse(current);
      lastScore = parsed.score;
      self.postMessage({ type: 'progress', elapsed, totalSeconds, score: lastScore, cancelled: cancelRequested });

      if (bestScoreFeasible && lastScore && lastScore.hard >= 0) break;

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
