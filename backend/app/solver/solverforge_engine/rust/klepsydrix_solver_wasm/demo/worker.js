// Boucle de paquets (plan_migration_multi_solver.md §2.3/§5.5) : `solve_*_chunk` (lib.rs) fait un
// seul appel Rust synchrone `Schedule::solve_with_config` par paquet — pendant qu'il tourne, ce
// Worker ne peut rien envoyer ni recevoir. En rappelant la fonction plusieurs fois, en reprenant
// chaque fois le `Schedule` renvoyé par le paquet précédent, on retrouve une fenêtre ENTRE deux
// paquets pour publier la progression et vérifier une demande d'annulation — c'est CE fichier qui
// orchestre la boucle, le binaire WASM ne fait qu'un paquet par appel.
import init, {
  solve_course_placement_chunk, solve_classroom_assignment_chunk,
  course_placement_schedule_from_raw, classroom_assignment_schedule_from_raw,
} from "./pkg/klepsydrix_solver_wasm.js";

let ready = init();
let cancelRequested = false;

self.onmessage = async (event) => {
  if (event.data.type === "cancel") {
    cancelRequested = true;
    return;
  }

  const { domain, json, chunkSeconds, totalSeconds } = event.data;
  cancelRequested = false;
  const fn = domain === "course_placement" ? solve_course_placement_chunk : solve_classroom_assignment_chunk;
  const fromRaw = domain === "course_placement" ? course_placement_schedule_from_raw : classroom_assignment_schedule_from_raw;

  // Lu UNE fois sur le JSON initial : si `best_score_feasible` est actif (COURSE_PLACEMENT,
  // réglage réel de "Générer"), le paquet s'arrête dès `hard=0` par lui-même (voir
  // course_placement_solver_config) — pas la peine de boucler plus loin dans ce cas précis.
  // Si ce n'est PAS actif (CLASSROOM_ASSIGNMENT, ou COURSE_PLACEMENT via "Optimiser"), hard=0
  // peut survenir SANS que le score soit stabilisé (ex: rien à résoudre, comme le jeu de démo
  // CLASSROOM_ASSIGNMENT actuel) — il faut alors consommer tout le budget demandé, pas s'arrêter
  // à la première amélioration.
  const bestScoreFeasible = JSON.parse(json).best_score_feasible === true;

  try {
    await ready;
    // `json` est encore la forme "brute" (plan_migration_multi_solver.md §5.2/§5.3, annexe point
    // 23 — exactement ce que le serveur envoie, EXACTEMENT ce qu'il passe déjà à PyO3) : UNE
    // conversion, ici, avant la boucle — jamais répétée à chaque paquet (`fn` ci-dessous ne
    // désérialise plus qu'un `Schedule` déjà converti, le sien ou celui du paquet précédent).
    let current = fromRaw(json);
    let elapsed = 0;
    let lastScore = null;

    while (elapsed < totalSeconds && !cancelRequested) {
      const thisChunk = Math.min(chunkSeconds, totalSeconds - elapsed);
      current = fn(current, thisChunk);
      elapsed += thisChunk;

      const parsed = JSON.parse(current);
      lastScore = parsed.score;
      self.postMessage({ type: "progress", elapsed, totalSeconds, score: lastScore, cancelled: cancelRequested });

      if (bestScoreFeasible && lastScore && lastScore.hard >= 0) break;

      // Sans ce point de cession explicite, `fn(...)` étant synchrone, toute la boucle s'exécute
      // d'une seule traite sans jamais rendre la main à la boucle d'événements du Worker — un
      // message "cancel" reçu entre-temps resterait en file d'attente, jamais traité, jusqu'à la
      // fin naturelle de la boucle (confirmé empiriquement : annulation ignorée sans ce `await`).
      await new Promise((resolve) => setTimeout(resolve, 0));
    }

    self.postMessage({ type: "done", result: current, cancelled: cancelRequested, elapsed });
  } catch (error) {
    self.postMessage({ type: "error", error: String(error && error.message ? error.message : error) });
  }
};
