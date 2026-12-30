// Orchestration du mode client (navigateur/WASM, plan_migration_multi_solver.md §5.x) — appelé
// UNIQUEMENT quand GET /api/solver/mode répond "client" (voir solver.ts::rpcOverride). Pilote
// le MÊME jeu de refs que le chemin serveur (checkStatus()) pour que SolverProgressOverlay.vue
// reste un unique composant, inconscient de savoir quel chemin tourne derrière.
//
// Mode exclusif (audit d'architecture SEP-1, architecture.md § 9.J) : le calcul prend le MÊME verrou
// que le calcul serveur, avant de lire le problème (`claim`, avec la version du moteur WASM), et
// reçoit un bail. Le Worker le renouvelle entre deux paquets ; le résultat l'emporte et lève le
// verrou dans le même commit ; un échec le rend ; la fermeture de la page le marque échu
// (`sendBeacon`). Un bail repris pendant une coupure arrête le calcul (`SOLVE_LEASE_LOST`) : bilan
// « interrompu », rien d'enregistré. Un résultat qui ne peut pas partir (réseau coupé) est renvoyé au
// retour du réseau ; « déjà enregistré » (réponse perdue) vaut succès.
//
// Fermeture et reprise (SEP-1 points 6 et 7, architecture.md § 26.H) : tant que le calcul tourne, la
// page demande confirmation avant de se fermer (source « page seule » de useUnsavedChanges.ts). Le
// Worker sauvegarde le calcul dans IndexedDB (solveCheckpoint.ts) quand le score progresse, au plus
// toutes les 30 s ; l'onglet tient un verrou du navigateur (Web Locks) au nom de la base. À la
// réouverture, `probeResume` trouve la sauvegarde et échange l'ancien bail contre un nouveau
// (`POST /api/solver/lease/resume`) si personne n'a écrit entre-temps ; `resume` relance la boucle du
// Worker depuis le `Schedule` sauvegardé, avec le budget restant, puis enchaîne la suite du calcul.
import * as api from './api';
import type { SolverProblemKind } from './api';
import { $gettext } from '../../i18n';
import { useScreenWakeLock } from '../../composables/useScreenWakeLock';
import { registerUnsavedChanges } from '../../composables/useUnsavedChanges';
import { newVersionAvailable } from '../../services/appVersion';
import { fetchWhoAmICached } from '../../services/api';
import { getSelectedDatabase } from '../../services/dbSession';
import type { ProgressMetrics, ReportPhase, SolverReport, StopRule } from './progress';
import {
  checkpointKey, indexedDbCheckpointStore, tryHoldSolveLock,
  type CheckpointMeta, type CheckpointStore, type SolveCheckpoint, type SolveLaunch,
} from './solveCheckpoint';
import { createEngineWorker } from './wasmModule';

export type { SolveCheckpoint, SolveLaunch } from './solveCheckpoint';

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
  // Message affiché pendant le calcul (ex. « Connexion perdue : le résultat sera envoyé… »).
  solverNotice: { value: string | null };
}

// Un résultat qui ne part pas faute de réseau est renvoyé au retour du réseau (événement `online`),
// ou au plus tard après ce délai.
const NETWORK_RETRY_SECONDS = 15;

// `fetch` rejette par une TypeError quand le réseau manque (et non par une réponse en erreur).
function isNetworkError(error: unknown): boolean {
  return error instanceof TypeError;
}

// Refus qui terminent le calcul sans résultat : bilan « interrompu », avec la raison du serveur.
const INTERRUPTING_CODES = new Set(['SOLVE_LEASE_LOST', 'SOLVER_ENGINE_OUTDATED']);

// Un cours sélectionné (de premier niveau, présent dans le problème) est-il resté sans créneau ?
// Les ids d'enfants ou de cours épinglés sélectionnés n'y figurent pas comme non placés : un enfant
// n'est pas dans le problème, un cours épinglé est toujours placé.
export function selectionHasUnplaced(schedule: { courses?: { id: number; timeslot_idx: number | null }[] }, courseIds: number[]): boolean {
  const selected = new Set(courseIds.map(Number));
  return (schedule.courses || []).some((course) => selected.has(Number(course.id)) && course.timeslot_idx == null);
}

