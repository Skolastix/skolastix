// Bilan d'un placement de sélection : cours sélectionnés restés non placés, et — gel souple —
// cours non sélectionnés déplacés.
import { describe, it, expect } from 'vitest';
import { placementReportMessage } from './placementReport';

const snapshot = (softFreeze: boolean) => ({
  selectedIds: [1, 2, 3],
  softFreeze,
  // Avant : 1, 2, 3 non placés ; 10 et 11 placés ; 12 non placé (hors sélection).
  before: new Map<number, string | null>([[1, null], [2, null], [3, null], [10, '5/W'], [11, '6/A'], [12, null]]),
});

describe('placementReportMessage', () => {
  it('tout placé, rien déplacé : rien à dire', () => {
    const after = [{ id: 1, timeslot_id: 1 }, { id: 2, timeslot_id: 2 }, { id: 3, timeslot_id: 3 },
      { id: 10, timeslot_id: 5, week_type: 'W' }, { id: 11, timeslot_id: 6, week_type: 'A' }, { id: 12, timeslot_id: null }];
    expect(placementReportMessage(snapshot(true), after)).toBeNull();
  });

  it('gel strict : compte les cours non placés et propose le gel souple', () => {
    const after = [{ id: 1, timeslot_id: 1 }, { id: 2, timeslot_id: null }, { id: 3, timeslot_id: null }];
    const message = placementReportMessage(snapshot(false), after)!;
    expect(message).toContain('2 cours sélectionnés sur 3 n\'ont pas pu être placés.');
    expect(message).toContain('autorisant à déplacer');
  });

  it('gel souple : compte les cours déplacés (créneau ou semaine), pas les cours non placés hors sélection', () => {
    const after = [{ id: 1, timeslot_id: 1 }, { id: 2, timeslot_id: 2 }, { id: 3, timeslot_id: 3 },
      { id: 10, timeslot_id: 7, week_type: 'W' }, { id: 11, timeslot_id: 6, week_type: 'B' }, { id: 12, timeslot_id: null },
      // Un cours enfant ne compte pas : il suit son parent.
      { id: 20, parent_id: 10, timeslot_id: 8 }];
    expect(placementReportMessage(snapshot(true), after)).toBe('2 cours non sélectionnés ont été déplacés pour faire de la place.');
  });
});

describe('selectionHasUnplaced (passe souple du gel souple, mode navigateur)', () => {
  it('vrai seulement si un cours sélectionné du problème est resté sans créneau', async () => {
    const { selectionHasUnplaced } = await import('./useClientSolve');
    const schedule = { courses: [{ id: 1, timeslot_idx: 3 }, { id: 2, timeslot_idx: null }, { id: 3, timeslot_idx: null }] };
    expect(selectionHasUnplaced(schedule, [1, 2])).toBe(true);
    expect(selectionHasUnplaced(schedule, [1])).toBe(false);
    // Un id absent du problème (cours enfant) ne compte pas.
    expect(selectionHasUnplaced(schedule, [1, 99])).toBe(false);
  });
});
