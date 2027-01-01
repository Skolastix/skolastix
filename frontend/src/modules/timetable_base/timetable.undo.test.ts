/**
 * « Annuler » un geste sur la grille (specs/archive/proposition_visualiseur_evolutions.md § 11 ; spec.md,
 * « Annuler un geste sur la grille ») : la notification du retrait offre « Annuler », qui rend au
 * cours sa place d'avant par POST /courses/restore-places ; Ctrl+Z (undoLast) annule le dernier.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('./api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./api')>()),
  updateCourse: vi.fn(async (id: number) => ({ courses: [{ id, timeslot_id: null, week_type: 'A', duration_minutes: 90 }] })),
  restoreCoursePlaces: vi.fn(async (places: unknown[]) => ({ courses: places })),
}));

import * as timetableApi from './api';
import { setAppHost, type AppHost } from '../registry';
import type { Course, Timeslot } from './types';
import { courses, timeslots, setupTimetable, onUnassignCourse, undoLast, lastUndo } from './timetable';

const notify = vi.fn<(...args: Parameters<AppHost['notify']>) => number>(() => 41);
const dismissNotification = vi.fn();

beforeEach(() => {
  setActivePinia(createPinia());
  notify.mockClear();
  dismissNotification.mockClear();
  vi.mocked(timetableApi.restoreCoursePlaces).mockClear();
  const host = { notify, dismissNotification } as unknown as AppHost;
  setAppHost(host);
  setupTimetable(host);
  courses.value = [{ id: 7, timeslot_id: 12, week_type: 'A', duration_minutes: 90, display_name: 'Histoire-Géographie - 6A' } as Course];
  timeslots.value = [{ id: 12, day_of_week: 1, minutes_from_midnight: 600 } as Timeslot];
});

describe('Annuler un geste sur la grille', () => {
  it('le retrait offre « Annuler », qui remet le cours à sa place d\'avant', async () => {
    await onUnassignCourse(7);
    expect(courses.value[0].timeslot_id).toBeNull();
    const [, message, options] = notify.mock.calls[0];
    expect(message).toContain('retiré');
    expect(options!.action!.label).toBe('Annuler');
    options!.action!.handler();
    await vi.waitFor(() => expect(timetableApi.restoreCoursePlaces).toHaveBeenCalledWith([
      { id: 7, timeslot_id: 12, week_type: 'A', duration_minutes: 90 },
    ]));
    await vi.waitFor(() => expect(courses.value[0].timeslot_id).toBe(12));
    // Le message dit le geste annulé et où le cours est revenu.
    await vi.waitFor(() => expect(notify).toHaveBeenLastCalledWith('success',
      'Retrait annulé : « Histoire-Géographie - 6A » revient lundi 10h00 – 11h30, semaine A.'));
  });

  it('Ctrl+Z annule le dernier geste, une seule fois, et ferme sa notification', async () => {
    await onUnassignCourse(7);
    expect(lastUndo.value).not.toBeNull();
    await undoLast();
    expect(dismissNotification).toHaveBeenCalledWith(41);
    expect(timetableApi.restoreCoursePlaces).toHaveBeenCalledTimes(1);
    expect(lastUndo.value).toBeNull();
    await undoLast();
    expect(timetableApi.restoreCoursePlaces).toHaveBeenCalledTimes(1);
  });
});
