/**
 * Fiche générique : bandeau conditionnel (nœud de mise en page `alert`) et action mise en avant
 * (`highlight` d'une action du modèle, le `oe_highlight` d'Odoo) — proposition_decomposition_cours.md,
 * P5-2 : « Décomposer le cours » sort du menu quand le cours est à décomposer, et un bandeau le dit.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GenericForm from './GenericForm.vue';
import type { FieldDef, FormElement } from '../types/ui';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  fetchGenericActions: vi.fn(async () => [{
    id: 'compose', type: 'wizard', label: 'Décomposer le cours', steps: [],
    condition: [['status', '!=', 'PLACED']],
    highlight: [['decomposition_status', '=', 'PARTIALLY_VENTILATED']],
  }]),
}));

const FIELDS: FieldDef[] = [
  { key: 'decomposition_status', label: 'Décomposition', type: 'text' },
  { key: 'status', label: 'Statut', type: 'text' },
];
const LAYOUT: FormElement[] = [
  { id: 'a', type: 'alert', severity: 'warning', label: 'Pas entièrement décomposé', invisible: [['decomposition_status', '!=', 'PARTIALLY_VENTILATED']] },
  'decomposition_status',
];

async function monter(decomposition_status: string) {
  setActivePinia(createPinia());
  const w = mount(GenericForm, {
    props: {
      title: 'Cours', fields: FIELDS, inline: true, resourceKey: 'courses',
      formConfig: { fields: LAYOUT },
      modelValue: { id: 7, status: 'UNPLACED', decomposition_status },
    },
    attachTo: document.body,
    global: { stubs: { BaseModal: true, GenericWizard: true, ScreenView: true } },
  });
  await flushPromises();
  return w;
}

describe('Fiche : bandeau conditionnel et action mise en avant', () => {
  it('cours partiel : le bandeau s\'affiche et l\'action est un bouton principal hors du menu', async () => {
    const w = await monter('PARTIALLY_VENTILATED');
    const alerte = w.find('.form-alert');
    expect(alerte.isVisible()).toBe(true);
    expect(alerte.text()).toContain('Pas entièrement décomposé');
    expect(alerte.attributes('role')).toBe('status');
    expect(w.find('.btn-highlighted-action').text()).toBe('Décomposer le cours');
    w.unmount();
  });

  it('cours décomposé : pas de bandeau, l\'action reste dans le menu', async () => {
    const w = await monter('FULLY_VENTILATED');
    expect(w.find('.form-alert').isVisible()).toBe(false);
    expect(w.find('.btn-highlighted-action').exists()).toBe(false);
    await w.find('.form-header-actions .dropdown-menu-button button').trigger('click');
    await flushPromises();
    const entries = Array.from(document.body.querySelectorAll('.dropdown-menu-item')).map(e => e.textContent?.trim());
    expect(entries).toContain('Décomposer le cours');
    w.unmount();
  });
});
