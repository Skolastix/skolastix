import { describe, it, expect, vi } from 'vitest';
import type { AppHost, LlmToolContext } from '../registry';

const heatmap = {
  1: { hard: -1000, medium: 0, soft: 0, reasons: [{ name: 'Division conflict', impact_hard: -1000, impact_medium: 0, impact_soft: 0 }] },
  2: { hard: -2000, medium: 0, soft: 0, reasons: [{ name: 'Division conflict', impact_hard: -1000 }, { name: 'Teacher conflict', impact_hard: -1000 }] },
  3: { hard: 0, medium: -120, soft: 0, reasons: [{ name: 'Teacher gap minimization', impact_medium: -120 }] },
  4: { hard: 0, medium: 0, soft: -1, reasons: [] },
};
vi.mock('../registry', () => ({ getModuleHooks: (name: string) => (name === 'fetchHeatmap' ? [async () => heatmap] : []) }));
vi.mock('./api', () => ({ fetchTimetableScore: async () => null, fetchTimetableStatus: async () => ({ status: 'idle' }) }));

const { default: tools } = await import('./llmTools');
// Résultat de l'outil, lu champ par champ.
type PlacementResult = { timeslot?: string; reasons?: unknown[]; blocking_constraints?: unknown[]; best: Array<{ timeslot: string }> };
const context: LlmToolContext = {
  host: {} as AppHost, displayName: async () => null, budget: 10000,
  readAll: async () => [1, 2, 3, 4].map((id) => ({ id, day_of_week: 1, minutes_from_midnight: 420 + id * 60 })),
};

describe('outils de l\'assistant du module timetable_solver', () => {
  it('résume l\'aide au placement : possibles, bloqués par contrainte, meilleurs créneaux', async () => {
    const result = await tools.find((t) => t.name === 'explain_placement')!.execute({ course_id: 9 }, context) as PlacementResult;
    expect(result).toMatchObject({ timeslots: 4, possible: 2, blocked: 2 });
    expect(result.blocking_constraints).toEqual([
      { constraint: 'Division conflict', timeslots: 2, examples: ['lundi 8h00', 'lundi 9h00'] },
      { constraint: 'Teacher conflict', timeslots: 1, examples: ['lundi 9h00'] },
    ]);
    expect(result.best.map((b) => b.timeslot)).toEqual(['lundi 11h00', 'lundi 10h00']);
  });

  it('détaille un créneau donné', async () => {
    const result = await tools.find((t) => t.name === 'explain_placement')!.execute({ course_id: 9, timeslot_id: 2 }, context) as PlacementResult;
    expect(result.timeslot).toBe('lundi 9h00');
    expect(result.reasons).toHaveLength(2);
  });

  it('score indisponible : une erreur exploitable', async () => {
    expect(await tools.find((t) => t.name === 'get_score')!.execute({}, context)).toEqual({ error: 'Score indisponible.' });
  });
});
