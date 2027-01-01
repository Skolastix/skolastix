/**
 * Ce que montre une classe (spec.md, « Ce que montre une classe » ; constat C14 de
 * proposition_pre_rentree.md) : filtrée sur une classe, la grille montre ses cours de classe entière
 * ET les cours de ses groupes et de ses parties de classe — un cours de groupe n'a pas de classe
 * directe ; avant, il n'apparaissait dans la vue d'aucune classe.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { ref } from 'vue';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../../../services/access', () => ({
  fetchResourceAccess: vi.fn(async () => ({ read: true, create: false, write: false, unlink: false })),
}));
vi.mock('../composables/useTimeslotGrid', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  useTimeslotGrid: () => ({ currentStandardDuration: ref(60), getCellKey: (day: number, hour: number) => `${day}-${hour}` }),
}));

import TimetableGrid from './TimetableGrid.vue';
import { useDataStore } from '../stores/data';
import { classPartsList, groupsList, courseDivisionIds } from '../timetable';
import type { ClassPart, Course, Group, Timeslot } from '../types';

const TIMESLOTS = [{ id: 12, day_of_week: 1, minutes_from_midnight: 480 }];
// 6E1 (id 1) et 6E2 (id 2), chacune une partie ALL1 (ids 11 et 21) ; le groupe 6LV1ALL1 (id 100)
// réunit les deux, le groupe 100+ (id 101) seulement celle de la 6E2.
const CLASS_PARTS = [{ id: 11, division_id: 1 }, { id: 21, division_id: 2 }];
const GROUPS = [{ id: 100, class_part_ids: [11, 21] }, { id: 101, class_part_ids: [21] }];
const course = (id: number, targets: Partial<Record<'division_ids' | 'group_ids' | 'class_part_ids', number[]>>) => ({
  id, timeslot_id: 12, parent_id: null, week_type: 'W', duration_minutes: 60,
  teacher_ids: [], division_ids: [], non_teaching_staff_ids: [], group_ids: [], class_part_ids: [], classroom_requirement_ids: [],
  ...targets,
});
const COURSES = [
  course(1, { division_ids: [1] }), // classe entière 6E1
  course(2, { group_ids: [100] }), // groupe des deux classes
  course(3, { group_ids: [101] }), // groupe de la 6E2 seule
  course(4, { class_part_ids: [11] }), // partie ALL1 de la 6E1
];

const CardStub = { name: 'CourseCard', props: ['course'], template: '<div class="card" :data-id="course.id" />' };
const GridStub = {
  name: 'GridContainer',
  template: `<div><div class="cell" data-cell="1-8"><slot name="cell-content" :day="1" :time="8" /></div></div>`,
};

function monter(selectedDivisionIds: number[]) {
  return mount(TimetableGrid, {
    props: {
      courses: COURSES as unknown as Course[], timeslots: TIMESLOTS as unknown as Timeslot[], teachers: [], nonTeachingStaffs: [], divisions: [], classrooms: [],
      selectedTeacherIds: [], selectedNonTeachingStaffIds: [], selectedDivisionIds, selectedClassroomIds: [],
      loading: false, layoutMode: 'merged',
    },
    global: { stubs: { GridContainer: GridStub, Sidebar: true, CourseCard: CardStub, HeatmapTooltip: true, BaseTooltip: true, BaseButton: true, BaseIcon: true } },
  });
}
const shown = (w: ReturnType<typeof monter>) => w.findAll('.card').map(c => Number(c.attributes('data-id'))).sort();

beforeEach(() => {
  setActivePinia(createPinia());
  useDataStore().setTimeslots(TIMESLOTS as unknown as Timeslot[]);
  classPartsList.value = CLASS_PARTS as unknown as ClassPart[];
  groupsList.value = GROUPS as unknown as Group[];
});
afterEach(() => {
  classPartsList.value = [];
  groupsList.value = [];
});

describe('Ce que montre une classe', () => {
  it('les classes atteintes par un cours : directes, par ses groupes, par ses parties', () => {
    expect(courseDivisionIds(COURSES[0] as unknown as Course)).toEqual([1]);
    expect(courseDivisionIds(COURSES[1] as unknown as Course).sort()).toEqual([1, 2]);
    expect(courseDivisionIds(COURSES[2] as unknown as Course)).toEqual([2]);
    expect(courseDivisionIds(COURSES[3] as unknown as Course)).toEqual([1]);
  });

  it('la vue de la 6E1 montre ses cours de groupe et de partie, pas ceux des groupes d\'autres classes', () => {
    expect(shown(monter([1]))).toEqual([1, 2, 4]);
  });

  it('la vue de la 6E2 montre les deux groupes qui la touchent', () => {
    expect(shown(monter([2]))).toEqual([2, 3]);
  });
});
