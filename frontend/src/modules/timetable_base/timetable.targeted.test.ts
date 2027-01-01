/**
 * Visualiseur à l'échelle (audit d'architecture FRONT-3 et FRONT-5, architecture.md § 15.AQ) :
 * - un geste ne copie plus toute la liste des cours (`JSON.parse(JSON.stringify(courses))` à chaque
 *   dépôt) : seul le cours touché est remplacé, et remis tel quel si le serveur refuse ;
 * - une modification ne recharge plus les huit ressources de la grille : les cours renvoyés par le
 *   serveur (création, duplication) sont ajoutés, les cours supprimés retirés, et une ressource
 *   modifiée ailleurs ne fait relire qu'elle-même et les cours.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref, toRaw } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { QueryClient, QueryObserver } from '@tanstack/vue-query';

vi.mock('../../services/api', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  copyGenericItems: vi.fn(),
  createGenericItem: vi.fn(),
  deleteGenericItems: vi.fn(async () => ({})),
  fetchAllGenericItems: vi.fn(async () => ({ total: 0, items: [] })),
  fetchWhoAmICached: vi.fn(async () => ({ id: 1 })),
}));
vi.mock('./api', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  updateCourse: vi.fn(),
}));
vi.mock('../../services/access', () => ({
  fetchResourceAccess: vi.fn(async () => ({ read: false, create: false, write: false, unlink: false })),
}));

import * as api from '../../services/api';
import * as timetableApi from './api';
import { setAppHost, type AppHost } from '../registry';
import type { Course } from './types';
import { useDataStore } from './stores/data';
import {
  courses, setupTimetable, onMoveCourse, onUnassignCourse, onTogglePinCourse, duplicateCourses, undoLast,
  loadData, GRID_RELOAD_ON_MUTATION,
} from './timetable';

const course = (id: number, fields: Record<string, unknown> = {}) => ({
  id, timeslot_id: 12, week_type: 'W', duration_minutes: 60, is_pinned: false, teacher_ids: [], division_ids: [],
  classroom_requirement_ids: [], display_name: `Cours ${id}`, ...fields,
});

const queryClient = {
  invalidateQueries: vi.fn(async () => {}),
  fetchQuery: vi.fn(async ({ queryFn }: { queryFn: (context: { signal: AbortSignal }) => unknown }) => queryFn({ signal: new AbortController().signal })),
};
const notify = vi.fn((type: string, message: string) => (type && message ? 1 : 0));
let hooks: ReturnType<typeof setupTimetable>;

beforeEach(() => {
  setActivePinia(createPinia());
  vi.clearAllMocks();
  const notifyError = (error: unknown, fallback: string) => notify('error', error instanceof Error && error.message ? error.message : fallback);
  const host = { notify, notifyError, dismissNotification: vi.fn(), loading: ref(false), invalidateResource: vi.fn(), queryClient } as unknown as AppHost;
  setAppHost(host);
  hooks = setupTimetable(host);
  courses.value = [course(1), course(2, { timeslot_id: 13 }), course(3, { timeslot_id: null })] as unknown as Course[];
});

const fetchedResources = () => vi.mocked(api.fetchAllGenericItems).mock.calls.map(call => call[0]);

describe('FRONT-3 — mise à jour optimiste sans copie de tous les cours', () => {
  it('un dépôt refusé remet le cours tel quel, sans toucher aux autres', async () => {
    const before = courses.value.map(c => toRaw(c));
    let reject!: (e: Error) => void;
    vi.mocked(timetableApi.updateCourse).mockReturnValue(new Promise<{ status: string; courses: Course[] }>((_, r) => { reject = r; }));

    const pending = onMoveCourse(1, 14, 'A');
    // Pendant la requête : le cours est déjà à sa nouvelle place (copie modifiée)…
    expect(courses.value[0]).toMatchObject({ id: 1, timeslot_id: 14, week_type: 'A' });
    // … l'ancien objet n'a pas été modifié, et les autres cours sont les mêmes objets.
    expect(before[0]).toMatchObject({ timeslot_id: 12, week_type: 'W' });
    expect(toRaw(courses.value[1])).toBe(before[1]);
    expect(toRaw(courses.value[2])).toBe(before[2]);

    reject(new Error('Salle indisponible'));
    await pending;
    expect(courses.value.map(c => toRaw(c))).toEqual(before);
    expect(toRaw(courses.value[0])).toBe(before[0]);
    expect(notify).toHaveBeenCalledWith('error', 'Salle indisponible');
  });

  it('un dépôt accepté prend les cours renvoyés par le serveur', async () => {
    vi.mocked(timetableApi.updateCourse).mockResolvedValue({ status: 'success', courses: [course(1, { timeslot_id: 14 })] as unknown as Course[] });
    await onMoveCourse(1, 14);
    expect(courses.value[0].timeslot_id).toBe(14);
    expect(courses.value).toHaveLength(3);
  });

  it('un retrait ou un verrou refusé est annulé de la même façon', async () => {
    const before = courses.value.map(c => toRaw(c));
    vi.mocked(timetableApi.updateCourse).mockRejectedValue(new Error('refus'));
    await onUnassignCourse(2);
    await onTogglePinCourse(1);
    expect(courses.value.map(c => toRaw(c))).toEqual(before);
    expect(before.every(c => c.is_pinned === false)).toBe(true);
  });

  it('le code ne copie plus la liste des cours', async () => {
    // Garde-fou : la copie complète coûtait 80 à 800 ms par dépôt (audit FRONT-3).
    const source = (await import('./timetable?raw')).default as string;
    expect(source).not.toMatch(/JSON\.parse\(JSON\.stringify\(courses\.value\)\)/);
  });
});

describe('FRONT-5 — mise à jour ciblée après une modification', () => {
  it('une duplication ajoute les copies et leurs salles, sans relire la grille', async () => {
    vi.mocked(api.copyGenericItems).mockResolvedValue([course(10, { timeslot_id: null, classroom_requirement_ids: [55] })]);
    vi.mocked(api.fetchAllGenericItems).mockResolvedValue({ total: 1, items: [{ id: 55, course_id: 10, classroom_id: 7 }] });
    await duplicateCourses([3]);

    expect(courses.value.map(c => c.id)).toEqual([1, 2, 3, 10]);
    // Une seule lecture : les exigences de salle des copies, par leurs identifiants.
    expect(vi.mocked(api.fetchAllGenericItems).mock.calls).toEqual([
      ['course_classroom_requirements', undefined, { ids: '55' }],
    ]);
    expect(useDataStore().courseClassroomIdsMap[10]).toEqual([7]);
    expect(api.copyGenericItems).toHaveBeenCalledWith('courses', [3]);
    // Les autres écrans relisent les cours à leur prochain affichage.
    expect(queryClient.invalidateQueries).toHaveBeenCalledWith({ queryKey: ['genericList', 'courses'] });
  });

  it('annuler la duplication retire les copies, sans relire la grille', async () => {
    vi.mocked(api.copyGenericItems).mockResolvedValue([course(10, { timeslot_id: null })]);
    await duplicateCourses([3]);
    vi.mocked(api.fetchAllGenericItems).mockClear();
    await undoLast();
    expect(api.deleteGenericItems).toHaveBeenCalledWith('courses', [10]);
    expect(courses.value.map(c => c.id)).toEqual([1, 2, 3]);
    expect(api.fetchAllGenericItems).not.toHaveBeenCalled();
  });

  it('une ressource modifiée ailleurs ne fait relire qu\'elle-même et les cours', async () => {
    hooks.resourceMutated!('teachers');
    await vi.waitFor(() => expect(api.fetchAllGenericItems).toHaveBeenCalledTimes(2));
    expect(fetchedResources().sort()).toEqual(['courses', 'teachers']);
    expect(GRID_RELOAD_ON_MUTATION.courses).toEqual(['courses', 'course_classroom_requirements']);
  });

  it('le rechargement complet relit toujours les huit ressources, avec annulation', async () => {
    await loadData();
    expect(fetchedResources().sort()).toEqual([
      'classrooms', 'course_classroom_requirements', 'courses', 'divisions', 'non_teaching_staffs', 'sites', 'teachers', 'timeslots',
    ]);
    // `signal` de TanStack transmis (audit FRONT-4).
    for (const call of vi.mocked(api.fetchAllGenericItems).mock.calls) expect(call[3]?.signal).toBeInstanceOf(AbortSignal);
  });

  it('les cours de la grille sont lus par la projection légère `grid` (audit SEP-5 temps 1)', async () => {
    await loadData(['courses']);
    const call = vi.mocked(api.fetchAllGenericItems).mock.calls.find(c => c[0] === 'courses')!;
    expect(call[2]).toEqual({ projection: 'grid' });
  });
});

describe('premier chargement de la grille, au démarrage (architecture.md § 15.AT, « Fraîcheur des données »)', () => {
  it('ne relit pas la liste affichée d\'une même ressource ; un rechargement la relit', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 0 } } });
    setAppHost({ notify, notifyError: vi.fn(), dismissNotification: vi.fn(), loading: ref(false), invalidateResource: vi.fn(), queryClient: client } as unknown as AppHost);
    // Liste des enseignants affichée, sa première page déjà lue : sa clé commence par la clé sans
    // filtre que la grille lit (`['genericList', 'teachers']`).
    const listRead = vi.fn(async () => ({ total: 1, items: [{ id: 1 }] }));
    const observer = new QueryObserver(client, { queryKey: ['genericList', 'teachers', { list: { offset: 0, limit: 30 } }], queryFn: listRead });
    const unsubscribe = observer.subscribe(() => {});
    await vi.waitFor(() => expect(observer.getCurrentResult().isSuccess).toBe(true));

    await hooks.reloadData!({ initial: true });
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(fetchedResources()).toContain('teachers');
    expect(listRead).toHaveBeenCalledTimes(1);

    // Jeton périmé, fin d'un calcul : la grille invalide ses ressources, la liste affichée est relue.
    await hooks.reloadData!();
    await vi.waitFor(() => expect(listRead).toHaveBeenCalledTimes(2));
    unsubscribe();
    client.clear();
  });
});
