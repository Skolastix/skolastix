/**
 * Fenêtre de conflit au dépôt (specs/archive/proposition_visualiseur_evolutions.md § 3) : liste des cours
 * gênants, « Retirer N cours et placer » (inactif si un cours épinglé gêne), case « Replacer
 * automatiquement » cochée par défaut, « Échanger » seulement pour un seul cours de même durée.
 */
import { describe, it, expect } from 'vitest';
import { mount, type VueWrapper } from '@vue/test-utils';
import PlacementConflictDialog from './PlacementConflictDialog.vue';
import type { PlacementConflict } from '../api';
import type { Course, Timeslot } from '../types';

const COURSES = [{ id: 1, display_name: 'Maths 6A', duration_minutes: 60 }] as unknown as Course[];
const TIMESLOTS = [{ id: 3, day_of_week: 0, minutes_from_midnight: 540 }] as unknown as Timeslot[];
const blocker = (id: number, extra: Partial<PlacementConflict> = {}): PlacementConflict => ({
  course_id: id, name: `Cours ${id}`, pinned: false, timeslot_id: 3, week_type: 'W', duration_minutes: 60,
  resources: [{ type: 'division', id: 7, name: '6A' }], ...extra,
});

function monter(conflicts: PlacementConflict[], canReplace = true) {
  return mount(PlacementConflictDialog, {
    props: { conflict: { courseId: 1, timeslotId: 3, conflicts }, courses: COURSES, timeslots: TIMESLOTS, canReplace },
    global: { stubs: { BaseModal: { props: ['modelValue', 'title'], template: '<div><slot /><footer><slot name="footer" /></footer></div>' }, BaseIcon: true } },
  });
}
const button = (w: VueWrapper, text: string) => w.findAll('footer button').find((b) => b.text().includes(text));

describe('PlacementConflictDialog', () => {
  it('liste les cours gênants et retire-place avec replacement automatique par défaut', async () => {
    const w = monter([blocker(2), blocker(10, { resources: [{ type: 'teacher', id: 9, name: 'Prof Teacher_9' }] })]);
    expect(w.findAll('.conflict-row')).toHaveLength(2);
    expect(w.text()).toContain('Prof Teacher_9');
    expect(button(w, 'Échanger')).toBeUndefined();
    await button(w, 'Retirer 2 cours et placer')!.trigger('click');
    expect(w.emitted('displace')).toEqual([[true]]);
  });

  it('un seul cours de même durée : « Échanger » est proposé', async () => {
    const w = monter([blocker(2)]);
    await button(w, 'Échanger')!.trigger('click');
    expect(w.emitted('swap')).toHaveLength(1);
  });

  it('un cours épinglé gêne : « Retirer et placer » est inactif, pas d\'échange', () => {
    const w = monter([blocker(2, { pinned: true })]);
    expect(button(w, 'Retirer 1 cours et placer')!.attributes('disabled')).toBeDefined();
    expect(button(w, 'Échanger')).toBeUndefined();
  });

  it('sans module de placement, pas de case « Replacer automatiquement »', async () => {
    const w = monter([blocker(2), blocker(10)], false);
    expect(w.find('.conflict-option').exists()).toBe(false);
    await button(w, 'Retirer 2 cours et placer')!.trigger('click');
    expect(w.emitted('displace')).toEqual([[false]]);
  });
});
