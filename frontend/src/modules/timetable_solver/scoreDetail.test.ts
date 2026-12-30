// Score du mode client (architecture.md § 26.I ; audit d'architecture BACK-1) : le détail brut du
// moteur WASM est mis dans la forme de GET /api/timetable/score — règles déclenchées seules, de la
// plus grave à la moins grave, comme `_explain_timetable_score_solverforge` — et le résumé de
// l'infobulle est rédigé côté navigateur.
import { describe, it, expect } from 'vitest';
import { scoreSummary, timetableScoreFromDetail } from './scoreDetail';

const detail = {
  hard: -2,
  medium: -15,
  soft: -1,
  // Ordre du moteur : par nom ; le tri par gravité revient au navigateur.
  constraints: [
    { name: 'Minimize timetable disruption', hard: 0, medium: 0, soft: -1, count: 1 },
    { name: 'Resource preference preferred', hard: 0, medium: 10, soft: 0, count: 1 },
    { name: 'Teacher conflict', hard: -2, medium: 0, soft: 0, count: 2 },
    { name: 'Teacher time efficiency', hard: 0, medium: -25, soft: 0, count: 5 },
    { name: 'Unused rule', hard: 0, medium: 0, soft: 0, count: 0 },
    { name: 'Zero-impact match', hard: 0, medium: 0, soft: 0, count: 3 },
  ],
};

describe('timetableScoreFromDetail', () => {
  it('reprend le total et les seules règles déclenchées, de la plus grave à la moins grave', () => {
    const score = timetableScoreFromDetail(detail);
    expect(score.hard_score).toBe(-2);
    expect(score.medium_score).toBe(-15);
    expect(score.soft_score).toBe(-1);
    expect(Object.keys(score.matches)).toEqual([
      'Teacher conflict',
      'Teacher time efficiency',
      'Minimize timetable disruption',
      'Zero-impact match',
      'Resource preference preferred',
    ]);
    expect(score.matches['Teacher conflict']).toEqual({ hard: -2, medium: 0, soft: 0, count: 2 });
    expect(score.matches).not.toHaveProperty('Unused rule');
  });

  it('départage deux règles de même impact par leur nom, comme le serveur', () => {
    const score = timetableScoreFromDetail({
      hard: -2, medium: 0, soft: 0,
      constraints: [
        { name: 'b rule', hard: -1, medium: 0, soft: 0, count: 1 },
        { name: 'B rule', hard: -1, medium: 0, soft: 0, count: 1 },
      ],
    });
    expect(Object.keys(score.matches)).toEqual(['B rule', 'b rule']);
  });

  it('rédige le résumé : le total, puis chaque règle qui pèse sur le score', () => {
    expect(timetableScoreFromDetail(detail).summary).toBe([
      'Score : -2H / -15M / -1S',
      '  -2H/0M/0S : Teacher conflict (2 occurrences)',
      '  0H/-25M/0S : Teacher time efficiency (5 occurrences)',
      '  0H/0M/-1S : Minimize timetable disruption (1 occurrence)',
      '  0H/10M/0S : Resource preference preferred (1 occurrence)',
    ].join('\n'));
  });
});

describe('scoreSummary', () => {
  it('un emploi du temps sans pénalité ne donne que le total', () => {
    expect(scoreSummary({ hard_score: 0, medium_score: 0, soft_score: 0, matches: {} })).toBe('Score : 0H / 0M / 0S');
  });
});
