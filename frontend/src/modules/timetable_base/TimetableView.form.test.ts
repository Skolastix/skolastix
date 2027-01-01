/**
 * Onglet « Emploi du temps » d'une fiche (spec.md, « Grille temporelle » § 12) : le panneau du
 * visualiseur lit `panel.context` et passe à la grille la seule ressource de la fiche, sans barre de
 * filtres ; il n'écrit jamais dans les filtres du visualiseur (état partagé de timetable.ts), même
 * quand on clique un cours avec le ciblage automatique.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('./api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./api')>()),
  fetchStudentTimetable: vi.fn(async (id: number) => ({
    student: { id, name: 'Paul Martin', division: '4B', groups: [] }, date: '2026-12-28',
    fragments: [{ course_id: 7, timeslot_id: 12, duration_minutes: 30, week_type: 'W', partial: true }],
  })),
}));
vi.mock('./useTimetableLists', () => ({ useTimetableLists: () => {} }));
vi.mock('./components/TimetableGrid.vue', () => ({
  __esModule: true,
  default: { name: 'TimetableGrid', inheritAttrs: false, template: '<div class="grid-stub" />' },
}));
vi.mock('./components/PlacementConflictDialog.vue', () => ({ __esModule: true, default: { template: '<div />' } }));
vi.mock('./components/QuickCourseDialog.vue', () => ({ __esModule: true, default: { template: '<div />' } }));

import { setAppHost, type AppHost } from '../registry';
import type { Course } from './types';
import { useGridStore } from './stores/grid';
import TimetableView from './TimetableView.vue';
import { courses, selectedTeacherIds, selectedDivisionIds, selectedStudentIds, setupTimetable } from './timetable';

const notify = vi.fn();

// Attributs reçus par la grille (bouchon sans props déclarées : tout reste dans $attrs).
type GridAttrs = Record<string, unknown> & {
  studentCourses: Array<{ id: number; duration_minutes: number; student_piece: { student_id: number } }>;
};

beforeEach(() => {
  setActivePinia(createPinia());
  const host = { notify, loading: ref(false) } as unknown as AppHost;
  setAppHost(host);
  setupTimetable(host);
  selectedTeacherIds.value = [];
  selectedDivisionIds.value = [1];
  selectedStudentIds.value = [];
  courses.value = [{ id: 7, timeslot_id: 12, teacher_ids: [5], division_ids: [2], week_type: 'W', duration_minutes: 60 } as Course];
});

async function monter(context?: { resourceKey: string; recordIds: number[] }) {
  const w = mount(TimetableView, { props: { panel: { component: 'TimetableGrid', ...(context ? { context } : {}) } } });
  await flushPromises();
  return { w, grid: () => w.findComponent({ name: 'TimetableGrid' }) };
}

describe('TimetableView — onglet « Emploi du temps » d\'une fiche', () => {
  it('fiche enseignant : la seule ressource de la fiche, une grille, deux semaines, sans barre', async () => {
    const { grid } = await monter({ resourceKey: 'teachers', recordIds: [5] });
    const props = grid().vm.$attrs as GridAttrs;
    expect(props.selectedTeacherIds).toEqual([5]);
    expect(props.selectedDivisionIds).toEqual([]);
    expect(props.hideFilterBar).toBe(true);
    expect(props.limitPanelToSelection).toBe(true);
    expect(props.layoutMode).toBe('merged');
    expect(props.weekType).toBe('W');
    expect(props.autoTarget).toBe(false);
  });

  it('fiche groupe : le groupe est passé à la grille', async () => {
    const { grid } = await monter({ resourceKey: 'groups', recordIds: [3] });
    expect(grid().vm.$attrs.selectedGroupIds).toEqual([3]);
  });

  it('fiche élève : son emploi du temps effectif, calculé pour la fiche seule', async () => {
    const { grid } = await monter({ resourceKey: 'students', recordIds: [9] });
    const props = grid().vm.$attrs as GridAttrs;
    expect(props.selectedStudentIds).toEqual([9]);
    expect(props.studentCourses.map((c) => [c.id, c.duration_minutes, c.student_piece.student_id])).toEqual([[7, 30, 9]]);
    expect(selectedStudentIds.value).toEqual([]);
  });

  it('ne touche pas aux filtres du visualiseur : ni par la grille, ni par un clic avec ciblage auto', async () => {
    useGridStore().autoTarget = true;
    const { grid } = await monter({ resourceKey: 'teachers', recordIds: [5] });
    grid().vm.$emit('update:selectedTeacherIds', [8]);
    grid().vm.$emit('selectCourse', 7, new MouseEvent('click'));
    await flushPromises();
    expect(useGridStore().selectedCourseIds).toEqual([7]);
    expect(selectedTeacherIds.value).toEqual([]);
    expect(selectedDivisionIds.value).toEqual([1]);
    grid().vm.$emit('clearSelection');
    expect(useGridStore().selectedCourseIds).toEqual([]);
    expect(selectedDivisionIds.value).toEqual([1]);
  });

  it('jours masqués : le visualiseur les applique, une fiche montre toujours tous les jours', async () => {
    useGridStore().hiddenDays = [3];
    const page = await monter();
    expect(page.grid().vm.$attrs.hiddenDays).toEqual([3]);
    const fiche = await monter({ resourceKey: 'teachers', recordIds: [5] });
    expect(fiche.grid().vm.$attrs.hiddenDays).toEqual([]);
  });

    it('visualiseur (sans contexte) : les filtres partagés, et la barre', async () => {
    const { grid } = await monter();
    const props = grid().vm.$attrs as GridAttrs;
    expect(props.selectedDivisionIds).toEqual([1]);
    expect(props.hideFilterBar).toBeUndefined();
    grid().vm.$emit('update:selectedTeacherIds', [8]);
    expect(selectedTeacherIds.value).toEqual([8]);
  });
});
