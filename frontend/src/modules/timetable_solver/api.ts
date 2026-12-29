// Appels aux routes du module backend timetable_solver (/api/timetable/status, score, stop,
// courses/{id}/heatmap et /api/solver/*). Ce module frontend n'est activé que si le serveur charge
// ce module (voir modules/registry.ts) : ces routes existent donc toujours quand on les appelle.
import { apiFetch } from '../../services/api';
import { $gettext } from '../../i18n';
import type { ProgressMetrics, SolverReport, StopRule } from './progress';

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
export async function fetchTimetableStatus(): Promise<{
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
    // des calculs à part injoignable — architecture.md §9.J) dit à l'utilisateur ce qui se passe.
    let detail = '';
    try {
      const body = await response.json();
      if (typeof body?.detail === 'string') detail = body.detail;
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
): Promise<{ schedule: Record<string, unknown>; id_by_index: number[] }> {
  const params = new URLSearchParams();
  if (schoolId != null) params.set('school_id', String(schoolId));
  if (courseIds) params.set('course_ids', courseIds.join(','));
  if (softFreeze) params.set('soft_freeze', 'true');
  if (optimizeTarget) params.set('optimize_target', optimizeTarget);
  if (maxComputeSeconds != null) params.set('max_compute_seconds', String(maxComputeSeconds));
  if (maxNoProgressSeconds != null) params.set('max_no_progress_seconds', String(maxNoProgressSeconds));
  const query = params.toString() ? `?${params.toString()}` : '';
  const response = await apiFetch(`/api/solver/${kind}/problem${query}`);
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new Error(errorData.detail || $gettext('Erreur lors de la récupération du problème solveur'));
  }
  return response.json();
}

export async function postSolverResult(
  kind: SolverProblemKind,
  // `replace_rooms_with_groups` : lu uniquement pour OPTIMIZE_COURSE_PLACEMENT (voir
  // solver_endpoints.py::post_solver_result) — déclenche la mutation intermédiaire et annonce la
  // phase suivante via `next` dans la réponse.
  // `course_ids` : la même sélection qu'au `fetchSolverProblem`, renvoyée comme `id_by_index` —
  // filet de sécurité de l'écriture côté serveur (COURSE_PLACEMENT seul).
  body: { schedule: Record<string, unknown>; id_by_index: number[]; replace_rooms_with_groups?: boolean; course_ids?: number[]; soft_freeze?: boolean },
  schoolId?: number | null,
): Promise<{ status: string; hard_score: number; medium_score?: number; soft_score: number; next?: { kind: SolverProblemKind } }> {
  const params = schoolId != null ? `?school_id=${schoolId}` : '';
  const response = await apiFetch(`/api/solver/${kind}/result${params}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new Error(errorData.detail || $gettext('Erreur lors de la soumission du résultat solveur'));
  }
  return response.json();
}
