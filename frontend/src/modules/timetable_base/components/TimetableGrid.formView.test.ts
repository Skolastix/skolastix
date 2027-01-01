/**
 * Grille d'une fiche (spec.md, « Grille temporelle » § 12) : TimetableGrid sans barre de filtres,
 * cours d'un groupe, volet réduit aux cours non placés de la ressource affichée.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../../../services/access', () => ({
  fetchResourceAccess: vi.fn(async () => ({ read: true, create: false, write: false, unlink: false })),
}));
vi.mock('../composables/useTimeslotGrid', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../composables/useTimeslotGrid')>()),
  useTimeslotGrid: () => ({ currentStandardDuration: ref(60), getCellKey: (day: number, hour: number) => `${day}-${hour}` }),
}));

import TimetableGrid from './TimetableGrid.vue';
import { useDataStore } from '../stores/data';
import type { Course, Timeslot } from '../types';

const TIMESLOT = { id: 12, day_of_week: 1, minutes_from_midnight: 480 };
const course = (id: number, fields: Record<string, unknown>) => ({
  id, timeslot_id: 12, parent_id: null, week_type: 'W', duration_minutes: 60,
  teacher_ids: [], division_ids: [], non_teaching_staff_ids: [], group_ids: [], classroom_requirement_ids: [],
  ...fields,
});
const COURSES = [
  course(1, { group_ids: [3] }),
  course(2, { teacher_ids: [5] }),
  course(3, { group_ids: [3], timeslot_id: null }),
  course(4, { teacher_ids: [5], timeslot_id: null }),
] as unknown as Course[];

// GridContainer réduit à ce qui sert ici : la barre (prop), le volet et le contenu de la case 12.
const GridContainerStub = {
  name: 'GridContainer',
  props: ['hideFilterBar', 'showSidebar'],
  template: '<div><div class="sidebar-slot" v-if="showSidebar"><slot name="sidebar" /></div><div class="cell"><slot name="cell-content" :day="1" :time="8" /></div></div>',
};
const SidebarStub = { name: 'Sidebar', props: ['courses'], template: '<div class="sidebar" />' };
const CourseCardStub = { name: 'CourseCard', props: ['course'], template: '<div class="card" :data-id="course.id" />' };

function monter(props: { selectedGroupIds?: number[]; selectedTeacherIds?: number[]; hideFilterBar?: boolean; limitPanelToSelection?: boolean }) {
  return mount(TimetableGrid, {
    props: {
      courses: COURSES, timeslots: [TIMESLOT], teachers: [], nonTeachingStaffs: [], divisions: [], classrooms: [],
      selectedTeacherIds: [], selectedNonTeachingStaffIds: [], selectedDivisionIds: [], selectedClassroomIds: [],
      loading: false, layoutMode: 'merged',
      ...props,
    },
    global: { stubs: { GridContainer: GridContainerStub, Sidebar: SidebarStub, CourseCard: CourseCardStub, HeatmapTooltip: true, BaseTooltip: true, BaseButton: true, BaseIcon: true } },
  });
}

const shownIds = (w: ReturnType<typeof monter>) => w.findAll('.card').map(c => Number(c.attributes('data-id')));

beforeEach(() => {
  setActivePinia(createPinia());
  useDataStore().setTimeslots([TIMESLOT] as unknown as Timeslot[]);
});

describe('TimetableGrid — grille d\'une fiche', () => {
  it('un groupe : seuls ses cours placés sont affichés', () => {
    const w = monter({ selectedGroupIds: [3] });
    expect(shownIds(w)).toEqual([1]);
  });

  it('hideFilterBar est relayé à GridContainer', () => {
    expect(monter({ hideFilterBar: true }).findComponent({ name: 'GridContainer' }).props('hideFilterBar')).toBe(true);
    expect(monter({}).findComponent({ name: 'GridContainer' }).props('hideFilterBar')).toBeFalsy();
  });

  it('volet limité : seulement les cours non placés de la ressource affichée', () => {
    const w = monter({ selectedTeacherIds: [5], limitPanelToSelection: true });
    expect(shownIds(w)).toEqual([2]);
    expect(w.findComponent({ name: 'Sidebar' }).props('courses').map((c: Course) => c.id)).toEqual([4]);
  });

  it('sans limite (visualiseur) : le volet reçoit tous les cours', () => {
    const w = monter({ selectedTeacherIds: [5] });
    expect(w.findComponent({ name: 'Sidebar' }).props('courses').map((c: Course) => c.id)).toEqual([1, 2, 3, 4]);
  });
});
