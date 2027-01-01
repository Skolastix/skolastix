// Appels aux routes du module backend timetable_solver, toutes sous /api/solver (status, score,
// stop, courses/{id}/heatmap, et celles du calcul dans le navigateur). Ce module frontend n'est
// activé que si le serveur charge ce module (voir modules/registry.ts) : ces routes existent donc
// toujours quand on les appelle.
import { apiFetch } from '../../services/api';
import { ApiError, isApiError } from '../../services/apiError';
import { getSelectedDatabase } from '../../services/dbSession';
import { markNewVersionAvailable } from '../../services/appVersion';
import type { ProgressMetrics, SolverReport, StopRule } from './progress';
import type { ApiSchema } from '../../types/api';
import type { HeatmapCell } from '../registry';

/** Aide au placement lue sur le serveur : par identifiant de créneau ; `reasons` peut manquer. */
export type ServerHeatmap = Record<string, Omit<HeatmapCell, 'reasons'> & { reasons?: HeatmapCell['reasons'] }>;

/**
 * Refus du serveur sur un calcul : une `ApiError` (services/apiError.ts), levée par `apiFetch`, avec
 * son code — `SOLVE_IN_PROGRESS` (423), `SOLVER_ENGINE_OUTDATED`, `SOLVE_LEASE_LOST` (409, avec
 * `details.taken_by_name` et `details.taken_at`), `SOLVE_STOP_FORBIDDEN` (403)… — voir audit
 * d'architecture SEP-1 et architecture.md § 9.J. Un moteur périmé annonce aussitôt la nouvelle
 * version de l'interface, quel que soit l'appel qui l'a révélé.
 */
async function solverFetch(input: string, init: RequestInit = {}): Promise<Response> {
  try {
    return await apiFetch(input, init);
  } catch (error) {
    if (isApiError(error, 'SOLVER_ENGINE_OUTDATED')) markNewVersionAvailable();
    throw error;
  }
}

// progress/elapsed_seconds/time_limit_seconds : null tant qu'aucune résolution n'est en cours (ou
// pas encore de score connu pour `progress` — voir solver_orchestration.py, le
// listener Timefold ne se déclenche pas de façon garantie, à traiter comme "pas encore de
// donnée", jamais comme une erreur). status peut valoir NOT_SOLVING/QUEUED/SOLVING (voir
// solver_orchestration.py::SolverState, "Concurrence des résolutions") — queue_position/queue_length ne sont
// significatifs que pour QUEUED (null/0 sinon).
// kind : COURSE_PLACEMENT/CLASSROOM_ASSIGNMENT/OPTIMIZE_COURSE_PLACEMENT/
// OPTIMIZE_CLASSROOM_ASSIGNMENT/null (voir plan salles §4, solver_orchestration.py::SolverState) — null hors
// résolution, ou pour une résolution legacy (POST /solve, jamais taguée). pipeline_step/
// pipeline_total_steps : 1/1 pour un solve simple, 1 ou 2 sur 2 pour le pipeline /optimize.
// Qui calcule (audit d'architecture SEP-1 point 8) : `mode` (`client` : dans le navigateur de son
// auteur ; `server`), `is_mine` (lancé par l'utilisateur courant), nom et heure du lancement,
// `lease_stale`/`silent_seconds` (calcul navigateur sans nouvelles), `can_stop` (calcul serveur, et
// l'utilisateur en est l'auteur ou administrateur de la base). Le voile n'apparaît que chez l'auteur.
export interface SolverJobOverview {
  mode: 'client' | 'server' | null;
  is_mine: boolean;
  requested_by_name: string | null;
  requested_at: string | null;
  lease_stale: boolean;
  silent_seconds: number | null;
  can_stop: boolean;
}

export async function fetchTimetableStatus(): Promise<Partial<SolverJobOverview> & {
  status: string;
  progress: { hard_score: number; medium_score?: number; soft_score: number } | null;
  elapsed_seconds: number | null;
  time_limit_seconds: number | null;
  queue_position: number | null;
  queue_length: number;
  kind: string | null;
  pipeline_step: number;
  pipeline_total_steps: number;
  // Suivi d'un calcul (architecture.md § 26.N) : absents d'un exécuteur injoignable.
  metrics?: ProgressMetrics | null;
  initial_metrics?: ProgressMetrics | null;
  seconds_since_improvement?: number | null;
  stop_rule?: StopRule | null;
  report?: SolverReport | null;
}> {
  const response = await solverFetch('/api/solver/status');
  return response.json();
}

export async function fetchTimetableScore(): Promise<{ hard_score: number; medium_score: number; soft_score: number; summary: string; matches: Record<string, { hard: number; medium: number; soft: number; count: number }> } | null> {
  const response = await solverFetch('/api/solver/score');
  return response.json();
}

