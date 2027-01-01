/**
 * Sommaire des rubriques (`formConfig.outline`) et badge « Modifié » d'une fiche ordinaire
 * (`formConfig.showModifiedBadges`) — page de réglages, architecture.md § 28.I. La référence est
 * l'état enregistré de la fiche, pas `initialModelValue`, qui suit la saisie en fiche reliée par
 * v-model.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GenericForm from './GenericForm.vue';
import type { FieldDef, FormConfig, FormElement } from '../types/ui';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchGenericActions: vi.fn(async () => []),
}));

const CHAMPS: FieldDef[] = [
  { key: 'annee', label: 'Millésime', type: 'number' },
  { key: 'separateur', label: 'Séparateur', type: 'text' },
  { key: 'numerotation', label: 'Numérotation', type: 'text' },
];
const LAYOUT: FormElement[] = [
  { id: 'g1', type: 'group', label: 'Année scolaire', col: 1, children: [{ key: 'annee' }] },
  { id: 'g2', type: 'group', label: 'Nommage des groupes', col: 1, children: [{ key: 'separateur' }, { key: 'numerotation' }] },
];

async function monter(formConfig: FormConfig) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericForm, {
    props: {
      title: 'Réglages',
      fields: CHAMPS,
      modelValue: { id: 1, annee: 2026, separateur: 'G', numerotation: 'numerique' },
      inline: true,
      formConfig: { fields: LAYOUT, ...formConfig },
      // Fiche reliée par v-model, comme dans un écran : le parent renvoie chaque saisie.
      'onUpdate:modelValue': (value: Record<string, unknown>) => wrapper.setProps({ modelValue: value }),
    },
    attachTo: document.body,
    global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true } },
  });
  await flushPromises();
  return wrapper;
}

describe('GenericForm — sommaire et badge « Modifié »', () => {
  it('liste les groupes titrés du premier niveau, le premier actif', async () => {
    const w = await monter({ outline: true });
    const items = w.findAll('.form-outline-item');
    expect(items.map((item) => item.text())).toEqual(['Année scolaire', 'Nommage des groupes']);
    expect(items[0].attributes('aria-current')).toBe('true');
    w.unmount();
  });

  it('compte les champs modifiés par rubrique et marque le champ, jusqu’à l’annulation', async () => {
    const w = await monter({ outline: true, showModifiedBadges: true });
    await w.find('input[type="text"]').setValue('-');
    await flushPromises();
    expect(w.findAll('.field-modified-badge')).toHaveLength(1);
    const counts = w.findAll('.form-outline-item').map((item) => item.find('.form-outline-count').exists() ? item.find('.form-outline-count').text() : '');
    expect(counts).toEqual(['', '1']);
    w.unmount();
  });

  it('sans les options : ni sommaire ni badge', async () => {
    const w = await monter({});
    expect(w.find('.form-outline').exists()).toBe(false);
    await w.find('input[type="text"]').setValue('-');
    await flushPromises();
    expect(w.findAll('.field-modified-badge')).toHaveLength(0);
    w.unmount();
  });
});
