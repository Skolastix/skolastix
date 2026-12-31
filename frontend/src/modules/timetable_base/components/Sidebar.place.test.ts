/**
 * Volet des cours à placer : « Placer les N » (specs/archive/proposition_visualiseur_evolutions.md § 2) vise
 * les cours du volet sélectionnés, sinon tous les cours du volet ; un cours placé sélectionné sur
 * la grille ne compte pas.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import Sidebar from './Sidebar.vue';
import type { Course } from '../types';

const course = (id: number, timeslot_id: number | null = null) => ({
  id, timeslot_id, parent_id: null, duration_minutes: 60, teacher_ids: [], division_ids: [],
});
const COURSES = [course(1), course(2), course(3), course(4, 10)];

function monter(selectedCourseIds: number[] = [], canPlace = true) {
  setActivePinia(createPinia());
  return mount(Sidebar, {
    props: { courses: COURSES as unknown as Course[], teachers: [], divisions: [], selectedCourseIds, canPlace },
    global: { stubs: { CourseCard: true, BaseIcon: true } },
  });
}

describe('Sidebar — « Placer les N »', () => {
  it('sans sélection, vise tous les cours du volet', async () => {
    const w = monter();
    expect(w.find('.sidebar-place-btn').text()).toContain('Placer les 3');
    await w.find('.sidebar-place-btn').trigger('click');
    expect(w.emitted('place')).toEqual([[[1, 2, 3]]]);
  });

  it('vise les cours du volet sélectionnés, pas un cours placé sélectionné', async () => {
    const w = monter([2, 4]);
    expect(w.find('.sidebar-place-btn').text()).toContain('Placer les 1');
    await w.find('.sidebar-place-btn').trigger('click');
    expect(w.emitted('place')).toEqual([[[2]]]);
  });

  it('sans module de placement, pas de bouton', () => {
    expect(monter([], false).find('.sidebar-place-btn').exists()).toBe(false);
  });
});
