/**
 * Création rapide après une plage dessinée (specs/archive/proposition_visualiseur_evolutions.md § 6) :
 * titre avec la plage, valeurs proposées reprises, semaine modifiable, « Créer et placer » et
 * « Plus d'options… » rendent les valeurs choisies.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import QuickCourseDialog from './QuickCourseDialog.vue';
import type { Timeslot } from '../types';

const CREATION = {
  timeslotId: 5, durationMinutes: 120,
  defaults: { subject_id: null, division_ids: [1], teacher_ids: [], week_type: 'W' as const },
};

function monter() {
  return mount(QuickCourseDialog, {
    props: {
      creation: CREATION, timeslots: [{ id: 5, day_of_week: 1, minutes_from_midnight: 600 }] as unknown as Timeslot[],
      subjects: [{ id: 3, name: 'Technologie' }], divisions: [{ id: 1, display_name: '6A' }], teachers: [],
    },
    global: { stubs: {
      BaseModal: { props: ['modelValue', 'title'], template: '<div><h2>{{ title }}</h2><slot /><footer><slot name="footer" /></footer></div>' },
      SearchableSelect: { name: 'SearchableSelect', props: ['modelValue'], emits: ['update:modelValue'], template: '<div class="ss"></div>' },
      SearchableMultiSelect: { name: 'SearchableMultiSelect', props: ['modelValue'], template: '<div class="sms"></div>' },
    } },
  });
}

describe('QuickCourseDialog', () => {
  it('reprend la plage et les valeurs proposées, puis rend les valeurs choisies', async () => {
    const w = monter();
    expect(w.find('h2').text()).toContain('10h00 – 12h00');
    expect(w.findComponent({ name: 'SearchableMultiSelect' }).props('modelValue')).toEqual([1]);
    w.findComponent({ name: 'SearchableSelect' }).vm.$emit('update:modelValue', 3);
    await w.findAll('.qc-segment button')[1].trigger('click');
    await w.findAll('footer button').find(b => b.text().includes('Créer et placer'))!.trigger('click');
    expect(w.emitted('create')![0][0]).toMatchObject({ subject_id: 3, division_ids: [1], week_type: 'A' });
  });

  it('« Plus d\'options… » rend aussi les valeurs, pour la fiche complète', async () => {
    const w = monter();
    await w.find('.qc-more').trigger('click');
    expect(w.emitted('more')![0][0]).toMatchObject({ division_ids: [1], week_type: 'W' });
  });
});
