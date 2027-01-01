/**
 * Fiche T : « Élèves détachés », ressource du cours comme les autres (spec.md, « Élèves détachés ») —
 * sa ligne quand elle est renseignée, ses options libellées avec la classe de l'élève, et une
 * modification envoyée comme `detached_student_ids` (le serveur la traduit en lignes).
 */
import { describe, it, expect, vi } from 'vitest';
import { computed } from 'vue';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

const updateGenericItem = vi.fn(async (_r: string, id: number, vals: Record<string, unknown>) => ({ id, ...vals }));
vi.mock('../../../services/api', () => ({ updateGenericItem: (...args: unknown[]) => updateGenericItem(...(args as [string, number, Record<string, unknown>])) }));
// Droits sur les cours (pied de la fiche) : tout permis, sans appel au serveur.
vi.mock('../../../services/access', () => ({
  FULL_ACCESS: { read: true, write: true, create: true, unlink: true },
  fetchResourceAccess: async () => ({ read: true, write: true, create: true, unlink: true }),
}));
vi.mock('../../../composables/useGenericCache', () => ({
  useGenericCache: () => ({ items: computed(() => [
    { id: 5, display_name: 'Paul Martin', division_id: 2 },
    { id: 6, display_name: 'Léa Petit', division_id: 2 },
  ]) }),
  genericCacheKey: (name: string) => [name],
}));

import CoursePopin from './CoursePopin.vue';
import type { Course, Division } from '../types';

const COURSE = {
  id: 1, subject_id: null, duration_minutes: 60, week_type: 'W', teacher_ids: [], division_ids: [], group_ids: [],
  class_part_ids: [], non_teaching_staff_ids: [], material_ids: [], detached_student_ids: [5],
} as unknown as Course;

function monter(course: Course = COURSE) {
  setActivePinia(createPinia());
  return mount(CoursePopin, {
    props: {
      show: true, courses: [course], teachers: [], nonTeachingStaffs: [], divisions: [{ id: 2, display_name: '4e B', name: '4e B', school_id: 1 }] as Division[],
      classrooms: [], timeslots: [], groups: [], classParts: [], materials: [], periods: [], subjects: [],
    },
    global: { stubs: { SearchableMultiSelect: { name: 'SearchableMultiSelect', props: ['modelValue', 'options', 'ariaLabel'], template: '<div class="msel" :data-label="ariaLabel"></div>' }, SearchableSelect: true, OwnedRelationField: true, ConsolidatedChip: true, BaseIcon: true } },
    attachTo: document.body,
  });
}

const detachedSelect = (w: VueWrapper) => w.findAllComponents({ name: 'SearchableMultiSelect' }).find((c) => c.props('ariaLabel') === 'Élèves détachés');

describe('CoursePopin — élèves détachés', () => {
  it('montre la ligne avec ses élèves, libellés avec leur classe', async () => {
    const w = monter();
    await flushPromises();
    const select = detachedSelect(w);
    expect(select).toBeTruthy();
    expect(select!.props('modelValue')).toEqual([5]);
    expect(select!.props('options')).toEqual([{ value: 5, label: 'Paul Martin (4e B)' }, { value: 6, label: 'Léa Petit (4e B)' }]);
    w.unmount();
  });

  it('envoie la nouvelle liste au serveur', async () => {
    const w = monter();
    await flushPromises();
    detachedSelect(w)!.vm.$emit('update:modelValue', [5, 6]);
    await flushPromises();
    expect(updateGenericItem).toHaveBeenCalledWith('courses', 1, { detached_student_ids: [5, 6] });
    w.unmount();
  });

  it('sans élève détaché, la ligne est cachée derrière « Ajouter : élèves détachés »', async () => {
    const w = monter({ ...COURSE, detached_student_ids: [] });
    await flushPromises();
    expect(detachedSelect(w)).toBeUndefined();
    expect(w.text()).toContain('élèves détachés');
    w.unmount();
  });
});
