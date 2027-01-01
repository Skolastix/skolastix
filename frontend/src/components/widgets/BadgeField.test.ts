/**
 * Pastille colorée (`widget: "badge"`, BadgeField.vue) : le libellé de l'option sur la couleur
 * déclarée pour sa valeur (widgetParams.colors) ; rien pour une valeur vide.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import BadgeField from './BadgeField.vue';

const FIELD = { options: [{ value: 'PARTIALLY_VENTILATED', label: 'Partiel' }, { value: 'FULLY_VENTILATED', label: 'Décomposé' }] };
const PARAMS = { colors: { PARTIALLY_VENTILATED: 'warning', FULLY_VENTILATED: 'success' } };

describe('BadgeField', () => {
  it('affiche le libellé de la valeur, dans sa couleur', () => {
    const w = mount(BadgeField, { props: { modelValue: 'PARTIALLY_VENTILATED', field: FIELD, widgetParams: PARAMS } });
    expect(w.text()).toBe('Partiel');
    expect(w.find('.badge-field').classes()).toContain('badge-field--warning');
  });

  it('une valeur sans couleur déclarée est grisée ; une valeur vide ne montre rien', () => {
    const autre = mount(BadgeField, { props: { modelValue: 'AUTRE', field: FIELD, widgetParams: PARAMS } });
    expect(autre.find('.badge-field').classes()).toContain('badge-field--muted');
    expect(mount(BadgeField, { props: { modelValue: null, field: FIELD, widgetParams: PARAMS } }).find('.badge-field').exists()).toBe(false);
  });
});