/** Nombre de calculs sous un même bail : 2 pour un placement de sélection en gel souple (passe souple
 *  possible) et pour « Optimiser » avec remise des salles en groupes (phase « salles »). */
export function launchTotalSteps(launch: SolveLaunch): number {
  if (launch.entry === 'optimize') return launch.replaceRoomsWithGroups ? 2 : 1;
  return launch.courseIds && launch.selection.softFreeze ? 2 : 1;
}

/**
 * Ce que trouve un onglet qui s'ouvre (`probeResume`) :
 * - `none` : rien à reprendre ;
 * - `elsewhere` : le calcul vit dans un autre onglet de ce navigateur (verrou du navigateur tenu) ;
 * - `ready` : sauvegarde trouvée, bail échangé contre un nouveau — personne n'a écrit entre-temps ;
 * - `already_saved` : le résultat avait été enregistré juste avant la fermeture ;
 * - `impossible` : la grille a été modifiée ou un calcul lancé entre-temps (`taken`, avec qui et
 *   quand), ou le moteur a changé (`outdated`, verrou rendu par le serveur) ; sauvegarde effacée.
 */
export type ResumeProbe =
  | { state: 'none' | 'elsewhere' | 'already_saved' }
  | { state: 'ready'; checkpoint: SolveCheckpoint }
  | { state: 'impossible'; reason: 'taken' | 'outdated'; checkpoint: SolveCheckpoint; takenByName: string | null; takenAt: string | null; message: string };

export interface ClientSolveOptions {
  // Stockage de la sauvegarde (IndexedDB par défaut ; `null` : pas de reprise possible).
  store?: CheckpointStore | null;
  // Base courante (clé de la sauvegarde et nom du verrou du navigateur).
  database?: () => string | null;
  // Identifiant de l'utilisateur connecté (la sauvegarde d'un autre compte n'est jamais proposée).
  currentUserId?: () => Promise<number | null>;
}

async function whoAmIId(): Promise<number | null> {
  try {
    const me = await fetchWhoAmICached();
    return typeof me?.id === 'number' ? me.id : null;
  } catch {
    return null;
  }
}

// Copie « à plat » (sans proxy réactif de Vue) : le lancement voyage vers le Worker par `postMessage`.
function plain<T>(value: T): T {
  return JSON.parse(JSON.stringify(value));
}

type Lease = { id: string; renewSeconds: number; engineVersion: string };
type PassResult = { idByIndex: number[]; result: string; cancelled: boolean };
type PassOptions = { optimizeTarget?: 'TEACHER' | 'DIVISION'; maxComputeSeconds?: number; maxNoProgressSeconds?: number; courseIds?: number[]; softFreeze?: boolean };

