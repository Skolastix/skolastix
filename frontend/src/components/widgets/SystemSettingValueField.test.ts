/**
 * Champ « Valeur » des paramètres système (SystemSettingValueField.vue, audit § 3.11 et § 3.6).
 * Secret : un œil dans le même champ, seulement pendant la saisie d'une nouvelle valeur — la valeur
 * enregistrée, jamais renvoyée par le serveur, reste invisible. Booléen : la case commune. Le type
 * de saisie de chaque clé vient du serveur (widgetParams.valueTypes).
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import SystemSettingValueField from './SystemSettingValueField.vue';
import BaseCheckbox from '../BaseCheckbox.vue';

const SECRET = { widgetParams: { secretKeys: ['API_KEY'] }, parentRecord: { key: 'API_KEY' } };

describe('SystemSettingValueField — secret', () => {
  it("pas d'œil tant que rien n'est saisi, même avec une valeur enregistrée", () => {
    const w = mount(SystemSettingValueField, { props: { modelValue: 'sk-…a1b2', ...SECRET } });
    expect(w.find('.secret-reveal').exists()).toBe(false);
    const input = w.find('input');
    expect(input.attributes('type')).toBe('password');
    expect((input.element as HTMLInputElement).value).toBe('');
  });

  it('affiche puis masque la saisie en cours', async () => {
    const w = mount(SystemSettingValueField, { props: { modelValue: '', ...SECRET } });
    const input = w.find('input');
    await input.setValue('sk-nouvelle');
    const eye = w.find('button.secret-reveal');
    expect(eye.exists()).toBe(true);
    expect(eye.attributes('aria-label')).toBe('Afficher la saisie');
    expect(eye.attributes('aria-pressed')).toBe('false');

    await eye.trigger('click');
    expect(w.find('input').attributes('type')).toBe('text');
    expect(w.find('button.secret-reveal').attributes('aria-pressed')).toBe('true');
    expect(w.find('button.secret-reveal').attributes('title')).toBe('Masquer la saisie');

    await w.find('button.secret-reveal').trigger('click');
    expect(w.find('input').attributes('type')).toBe('password');
  });

  it("l'œil disparaît et le champ se remasque quand la saisie est vidée", async () => {
    const w = mount(SystemSettingValueField, { props: { modelValue: '', ...SECRET } });
    await w.find('input').setValue('abc');
    await w.find('button.secret-reveal').trigger('click');
    await w.find('input').setValue('');
    expect(w.find('.secret-reveal').exists()).toBe(false);
    await w.find('input').setValue('d');
    expect(w.find('input').attributes('type')).toBe('password');
  });

  it("pas d'œil en lecture seule", async () => {
    const w = mount(SystemSettingValueField, { props: { modelValue: '', disabled: true, ...SECRET } });
    await w.find('input').setValue('abc');
    expect(w.find('.secret-reveal').exists()).toBe(false);
  });
});

describe('SystemSettingValueField — booléen', () => {
  const props = {
    parentRecord: { key: 'GROUP_NAME_HAS_DIV_CODE' }, inputId: 'f-value', describedBy: 'f-value-help', invalid: true,
    widgetParams: { valueTypes: { GROUP_NAME_HAS_DIV_CODE: { type: 'boolean' } } },
  };

  it('rend la case commune avec le contrat d\'accessibilité', () => {
    const w = mount(SystemSettingValueField, { props: { modelValue: 'true', ...props } });
    expect(w.findComponent(BaseCheckbox).exists()).toBe(true);
    const input = w.find('input[type="checkbox"]');
    expect(input.attributes('id')).toBe('f-value');
    expect(input.attributes('aria-describedby')).toBe('f-value-help');
    expect(input.attributes('aria-invalid')).toBe('true');
    expect((input.element as HTMLInputElement).checked).toBe(true);
  });

  it("émet 'true' / 'false' en texte", async () => {
    const w = mount(SystemSettingValueField, { props: { modelValue: 'true', ...props } });
    await w.find('input[type="checkbox"]').setValue(false);
    expect(w.emitted('update:modelValue')?.at(-1)).toEqual(['false']);
  });
});

describe('SystemSettingValueField — type publié par le serveur', () => {
  const valueTypes = {
    HALF_BOARD_EVALUATION_MODE: {
      type: 'select',
      options: [{ value: 'auto', label: 'Automatique' }, { value: 'division', label: 'Par classe' }],
    },
  };

  it('rend la liste déroulante déclarée et émet la valeur choisie', async () => {
    const w = mount(SystemSettingValueField, {
      props: { modelValue: 'auto', parentRecord: { key: 'HALF_BOARD_EVALUATION_MODE' }, widgetParams: { valueTypes } },
    });
    const options = w.findAll('select option').map((o) => o.text());
    expect(options).toEqual(['Automatique', 'Par classe']);
    await w.find('select').setValue('division');
    expect(w.emitted('update:modelValue')?.at(-1)).toEqual(['division']);
  });

  it("champ texte pour une clé sans type déclaré", () => {
    const w = mount(SystemSettingValueField, {
      props: { modelValue: 'P', parentRecord: { key: 'GROUP_NAME_SEPARATOR' }, widgetParams: { valueTypes } },
    });
    expect(w.find('input[type="text"]').exists()).toBe(true);
  });
});
