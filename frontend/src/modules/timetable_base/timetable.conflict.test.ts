/**
 * Fenêtre de conflit ouverte par le code d'erreur `PLACEMENT_CONFLICT` (audit d'architecture SEP-6
 * point 4 et GEN-5) : d'où que vienne le refus — geste de la grille, Fiche T, formulaire générique
 * d'un cours —, le comportement du code (`openPlacementConflict`, enregistré par le module) ouvre la
 * même fenêtre avec les cours qui gênent et la place demandée, lues dans `details`.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../../services/api', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  fetchAllGenericItems: vi.fn(async () => ({ total: 0, items: [] })),
  fetchWhoAmICached: vi.fn(async () => ({ id: 1 })),
  fetchGenericItem: vi.fn(),
}));
vi.mock('./api', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  updateCourse: vi.fn(),
  placeCourseDisplacing: vi.fn(),
  swapCourses: vi.fn(),
}));
vi.mock('../../services/access', () => ({
  fetchResourceAccess: vi.fn(async () => ({ read: true, create: true, write: true, unlink: true })),
}));

import * as timetableApi from './api';
import * as api from '../../services/api';
import { ApiError } from '../../services/apiError';
import { registerErrorBehaviors, registerWriteRecoveries, resetErrorBehaviors, runErrorBehavior } from '../../services/errorBehaviors';
import { setAppHost, type AppHost } from '../registry';
import type { Course } from './types';
import { courses, setupTimetable, onMoveCourse, pendingConflict, resolveConflictByDisplacing, resolveConflictBySwap, cancelConflict } from './timetable';

const course = (id: number, fields: Record<string, unknown> = {}) => ({
  id, timeslot_id: 12, week_type: 'W', duration_minutes: 60, is_pinned: false, teacher_ids: [], division_ids: [],
  classroom_requirement_ids: [], display_name: `Cours ${id}`, ...fields,
});

const blocking = { course_id: 2, name: 'Maths 6B', pinned: false, timeslot_id: 14, week_type: 'W', duration_minutes: 60, resources: [] };

function conflictError(courseDetails: Record<string, unknown> | null = { id: 1, name: 'Cours 1', timeslot_id: 14, week_type: 'W', duration_minutes: 60 }) {
  return new ApiError('Conflit : enseignant occupé', {
    status: 409, code: 'PLACEMENT_CONFLICT',
    details: { conflicts: [blocking], ...(courseDetails ? { course: courseDetails } : {}) },
  });
}

const notify = vi.fn();
const invalidateResource = vi.fn();

beforeEach(() => {
  setActivePinia(createPinia());
  vi.clearAllMocks();
  resetErrorBehaviors();
  cancelConflict();
  const notifyError = (error: unknown, fallback: string) => {
    if (!runErrorBehavior(error)) notify('error', error instanceof Error && error.message ? error.message : fallback);
  };
  const host = { notify, notifyError, dismissNotification: vi.fn(), loading: ref(false), invalidateResource } as unknown as AppHost;
  setAppHost(host);
  const hooks = setupTimetable(host);
  // Ce que fait l'activation du module (modules/registry.ts::activateModules).
  registerErrorBehaviors(hooks.errorBehaviors || {});
  registerWriteRecoveries(hooks.writeRecoveries || {});
  courses.value = [course(1), course(2, { timeslot_id: 14 })] as unknown as Course[];
});

describe('PLACEMENT_CONFLICT', () => {
  it('un dépôt refusé pour chevauchement ouvre la fenêtre, sans notification d’erreur', async () => {
    vi.mocked(timetableApi.updateCourse).mockRejectedValue(conflictError());
    await onMoveCourse(1, 14);
    expect(pendingConflict.value).toEqual({ courseId: 1, courseName: 'Cours 1', timeslotId: 14, weekType: undefined, durationMinutes: undefined, conflicts: [blocking] });
    expect(notify).not.toHaveBeenCalled();
    expect(courses.value[0].timeslot_id).toBe(12); // mise à jour optimiste annulée
  });

  it('le même refus venu du formulaire générique ouvre la même fenêtre, avec la durée demandée', () => {
    expect(runErrorBehavior(conflictError({ id: 1, timeslot_id: 14, week_type: 'A', duration_minutes: 90 }))).toBe(true);
    expect(pendingConflict.value).toMatchObject({ courseId: 1, timeslotId: 14, weekType: 'A', durationMinutes: 90 });
  });

  it('sans place demandée (cours en cours de création), un simple message', async () => {
    vi.mocked(timetableApi.updateCourse).mockRejectedValue(conflictError(null));
    await onMoveCourse(1, 14);
    expect(pendingConflict.value).toBeNull();
    expect(notify).toHaveBeenCalledWith('error', 'Conflit : enseignant occupé');
  });

  it('une autre erreur reste une notification', async () => {
    vi.mocked(timetableApi.updateCourse).mockRejectedValue(new ApiError('Créneau invalide', { status: 400, code: 'VALIDATION_ERROR' }));
    await onMoveCourse(1, 14);
    expect(pendingConflict.value).toBeNull();
    expect(notify).toHaveBeenCalledWith('error', 'Créneau invalide');
  });

  it('« Retirer et placer » : une transaction, les listes de cours relues ; encore un conflit rouvre la fenêtre', async () => {
    runErrorBehavior(conflictError());
    vi.mocked(timetableApi.placeCourseDisplacing).mockResolvedValueOnce({ status: 'success', courses: [course(1, { timeslot_id: 14 }), course(2, { timeslot_id: null })] as unknown as Course[] });
    await resolveConflictByDisplacing(false);
    expect(timetableApi.placeCourseDisplacing).toHaveBeenCalledWith(1, 14, [2], undefined, undefined, undefined);
    expect(pendingConflict.value).toBeNull();
    expect(invalidateResource).toHaveBeenCalledWith('courses');
    expect(courses.value.map(c => c.timeslot_id)).toEqual([14, null]);

    runErrorBehavior(conflictError());
    const still = { ...blocking, course_id: 3, name: 'Français 6A' };
    vi.mocked(timetableApi.placeCourseDisplacing).mockRejectedValueOnce(new ApiError('Conflit', {
      status: 409, code: 'PLACEMENT_CONFLICT', details: { conflicts: [still], course: { id: 1, timeslot_id: 14, week_type: 'W', duration_minutes: 60 } },
    }));
    await resolveConflictByDisplacing(false);
    expect(pendingConflict.value?.conflicts).toEqual([still]);
    expect(notify).not.toHaveBeenCalledWith('error', expect.anything());
  });
});

/**
 * Depuis la fiche d'un cours (suivi de l'audit, décision n° 11) : l'enregistrement refusé pour
 * chevauchement (PATCH générique, `updateGenericItem`) attend la décision prise dans la fenêtre.
 * « Retirer N cours et placer » envoie la saisie de la fiche avec la place, en une transaction ;
 * l'enregistrement rend alors la fiche relue. Sinon il échoue sans autre message, la fiche garde sa
 * saisie.
 */
