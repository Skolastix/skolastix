/**
 * Carte de cours : pastille « à décomposer » sur un cours composé partiel, dont l'infobulle nomme ce
 * qu'aucune séance ne porte (proposition_decomposition_cours.md, P5-3). Pas de pastille sur un cours
 * entièrement décomposé ni sur un cours simple.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import CourseCard from './CourseCard.vue';
import { useDataStore } from '../stores/data';

const base = { id: 4, subject_id: null, duration_minutes: 60, week_type: 'W', timeslot_id: 3, is_pinned: false };

function monter(course: Record<string, unknown>) {
  setActivePinia(createPinia());
  useDataStore().teachers = [{ id: 5, display_name: 'S. LEROY' }] as never;
  return mount(CourseCard, { props: { course: { ...base, ...course } as never, isPlaced: true, height: '100px' }, global: { stubs: { BaseIcon: true } } });
}

describe('CourseCard — à décomposer', () => {
  it('cours composé partiel : pastille, infobulle avec les ressources portées par aucune séance', () => {
    const w = monter({ is_composed: true, children_ids: [7, 8], decomposition_status: 'PARTIALLY_VENTILATED', underventilated_resource_ids: { teacher_ids: [5] } });
    const badge = w.find('.decompose-badge');
    expect(badge.text()).toBe('à décomposer');
    expect(badge.attributes('title')).toContain('S. LEROY');
  });

  it('pas de pastille sur un cours entièrement décomposé ni sur un cours simple', () => {
    expect(monter({ is_composed: true, children_ids: [7], decomposition_status: 'FULLY_VENTILATED' }).find('.decompose-badge').exists()).toBe(false);
    expect(monter({}).find('.decompose-badge').exists()).toBe(false);
  });

  it('cours simple à plusieurs professeurs « Non décomposé » (D7) : pastille rouge', () => {
    const badge = monter({ teacher_ids: [1, 2], decomposition_status: 'UNVENTILATED' }).find('.decompose-badge');
    expect(badge.exists()).toBe(true);
    expect(badge.classes()).toContain('is-simple');
  });
});
