/**
 * Vue détaillée des cours composés (réglage « Cours composés : Détaillé ») : un cours entièrement
 * décomposé montre ses séances à sa place ; un cours composé PARTIEL (une ressource portée par aucune
 * séance) reste d'un bloc, pour que rien de ce qu'il réserve ne disparaisse de la grille
 * (proposition_decomposition_cours.md, D9). La vue compacte montre les cours composés seulement.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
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
import { useGridStore } from '../stores/grid';
import type { Course, Timeslot } from '../types';

const TIMESLOTS = [{ id: 12, day_of_week: 1, minutes_from_midnight: 480 }];
const course = (id: number, extra: Record<string, unknown> = {}) => ({
  id, timeslot_id: 12, parent_id: null, week_type: 'W', duration_minutes: 60,
  teacher_ids: [], division_ids: [1], non_teaching_staff_ids: [], group_ids: [], class_part_ids: [], classroom_requirement_ids: [],
  ...extra,
});
const COURSES = [
  course(10, { is_composed: true, decomposition_status: 'PARTIALLY_VENTILATED' }),
  course(11, { parent_id: 10 }),
  course(20, { is_composed: true, decomposition_status: 'FULLY_VENTILATED' }),
  course(21, { parent_id: 20 }),
  course(22, { parent_id: 20 }),
  course(30),
];

const CardStub = { name: 'CourseCard', props: ['course'], template: '<div class="card" :data-id="course.id" />' };
const GridStub = {
  name: 'GridContainer',
  template: `<div><div class="cell" data-cell="1-8"><slot name="cell-content" :day="1" :time="8" /></div></div>`,
};

function shown(): number[] {
  const w = mount(TimetableGrid, {
    props: {
      courses: COURSES as unknown as Course[], timeslots: TIMESLOTS as unknown as Timeslot[], teachers: [], nonTeachingStaffs: [], divisions: [], classrooms: [],
      selectedTeacherIds: [], selectedNonTeachingStaffIds: [], selectedDivisionIds: [], selectedClassroomIds: [],
      loading: false, layoutMode: 'merged',
    },
    global: { stubs: { GridContainer: GridStub, Sidebar: true, CourseCard: CardStub, HeatmapTooltip: true, BaseTooltip: true, BaseButton: true, BaseIcon: true } },
  });
  return w.findAll('.card').map(c => Number(c.attributes('data-id'))).sort((a, b) => a - b);
}

beforeEach(() => {
  setActivePinia(createPinia());
  useDataStore().setTimeslots(TIMESLOTS as unknown as Timeslot[]);
});

describe('Cours composés en vue détaillée', () => {
  it('le cours entièrement décomposé cède la place à ses séances, le cours partiel reste d\'un bloc', () => {
    useGridStore().isDetailedView = true;
    expect(shown()).toEqual([10, 21, 22, 30]);
  });

  it('la vue compacte montre les cours composés, jamais leurs séances', () => {
    useGridStore().isDetailedView = false;
    expect(shown()).toEqual([10, 20, 30]);
  });
});