export async function stopTimetable(): Promise<{ status: string; message: string }> {
  const response = await solverFetch('/api/solver/stop', {
    method: 'POST',
  });
  // Un refus lève une `ApiError` avec le message du serveur : « le service de calcul ne répond pas »
  // (503, exécuteur des calculs à part injoignable — architecture.md §9.J), arrêt réservé à l'auteur
  // du calcul et aux administrateurs de la base (403 `SOLVE_STOP_FORBIDDEN`).
  return response.json();
}

// Aide au placement calculée par le serveur (mode `execution_mode: server`) : clé = id du créneau,
// valeur = { hard, medium, soft, reasons } — même forme que la heatmap locale (useLocalHeatmap.ts).
export async function fetchCourseHeatmap(courseId: number): Promise<ServerHeatmap | null> {
  try {
    const response = await solverFetch(`/api/solver/courses/${courseId}/heatmap`);
    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) return null; // aide indisponible : la grille fait sans
    throw error;
  }
}

// ==========================================
// MODE CLIENT/SERVEUR (plan_migration_multi_solver.md §5.1-§5.3) — endpoints génériques
// /api/solver/*, consommés uniquement quand GET /mode répond "client" (voir useClientSolve.ts) ;
// chemin serveur par défaut inchangé sinon.
// ==========================================

// Corps et réponses des routes /api/solver/* : types GÉNÉRÉS depuis le contrat du serveur (audit
// d'architecture SEP-3, types/api.generated.ts).
export type SolverResultBody = ApiSchema<'SolverResultBody'>;
export type SolverResultResponse = ApiSchema<'SolverResultResponse'>;

export async function fetchSolverMode(): Promise<ApiSchema<'SolverModeResponse'>> {
  const response = await solverFetch('/api/solver/mode');
  return response.json();
}

// `schedule` : JSON opaque (le `Schedule` Rust, forme "brute" avant conversion WASM) — jamais
// interprété ici, seulement transmis au Worker puis réexpédié tel quel (éventuellement muté par
// le solve) à `postSolverResult`. `id_by_index` : à réexpédier tel quel également, voir
// solver_endpoints.py — ni l'un ni l'autre n'a de sens à retraiter côté TypeScript.
export type SolverProblemKind = ApiSchema<'SolverNext'>['kind'];

export async function fetchSolverProblem(
  kind: SolverProblemKind,
  schoolId?: number | null,
  // Ignoré par COURSE_PLACEMENT/OPTIMIZE_CLASSROOM_ASSIGNMENT côté serveur (voir
  // solver_endpoints.py) — propagé tel quel seulement pour CLASSROOM_ASSIGNMENT (choix réel de
  // l'utilisateur dans le wizard "Attribuer les salles", voir wizard_classroom_assignment.py::
  // optimize_target).
  optimizeTarget?: 'TEACHER' | 'DIVISION',
  // Requis uniquement par OPTIMIZE_COURSE_PLACEMENT (budget choisi par l'utilisateur dans le
  // wizard "Optimiser l'emploi du temps", voir wizard_optimize_timetable.py) — la phase salles de
  // ce pipeline n'a pas de réglage équivalent exposé, elle reste sur les valeurs par défaut
  // serveur (voir solver_endpoints.py::_optimize_course_placement_problem).
  maxComputeSeconds?: number,
  maxNoProgressSeconds?: number,
  // COURSE_PLACEMENT seul : placement d'une sélection, le reste gelé (PlacementScope côté
  // serveur). Forme compacte `4,9,12`, comme le filtre `?ids=` de l'API générique.
  courseIds?: number[],
  // COURSE_PLACEMENT avec `courseIds` seulement : gel souple (déplacer d'autres cours si c'est
  // nécessaire pour placer la sélection). `maxNoProgressSeconds` sert alors d'arrêt « sans
  // amélioration » de la sélection.
  softFreeze?: boolean,
  // Le problème d'un calcul se lit sous bail (`lease`, rendu par `claimSolve`), verrou posé ;
  // `preview` : lecture sans bail, pour l'aide au placement et le score locaux (useLocalHeatmap.ts).
  access: { lease?: string; preview?: boolean } = {},
): Promise<ApiSchema<'SolverProblemResponse'>> {
  const params = new URLSearchParams();
  if (access.lease) params.set('lease', access.lease);
  else if (access.preview) params.set('preview', 'true');
  if (schoolId != null) params.set('school_id', String(schoolId));
  if (courseIds) params.set('course_ids', courseIds.join(','));
  if (softFreeze) params.set('soft_freeze', 'true');
  if (optimizeTarget) params.set('optimize_target', optimizeTarget);
  if (maxComputeSeconds != null) params.set('max_compute_seconds', String(maxComputeSeconds));
  if (maxNoProgressSeconds != null) params.set('max_no_progress_seconds', String(maxNoProgressSeconds));
  const query = params.toString() ? `?${params.toString()}` : '';
  const response = await solverFetch(`/api/solver/${kind}/problem${query}`);
  return response.json();
}

// ==========================================
// MODE EXCLUSIF DU CALCUL DANS LE NAVIGATEUR (audit d'architecture SEP-1, architecture.md § 9.J)
// ==========================================

