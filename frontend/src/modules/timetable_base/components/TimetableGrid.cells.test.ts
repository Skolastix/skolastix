/**
 * Cours de chaque case de la grille (audit d'architecture FRONT-5, architecture.md § 15.AQ) : les
 * cours affichés sont rangés une fois par créneau (`Map`), chaque case lit les siens, et une case de
 * grille par ressource ne garde que ceux de sa ressource.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../../../services/access', () => ({
  fetchResourceAccess: vi.fn(async () => ({ read: true, create: false, write: false, unlink: false })),
}));
vi.mock('../../../composables/useTimeslotGrid', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  useTimeslotGrid: () => ({ currentStandardDuration: ref(60), getCellKey: (day: number, hour: number) => `${day}-${hour}` }),
}));

import TimetableGrid from './TimetableGrid.vue';
import { useDataStore } from '../../../stores/data';
import type { Course, Timeslot } from '../../../types';

const TIMESLOTS = [
  { id: 12, day_of_week: 1, minutes_from_midnight: 480 },
  { id: 13, day_of_week: 1, minutes_from_midnight: 540 },
  { id: 14, day_of_week: 2, minutes_from_midnight: 480 },
];
const course = (id: number, timeslot_id: number | null, teacher_ids: number[]) => ({
  id, timeslot_id, parent_id: null, week_type: 'W', duration_minutes: 60,
  teacher_ids, division_ids: [], non_teaching_staff_ids: [], group_ids: [], classroom_requirement_ids: [],
});

// GridContainer réduit à trois cases (lundi 8 h, lundi 9 h, mardi 8 h), pour une ressource ou toutes.
const CELLS = [[1, 8], [1, 9], [2, 8]];
const GridContainerStub = {
  name: 'GridContainer',
  props: ['cellResource'],
  setup: () => ({ CELLS }),
  template: `<div>
    <div v-for="[day, time] in CELLS" :key="day + '-' + time" class="cell" :data-cell="day + '-' + time">
      <slot name="cell-content" :day="day" :time="time" :resource="cellResource" />
    </div>
  </div>`,
};
const CourseCardStub = { name: 'CourseCard', props: ['course'], template: '<div class="card" :data-id="course.id" />' };

function monter(courses: ReturnType<typeof course>[], props: Record<string, unknown> = {}, cellResource?: { type: string; id: number }) {
  return mount(TimetableGrid, {
    props: {
      courses: courses as unknown as Course[], timeslots: TIMESLOTS as unknown as Timeslot[], teachers: [], nonTeachingStaffs: [], divisions: [], classrooms: [],
      selectedTeacherIds: [5, 6], selectedNonTeachingStaffIds: [], selectedDivisionIds: [], selectedClassroomIds: [],
      loading: false, layoutMode: 'merged',
      ...props,
    },
    global: {
      stubs: {
        GridContainer: { ...GridContainerStub, props: [], setup: () => ({ CELLS, cellResource }) },
        Sidebar: true, CourseCard: CourseCardStub, HeatmapTooltip: true, BaseTooltip: true, BaseButton: true, BaseIcon: true,
      },
    },
  });
}

const cellIds = (w: ReturnType<typeof monter>, cell: string) =>
  w.find(`[data-cell="${cell}"]`).findAll('.card').map(c => Number(c.attributes('data-id')));

beforeEach(() => {
  setActivePinia(createPinia());
  useDataStore().setTimeslots(TIMESLOTS as unknown as Timeslot[]);
});

describe('TimetableGrid — cours de chaque case', () => {
  const COURSES = [
    course(1, 12, [5]), course(2, 13, [5]), course(3, 12, [6]), course(4, 14, [6]), course(5, null, [5]),
  ];

  it('chaque case montre les cours de son créneau, et seulement eux', () => {
    const w = monter(COURSES);
    expect(cellIds(w, '1-8')).toEqual([1, 3]);
    expect(cellIds(w, '1-9')).toEqual([2]);
    expect(cellIds(w, '2-8')).toEqual([4]);
  });

  it('une grille par ressource : la case garde les cours de sa ressource', () => {
    const w = monter(COURSES, { layoutMode: 'resource_grids' }, { type: 'teacher', id: 6 });
    expect(cellIds(w, '1-8')).toEqual([3]);
    expect(cellIds(w, '1-9')).toEqual([]);
    expect(cellIds(w, '2-8')).toEqual([4]);
  });

  it('un cours déplacé change de case (le rangement suit les cours affichés)', async () => {
    const w = monter(COURSES);
    await w.setProps({ courses: COURSES.map(c => (c.id === 1 ? { ...c, timeslot_id: 13 } : c)) as unknown as Course[] });
    expect(cellIds(w, '1-8')).toEqual([3]);
    expect(cellIds(w, '1-9')).toEqual([1, 2]);
  });
});
