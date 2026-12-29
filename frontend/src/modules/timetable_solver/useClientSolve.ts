// Orchestration du mode client (navigateur/WASM, plan_migration_multi_solver.md §5.x) — appelé
// UNIQUEMENT quand GET /api/solver/mode répond "client" (voir solver.ts::rpcOverride). Pilote
// le MÊME jeu de refs que le chemin serveur (checkStatus()) pour que SolverProgressOverlay.vue
// reste un unique composant, inconscient de savoir quel chemin tourne derrière.
import * as api from './api';
import type { SolverProblemKind } from './api';
import { $gettext } from '../../i18n';
import { useScreenWakeLock } from '../../composables/useScreenWakeLock';
import type { ProgressMetrics, ReportPhase, SolverReport, StopRule } from './progress';

export type SolverKind = 'COURSE_PLACEMENT' | 'CLASSROOM_ASSIGNMENT';
type WorkerDomain = 'course_placement' | 'classroom_assignment';

const KIND_TO_DOMAIN: Record<SolverProblemKind, WorkerDomain> = {
  COURSE_PLACEMENT: 'course_placement',
  CLASSROOM_ASSIGNMENT: 'classroom_assignment',
  OPTIMIZE_COURSE_PLACEMENT: 'course_placement',
  OPTIMIZE_CLASSROOM_ASSIGNMENT: 'classroom_assignment',
};

// Granularité de progression/annulation — voir workers/solver.worker.js pour la justification
// complète : chaque paquet reste un appel Rust synchrone, l'annulation n'est jamais possible
// PENDANT un paquet, seulement entre deux.
const CHUNK_SECONDS = 5;

interface ProgressRefs {
  loading: { value: boolean };
  solverProgress: { value: { hard_score: number; medium_score?: number; soft_score: number } | null };
  solverElapsedSeconds: { value: number | null };
  solverTimeLimitSeconds: { value: number | null };
  solverKind: { value: string | null };
  solverPipelineStep: { value: number };
  solverPipelineTotalSteps: { value: number };
  // Suivi d'un calcul (architecture.md § 26.N), voir solver.ts.
  solverMetrics: { value: ProgressMetrics | null };
  solverInitialMetrics: { value: ProgressMetrics | null };
  solverSecondsSinceImprovement: { value: number | null };
  solverStopRule: { value: StopRule | null };
  solverRefreshSeconds: { value: number };
  solverReport: { value: SolverReport | null };
}

// Un cours sélectionné (de premier niveau, présent dans le problème) est-il resté sans créneau ?
// Les ids d'enfants ou de cours épinglés sélectionnés n'y figurent pas comme non placés : un enfant
// n'est pas dans le problème, un cours épinglé est toujours placé.
export function selectionHasUnplaced(schedule: { courses?: { id: number; timeslot_idx: number | null }[] }, courseIds: number[]): boolean {
  const selected = new Set(courseIds.map(Number));
  return (schedule.courses || []).some((course) => selected.has(Number(course.id)) && course.timeslot_idx == null);
}

