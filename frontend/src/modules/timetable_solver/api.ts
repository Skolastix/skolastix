// Appels aux routes du module backend timetable_solver (/api/timetable/status, score, stop,
// courses/{id}/heatmap et /api/solver/*). Ce module frontend n'est activé que si le serveur charge
// ce module (voir modules/registry.ts) : ces routes existent donc toujours quand on les appelle.
import { apiFetch } from '../../services/api';
import { getSelectedDatabase } from '../../services/dbSession';
import { markNewVersionAvailable } from '../../services/appVersion';
import { $gettext } from '../../i18n';
import type { ProgressMetrics, SolverReport, StopRule } from './progress';

/**
 * Refus du serveur sur un calcul, avec son code quand il en donne un (`detail: {code, message}`) :
 * `SOLVE_IN_PROGRESS` (423), `SOLVER_ENGINE_OUTDATED`, `SOLVE_LEASE_LOST` (409),
 * `SOLVE_STOP_FORBIDDEN` (403)… — voir audit d'architecture SEP-1 et architecture.md § 9.J.
 */
export class SolverRequestError extends Error {
  constructor(message: string, readonly status: number, readonly code?: string, readonly detail?: Record<string, any>) {
    super(message);
    this.name = 'SolverRequestError';
  }
}

async function solverError(response: Response, fallback: string): Promise<SolverRequestError> {
  const data = await response.json().catch(() => ({}));
  const detail = data?.detail;
  if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
    if (detail.code === 'SOLVER_ENGINE_OUTDATED') markNewVersionAvailable();
    return new SolverRequestError(String(detail.message || fallback), response.status, detail.code, detail);
  }
  return new SolverRequestError(typeof detail === 'string' && detail ? detail : fallback, response.status);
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
  const response = await apiFetch('/api/timetable/status');
  if (!response.ok) {
    throw new Error($gettext('Erreur lors de la récupération du statut'));
  }
  return response.json();
}

export async function fetchTimetableScore(): Promise<{ hard_score: number; medium_score: number; soft_score: number; summary: string; matches: Record<string, { hard: number; medium: number; soft: number; count: number }> } | null> {
  const response = await apiFetch('/api/timetable/score');
  if (!response.ok) {
    throw new Error($gettext('Erreur lors de la récupération du score'));
  }
  return response.json();
}

export async function stopTimetable(): Promise<{ status: string; message: string }> {
  const response = await apiFetch('/api/timetable/stop', {
    method: 'POST',
  });
  if (!response.ok) {
    // Message du serveur quand il en donne un : « le service de calcul ne répond pas » (503, exécuteur
    // des calculs à part injoignable — architecture.md §9.J), arrêt réservé à l'auteur du calcul et
    // aux administrateurs de la base (403 `SOLVE_STOP_FORBIDDEN`).
    let detail = '';
    try {
      const body = await response.json();
      if (typeof body?.detail === 'string') detail = body.detail;
      else if (typeof body?.detail?.message === 'string') detail = body.detail.message;
    } catch {
      // corps absent ou illisible : message générique
    }
    throw new Error(detail || $gettext('Erreur lors de l\'interruption du solveur'));
  }
  return response.json();
}

// Aide au placement calculée par le serveur (mode `execution_mode: server`) : clé = id du créneau,
// valeur = { hard, medium, soft, reasons } — même forme que la heatmap locale (useLocalHeatmap.ts).
export async function fetchCourseHeatmap(courseId: number): Promise<Record<string, any> | null> {
  const response = await apiFetch(`/api/timetable/courses/${courseId}/heatmap`);
  return response.ok ? response.json() : null;
}

// ==========================================
// MODE CLIENT/SERVEUR (plan_migration_multi_solver.md §5.1-§5.3) — endpoints génériques
// /api/solver/*, consommés uniquement quand GET /mode répond "client" (voir useClientSolve.ts) ;
// chemin serveur par défaut inchangé sinon.
// ==========================================

export async function fetchSolverMode(): Promise<{ execution_mode: 'server' | 'client' }> {
  const response = await apiFetch('/api/solver/mode');
  if (!response.ok) {
    throw new Error($gettext('Erreur lors de la lecture du mode solveur'));
  }
  return response.json();
}

