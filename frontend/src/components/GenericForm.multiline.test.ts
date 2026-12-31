/**
 * Texte long (`FieldDef.multiline`, colonne `Text`, generic.py) : une zone sur plusieurs lignes
 * dans la fiche, qui garde les retours à la ligne ; un texte court reste sur une ligne.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GenericForm from './GenericForm.vue';
import type { FieldDef } from '../types/ui';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchGenericActions: vi.fn(async () => []),
}));

async function monter() {
  setActivePinia(createPinia());
  const wrapper = mount(GenericForm, {
    props: {
      title: 'Aménagement',
      fields: [
        { key: 'nom', label: 'Nom', type: 'text' },
        { key: 'comment', label: 'Commentaire', type: 'text', multiline: true },
      ] as FieldDef[],
      modelValue: { id: 1, nom: 'Détaché', comment: 'Ligne 1\nLigne 2' },
      inline: true,
      formConfig: { editableForm: true },
      'onUpdate:modelValue': (value) => wrapper.setProps({ modelValue: value }),
    },
    attachTo: document.body,
    global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true } },
  });
  await flushPromises();
  return wrapper;
}

describe('GenericForm — texte long', () => {
  it('rend un texte long en zone multiligne et garde ses retours à la ligne', async () => {
    const wrapper = await monter();
    const area = wrapper.find('textarea.form-textarea');
    expect(area.exists()).toBe(true);
    expect((area.element as HTMLTextAreaElement).value).toBe('Ligne 1\nLigne 2');
    await area.setValue('Ligne 1\nLigne 2\nLigne 3');
    expect((wrapper.vm as unknown as { localModel: Record<string, unknown> }).localModel.comment).toBe('Ligne 1\nLigne 2\nLigne 3');
    wrapper.unmount();
  });

  it('laisse un texte court sur une ligne', async () => {
    const wrapper = await monter();
    expect(wrapper.findAll('input[type="text"]').some((input) => (input.element as HTMLInputElement).value === 'Détaché')).toBe(true);
    expect(wrapper.findAll('textarea')).toHaveLength(1);
    wrapper.unmount();
  });
});
