/**
 * Fiche T en brouillon (assistant « Décomposer le cours », proposition_decomposition_cours.md P3) :
 * chaque changement est émis (`patch`) au lieu d'être écrit au serveur, sans pied d'actions ; posée
 * à sa place (`docked`) ; en lecture seule (`readOnly`), rien n'est émis ni fermable.
 */
import { describe, it, expect, vi } from 'vitest';
import { computed } from 'vue';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

const updateGenericItem = vi.fn();
vi.mock('../../../services/api', () => ({ updateGenericItem: (...args: unknown[]) => updateGenericItem(...args) }));
vi.mock('../../../services/access', () => ({
  FULL_ACCESS: { read: true, write: true, create: true, unlink: true },
  fetchResourceAccess: async () => ({ read: true, write: true, create: true, unlink: true }),
}));
vi.mock('../../../composables/useGenericCache', () => ({
  useGenericCache: () => ({ items: computed(() => []) }),
  genericCacheKey: (name: string) => [name],
}));

import CoursePopin from './CoursePopin.vue';
import type { Course } from '../types';

const SEANCE = {
  id: -1, subject_id: null, duration_minutes: 60, week_type: 'W', timeslot_id: null, teacher_ids: [3], division_ids: [], group_ids: [],
  class_part_ids: [], non_teaching_staff_ids: [], material_ids: [], detached_student_ids: [], children_ids: [], is_pinned: false,
  classroom_requirement_ids: [{ classroom_id: 4, quantity: 1 }],
} as unknown as Course;

function monter(props: Record<string, unknown>) {
  setActivePinia(createPinia());
  return mount(CoursePopin, {
    props: {
      show: true, courses: [SEANCE], teachers: [], nonTeachingStaffs: [], divisions: [], classrooms: [], timeslots: [], groups: [],
      classParts: [], materials: [], periods: [], subjects: [], ...props,
    },
    global: { stubs: { SearchableMultiSelect: { name: 'SearchableMultiSelect', props: ['modelValue', 'disabled', 'dragType', 'ariaLabel'], emits: ['update:modelValue'], template: '<div class="sms" />' }, SearchableSelect: true, OwnedRelationField: true, ConsolidatedChip: true, BaseIcon: true } },
    attachTo: document.body,
  });
}

describe('CoursePopin — brouillon', () => {
  it('émet les changements au lieu de les écrire, sans pied d\'actions, posée à sa place', async () => {
    const w = monter({ draft: true, docked: true });
    await flushPromises();
    const enseignants = w.findAllComponents({ name: 'SearchableMultiSelect' }).find(c => c.props('ariaLabel') === 'Enseignants')!;
    enseignants.vm.$emit('update:modelValue', [3, 8]);
    await flushPromises();
    expect(w.emitted('patch')).toEqual([['teacher_ids', [3, 8]]]);
    expect(updateGenericItem).not.toHaveBeenCalled();
    expect(w.find('.popin-footer').exists()).toBe(false);
    expect(w.find('.course-popin-container').classes()).toContain('is-docked');
    // Salles d'une séance : une simple liste, émise en besoins de salle.
    const salles = w.findAllComponents({ name: 'SearchableMultiSelect' }).find(c => c.props('ariaLabel') === 'Salles')!;
    expect(salles.props('modelValue')).toEqual([4]);
    salles.vm.$emit('update:modelValue', [4, 9]);
    expect(w.emitted('patch')![1]).toEqual(['classroom_requirement_ids', [{ classroom_id: 4, quantity: 1 }, { classroom_id: 9, quantity: 1 }]]);
    w.unmount();
  });

  it('en lecture seule : champs désactivés, rien n\'est émis, pas de bouton Fermer', async () => {
    const w = monter({ draft: true, docked: true, readOnly: true });
    await flushPromises();
    const enseignants = w.findAllComponents({ name: 'SearchableMultiSelect' }).find(c => c.props('ariaLabel') === 'Enseignants')!;
    expect(enseignants.props('disabled')).toBe(true);
    enseignants.vm.$emit('update:modelValue', [3, 8]);
    await flushPromises();
    expect(w.emitted('patch')).toBeUndefined();
    expect(w.find('.btn-close').exists()).toBe(false);
    w.unmount();
  });
});