export function useClientSolve(refs: ProgressRefs) {
  let activeWorker: Worker | null = null;
  // Écran gardé allumé pendant tout le calcul (architecture.md § 26.H, « Mise en veille ») : une
  // mise en veille suspendrait la page et son Worker. Pris avant la construction du problème,
  // rendu dans le `finally` de chaque point d'entrée, succès, arrêt ou échec.
  const wakeLock = useScreenWakeLock();
  // Bilan du calcul en cours (architecture.md § 26.N) : une ligne par phase, complétée par les
  // mesures du Worker ; le calcul fini, `refs.solverReport` l'affiche.
  let phases: ReportPhase[] = [];
  let startedAt = 0;

  function recordMetrics(metrics: ProgressMetrics | null) {
    if (!metrics) return;
    if (!refs.solverInitialMetrics.value) refs.solverInitialMetrics.value = metrics;
    refs.solverMetrics.value = metrics;
    const phase = phases[phases.length - 1];
    if (phase) {
      phase.initial_metrics ??= metrics;
      phase.metrics = metrics;
    }
  }

  function startJob() {
    phases = [];
    startedAt = performance.now();
    refs.solverReport.value = null;
    refs.solverRefreshSeconds.value = CHUNK_SECONDS;
  }

  function finishJob(outcome: SolverReport['outcome']) {
    if (!phases.length) return;
    refs.solverReport.value = {
      kind: phases[0].kind, outcome, elapsed_seconds: Math.round((performance.now() - startedAt) / 100) / 10, phases,
    };
  }

  function runWorker(domain: WorkerDomain, json: string): Promise<{ result: string; cancelled: boolean }> {
    return new Promise((resolve, reject) => {
      const worker = new Worker(new URL('./workers/solver.worker.js', import.meta.url), { type: 'module' });
      activeWorker = worker;

      worker.onmessage = (event: MessageEvent) => {
        const data = event.data;
        if (data.type === 'metrics') {
          recordMetrics(data.metrics);
          return;
        }
        if (data.type === 'progress') {
          refs.solverProgress.value = data.score
            ? { hard_score: data.score.hard, medium_score: data.score.medium, soft_score: data.score.soft }
            : null;
          refs.solverElapsedSeconds.value = data.elapsed;
          refs.solverSecondsSinceImprovement.value = typeof data.sinceImprovement === 'number' ? data.sinceImprovement : null;
          recordMetrics(data.metrics);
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
        reject(new Error(event.message || $gettext('Erreur du Worker solveur')));
      };

      worker.postMessage({ domain, json, chunkSeconds: CHUNK_SECONDS });
    });
  }

  // Commun aux 2 points d'entrée ci-dessous : construit le problème (`GET .../problem`) puis le
  // résout dans le Worker — jamais la soumission du résultat, qui porte des champs propres à
  // chaque appelant (`replace_rooms_with_groups` pour le pipeline, voir runOptimizePipeline).
  // `schoolId` : non transmis pour l'instant (voir plan_migration_multi_solver.md, annexe point
  // 24/25 — ni le chemin serveur actuel ni ce nouveau chemin client ne le scope encore à une
  // école précise ; hors périmètre de ce chantier, gap préexistant documenté séparément).
  async function fetchAndSolve(
    kind: SolverProblemKind,
    options: { optimizeTarget?: 'TEACHER' | 'DIVISION'; maxComputeSeconds?: number; maxNoProgressSeconds?: number; courseIds?: number[]; softFreeze?: boolean } = {},
  ): Promise<{ problem: { schedule: Record<string, unknown>; id_by_index: number[] }; result: string; cancelled: boolean }> {
    refs.solverKind.value = kind;
    refs.solverProgress.value = null;
    refs.solverElapsedSeconds.value = 0;
    refs.solverTimeLimitSeconds.value = null;
    refs.solverMetrics.value = null;
    refs.solverInitialMetrics.value = null;
    refs.solverSecondsSinceImprovement.value = null;
    refs.solverStopRule.value = null;

    const problem = await api.fetchSolverProblem(kind, null, options.optimizeTarget, options.maxComputeSeconds, options.maxNoProgressSeconds, options.courseIds, options.softFreeze);
    const schedule = problem.schedule as Record<string, unknown> & {
      spent_limit_seconds?: number; unimproved_spent_limit_seconds?: number | null; best_score_feasible?: boolean;
    };
    refs.solverTimeLimitSeconds.value = typeof schedule.spent_limit_seconds === 'number' ? schedule.spent_limit_seconds : null;
    refs.solverStopRule.value = {
      unimproved_seconds: schedule.unimproved_spent_limit_seconds ?? null, until_feasible: schedule.best_score_feasible === true,
    };
    phases.push({ kind, initial_metrics: null, metrics: null });

    const { result, cancelled } = await runWorker(KIND_TO_DOMAIN[kind], JSON.stringify(schedule));
    return { problem, result, cancelled };
  }

  function resetProgressRefs() {
    refs.loading.value = false;
    refs.solverKind.value = null;
    refs.solverProgress.value = null;
    refs.solverElapsedSeconds.value = null;
    refs.solverTimeLimitSeconds.value = null;
    refs.solverPipelineStep.value = 1;
    refs.solverPipelineTotalSteps.value = 1;
    refs.solverMetrics.value = null;
    refs.solverInitialMetrics.value = null;
    refs.solverSecondsSinceImprovement.value = null;
    refs.solverStopRule.value = null;
  }

  // `optimizeTarget` : ignoré pour COURSE_PLACEMENT, propagé tel quel pour CLASSROOM_ASSIGNMENT
  // (choix réel de l'utilisateur dans le wizard, voir solver.ts::rpcOverride). `courseIds` :
  // COURSE_PLACEMENT seul, placement d'une sélection (le reste gelé), envoyé à l'aller et au retour,
  // avec ses réglages (`selection` : arrêt « sans amélioration », gel souple).
  async function runSolve(
    kind: SolverKind, optimizeTarget?: 'TEACHER' | 'DIVISION', courseIds?: number[],
    selection: { maxNoProgressSeconds?: number; softFreeze?: boolean } = {},
  ): Promise<{ cancelled: boolean }> {
    refs.loading.value = true;
    void wakeLock.acquire();
    // Gel souple : passe stricte d'abord, passe souple ensuite seulement s'il reste des cours
    // sélectionnés non placés — même enchaînement que le chemin serveur
    // (course_placement_solver.py::build_course_placement_phases, PlacementScope).
    const softFreeze = !!courseIds && !!selection.softFreeze;
    refs.solverPipelineStep.value = 1;
    refs.solverPipelineTotalSteps.value = softFreeze ? 2 : 1;
    const solvePass = async (passSoftFreeze: boolean) => {
      const { problem, result, cancelled } = await fetchAndSolve(kind, {
        optimizeTarget, courseIds,
        ...(courseIds ? { maxNoProgressSeconds: selection.maxNoProgressSeconds, softFreeze: passSoftFreeze } : {}),
      });
      const schedule = JSON.parse(result);
      // Toujours persisté, même annulé — "meilleur résultat conservé" (voir worker.js) : jamais
      // de travail silencieusement jeté.
      await api.postSolverResult(kind, {
        schedule,
        id_by_index: problem.id_by_index,
        ...(courseIds ? { course_ids: courseIds, soft_freeze: passSoftFreeze } : {}),
      });
      return { schedule, cancelled };
    };
    startJob();
    let outcome: SolverReport['outcome'] = 'failed';
    try {
      const first = await solvePass(false);
      if (!softFreeze || first.cancelled || !selectionHasUnplaced(first.schedule, courseIds!)) {
        outcome = first.cancelled ? 'stopped' : 'done';
        return { cancelled: first.cancelled };
      }
      refs.solverPipelineStep.value = 2;
      const second = await solvePass(true);
      outcome = second.cancelled ? 'stopped' : 'done';
      return { cancelled: second.cancelled };
    } finally {
      finishJob(outcome);
      resetProgressRefs();
      void wakeLock.release();
    }
  }

  // Pipeline "Optimiser" (wizard_optimize_timetable.py::rpc_start_optimize) en mode client — MÊME
  // enchaînement que le chemin serveur (optimize_pipeline_solver.py::start_optimize_pipeline_
  // async) : phase 4a (OPTIMIZE_COURSE_PLACEMENT, budget choisi par l'utilisateur) toujours,
  // suivie, si `replaceRoomsWithGroups`, de la phase 4b (OPTIMIZE_CLASSROOM_ASSIGNMENT, valeurs
  // par défaut serveur — ce wizard n'expose pas de budget dédié pour elle). Le chaînage vient du
  // champ `next` de la réponse POST .../result (voir solver_endpoints.py), jamais décidé ici par
  // avance — après une annulation PENDANT la phase 1, `replace_rooms_with_groups` est envoyé à
  // `false` (quel que soit le choix de l'utilisateur) pour ne JAMAIS enchaîner sur la phase 2 :
  // même garde que `_run_job_phases` côté serveur (is_stop_requested vérifié AVANT la mutation
  // salles -> groupes ET avant la phase suivante), sans quoi une annulation laisserait des salles
  // remises à l'état groupe sans jamais être réattribuées.
  async function runOptimizePipeline(
    maxComputeSeconds: number, maxNoProgressSeconds: number, replaceRoomsWithGroups: boolean,
  ): Promise<{ cancelled: boolean }> {
    refs.loading.value = true;
    refs.solverPipelineStep.value = 1;
    refs.solverPipelineTotalSteps.value = replaceRoomsWithGroups ? 2 : 1;
    void wakeLock.acquire();
    startJob();
    let outcome: SolverReport['outcome'] = 'failed';
    try {
      const phase1 = await fetchAndSolve('OPTIMIZE_COURSE_PLACEMENT', { maxComputeSeconds, maxNoProgressSeconds });
      const response1 = await api.postSolverResult('OPTIMIZE_COURSE_PLACEMENT', {
        schedule: JSON.parse(phase1.result), id_by_index: phase1.problem.id_by_index,
        replace_rooms_with_groups: !phase1.cancelled && replaceRoomsWithGroups,
      });
      if (phase1.cancelled || !response1.next) {
        outcome = phase1.cancelled ? 'stopped' : 'done';
        return { cancelled: phase1.cancelled };
      }

      refs.solverPipelineStep.value = 2;
      const phase2 = await fetchAndSolve(response1.next.kind);
      await api.postSolverResult(response1.next.kind, { schedule: JSON.parse(phase2.result), id_by_index: phase2.problem.id_by_index });
      outcome = phase2.cancelled ? 'stopped' : 'done';
      return { cancelled: phase2.cancelled };
    } finally {
      finishJob(outcome);
      resetProgressRefs();
      void wakeLock.release();
    }
  }

  function cancel() {
    activeWorker?.postMessage({ type: 'cancel' });
  }

  return { runSolve, runOptimizePipeline, cancel };
}
