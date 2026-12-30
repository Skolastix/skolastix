// Suivi d'un calcul (spec.md, « Suivre un calcul, puis son bilan » ; architecture.md § 26.N) :
// types des chiffres remis par le moteur et mise en forme lue par SolverProgressOverlay.vue. Les
// chiffres viennent de la même fonction Rust, que le calcul tourne sur le serveur (`/status`) ou
// dans le navigateur (Web Worker) : `progress_metrics` de klepsydrix_solver_core.
import { $gettext } from '../../i18n';

/** `ProgressMetrics` du cœur Rust. Les comptes portent sur les cours que le calcul peut bouger. */
export interface ProgressMetrics {
  to_place: number;
  pinned: number;
  placed: number;
  conflicting: number;
  avoided_slots: number;
  teacher_gap_minutes: number | null;
  student_gap_minutes: number | null;
}

/** Règle d'arrêt de la phase en cours (`TerminationPolicy`). */
export interface StopRule {
  unimproved_seconds: number | null;
  until_feasible: boolean;
}

export interface ReportPhase {
  kind: string | null;
  initial_metrics: ProgressMetrics | null;
  metrics: ProgressMetrics | null;
}

/** Bilan d'un calcul fini : nature (celle de sa 1re phase), issue, durée, mesures par phase.
 *  `interrupted` : calcul fait dans le navigateur dont le verrou a été repris pendant qu'il ne
 *  donnait plus de nouvelles (`SOLVE_LEASE_LOST`, audit d'architecture SEP-1), ou refusé parce que
 *  le moteur a changé (`SOLVER_ENGINE_OUTDATED`) : rien n'est enregistré, `message` dit pourquoi. */
export interface SolverReport {
  kind: string | null;
  outcome: 'done' | 'stopped' | 'failed' | 'interrupted';
  elapsed_seconds: number | null;
  phases: ReportPhase[];
  message?: string;
}

export const isRoomKind = (kind: string | null | undefined): boolean => !!kind && kind.endsWith('CLASSROOM_ASSIGNMENT');
export const isOptimizeKind = (kind: string | null | undefined): boolean => !!kind && kind.startsWith('OPTIMIZE_');

/** Trous : « 1 h 45 », « 40 min », « 2 h ». */
export function formatGap(minutes: number): string {
  const total = Math.max(0, Math.round(minutes));
  const hours = Math.floor(total / 60);
  const rest = total % 60;
  if (!hours) return $gettext('%{minutes} min', { minutes: rest });
  if (!rest) return $gettext('%{hours} h', { hours });
  return $gettext('%{hours} h %{minutes}', { hours, minutes: String(rest).padStart(2, '0') });
}

/** Durées : « 5 s », « 1 min 12 s », « 5 min », « 1 h 05 min ». */
export function formatDuration(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hours) return minutes ? $gettext('%{hours} h %{minutes} min', { hours, minutes: String(minutes).padStart(2, '0') }) : $gettext('%{hours} h', { hours });
  if (minutes) return secs ? $gettext('%{minutes} min %{seconds} s', { minutes, seconds: secs }) : $gettext('%{minutes} min', { minutes });
  return $gettext('%{seconds} s', { seconds: secs });
}

/** Parts de la barre d'avancement, en pourcentage de `to_place` (somme = 100 quand il y a des cours). */
export function progressShares(m: ProgressMetrics): { placed: number; conflicting: number; unplaced: number } {
  if (!m.to_place) return { placed: 0, conflicting: 0, unplaced: 0 };
  const conflicting = Math.min(m.conflicting, m.placed);
  return {
    placed: ((m.placed - conflicting) / m.to_place) * 100,
    conflicting: (conflicting / m.to_place) * 100,
    unplaced: ((m.to_place - m.placed) / m.to_place) * 100,
  };
}

/** Une ligne de la qualité : son libellé, sa valeur de départ et sa valeur actuelle, mises en forme. */
export interface QualityRow {
  label: string;
  initial: string | null;
  current: string;
  improved: boolean;
}

/**
 * Lignes de qualité d'une phase de placement des cours : trous par élève, par enseignant et, en
 * optimisation, cours sur un créneau à éviter. `withInitial` : colonne « au départ » (optimisation),
 * absente au placement où l'état de départ n'a pas de sens.
 */
export function qualityRows(current: ProgressMetrics, initial: ProgressMetrics | null, withInitial: boolean, withAvoided: boolean): QualityRow[] {
  const rows: QualityRow[] = [];
  const add = (label: string, now: number | null, before: number | null | undefined, format: (v: number) => string) => {
    if (now == null) return;
    const shown = withInitial && before != null;
    rows.push({ label, current: format(now), initial: shown ? format(before!) : null, improved: shown && now < before! });
  };
  add($gettext('Trous moyens par élève, par semaine'), current.student_gap_minutes, initial?.student_gap_minutes, formatGap);
  add($gettext('Trous moyens par enseignant, par semaine'), current.teacher_gap_minutes, initial?.teacher_gap_minutes, formatGap);
  if (withAvoided) add($gettext('Cours sur un créneau à éviter'), current.avoided_slots, initial?.avoided_slots, (v) => String(v));
  return rows;
}

/** Phrase de la règle d'arrêt, ou `null` sans règle autre que le plafond. */
export function stopRuleText(rule: StopRule | null, roomKind: boolean): string | null {
  if (!rule) return null;
  const parts: string[] = [];
  if (rule.until_feasible) {
    parts.push(roomKind
      ? $gettext('S\'arrête dès que toutes les salles sont attribuées sans conflit.')
      : $gettext('S\'arrête dès que tous les cours sont placés sans conflit.'));
  }
  if (rule.unimproved_seconds) {
    parts.push($gettext('S\'arrête après %{duration} sans amélioration.', { duration: formatDuration(rule.unimproved_seconds) }));
  }
  return parts.length ? parts.join(' ') : null;
}