/** Prise du verrou avant de lire le problème ; `engineVersion` : `rules_version()` du moteur WASM. */
export async function claimSolve(
  kind: SolverProblemKind, engineVersion: string, params: Record<string, unknown> = {},
): Promise<ApiSchema<'SolverClaimResponse'>> {
  const body: ApiSchema<'ClaimBody'> = { engine_version: engineVersion, params };
  const response = await solverFetch(`/api/solver/${kind}/claim`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  return response.json();
}

export const LEASE_RENEW_URL = '/api/solver/lease/renew';

/** Requête de renouvellement du bail, envoyée par le Worker du calcul lui-même entre deux paquets
 *  (workers/solver.worker.js) : un onglet en arrière-plan ralentit ses minuteries, pas son Worker. */
export function leaseRenewRequest(leaseId: string): { url: string; headers: Record<string, string>; body: string } {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  const database = getSelectedDatabase();
  if (database) headers['X-Skolastix-Database'] = database;
  const body: ApiSchema<'LeaseBody'> = { lease_id: leaseId };
  return { url: LEASE_RENEW_URL, headers, body: JSON.stringify(body) };
}

/** Renouvelle le bail depuis la page (reprise d'un calcul : le bail est vérifié avant de relancer le
 *  Worker). Lève `SOLVE_LEASE_LOST` (409) s'il a été repris entre-temps. */
export async function renewSolveLease(leaseId: string): Promise<void> {
  const request = leaseRenewRequest(leaseId);
  await solverFetch(request.url, { method: 'POST', headers: request.headers, body: request.body });
}

/**
 * Reprise d'un calcul après la fermeture de son onglet (audit d'architecture SEP-1 point 7) : l'ancien
 * bail, gardé dans la sauvegarde du navigateur, est échangé contre un nouveau si personne n'a écrit ni
 * lancé de calcul entre-temps. Refus : `SOLVE_LEASE_LOST` (409, avec `taken_by_name`, `taken_at`),
 * `SOLVER_ENGINE_OUTDATED` (409, verrou rendu), `SOLVE_RESUME_FORBIDDEN` (403, calcul d'un autre).
 */
export async function resumeSolveLease(leaseId: string, engineVersion: string): Promise<
  ApiSchema<'SolverResumedResponse'> | ApiSchema<'SolverAlreadySavedResponse'>
> {
  const body: ApiSchema<'ResumeBody'> = { lease_id: leaseId, engine_version: engineVersion };
  const response = await solverFetch('/api/solver/lease/resume', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  return response.json();
}

/** Rend le verrou sans résultat (échec, abandon ; `interrupted` : calcul interrompu par la fermeture
 *  de son onglet, que son auteur abandonne). Ne lève jamais : au pire, le bail échoira. */
export async function releaseSolveLease(leaseId: string, outcome: 'failed' | 'stopped' | 'interrupted' = 'failed'): Promise<void> {
  const body: ApiSchema<'ReleaseBody'> = { lease_id: leaseId, outcome };
  try {
    await solverFetch('/api/solver/lease/release', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch {
    // Réseau absent : le bail échoira de lui-même, et le premier qui a besoin de la base le reprendra.
  }
}

/** Fermeture de la page (`pagehide`) : le bail est marqué échu sans être rendu. `sendBeacon` part
 *  même pendant la fermeture, mais sans en-têtes : la base voyage dans le corps (texte). */
export function markSolveLeaseStale(leaseId: string): boolean {
  if (typeof navigator === 'undefined' || typeof navigator.sendBeacon !== 'function') return false;
  return navigator.sendBeacon('/api/exclusive-mode/lease/stale', JSON.stringify({ database: getSelectedDatabase(), lease_id: leaseId }));
}

export async function postSolverResult(
  kind: SolverProblemKind,
  // `replace_rooms_with_groups` : lu uniquement pour OPTIMIZE_COURSE_PLACEMENT (voir
  // solver_endpoints.py::post_solver_result) — déclenche la mutation intermédiaire et annonce la
  // phase suivante via `next` dans la réponse.
  // `course_ids` : la même sélection qu'au `fetchSolverProblem`, renvoyée comme `id_by_index` —
  // filet de sécurité de l'écriture côté serveur (COURSE_PLACEMENT seul).
  // `lease_id`/`engine_version` : bail et version du moteur (SEP-1) ; `keep_lease` : un calcul suit
  // (passe souple d'un placement de sélection), le verrou est gardé ; `cancelled` : arrêté par
  // l'utilisateur, meilleur résultat enregistré ; `step` : rang du calcul sous ce bail (un renvoi
  // d'une étape déjà enregistrée reçoit `status: "already_saved"`, avec le `next` d'alors).
  body: SolverResultBody,
  schoolId?: number | null,
): Promise<SolverResultResponse> {
  const params = schoolId != null ? `?school_id=${schoolId}` : '';
  const response = await solverFetch(`/api/solver/${kind}/result${params}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
  });
  return response.json();
}
