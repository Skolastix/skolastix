// Orchestration du mode client (navigateur/WASM, plan_migration_multi_solver.md §5.x) — appelé
// UNIQUEMENT quand GET /api/solver/mode répond "client" (voir App.vue::onTriggerAction). Pilote
// le MÊME jeu de refs que le chemin serveur (checkStatus()) pour que SolverProgressOverlay.vue
// reste un unique composant, inconscient de savoir quel chemin tourne derrière.
import * as api from '../services/api';

export type SolverKind = 'COURSE_PLACEMENT' | 'CLASSROOM_ASSIGNMENT';
type WorkerDomain = 'course_placement' | 'classroom_assignment';

const KIND_TO_DOMAIN: Record<SolverKind, WorkerDomain> = {
  COURSE_PLACEMENT: 'course_placement',
  CLASSROOM_ASSIGNMENT: 'classroom_assignment',
};

// Granularité de progression/annulation — voir worker.js (harnais de démo) pour la justification
// complète : chaque paquet reste un appel Rust synchrone, l'annulation n'est jamais possible
// PENDANT un paquet, seulement entre deux.
const CHUNK_SECONDS = 5;

interface ProgressRefs {
  loading: { value: boolean };
  solverProgress: { value: { hard_score: number; soft_score: number } | null };
  solverElapsedSeconds: { value: number | null };
  solverTimeLimitSeconds: { value: number | null };
  solverKind: { value: string | null };
}

export function useClientSolve(refs: ProgressRefs) {
  let activeWorker: Worker | null = null;

  function runWorker(domain: WorkerDomain, json: string): Promise<{ result: string; cancelled: boolean }> {
    return new Promise((resolve, reject) => {
      const worker = new Worker(new URL('../workers/solver.worker.js', import.meta.url), { type: 'module' });
      activeWorker = worker;

      worker.onmessage = (event: MessageEvent) => {
        const data = event.data;
        if (data.type === 'progress') {
          refs.solverProgress.value = data.score ? { hard_score: data.score.hard, soft_score: data.score.soft } : null;
          refs.solverElapsedSeconds.value = data.elapsed;
          return;
        }
        worker.terminate();
        activeWorker = null;
        if (data.type === 'error') {
          reject(new Error(data.error));
        } else {
          resolve({ result: data.result, cancelled: data.cancelled === true });
        }
      };

      worker.onerror = (event: ErrorEvent) => {
        worker.terminate();
        activeWorker = null;
        reject(new Error(event.message || 'Erreur du Worker solveur'));
      };

      worker.postMessage({ domain, json, chunkSeconds: CHUNK_SECONDS });
    });
  }

  // `schoolId` : non transmis pour l'instant (voir plan_migration_multi_solver.md, annexe point
  // 24/25 — ni le chemin serveur actuel ni ce nouveau chemin client ne le scope encore à une
  // école précise ; hors périmètre de ce chantier, gap préexistant documenté séparément).
  // `optimizeTarget` : ignoré pour COURSE_PLACEMENT, propagé tel quel pour CLASSROOM_ASSIGNMENT
  // (choix réel de l'utilisateur dans le wizard, voir App.vue::solverRpcOverride).
  async function runSolve(kind: SolverKind, optimizeTarget?: 'TEACHER' | 'DIVISION'): Promise<{ cancelled: boolean }> {
    refs.loading.value = true;
    refs.solverKind.value = kind;
    refs.solverProgress.value = null;
    refs.solverElapsedSeconds.value = 0;
    refs.solverTimeLimitSeconds.value = null;

    try {
      const problem = await api.fetchSolverProblem(kind, null, optimizeTarget);
      const schedule = problem.schedule as Record<string, unknown> & { spent_limit_seconds?: number };
      refs.solverTimeLimitSeconds.value = typeof schedule.spent_limit_seconds === 'number' ? schedule.spent_limit_seconds : null;

      const { result, cancelled } = await runWorker(KIND_TO_DOMAIN[kind], JSON.stringify(schedule));

      // Toujours persisté, même annulé — "meilleur résultat conservé" (voir worker.js) : jamais
      // de travail silencieusement jeté.
      await api.postSolverResult(kind, { schedule: JSON.parse(result), id_by_index: problem.id_by_index });

      return { cancelled };
    } finally {
      refs.loading.value = false;
      refs.solverKind.value = null;
      refs.solverProgress.value = null;
      refs.solverElapsedSeconds.value = null;
      refs.solverTimeLimitSeconds.value = null;
    }
  }

  function cancel() {
    activeWorker?.postMessage({ type: 'cancel' });
  }

  return { runSolve, cancel };
}
