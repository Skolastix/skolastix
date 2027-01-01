/**
 * Fiche T : pied d'actions (specs/archive/proposition_visualiseur_evolutions.md § 1) — « Ouvrir la fiche »
 * (Ctrl+clic : nouvel onglet), « Dupliquer », la corbeille et, en sélection multiple, « Placer les N »
 * quand un module fournit le placement. Chaque bouton suit les droits sur les cours.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { computed } from 'vue';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

let access = { read: true, write: true, create: true, unlink: true };
vi.mock('../../../services/api', () => ({ updateGenericItem: vi.fn() }));
vi.mock('../../../services/access', () => ({
  FULL_ACCESS: { read: true, write: true, create: true, unlink: true },
  fetchResourceAccess: async () => access,
}));
vi.mock('../../../composables/useGenericCache', () => ({
  useGenericCache: () => ({ items: computed(() => []) }),
  genericCacheKey: (name: string) => [name],
}));

import CoursePopin from './CoursePopin.vue';
import type { Course } from '../types';

const course = (id: number, extra: Record<string, unknown> = {}) => ({
  id, subject_id: null, duration_minutes: 60, week_type: 'W', timeslot_id: 3, teacher_ids: [], division_ids: [], group_ids: [],
  class_part_ids: [], non_teaching_staff_ids: [], material_ids: [], detached_student_ids: [], ...extra,
}) as unknown as Course;

function monter(courses: Course[], canPlace = true) {
  setActivePinia(createPinia());
  return mount(CoursePopin, {
    props: {
      show: true, courses, teachers: [], nonTeachingStaffs: [], divisions: [], classrooms: [], timeslots: [], groups: [],
      classParts: [], materials: [], periods: [], subjects: [], canPlace,
    },
    global: { stubs: { SearchableMultiSelect: true, SearchableSelect: true, OwnedRelationField: true, ConsolidatedChip: true, BaseIcon: true } },
    attachTo: document.body,
  });
}

const footerButton = (w: VueWrapper, text: string) => w.findAll('.popin-footer button').find((b) => b.text().includes(text));

describe('CoursePopin — pied d\'actions', () => {
  beforeEach(() => { access = { read: true, write: true, create: true, unlink: true }; });

  it('un cours : ouvrir (en fenêtre ou, avec Ctrl, dans un nouvel onglet), dupliquer, supprimer', async () => {
    const w = monter([course(7)]);
    await flushPromises();
    await footerButton(w, 'Ouvrir la fiche')!.trigger('click');
    await footerButton(w, 'Ouvrir la fiche')!.trigger('click', { ctrlKey: true });
    expect(w.emitted('open-form')).toEqual([[7, false], [7, true]]);
    await footerButton(w, 'Dupliquer')!.trigger('click');
    expect(w.emitted('duplicate')).toEqual([[[7]]]);
    await w.find('.popin-footer .is-danger').trigger('click');
    expect(w.emitted('delete')).toEqual([[[7]]]);
    expect(footerButton(w, 'Placer')).toBeUndefined();
    w.unmount();
  });

  it('plusieurs cours : « Placer les N », sans « Ouvrir la fiche »', async () => {
    const w = monter([course(7), course(8)]);
    await flushPromises();
    expect(footerButton(w, 'Ouvrir la fiche')).toBeUndefined();
    await footerButton(w, 'Placer les 2')!.trigger('click');
    expect(w.emitted('place')).toEqual([[[7, 8]]]);
    w.unmount();
  });

  it('sans module de placement, pas de « Placer les N »', async () => {
    const w = monter([course(7), course(8)], false);
    await flushPromises();
    expect(footerButton(w, 'Placer')).toBeUndefined();
    w.unmount();
  });

  it('sans droit de création ni de suppression : ni « Dupliquer » ni corbeille', async () => {
    access = { read: true, write: true, create: false, unlink: false };
    const w = monter([course(7)]);
    await flushPromises();
    expect(footerButton(w, 'Dupliquer')).toBeUndefined();
    expect(w.find('.popin-footer .is-danger').exists()).toBe(false);
    w.unmount();
  });
  it('une paire de cours A et B au même créneau : « Inverser A et B »', async () => {
    const w = monter([course(7, { week_type: 'A' }), course(8, { week_type: 'B' })]);
    await flushPromises();
    await footerButton(w, 'Inverser A et B')!.trigger('click');
    expect(w.emitted('swap-weeks')).toEqual([[[7, 8]]]);
    w.unmount();
  });

  it('pas d\'inversion si les semaines ne forment pas une paire ou si un cours est verrouillé', async () => {
    const w1 = monter([course(7, { week_type: 'A' }), course(8, { week_type: 'A' })]);
    const w2 = monter([course(7, { week_type: 'A' }), course(8, { week_type: 'B', is_pinned: true })]);
    await flushPromises();
    expect(footerButton(w1, 'Inverser')).toBeUndefined();
    expect(footerButton(w2, 'Inverser')).toBeUndefined();
    w1.unmount(); w2.unmount();
  });

  it('« Décomposer… » : cours composé partiel, placé ou non, et cours simple « Non décomposé » ; absent sinon', async () => {
    const partiel = course(9, { timeslot_id: null, is_composed: true, children_ids: [10, 11], decomposition_status: 'PARTIALLY_VENTILATED' });
    const w = monter([partiel]);
    await flushPromises();
    await footerButton(w, 'Décomposer')!.trigger('click');
    expect(w.emitted('decompose')).toEqual([[9]]);
    w.unmount();
    // Placé : décomposable aussi (D5).
    const place = monter([{ ...partiel, timeslot_id: 3 }]);
    await flushPromises();
    expect(footerButton(place, 'Décomposer')).toBeDefined();
    place.unmount();
    // Cours simple à plusieurs professeurs, sans co-enseignement (D7).
    const simple = monter([course(12, { teacher_ids: [1, 2], decomposition_status: 'UNVENTILATED' })]);
    await flushPromises();
    expect(footerButton(simple, 'Décomposer')).toBeDefined();
    simple.unmount();
    const fini = monter([{ ...partiel, decomposition_status: 'FULLY_VENTILATED' }]);
    await flushPromises();
    expect(footerButton(fini, 'Décomposer')).toBeUndefined();
    fini.unmount();
  });
});
