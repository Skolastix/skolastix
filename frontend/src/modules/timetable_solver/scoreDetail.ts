// Score de l'emploi du temps (badge de la grille, alertes après une modification à la main) —
// architecture.md § 26.I. En mode client, le Worker de la heatmap renvoie le détail brut du moteur
// (`course_placement_score`, le même code Rust que le serveur) ; il est mis ici dans la forme de
// `GET /api/timetable/score` (`solverforge_engine/course_placement_adapter.py::
// _explain_timetable_score_solverforge`) : seules les règles déclenchées, de la plus grave à la moins
// grave. Le résumé de l'infobulle du badge est rédigé ici, dans la langue de l'interface, dans les
// deux modes.
import type { TimetableScore } from '../registry';
import { $gettext, $ngettext } from '../../i18n';

/** Impact d'une règle et son nombre de cas, tel que renvoyé par le moteur. */
export interface ConstraintScore {
  name: string;
  hard: number;
  medium: number;
  soft: number;
  count: number;
}

/** Détail brut du moteur (`klepsydrix_solver_core::course_placement::score::ScoreDetail`). */
export interface ScoreDetail {
  hard: number;
  medium: number;
  soft: number;
  constraints: ConstraintScore[];
}

// Ordre du serveur : hard, puis medium, puis soft (le plus négatif d'abord), puis le nom. Comparaison
// des noms par point de code, comme Python (`sorted`), jamais `localeCompare`.
function bySeverity(a: ConstraintScore, b: ConstraintScore): number {
  return (a.hard - b.hard) || (a.medium - b.medium) || (a.soft - b.soft) || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0);
}

/** Résumé de l'infobulle du badge : le total, puis chaque règle qui pèse sur le score. */
export function scoreSummary(score: Pick<TimetableScore, 'hard_score' | 'medium_score' | 'soft_score' | 'matches'>): string {
  const lines = [$gettext('Score : %{hard}H / %{medium}M / %{soft}S', {
    hard: score.hard_score, medium: score.medium_score, soft: score.soft_score,
  })];
  for (const [name, c] of Object.entries(score.matches || {})) {
    if (!c.hard && !c.medium && !c.soft) continue;
    // Hors d'un gabarit `${…}` : l'extraction des textes à traduire ne l'y relèverait pas.
    const line = $ngettext(
      '%{hard}H/%{medium}M/%{soft}S : %{name} (%{count} occurrence)',
      '%{hard}H/%{medium}M/%{soft}S : %{name} (%{count} occurrences)',
      c.count, { hard: c.hard, medium: c.medium, soft: c.soft, name, count: c.count },
    );
    lines.push(`  ${line}`);
  }
  return lines.join('\n');
}

/** Détail brut du moteur → forme de `GET /api/timetable/score`. */
export function timetableScoreFromDetail(detail: ScoreDetail): TimetableScore {
  const triggered = detail.constraints
    .filter((c) => c.count || c.hard || c.medium || c.soft)
    .sort(bySeverity);
  const matches: TimetableScore['matches'] = {};
  for (const c of triggered) matches[c.name] = { hard: c.hard, medium: c.medium, soft: c.soft, count: c.count };
  const score = { hard_score: detail.hard, medium_score: detail.medium, soft_score: detail.soft, matches };
  return { ...score, summary: scoreSummary(score) };
}
