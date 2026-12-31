/**
 * Barre des périodes (`widget: "period_bar"`, PeriodBarField.vue) : un segment par période du type du
 * cours, dans l'ordre chronologique, sa largeur selon ses dates ; un clic allume ou éteint la période.
 */
import { describe, it, expect, vi } from 'vitest';
import { computed } from 'vue';
import { mount } from '@vue/test-utils';

vi.mock('../../composables/useGenericCache', () => ({
  useGenericCache: () => ({ items: computed(() => [
    { id: 2, name: 'Semestre 2', period_type_id: 1, start_date: '2027-02-01', end_date: '2027-07-04' },
    { id: 1, name: 'Semestre 1', period_type_id: 1, start_date: '2026-09-01', end_date: '2027-01-31' },
    { id: 9, name: 'Trimestre 1', period_type_id: 2, start_date: '2026-09-01', end_date: '2026-11-30' },
  ]) }),
}));

import PeriodBarField from './PeriodBarField.vue';

describe('PeriodBarField', () => {
  it('montre les périodes du type du cours, dans l\'ordre, larges selon leurs dates', () => {
    const w = mount(PeriodBarField, { props: { modelValue: [1], parentRecord: { period_type_id: 1 }, widgetParams: { periodTypeField: 'period_type_id' } } });
    const segments = w.findAll('.period-bar-segment');
    expect(segments.map(s => s.find('.period-bar-name').text())).toEqual(['Semestre 1', 'Semestre 2']);
    expect(segments[0].classes()).toContain('is-on');
    expect(segments[1].classes()).not.toContain('is-on');
    expect(Number(segments[1].attributes('style')!.match(/flex-grow: (\d+)/)![1])).toBeGreaterThan(100);
  });

  it('un clic allume ou éteint une période', async () => {
    const w = mount(PeriodBarField, { props: { modelValue: [1], widgetParams: { periodTypeId: 1 } } });
    await w.findAll('input[type=checkbox]')[1].trigger('change');
    expect(w.emitted('update:modelValue')![0][0]).toEqual([1, 2]);
    await w.findAll('input[type=checkbox]')[0].trigger('change');
    expect(w.emitted('update:modelValue')![1][0]).toEqual([]);
  });

  it('sans type de période sur la fiche : toutes les périodes', () => {
    const w = mount(PeriodBarField, { props: { modelValue: [], parentRecord: { period_type_id: null }, widgetParams: { periodTypeField: 'period_type_id', emptyText: 'Rien.' } } });
    // Aucun type : toutes les périodes sont proposées.
    expect(w.findAll('.period-bar-segment')).toHaveLength(3);
  });
});