// `schedule` : JSON opaque (le `Schedule` Rust, forme "brute" avant conversion WASM) — jamais
// interprété ici, seulement transmis au Worker puis réexpédié tel quel (éventuellement muté par
// le solve) à `postSolverResult`. `id_by_index` : à réexpédier tel quel également, voir
// solver_endpoints.py — ni l'un ni l'autre n'a de sens à retraiter côté TypeScript.
export type SolverProblemKind = 'COURSE_PLACEMENT' | 'CLASSROOM_ASSIGNMENT' | 'OPTIMIZE_COURSE_PLACEMENT' | 'OPTIMIZE_CLASSROOM_ASSIGNMENT';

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
): Promise<{ schedule: Record<string, unknown>; id_by_index: number[] }> {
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
  const response = await apiFetch(`/api/solver/${kind}/problem${query}`);
  if (!response.ok) {
    throw await solverError(response, $gettext('Erreur lors de la récupération du problème solveur'));
  }
  return response.json();
}

// ==========================================
// MODE EXCLUSIF DU CALCUL DANS LE NAVIGATEUR (audit d'architecture SEP-1, architecture.md § 9.J)
// ==========================================

/** Prise du verrou avant de lire le problème ; `engineVersion` : `rules_version()` du moteur WASM. */
export async function claimSolve(
  kind: SolverProblemKind, engineVersion: string, params: Record<string, unknown> = {},
): Promise<{ lease_id: string; lease_seconds: number; renew_seconds: number }> {
  const response = await apiFetch(`/api/solver/${kind}/claim`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ engine_version: engineVersion, params }),
  });
  if (!response.ok) throw await solverError(response, $gettext('Impossible de lancer le calcul.'));
  return response.json();
}

export const LEASE_RENEW_URL = '/api/solver/lease/renew';

/** Requête de renouvellement du bail, envoyée par le Worker du calcul lui-même entre deux paquets
 *  (workers/solver.worker.js) : un onglet en arrière-plan ralentit ses minuteries, pas son Worker. */
export function leaseRenewRequest(leaseId: string): { url: string; headers: Record<string, string>; body: string } {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  const database = getSelectedDatabase();
  if (database) headers['X-Skolastix-Database'] = database;
  return { url: LEASE_RENEW_URL, headers, body: JSON.stringify({ lease_id: leaseId }) };
}

/** Renouvelle le bail depuis la page (reprise d'un calcul : le bail est vérifié avant de relancer le
 *  Worker). Lève `SOLVE_LEASE_LOST` (409) s'il a été repris entre-temps. */
export async function renewSolveLease(leaseId: string): Promise<void> {
  const request = leaseRenewRequest(leaseId);
  const response = await apiFetch(request.url, { method: 'POST', headers: request.headers, body: request.body });
  if (!response.ok) throw await solverError(response, $gettext('Le verrou de la grille a été repris.'));
}

/**
 * Reprise d'un calcul après la fermeture de son onglet (audit d'architecture SEP-1 point 7) : l'ancien
 * bail, gardé dans la sauvegarde du navigateur, est échangé contre un nouveau si personne n'a écrit ni
 * lancé de calcul entre-temps. Refus : `SOLVE_LEASE_LOST` (409, avec `taken_by_name`, `taken_at`),
 * `SOLVER_ENGINE_OUTDATED` (409, verrou rendu), `SOLVE_RESUME_FORBIDDEN` (403, calcul d'un autre).
 */
export async function resumeSolveLease(leaseId: string, engineVersion: string): Promise<
  | { status: 'resumed'; lease_id: string; lease_seconds: number; renew_seconds: number; kind: SolverProblemKind; params: Record<string, unknown> }
  | { status: 'already_saved' }
> {
  const response = await apiFetch('/api/solver/lease/resume', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ lease_id: leaseId, engine_version: engineVersion }),
  });
  if (!response.ok) throw await solverError(response, $gettext('Impossible de reprendre le calcul.'));
  return response.json();
}

/** Rend le verrou sans résultat (échec, abandon ; `interrupted` : calcul interrompu par la fermeture
 *  de son onglet, que son auteur abandonne). Ne lève jamais : au pire, le bail échoira. */
export async function releaseSolveLease(leaseId: string, outcome: 'failed' | 'stopped' | 'interrupted' = 'failed'): Promise<void> {
  try {
    await apiFetch('/api/solver/lease/release', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ lease_id: leaseId, outcome }),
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
  body: {
    schedule: Record<string, unknown>; id_by_index: number[]; replace_rooms_with_groups?: boolean; course_ids?: number[]; soft_freeze?: boolean;
    lease_id?: string; engine_version?: string; keep_lease?: boolean; cancelled?: boolean; step?: number;
  },
  schoolId?: number | null,
): Promise<{ status: string; hard_score?: number; medium_score?: number; soft_score?: number; next?: { kind: SolverProblemKind } }> {
  const params = schoolId != null ? `?school_id=${schoolId}` : '';
  const response = await apiFetch(`/api/solver/${kind}/result${params}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw await solverError(response, $gettext('Erreur lors de la soumission du résultat solveur'));
  }
  return response.json();
}
