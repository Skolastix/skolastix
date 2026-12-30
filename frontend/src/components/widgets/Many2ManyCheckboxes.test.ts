/**
 * Widget « many2many_checkboxes » (Many2ManyCheckboxes.vue) : une case par choix, limitée par le
 * `domain` du champ ; une valeur cochée hors domaine reste affichée pour pouvoir la retirer.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import Many2ManyCheckboxes from './Many2ManyCheckboxes.vue';

const nameSearch = vi.fn<(resource: string, options: unknown) => Promise<[number, string][]>>(async () => [[1, 'S1'], [2, 'S2']]);
vi.mock('../../services/relatedRecords', () => ({
  nameSearch: (resource: string, options: unknown) => nameSearch(resource, options),
  requestRelatedRecords: vi.fn(),
  relatedRecord: () => undefined,
}));

const periods = [
  { value: 1, label: 'S1', rawData: { id: 1, period_type_id: 2 } },
  { value: 2, label: 'S2', rawData: { id: 2, period_type_id: 2 } },
  { value: 3, label: 'T1', rawData: { id: 3, period_type_id: 1 } },
];
const domain = [['period_type_id', '=', { expr: 'model.period_type_id' }]];

describe('Many2ManyCheckboxes', () => {
  it('propose une case par option du domaine, cochée selon la valeur', () => {
    const w = mount(Many2ManyCheckboxes, { props: { modelValue: [2], field: { options: periods }, widgetParams: { domain }, parentRecord: { period_type_id: 2 } } });
    expect(w.findAll('label').map(l => l.text())).toEqual(['S1', 'S2']);
    expect(w.findAll('input').map(i => (i.element as HTMLInputElement).checked)).toEqual([false, true]);
  });

  it('coche et décoche en émettant la liste des identifiants', async () => {
    const w = mount(Many2ManyCheckboxes, { props: { modelValue: [2], field: { options: periods } } });
    await w.findAll('input')[0].setValue(true);
    expect(w.emitted('update:modelValue')![0]).toEqual([[2, 1]]);
    await w.findAll('input')[1].setValue(false);
    expect(w.emitted('update:modelValue')![1]).toEqual([[]]);
  });

  it('garde une valeur cochée hors domaine, et dit quand rien ne peut être choisi', () => {
    const w = mount(Many2ManyCheckboxes, { props: { modelValue: [3], field: { options: periods }, widgetParams: { domain }, parentRecord: { period_type_id: 2 } } });
    expect(w.findAll('label').map(l => l.text())).toEqual(['S1', 'S2', 'T1']);
    const empty = mount(Many2ManyCheckboxes, { props: { modelValue: [], field: { options: periods }, widgetParams: { domain }, parentRecord: {} } });
    expect(empty.text()).toContain('Aucun choix possible.');
  });

  it('respecte la lecture seule', () => {
    const w = mount(Many2ManyCheckboxes, { props: { modelValue: [], field: { options: periods }, disabled: true } });
    expect(w.findAll('input').every(i => (i.element as HTMLInputElement).disabled)).toBe(true);
  });
});

describe('Many2ManyCheckboxes — choix cherchés au serveur (audit FRONT-1)', () => {
  it('sans options fournies : name_search avec le domaine résolu, relu quand il change ; valeur hors choix gardée', async () => {
    const w = mount(Many2ManyCheckboxes, {
      props: {
        modelValue: [2, 9],
        field: { key: 'period_ids', resource: 'periods' },
        widgetParams: { domain },
        parentRecord: { period_type_id: 2, relation_names: { period_ids: [[9, 'Ancienne période']] } },
      },
    });
    await flushPromises();
    expect(nameSearch).toHaveBeenLastCalledWith('periods', { domain: [['period_type_id', '=', 2]], limit: 200 });
    expect(w.findAll('label').map(l => l.text())).toEqual(['S1', 'S2', 'Ancienne période']);
    await w.setProps({ parentRecord: { period_type_id: 1 } });
    await flushPromises();
    expect(nameSearch).toHaveBeenLastCalledWith('periods', { domain: [['period_type_id', '=', 1]], limit: 200 });
  });
});
