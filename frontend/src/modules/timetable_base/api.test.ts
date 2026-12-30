/**
 * Emploi du temps effectif d'un élève : méthode de lecture `timetable` de l'élève, appelée par le
 * mécanisme générique des méthodes (décision n° 13 du suivi de l'audit d'architecture) — plus de
 * route propre à timetable_base.
 */
import { describe, it, expect, vi } from 'vitest';

const callInstanceMethod = vi.fn<(...args: unknown[]) => Promise<unknown>>()
  .mockResolvedValue({ date: '2026-12-30', student: { id: 5 }, fragments: [] });
vi.mock('../../services/api', () => ({
  callInstanceMethod: (...args: unknown[]) => callInstanceMethod(...args),
  callClassMethod: vi.fn(),
}));

import { fetchStudentTimetable } from './api';

describe('fetchStudentTimetable', () => {
  it('appelle la méthode `timetable` de l\'élève et rend sa réponse telle quelle', async () => {
    const result = await fetchStudentTimetable(5);
    expect(callInstanceMethod).toHaveBeenCalledWith('students', 5, 'timetable');
    expect(result).toEqual({ date: '2026-12-30', student: { id: 5 }, fragments: [] });
  });
});
