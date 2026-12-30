// Boucle de paquets (plan_migration_multi_solver.md §2.3/§5.5, câblage navigateur réel §5.x) —
// issu du harnais de démo autonome du §2.3, supprimé depuis : chaque appel
// `solve_*_chunk` (Rust) reste SYNCHRONE (un seul thread WASM, pas de vrais threads) ; ce Worker
// boucle de petits paquets pour retrouver une fenêtre ENTRE deux paquets où publier la
// progression et vérifier une demande d'annulation — jamais pendant un paquet lui-même. La boucle
// elle-même vit dans `solveLoop.ts` (testée sans moteur) ; ce Worker lui fournit le moteur, le
// renouvellement du bail et la sauvegarde qui permet de reprendre le calcul après la fermeture de
// l'onglet (`solveCheckpoint.ts`, audit d'architecture SEP-1 point 7).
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
  rules_version,
} from '../wasm-solver/pkg/klepsydrix_solver_wasm.js';
import { limitsOf, runSolveLoop } from '../solveLoop';
import { createCheckpointWriter, indexedDbCheckpointStore } from '../solveCheckpoint';

// Moteur : instancié depuis le module déjà compilé par la page (message `init`, audit d'architecture
// FRONT-6 point 5, wasmModule.ts) ; à défaut, ce Worker compile sa propre copie.
let ready = null;
const engine = () => (ready ??= init());

let cancelRequested = false;
// Renouvellement du bail (audit d'architecture SEP-1 point 3, architecture.md § 9.J) : fait ICI,
// entre deux paquets, plutôt que par une minuterie de la page — un onglet en arrière-plan ralentit
// ses minuteries (une par minute au mieux), pas son Worker. `renewNow` : demandé par la page au
// retour du réseau (événement `online`).
let renewNow = false;

// Renouvelle le bail si son heure est venue (ou si le précédent essai a échoué). Rend 'lost' si le
// serveur répond que le bail a été repris (409) : le calcul s'arrête aussitôt, sans résultat.
async function renewLeaseIfDue(lease, state) {
  if (!lease) return 'ok';
  const due = renewNow || state.failed || Date.now() - state.lastRenewal >= lease.everySeconds * 1000;
  if (!due) return 'ok';
  renewNow = false;
  try {
    const response = await fetch(lease.url, { method: 'POST', credentials: 'same-origin', headers: lease.headers, body: lease.body });
    if (response.status === 409) {
      // Corps de l'erreur (enveloppe `{code, message, details}`), relu par la page (ApiError.fromBody).
      state.lostBody = await response.json().catch(() => null);
      return 'lost';
    }
    // Autre échec (serveur qui redémarre…) : réessayé au paquet suivant ; l'échéance de 3 minutes en
    // laisse passer plusieurs, et l'expiration est paresseuse.
    state.failed = !response.ok;
    if (response.ok) state.lastRenewal = Date.now();
  } catch (error) {
    state.failed = true; // réseau absent : réessayé au paquet suivant (5 s) ou au retour du réseau
  }
  return 'ok';
}

const errorText = (error) => String(error && error.message ? error.message : error);

self.onmessage = async (event) => {
  if (event.data.type === 'init') {
    ready = event.data.module ? init({ module_or_path: event.data.module }) : init();
    return;
  }
  if (event.data.type === 'cancel') {
    cancelRequested = true;
    return;
  }
  if (event.data.type === 'renew_now') {
    renewNow = true;
    return;
  }
  // Version des règles du moteur, envoyée au serveur à la prise du verrou (SOLVER_ENGINE_OUTDATED).
  if (event.data.type === 'version') {
    try {
      await engine();
      self.postMessage({ type: 'version', version: rules_version() });
    } catch (error) {
      self.postMessage({ type: 'error', error: errorText(error) });
    }
    return;
  }

  // Calcul : `json` (problème « brut » du serveur), ou `resume` (calcul repris après la fermeture de
  // son onglet : `Schedule` déjà converti et compteurs sauvegardés, avec `limits`) — SEP-1 point 7.
  // `checkpoint` : partie de la sauvegarde fournie par la page (solveCheckpoint.ts), ou null.
  const { domain, json, resume, limits: resumeLimits, chunkSeconds, lease, checkpoint } = event.data;
  const leaseState = { lastRenewal: Date.now(), failed: false, lostDetail: null };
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
  // Sauvegarde pour la reprise : quand le score progresse, au plus toutes les 30 s (solveCheckpoint.ts).
  const store = checkpoint ? indexedDbCheckpointStore() : null;
  const saveCheckpoint = store ? createCheckpointWriter(store, checkpoint) : null;

  try {
    await engine();
    // Le budget TOTAL (`spent_limit_seconds`) et les règles d'arrêt viennent du problème construit par
    // le serveur (GET /api/solver/{kind}/problem) — jamais une constante de ce fichier. Un calcul repris
    // reçoit ceux de sa sauvegarde, et ne consomme que le budget restant.
    const limits = resume ? resumeLimits : limitsOf(JSON.parse(json));
    // `json` est la forme « brute » envoyée par le serveur — UNE conversion ici, avant la boucle,
    // jamais répétée à chaque paquet (voir course_placement_schedule_from_raw, lib.rs). Un `Schedule`
    // sauvegardé est déjà converti.
    const start = resume ? resume.schedule : fromRaw(json);
    self.postMessage({ type: 'metrics', metrics: measure(start) });

    const outcome = await runSolveLoop(start, limits, chunkSeconds, {
      solveChunk,
      measure,
      post: (message) => self.postMessage(message),
      isCancelled: () => cancelRequested,
      renewLease: () => renewLeaseIfDue(lease, leaseState),
      checkpoint: saveCheckpoint ? (schedule, counters, loopLimits, improved) => saveCheckpoint(schedule, counters, loopLimits, improved) : undefined,
      // Point de cession : un message « cancel » reçu pendant un paquet est lu ici.
      yieldToEvents: () => new Promise((resolve) => setTimeout(resolve, 0)),
    }, resume ? resume.counters : undefined);

    if (outcome.type === 'lease_lost') {
      self.postMessage({ type: 'lease_lost', body: leaseState.lostBody });
      return;
    }
    self.postMessage(outcome);
  } catch (error) {
    self.postMessage({ type: 'error', error: errorText(error) });
  }
};
