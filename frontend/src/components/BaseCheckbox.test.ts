/** Case à cocher des booléens (audit § 3.6) et résumé JSON avec détail au clavier (RGAA 10.13). */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import BaseCheckbox from './BaseCheckbox.vue';
import JsonSummaryField from './JsonSummaryField.vue';

describe('BaseCheckbox', () => {
  it('est une case native reliée au contrat d\'accessibilité', async () => {
    const w = mount(BaseCheckbox, { props: { modelValue: true, inputId: 'f-actif', describedBy: 'aide' } });
    const input = w.find('input');
    expect(input.attributes('type')).toBe('checkbox');
    expect(input.attributes('role')).toBeUndefined();
    expect(input.attributes('id')).toBe('f-actif');
    expect(input.attributes('aria-describedby')).toBe('aide');
    expect((input.element as HTMLInputElement).checked).toBe(true);
    (input.element as HTMLInputElement).checked = false;
    await input.trigger('change');
    expect(w.emitted('update:modelValue')?.[0]).toEqual([false]);
  });

  it('est nommée par ariaLabel hors formulaire et indéterminée en édition groupée divergente', () => {
    const w = mount(BaseCheckbox, { props: { modelValue: false, ariaLabel: 'Actif', isDivergent: true } });
    const input = w.find('input').element as HTMLInputElement;
    expect(input.getAttribute('aria-label')).toBe('Actif');
    expect(input.indeterminate).toBe(true);
  });
});

describe('JsonSummaryField', () => {
  it('résume et expose le détail par un bouton nommé', async () => {
    const w = mount(JsonSummaryField, {
      props: { value: { rooms: [1], teachers: [2] }, label: 'Ressources' },
      global: { stubs: { BaseModal: { props: ['modelValue'], template: '<div v-if="modelValue" class="detail"><slot /></div>' } } },
    });
    expect(w.text()).toContain('2 type(s) de ressource');
    const button = w.find('button.json-summary-btn');
    expect(button.attributes('aria-label')).toBe('Voir le détail : Ressources');
    await button.trigger('click');
    expect(w.find('.detail pre').text()).toContain('"teachers"');
  });

  it('affiche un tiret sans valeur', () => {
    const w = mount(JsonSummaryField, { props: { value: {} } });
    expect(w.text()).toBe('—');
    expect(w.find('button').exists()).toBe(false);
  });
});