describe('PLACEMENT_CONFLICT à l’enregistrement d’une fiche', () => {
  const draft = { id: 1, timeslot_id: 14, teacher_ids: [7, 8], name: 'Maths renforcées' };

  function stubPatchRefused(error = { code: 'PLACEMENT_CONFLICT', message: 'Conflit : enseignant occupé', details: {
    conflicts: [blocking], course: { id: 1, name: 'Cours 1', timeslot_id: 14, week_type: 'W', duration_minutes: 60 },
  } }) {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ ...error, detail: error.message }), {
      status: 409, headers: { 'Content-Type': 'application/json' },
    }));
    vi.stubGlobal('fetch', fetchMock);
    return fetchMock;
  }

  /** L'enregistrement de la fiche, lancé ; la fenêtre est ouverte quand la promesse est en attente. */
  async function saveForm() {
    const saving = api.updateGenericItem('courses', 1, draft);
    const outcome = saving.then(record => ({ record }), (error: unknown) => ({ error }));
    await vi.waitFor(() => expect(pendingConflict.value).not.toBeNull());
    // Dans un objet : rendue telle quelle par une fonction `async`, la promesse serait attendue.
    return { outcome };
  }

  it('« Retirer et placer » enregistre la saisie avec la place ; la fiche reçoit l’enregistrement relu', async () => {
    stubPatchRefused();
    const { outcome } = await saveForm();
    expect(pendingConflict.value).toMatchObject({ courseId: 1, timeslotId: 14, values: { timeslot_id: 14, teacher_ids: [7, 8], name: 'Maths renforcées' } });
    expect(pendingConflict.value?.values).not.toHaveProperty('id');

    vi.mocked(timetableApi.placeCourseDisplacing).mockResolvedValueOnce({ status: 'success', courses: [course(1, { timeslot_id: 14 }), course(2, { timeslot_id: null })] as unknown as Course[] });
    const reread = { ...course(1, { timeslot_id: 14, teacher_ids: [7, 8] }), name: 'Maths renforcées' };
    vi.mocked(api.fetchGenericItem).mockResolvedValueOnce(reread);
    await resolveConflictByDisplacing(false);

    expect(timetableApi.placeCourseDisplacing).toHaveBeenCalledWith(1, 14, [2], undefined, undefined, { timeslot_id: 14, teacher_ids: [7, 8], name: 'Maths renforcées' });
    expect(api.fetchGenericItem).toHaveBeenCalledWith('courses', 1);
    expect(await outcome).toEqual({ record: reread });
    expect(pendingConflict.value).toBeNull();
    expect(invalidateResource).toHaveBeenCalledWith('courses');
    expect(notify).not.toHaveBeenCalledWith('error', expect.anything());
    vi.unstubAllGlobals();
  });

  it('autre erreur au moment de placer : message, rien d’enregistré, l’enregistrement de la fiche échoue sans second message', async () => {
    stubPatchRefused();
    const { outcome } = await saveForm();
    vi.mocked(timetableApi.placeCourseDisplacing).mockRejectedValueOnce(new ApiError('La durée du cours (7 min) doit être un multiple exact du créneau standard (60 min).', { status: 400, code: 'VALIDATION_ERROR' }));
    await resolveConflictByDisplacing(false);

    expect(notify).toHaveBeenCalledWith('error', 'La durée du cours (7 min) doit être un multiple exact du créneau standard (60 min).');
    expect(pendingConflict.value).toBeNull();
    const { error } = await outcome as { error: ApiError };
    expect(error.code).toBe('PLACEMENT_CONFLICT');
    expect(error.handled).toBe(true); // l'écran (showError) n'affiche rien de plus
    expect(api.fetchGenericItem).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });

  it('encore un conflit : la fenêtre se rouvre en gardant la saisie de la fiche', async () => {
    stubPatchRefused();
    const { outcome } = await saveForm();
    const still = { ...blocking, course_id: 3, name: 'Français 6A' };
    vi.mocked(timetableApi.placeCourseDisplacing).mockRejectedValueOnce(new ApiError('Conflit', {
      status: 409, code: 'PLACEMENT_CONFLICT', details: { conflicts: [still], course: { id: 1, timeslot_id: 14, week_type: 'W', duration_minutes: 60 } },
    }));
    await resolveConflictByDisplacing(false);
    expect(pendingConflict.value).toMatchObject({ conflicts: [still], values: { teacher_ids: [7, 8] } });

    vi.mocked(timetableApi.placeCourseDisplacing).mockResolvedValueOnce({ status: 'success', courses: [course(1, { timeslot_id: 14 })] as unknown as Course[] });
    vi.mocked(api.fetchGenericItem).mockResolvedValueOnce(course(1, { timeslot_id: 14 }));
    await resolveConflictByDisplacing(false);
    expect(vi.mocked(timetableApi.placeCourseDisplacing).mock.calls[1]).toEqual([1, 14, [3], undefined, undefined, { timeslot_id: 14, teacher_ids: [7, 8], name: 'Maths renforcées' }]);
    expect(await outcome).toEqual({ record: course(1, { timeslot_id: 14 }) });
    vi.unstubAllGlobals();
  });

  it('« Annuler » ou « Échanger » : la fiche n’est pas enregistrée et garde sa saisie', async () => {
    stubPatchRefused();
    let { outcome } = await saveForm();
    cancelConflict();
    expect(((await outcome) as { error: ApiError }).error.handled).toBe(true);

    ({ outcome } = await saveForm());
    vi.mocked(timetableApi.swapCourses).mockResolvedValueOnce({ status: 'success', courses: [] });
    await resolveConflictBySwap();
    expect(((await outcome) as { error: ApiError }).error.handled).toBe(true);
    expect(timetableApi.placeCourseDisplacing).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });

  it('un refus d’une autre ressource, ou d’un autre cours, n’est pas rattrapé', async () => {
    stubPatchRefused();
    await expect(api.updateGenericItem('teachers', 1, { id: 1 })).rejects.toMatchObject({ code: 'PLACEMENT_CONFLICT', handled: false });
    await expect(api.updateGenericItem('courses', 5, { id: 5 })).rejects.toMatchObject({ code: 'PLACEMENT_CONFLICT', handled: false });
    expect(pendingConflict.value).toBeNull();
    vi.unstubAllGlobals();
  });
});
