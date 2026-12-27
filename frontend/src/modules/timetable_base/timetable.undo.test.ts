/**
 * « Annuler » un geste sur la grille (specs/proposition_visualiseur_evolutions.md § 11 ; spec.md,
 * « Annuler un geste sur la grille ») : la notification du retrait offre « Annuler », qui rend au
 * cours sa place d'avant par POST /courses/restore-places ; Ctrl+Z (undoLast) annule le dernier.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../../services/api', async (importOriginal) => ({
  ...(await importOriginal<any>()),
  updateCourse: vi.fn(async (id: number) => ({ courses: [{ id, timeslot_id: null, week_type: 'A', duration_minutes: 90 }] })),
  restoreCoursePlaces: vi.fn(async (places: any[]) => ({ courses: places })),
}));

import * as api from '../../services/api';
import { setAppHost } from '../registry';
import { courses, setupTimetable, onUnassignCourse, undoLast, lastUndo } from './timetable';

const notify = vi.fn((..._args: any[]): number => 41);
const dismissNotification = vi.fn();

beforeEach(() => {
  setActivePinia(createPinia());
  notify.mockClear();
  dismissNotification.mockClear();
  vi.mocked(api.restoreCoursePlaces).mockClear();
  const host = { notify, dismissNotification } as any;
  setAppHost(host);
  setupTimetable(host);
  courses.value = [{ id: 7, timeslot_id: 12, week_type: 'A', duration_minutes: 90 } as any];
});

describe('Annuler un geste sur la grille', () => {
  it('le retrait offre « Annuler », qui remet le cours à sa place d\'avant', async () => {
    await onUnassignCourse(7);
    expect(courses.value[0].timeslot_id).toBeNull();
    const [, message, options] = notify.mock.calls[0];
    expect(message).toContain('retiré');
    expect(options.action.label).toBe('Annuler');
    options.action.handler();
    await vi.waitFor(() => expect(api.restoreCoursePlaces).toHaveBeenCalledWith([
      { id: 7, timeslot_id: 12, week_type: 'A', duration_minutes: 90 },
    ]));
    await vi.waitFor(() => expect(courses.value[0].timeslot_id).toBe(12));
  });

  it('Ctrl+Z annule le dernier geste, une seule fois, et ferme sa notification', async () => {
    await onUnassignCourse(7);
    expect(lastUndo.value).not.toBeNull();
    await undoLast();
    expect(dismissNotification).toHaveBeenCalledWith(41);
    expect(api.restoreCoursePlaces).toHaveBeenCalledTimes(1);
    expect(lastUndo.value).toBeNull();
    await undoLast();
    expect(api.restoreCoursePlaces).toHaveBeenCalledTimes(1);
  });
});
