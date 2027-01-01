/**
 * Regroupement par date sur plusieurs niveaux (année > mois > jour, année > semaine…) : un même
 * champ date revient à chaque niveau avec une maille différente, dans l'ordre choisi, comme Odoo.
 */
import { describe, it, expect } from 'vitest';
import { mount, type VueWrapper } from '@vue/test-utils';
import GenericListGroupByPicker from './GenericListGroupByPicker.vue';
import type { GroupByLevel } from '../composables/listData';

const candidateFields = [
  { key: 'name', label: 'Nom', type: 'text' },
  { key: 'create_date', label: 'Créé le', type: 'text', dateTime: true },
];

async function open(modelValue: GroupByLevel[]) {
  const wrapper = mount(GenericListGroupByPicker, {
    props: { modelValue, candidateFields },
    global: { stubs: { teleport: true } },
  });
  await wrapper.find('.groupby-trigger-btn').trigger('click');
  return wrapper;
}

function addableKeys(wrapper: VueWrapper): string[] {
  return wrapper.findAll('.groupby-add-select option').map((o) => o.attributes('value')).filter((value): value is string => Boolean(value));
}

describe('GenericListGroupByPicker — plusieurs niveaux sur un champ date', () => {
  it("propose encore un champ date déjà choisi, plus un champ ordinaire", async () => {
    const wrapper = await open([{ key: 'name' }, { key: 'create_date', granularity: 'year' }]);
    expect(addableKeys(wrapper)).toEqual(['create_date']);
  });

  it('ajoute le mois par défaut, puis la première maille libre', async () => {
    const wrapper = await open([{ key: 'create_date', granularity: 'month' }]);
    await wrapper.find('.groupby-add-select').setValue('create_date');
    await wrapper.find('.groupby-add-btn').trigger('click');
    const emitted = wrapper.emitted<[GroupByLevel[]]>('update:modelValue')!.at(-1)![0];
    expect(emitted).toEqual([
      { key: 'create_date', granularity: 'month' },
      { key: 'create_date', granularity: 'year' },
    ]);
  });

  it("désactive, à chaque niveau, les mailles prises par les autres niveaux du même champ", async () => {
    const wrapper = await open([
      { key: 'create_date', granularity: 'year' },
      { key: 'create_date', granularity: 'week' },
    ]);
    const disabled = (index: number) => wrapper.findAll('.groupby-granularity-select')[index]
      .findAll('option').filter((o) => o.attributes('disabled') !== undefined).map((o) => o.attributes('value'));
    expect(disabled(0)).toEqual(['week']);
    expect(disabled(1)).toEqual(['year']);
  });

  it("ne propose plus le champ quand ses cinq mailles sont prises", async () => {
    const all = (['year', 'quarter', 'month', 'week', 'day'] as const).map(granularity => ({ key: 'create_date', granularity }));
    const wrapper = await open([{ key: 'name' }, ...all]);
    expect(wrapper.find('.groupby-add-select').exists()).toBe(false);
  });
});