export function useClientSolve(refs: ProgressRefs, options: ClientSolveOptions = {}) {
  const store = options.store !== undefined ? options.store : indexedDbCheckpointStore();
  const databaseKey = () => checkpointKey((options.database ?? getSelectedDatabase)());
  const currentUserId = options.currentUserId ?? whoAmIId;
  let activeWorker: Worker | null = null;
  // Worker créé à la prise du verrou (il donne la version de son moteur), repris par le premier
  // calcul.
  let preparedWorker: Worker | null = null;
  // Bail du calcul en cours (SEP-1) : identifiant, rythme de renouvellement, version du moteur.
  let lease: Lease | null = null;
  const networkWaiters: (() => void)[] = [];
  // Verrou du navigateur (Web Locks) tenu par cet onglet, rendu avec le bail.
  let releaseBrowserLock: (() => void) | null = null;
  // Ce qui a été lancé, et par qui : écrit dans chaque sauvegarde.
  let launch: SolveLaunch | null = null;
  let userId: number | null = null;
  // Un calcul tourne dans cet onglet : fermer la page le perdrait, le navigateur demande confirmation
  // (source « page seule » : changer d'écran dans l'application ne l'arrête pas).
  let running = false;
  registerUnsavedChanges({ isDirty: () => running, save: async () => true, discard: () => {}, pageOnly: true });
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
    refs.solverNotice.value = null;
    refs.solverRefreshSeconds.value = CHUNK_SECONDS;
  }

  function finishJob(outcome: SolverReport['outcome'], message?: string) {
    if (!phases.length) return;
    refs.solverReport.value = {
      kind: phases[0].kind, outcome, elapsed_seconds: Math.round((performance.now() - startedAt) / 100) / 10, phases,
      ...(message ? { message } : {}),
    };
  }

  // Un Worker par passe, terminé ensuite (sa mémoire est rendue) ; le moteur, lui, n'est compilé
  // qu'une fois par page et transmis à chaque Worker (wasmModule.ts, audit d'architecture FRONT-6
  // point 5).
  function createWorker(): Promise<Worker> {
    return createEngineWorker(() => new Worker(new URL('./workers/solver.worker.js', import.meta.url), { type: 'module' }));
  }

  // Version des règles du moteur WASM de ce Worker (`rules_version()`), comparée par le serveur.
  function engineVersionOf(worker: Worker): Promise<string> {
    return new Promise((resolve, reject) => {
      worker.onmessage = (event: MessageEvent) => {
        if (event.data.type === 'version') resolve(String(event.data.version));
        else if (event.data.type === 'error') reject(new Error(event.data.error));
      };
      worker.onerror = (event: ErrorEvent) => reject(new Error(event.message || $gettext('Erreur du Worker solveur')));
      worker.postMessage({ type: 'version' });
    });
  }

  // Fermeture de la page : le bail est marqué échu, sans être rendu (SEP-1 point 6) ; la sauvegarde
  // reste, pour une reprise à la réouverture.
  function onPageHide() {
    if (lease) api.markSolveLeaseStale(lease.id);
  }

  // Retour du réseau : renouvellement immédiat du bail, et renvoi d'un résultat en attente.
  function onOnline() {
    activeWorker?.postMessage({ type: 'renew_now' });
    networkWaiters.splice(0).forEach((resolve) => resolve());
  }

  function waitForNetwork(): Promise<void> {
    return new Promise((resolve) => {
      networkWaiters.push(resolve);
      window.setTimeout(resolve, NETWORK_RETRY_SECONDS * 1000);
    });
  }

  // Le bail est à cet onglet (prise du verrou, ou reprise) : fermer la page le marquera échu.
  function holdLease(held: Lease) {
    lease = held;
    window.addEventListener('pagehide', onPageHide);
    window.addEventListener('online', onOnline);
  }

  function endLease() {
    lease = null;
    launch = null;
    preparedWorker?.terminate();
    preparedWorker = null;
    releaseBrowserLock?.();
    releaseBrowserLock = null;
    window.removeEventListener('pagehide', onPageHide);
    window.removeEventListener('online', onOnline);
    networkWaiters.splice(0).forEach((resolve) => resolve());
  }

  // Le résultat est enregistré, refusé ou abandonné : la sauvegarde ne sert plus. `leaseId` : effacée
  // seulement si elle porte encore ce bail.
  async function clearCheckpoint(leaseId?: string) {
    try {
      await store?.delete(databaseKey(), leaseId);
    } catch {
      // IndexedDB indisponible : une reprise serait refusée (bail inconnu), puis la sauvegarde effacée.
    }
  }

  /**
   * Prise du verrou AVANT de lire le problème (SEP-1 point 1), avec la version du moteur WASM
   * (point 2). Appelée par rpcOverride avant de fermer l'assistant, pour qu'un refus (calcul déjà en
   * cours, moteur périmé) s'y affiche ; sans effet si le verrou est déjà pris pour ce calcul. Prend
   * aussi le verrou du navigateur au nom de la base (point 7) : un autre onglet saura que le calcul
   * vit ici.
   */
  async function claim(kind: SolverProblemKind, params: Record<string, unknown> = {}): Promise<void> {
    if (lease) return;
    if (newVersionAvailable.value) {
      throw new Error($gettext('Une nouvelle version de Skolastix est disponible : rechargez la page avant de lancer le calcul.'));
    }
    const worker = await createWorker();
    const held = await tryHoldSolveLock(databaseKey());
    try {
      const engineVersion = await engineVersionOf(worker);
      const claimed = await api.claimSolve(kind, engineVersion, params);
      holdLease({ id: claimed.lease_id, renewSeconds: claimed.renew_seconds, engineVersion });
    } catch (error) {
      worker.terminate();
      if (typeof held === 'function') held();
      throw error;
    }
    // Tenu ailleurs (un onglet qui propose une reprise ?) : le serveur aurait refusé ; on continue
    // sans verrou du navigateur plutôt que de bloquer.
    if (typeof held === 'function') releaseBrowserLock = held;
    preparedWorker = worker;
    if (store) userId = await currentUserId();
  }

  // Partie de la sauvegarde fournie par la page pour une passe ; le Worker y ajoute son état.
  function checkpointMeta(kind: SolverProblemKind, step: number, passSoftFreeze: boolean, idByIndex: number[]): CheckpointMeta | null {
    if (!store || !lease || !launch) return null;
    return {
      database: databaseKey(), userId, leaseId: lease.id, engineVersion: lease.engineVersion, launch,
      step, totalSteps: refs.solverPipelineTotalSteps.value, kind, passSoftFreeze, idByIndex,
    };
  }

  // Une passe dans le Worker : `start.json` (problème du serveur) ou `start.resume` (calcul repris
  // depuis sa sauvegarde, avec ses règles d'arrêt et ses compteurs). `checkpoint` : sauvegarde à tenir.
  async function runWorker(
    domain: WorkerDomain,
    start: { json: string } | { resume: Pick<SolveCheckpoint, 'schedule' | 'counters'>; limits: SolveCheckpoint['limits'] },
    checkpoint: CheckpointMeta | null,
  ): Promise<{ result: string; cancelled: boolean }> {
    const worker = preparedWorker ?? await createWorker();
    preparedWorker = null;
    activeWorker = worker;
    return new Promise((resolve, reject) => {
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
        if (data.type === 'lease_lost') {
          // Bail repris pendant une coupure (SEP-1, cas 3 et 4) : le calcul s'arrête aussitôt.
          reject(new api.SolverRequestError(
            String(data.detail?.message || $gettext('Le calcul a été interrompu : le verrou de la grille a été repris.')),
            409, 'SOLVE_LEASE_LOST', data.detail || undefined,
          ));
        } else if (data.type === 'error') {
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

      const leaseMessage = lease ? { ...api.leaseRenewRequest(lease.id), everySeconds: lease.renewSeconds } : null;
      worker.postMessage({ domain, ...start, chunkSeconds: CHUNK_SECONDS, lease: leaseMessage, checkpoint });
    });
  }

  // Envoi d'un résultat sous bail (SEP-1 point 4). Réseau coupé : le résultat est gardé et renvoyé
  // au retour du réseau (cas 6) ; « déjà enregistré » (réponse perdue, cas 7) vaut succès. Le
  // résultat enregistré, la sauvegarde de la passe est effacée.
  async function postResult(kind: SolverProblemKind, body: Parameters<typeof api.postSolverResult>[1]) {
    for (;;) {
      try {
        const response = await api.postSolverResult(kind, { ...body, lease_id: lease?.id, engine_version: lease?.engineVersion });
        refs.solverNotice.value = null;
        await clearCheckpoint(lease?.id);
        return response;
      } catch (error) {
        if (!isNetworkError(error)) throw error;
        refs.solverNotice.value = $gettext('Connexion perdue : le résultat sera envoyé dès le retour du réseau. Gardez cet onglet ouvert.');
        await waitForNetwork();
      }
    }
  }

  function resetPassRefs(kind: SolverProblemKind) {
    refs.solverKind.value = kind;
    refs.solverProgress.value = null;
    refs.solverElapsedSeconds.value = 0;
    refs.solverTimeLimitSeconds.value = null;
    refs.solverMetrics.value = null;
    refs.solverInitialMetrics.value = null;
    refs.solverSecondsSinceImprovement.value = null;
    refs.solverStopRule.value = null;
  }

  // Une passe neuve : construit le problème (`GET .../problem`, sous bail) puis le résout dans le
  // Worker — jamais la soumission du résultat, qui porte des champs propres à chaque appelant
  // (`replace_rooms_with_groups` pour le pipeline, voir runOptimizePipeline). `schoolId` : non transmis
  // pour l'instant (voir plan_migration_multi_solver.md, annexe point 24/25 — gap préexistant).
  async function fetchAndSolve(kind: SolverProblemKind, step: number, passOptions: PassOptions = {}): Promise<PassResult> {
    resetPassRefs(kind);
    const problem = await api.fetchSolverProblem(
      kind, null, passOptions.optimizeTarget, passOptions.maxComputeSeconds, passOptions.maxNoProgressSeconds, passOptions.courseIds,
      passOptions.softFreeze, { lease: lease?.id },
    );
    const schedule = problem.schedule as Record<string, unknown> & {
      spent_limit_seconds?: number; unimproved_spent_limit_seconds?: number | null; best_score_feasible?: boolean;
    };
    refs.solverTimeLimitSeconds.value = typeof schedule.spent_limit_seconds === 'number' ? schedule.spent_limit_seconds : null;
    refs.solverStopRule.value = {
      unimproved_seconds: schedule.unimproved_spent_limit_seconds ?? null, until_feasible: schedule.best_score_feasible === true,
    };
    phases.push({ kind, initial_metrics: null, metrics: null });

    const { result, cancelled } = await runWorker(
      KIND_TO_DOMAIN[kind], { json: JSON.stringify(schedule) },
      checkpointMeta(kind, step, !!passOptions.softFreeze, problem.id_by_index),
    );
    return { idByIndex: problem.id_by_index, result, cancelled };
  }

  // Une passe reprise (SEP-1 point 7) : le bail est vérifié (le message de reprise a pu rester affiché
  // plusieurs minutes), puis la boucle du Worker repart du `Schedule` sauvegardé avec ses compteurs —
  // elle ne consomme que le budget restant.
  async function resumeAndSolve(checkpoint: SolveCheckpoint): Promise<PassResult> {
    resetPassRefs(checkpoint.kind);
    phases.push({ kind: checkpoint.kind, initial_metrics: null, metrics: null });
    await api.renewSolveLease(lease!.id);
    const { limits, counters } = checkpoint;
    refs.solverTimeLimitSeconds.value = limits.totalSeconds;
    refs.solverStopRule.value = { unimproved_seconds: limits.unimprovedLimit, until_feasible: limits.bestScoreFeasible };
    refs.solverElapsedSeconds.value = counters.elapsed;
    refs.solverSecondsSinceImprovement.value = counters.secondsSinceImprovement;
    const score = counters.lastScore ?? counters.bestScore;
    refs.solverProgress.value = score ? { hard_score: score.hard, medium_score: score.medium, soft_score: score.soft } : null;

    const { result, cancelled } = await runWorker(
      KIND_TO_DOMAIN[checkpoint.kind], { resume: { schedule: checkpoint.schedule, counters }, limits },
      checkpointMeta(checkpoint.kind, checkpoint.step, checkpoint.passSoftFreeze, checkpoint.idByIndex),
    );
    return { idByIndex: checkpoint.idByIndex, result, cancelled };
  }

  // La passe `step` : reprise depuis la sauvegarde si c'est elle qui a été interrompue, sinon neuve.
  function solvePass(kind: SolverProblemKind, step: number, passOptions: PassOptions, resumeFrom?: SolveCheckpoint): Promise<PassResult> {
    return resumeFrom && resumeFrom.step === step ? resumeAndSolve(resumeFrom) : fetchAndSolve(kind, step, passOptions);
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
    refs.solverNotice.value = null;
  }

  // Fin en erreur d'un calcul : un refus qui l'interrompt (bail repris, moteur périmé) donne le bilan
  // « interrompu » ; toute autre erreur rend le verrou, s'il est encore à nous. Dans les deux cas, la
  // sauvegarde ne sert plus.
  async function settleFailure(error: unknown): Promise<{ outcome: SolverReport['outcome']; message?: string }> {
    const code = error instanceof api.SolverRequestError ? error.code : undefined;
    await clearCheckpoint(lease?.id);
    if (code && INTERRUPTING_CODES.has(code)) {
      return { outcome: 'interrupted', message: (error as Error).message };
    }
    if (lease) await api.releaseSolveLease(lease.id, 'failed');
    return { outcome: 'failed' };
  }

  // Début commun des deux points d'entrée. Un calcul repris garde le bail échangé par `probeResume`.
  function beginRun(launched: SolveLaunch, resumeFrom?: SolveCheckpoint) {
    running = true;
    refs.loading.value = true;
    launch = plain(launched);
    refs.solverPipelineStep.value = resumeFrom?.step ?? 1;
    refs.solverPipelineTotalSteps.value = launchTotalSteps(launched);
    void wakeLock.acquire();
    startJob();
  }

  function endRun(outcome: SolverReport['outcome'], message?: string) {
    finishJob(outcome, message);
    resetProgressRefs();
    endLease();
    running = false;
    void wakeLock.release();
  }

  // `optimizeTarget` : ignoré pour COURSE_PLACEMENT, propagé tel quel pour CLASSROOM_ASSIGNMENT
  // (choix réel de l'utilisateur dans le wizard, voir solver.ts::rpcOverride). `courseIds` :
  // COURSE_PLACEMENT seul, placement d'une sélection (le reste gelé), envoyé à l'aller et au retour,
  // avec ses réglages (`selection` : arrêt « sans amélioration », gel souple). `resumeFrom` : calcul
  // repris après la fermeture de son onglet (`resume`).
  async function runSolve(
    kind: SolverKind, optimizeTarget?: 'TEACHER' | 'DIVISION', courseIds?: number[],
    selection: { maxNoProgressSeconds?: number; softFreeze?: boolean } = {}, resumeFrom?: SolveCheckpoint,
  ): Promise<{ cancelled: boolean }> {
    // Gel souple : passe stricte d'abord, passe souple ensuite seulement s'il reste des cours
    // sélectionnés non placés — même enchaînement que le chemin serveur
    // (course_placement_solver.py::build_course_placement_phases, PlacementScope). Le même bail sert
    // aux deux passes : la première le garde (`keep_lease`) quand la seconde doit suivre.
    const softFreeze = !!courseIds && !!selection.softFreeze;
    const pass = async (passSoftFreeze: boolean, mayContinue: boolean, step: number) => {
      const { idByIndex, result, cancelled } = await solvePass(kind, step, {
        optimizeTarget, courseIds,
        ...(courseIds ? { maxNoProgressSeconds: selection.maxNoProgressSeconds, softFreeze: passSoftFreeze } : {}),
      }, resumeFrom);
      const schedule = JSON.parse(result);
      const continues = mayContinue && !cancelled && selectionHasUnplaced(schedule, courseIds!);
      // Toujours persisté, même annulé — "meilleur résultat conservé" (voir worker.js) : jamais
      // de travail silencieusement jeté.
      await postResult(kind, {
        schedule,
        id_by_index: idByIndex,
        ...(courseIds ? { course_ids: courseIds, soft_freeze: passSoftFreeze } : {}),
        keep_lease: continues,
        cancelled,
        step,
      });
      return { cancelled, continues };
    };
    beginRun({ entry: 'solve', kind, optimizeTarget, courseIds, selection }, resumeFrom);
    let outcome: SolverReport['outcome'] = 'failed';
    let message: string | undefined;
    try {
      if (!resumeFrom) await claim(kind, { optimize_target: optimizeTarget, course_ids: courseIds, soft_freeze: softFreeze });
      if ((resumeFrom?.step ?? 1) === 1) {
        const first = await pass(false, softFreeze, 1);
        if (!first.continues) {
          outcome = first.cancelled ? 'stopped' : 'done';
          return { cancelled: first.cancelled };
        }
        refs.solverPipelineStep.value = 2;
      }
      const second = await pass(true, false, 2);
      outcome = second.cancelled ? 'stopped' : 'done';
      return { cancelled: second.cancelled };
    } catch (error) {
      ({ outcome, message } = await settleFailure(error));
      throw error;
    } finally {
      endRun(outcome, message);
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
  // remises à l'état groupe sans jamais être réattribuées. Un seul bail pour les deux phases : le
  // serveur le garde quand il annonce `next`. `resumeFrom` : calcul repris après la fermeture de son
  // onglet, à la phase où il s'était arrêté.
  async function runOptimizePipeline(
    maxComputeSeconds: number, maxNoProgressSeconds: number, replaceRoomsWithGroups: boolean, resumeFrom?: SolveCheckpoint,
  ): Promise<{ cancelled: boolean }> {
    beginRun({ entry: 'optimize', maxComputeSeconds, maxNoProgressSeconds, replaceRoomsWithGroups }, resumeFrom);
    let outcome: SolverReport['outcome'] = 'failed';
    let message: string | undefined;
    try {
      let nextKind: SolverProblemKind | undefined = resumeFrom?.step === 2 ? resumeFrom.kind : undefined;
      if (!nextKind) {
        if (!resumeFrom) {
          await claim('OPTIMIZE_COURSE_PLACEMENT', {
            max_compute_seconds: maxComputeSeconds, max_no_progress_seconds: maxNoProgressSeconds, replace_rooms_with_groups: replaceRoomsWithGroups,
          });
        }
        const phase1 = await solvePass('OPTIMIZE_COURSE_PLACEMENT', 1, { maxComputeSeconds, maxNoProgressSeconds }, resumeFrom);
        const response1 = await postResult('OPTIMIZE_COURSE_PLACEMENT', {
          schedule: JSON.parse(phase1.result), id_by_index: phase1.idByIndex,
          replace_rooms_with_groups: !phase1.cancelled && replaceRoomsWithGroups, cancelled: phase1.cancelled, step: 1,
        });
        if (phase1.cancelled || !response1.next) {
          outcome = phase1.cancelled ? 'stopped' : 'done';
          return { cancelled: phase1.cancelled };
        }
        nextKind = response1.next.kind;
        refs.solverPipelineStep.value = 2;
      }

      const phase2 = await solvePass(nextKind, 2, {}, resumeFrom);
      await postResult(nextKind, {
        schedule: JSON.parse(phase2.result), id_by_index: phase2.idByIndex, cancelled: phase2.cancelled, step: 2,
      });
      outcome = phase2.cancelled ? 'stopped' : 'done';
      return { cancelled: phase2.cancelled };
    } catch (error) {
      ({ outcome, message } = await settleFailure(error));
      throw error;
    } finally {
      endRun(outcome, message);
    }
  }

  function cancel() {
    activeWorker?.postMessage({ type: 'cancel' });
  }

  // -------------------------------------------------------------------------------------------
  // Reprise après la fermeture de l'onglet (SEP-1 point 7)
  // -------------------------------------------------------------------------------------------

  /**
   * À l'ouverture de l'application : y a-t-il un calcul à reprendre dans ce navigateur ? Le verrou
   * du navigateur est tenté sans attendre — tenu, le calcul vit dans un autre onglet ; libre, il est
   * GARDÉ tant que la reprise est proposée, pour qu'un second onglet ouvert en même temps ne propose
   * pas la même. La sauvegarde trouvée, l'ancien bail est échangé contre un nouveau (`resume`).
   */
  async function probeResume(): Promise<ResumeProbe> {
    if (!store || lease || running) return { state: 'none' };
    const key = databaseKey();
    const held = await tryHoldSolveLock(key);
    if (held === 'held') return { state: 'elsewhere' };
    const letGo = () => { if (typeof held === 'function') held(); };
    let checkpoint: SolveCheckpoint | null = null;
    try {
      checkpoint = await store.get(key);
    } catch {
      checkpoint = null;
    }
    if (!checkpoint) {
      letGo();
      return { state: 'none' };
    }
    const me = await currentUserId();
    if (checkpoint.userId != null && me != null && checkpoint.userId !== me) {
      letGo(); // calcul d'un autre compte, dans ce même navigateur : rien à proposer
      return { state: 'none' };
    }

    let worker: Worker | null = null;
    try {
      worker = await createWorker();
      const engineVersion = await engineVersionOf(worker);
      const resumed = await api.resumeSolveLease(checkpoint.leaseId, engineVersion);
      if (resumed.status === 'already_saved') {
        worker.terminate();
        letGo();
        await clearCheckpoint();
        return { state: 'already_saved' };
      }
      // Bail échangé : la sauvegarde porte désormais le nouveau, au cas où l'onglet se refermerait
      // avant la sauvegarde suivante.
      checkpoint = { ...checkpoint, leaseId: resumed.lease_id, engineVersion };
      holdLease({ id: resumed.lease_id, renewSeconds: resumed.renew_seconds, engineVersion });
      if (typeof held === 'function') releaseBrowserLock = held;
      preparedWorker = worker;
      userId = me;
      try {
        await store.put(checkpoint);
      } catch {
        // Sauvegarde non mise à jour : la reprise proposée maintenant reste possible.
      }
      return { state: 'ready', checkpoint };
    } catch (error) {
      worker?.terminate();
      letGo();
      const code = error instanceof api.SolverRequestError ? error.code : undefined;
      if (code === 'SOLVE_LEASE_LOST' || code === 'SOLVER_ENGINE_OUTDATED') {
        await clearCheckpoint(checkpoint.leaseId);
        const detail = (error as api.SolverRequestError).detail || {};
        return {
          state: 'impossible', reason: code === 'SOLVE_LEASE_LOST' ? 'taken' : 'outdated', checkpoint,
          takenByName: detail.taken_by_name ?? null, takenAt: detail.taken_at ?? null, message: (error as Error).message,
        };
      }
      // Réseau, serveur indisponible, calcul d'un autre utilisateur : rien à proposer maintenant, la
      // sauvegarde est gardée.
      return { state: 'none' };
    }
  }

  /** « Reprendre le calcul » : la boucle repart de la sauvegarde, puis la suite du calcul s'enchaîne. */
  function resume(checkpoint: SolveCheckpoint): Promise<{ cancelled: boolean }> {
    const launched = checkpoint.launch;
    return launched.entry === 'optimize'
      ? runOptimizePipeline(launched.maxComputeSeconds, launched.maxNoProgressSeconds, launched.replaceRoomsWithGroups, checkpoint)
      : runSolve(launched.kind, launched.optimizeTarget, launched.courseIds, launched.selection, checkpoint);
  }

  /** « Abandonner » : le verrou est rendu (issue `interrupted`) et la sauvegarde effacée. */
  async function abandon(): Promise<void> {
    if (lease) await api.releaseSolveLease(lease.id, 'interrupted');
    await clearCheckpoint();
    endLease();
  }

  return { claim, runSolve, runOptimizePipeline, cancel, probeResume, resume, abandon };
}
