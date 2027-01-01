/**
 * Caches des modules tirés de la grille (heatmap et score locaux du mode client, architecture.md
 * § 26.I ; audit d'architecture BACK-1) : chaque modification de la grille déclare son delta
 * (`courseMoved` : créneau et semaine) ou vide le cache (`dataChanged`).
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';
import { createPinia, setActivePinia } from 'pinia';

const { courseMoved, dataChanged } = vi.hoisted(() => ({ courseMoved: vi.fn(), dataChanged: vi.fn() }));

vi.mock('../registry', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../registry')>()),
  getModuleHooks: (name: string) => (name === 'courseMoved' ? [courseMoved] : name === 'dataChanged' ? [dataChanged] : []),
}));

vi.mock('../../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../services/api')>()),
  fetchAllGenericItems: vi.fn(async () => ({ items: [] })),
}));
vi.mock('./api', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  updateCourse: vi.fn(async (id: number, timeslotId: number | null) => ({ courses: [{ id, timeslot_id: timeslotId, week_type: 'A', duration_minutes: 60 }] })),
  resizeCourse: vi.fn(async (id: number, duration: number) => ({ courses: [{ id, timeslot_id: 12, week_type: 'A', duration_minutes: duration }] })),
  swapCourseWeeks: vi.fn(async (ids: number[]) => ({ courses: ids.map((id) => ({ id, timeslot_id: 12, week_type: 'B', duration_minutes: 60 })) })),
  resetTimetable: vi.fn(async () => ({ status: 'success' })),
}));

import { setAppHost, type AppHost } from '../registry';
import type { Course, Timeslot } from './types';
import {
  courses, timeslots, setupTimetable, onMoveCourse, onResizeCourse, swapCourseWeeks, onTogglePinCourse,
  onReset, onCoursePopinCourseUpdated,
} from './timetable';

beforeEach(() => {
  setActivePinia(createPinia());
  courseMoved.mockClear();
  dataChanged.mockClear();
  const host = { notify: vi.fn(), notifyError: vi.fn(), dismissNotification: vi.fn(), loading: ref(false), invalidateResource: vi.fn() } as unknown as AppHost;
  setAppHost(host);
  setupTimetable(host);
  courses.value = [{ id: 7, timeslot_id: 12, week_type: 'A', duration_minutes: 60, is_pinned: false } as Course];
  timeslots.value = [
    { id: 12, day_of_week: 1, minutes_from_midnight: 600 } as Timeslot,
    { id: 13, day_of_week: 1, minutes_from_midnight: 660 } as Timeslot,
  ];
});

describe('caches des modules après une modification de la grille', () => {
  it('un déplacement déclare son delta (créneau et semaine)', async () => {
    await onMoveCourse(7, 13);
    expect(courseMoved).toHaveBeenCalledWith(7, 13, 'A');
    expect(dataChanged).not.toHaveBeenCalled();
  });

  it('l\'inversion des semaines A et B déclare son delta', async () => {
    await swapCourseWeeks([7]);
    expect(courseMoved).toHaveBeenCalledWith(7, 12, 'B');
    expect(dataChanged).not.toHaveBeenCalled();
  });

  it('un changement de durée vide le cache (hors du delta)', async () => {
    await onResizeCourse(7, 'bottom', 30);
    expect(dataChanged).toHaveBeenCalled();
    expect(courseMoved).not.toHaveBeenCalled();
  });

  it('le vidage de la grille vide le cache', async () => {
    await onReset();
    expect(dataChanged).toHaveBeenCalled();
  });

  it('une modification depuis la fiche T (enseignants, classes…) vide le cache', () => {
    onCoursePopinCourseUpdated({ id: 7, timeslot_id: 12, week_type: 'A', duration_minutes: 60, teacher_ids: [3] } as Course);
    expect(dataChanged).toHaveBeenCalled();
  });

  it('le verrouillage ne touche pas le cache : le verrou ne change pas le score', async () => {
    await onTogglePinCourse(7);
    expect(courseMoved).not.toHaveBeenCalled();
    expect(dataChanged).not.toHaveBeenCalled();
  });
});
