/**
 * Widget « heure » borné (ClockTimeField.vue, audit § 3.7) : une heure hors bornes n'est plus
 * ramenée dans la plage. Elle est émise telle quelle et le champ passe en erreur, avec un message
 * court relié par aria-describedby — c'est le serveur qui refuse l'enregistrement.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import ClockTimeField from './ClockTimeField.vue';

const ROW = { start_min: 466, start_max: 494 };
const PARAMS = { minField: 'start_min', maxField: 'start_max' };

// jsdom vide un <input type="time"> dont la valeur sort de min/max (un navigateur, lui, la garde
// et marque le champ :invalid) : on retire ces attributs avant de simuler la saisie.
function saisir(w: ReturnType<typeof monter>, value: string) {
  const input = w.find('input');
  input.element.removeAttribute('min');
  input.element.removeAttribute('max');
  return input.setValue(value).then(() => input.trigger('change'));
}

function monter(props: Partial<InstanceType<typeof ClockTimeField>['$props']> = {}) {
  return mount(ClockTimeField, {
    props: { modelValue: 480, widgetParams: PARAMS, parentRecord: ROW, ...props },
  });
}

describe('ClockTimeField — bornes', () => {
  it('émet une heure au-delà de la borne haute sans la corriger', async () => {
    const w = monter();
    await saisir(w, '19:00');
    expect(w.emitted('update:modelValue')?.at(-1)).toEqual([19 * 60]);
  });

  it('émet une heure en deçà de la borne basse sans la corriger', async () => {
    const w = monter();
    await saisir(w, '07:00');
    expect(w.emitted('update:modelValue')?.at(-1)).toEqual([7 * 60]);
  });

  it('signale une heure trop tardive : aria-invalid et message relié', () => {
    const w = monter({ modelValue: 500, describedBy: 'aide-1' });
    const input = w.find('input');
    expect(input.attributes('aria-invalid')).toBe('true');
    const error = w.find('.clock-time-error');
    expect(error.exists()).toBe(true);
    expect(error.text()).toContain('dépasse');
    expect(error.text()).toContain('08h14');
    const ids = (input.attributes('aria-describedby') || '').split(' ');
    expect(ids).toContain('aide-1');
    expect(ids).toContain(error.attributes('id'));
  });

  it('signale une heure trop matinale', () => {
    const w = monter({ modelValue: 460 });
    expect(w.find('input').attributes('aria-invalid')).toBe('true');
    expect(w.find('.clock-time-error').text()).toContain('précède');
    expect(w.find('.clock-time-error').text()).toContain('07h46');
  });

  it('aucune erreur dans les bornes, ni sans valeur', () => {
    for (const modelValue of [466, 494, null]) {
      const w = monter({ modelValue });
      expect(w.find('input').attributes('aria-invalid')).toBeUndefined();
      expect(w.find('.clock-time-error').exists()).toBe(false);
    }
  });

  it('garde l\'erreur transmise par le formulaire (invalid)', () => {
    const w = monter({ invalid: true });
    expect(w.find('input').attributes('aria-invalid')).toBe('true');
  });

  it('nommé par ariaLabel en cellule de liste', () => {
    const w = monter({ ariaLabel: 'Début public' });
    expect(w.find('input').attributes('aria-label')).toBe('Début public');
  });
});
