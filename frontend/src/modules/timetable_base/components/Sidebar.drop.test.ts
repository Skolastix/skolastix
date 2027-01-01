/**
 * Volet des cours à placer, zone de dépose (specs/archive/proposition_visualiseur_evolutions.md § 9) : un
 * cours posé lâché sur le volet est retiré de la grille ; un cours verrouillé est refusé, et la zone
 * le dit ; un cours qui vient du volet n'en fait pas une zone de dépose.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import Sidebar from './Sidebar.vue';
import type { Course } from '../types';

const course = (id: number, timeslot_id: number | null, is_pinned = false) => ({
  id, timeslot_id, is_pinned, parent_id: null, duration_minutes: 60, teacher_ids: [], division_ids: [],
});

function monter(draggedCourse: ReturnType<typeof course>) {
  setActivePinia(createPinia());
  return mount(Sidebar, {
    props: { courses: [course(1, null)] as unknown as Course[], teachers: [], divisions: [], draggedCourse: draggedCourse as unknown as Course },
    global: { stubs: { CourseCard: true, BaseIcon: true } },
  });
}

describe('Sidebar — retrait par glisser vers le volet', () => {
  it('un cours posé : la zone s\'éclaire, et le dépôt demande son retrait', async () => {
    const w = monter(course(7, 12));
    await w.find('aside').trigger('dragenter');
    expect(w.find('aside').classes()).toContain('is-drop-target');
    expect(w.find('.panel-drop-message').text()).toContain('retirer de la grille');
    await w.find('aside').trigger('drop');
    expect(w.emitted('unassign')).toEqual([[7]]);
    expect(w.find('aside').classes()).not.toContain('is-drop-target');
  });

  it('un cours verrouillé : refusé, la zone le dit, rien n\'est demandé', async () => {
    const w = monter(course(7, 12, true));
    await w.find('aside').trigger('dragenter');
    expect(w.find('aside').classes()).toContain('is-drop-refused');
    expect(w.find('.panel-drop-message').text()).toContain('verrouillé');
    await w.find('aside').trigger('drop');
    expect(w.emitted('unassign')).toBeUndefined();
  });

  it('un cours qui vient du volet ne fait pas du volet une zone de dépose', async () => {
    const w = monter(course(1, null));
    await w.find('aside').trigger('dragenter');
    expect(w.find('.panel-drop-message').exists()).toBe(false);
    await w.find('aside').trigger('drop');
    expect(w.emitted('unassign')).toBeUndefined();
  });
});
