/**
 * La liste lit les capacités publiées par le modèle pour chaque champ (generic.py::
 * _publish_capabilities, comme `fields_get` d'Odoo) : un en-tête n'est triable, un champ n'est
 * proposé dans « Regrouper par », que si le modèle le dit — plus aucune règle sur le type ici.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

import GenericList from './GenericList.vue';
import type { FieldDef } from '../types/ui';

async function monter() {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'services',
      columns: [{ key: 'name', label: 'Nom' }, { key: 'teacher_ids', label: 'Enseignants' }, { key: 'line_ids', label: 'Lignes' }],
      fields: [
        { key: 'name', label: 'Nom', type: 'text', sortable: true, filterable: true, groupable: true },
        { key: 'teacher_ids', label: 'Enseignants', type: 'multiselect', resource: 'teachers', sortable: false, filterable: true, groupable: true },
        { key: 'line_ids', label: 'Lignes', type: 'multiselect', resource: 'lines', parentField: 'service_id', sortable: false, filterable: false, groupable: false },
        // Champ technique : champ du modèle comme un autre, sans colonne.
        { key: 'create_date', label: 'Créé le', type: 'text', dateTime: true, technical: true, sortable: true, filterable: true, groupable: true },
      ] as FieldDef[],
      items: [{ id: 1, name: 'A', teacher_ids: [1], line_ids: [], create_date: '2026-12-28T10:00:00' }],
      listConfig: {},
    },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true } },
  });
  await flushPromises();
  return wrapper;
}

describe('capacités publiées par le modèle', () => {
  it("n'offre le tri que sur les colonnes triables", async () => {
    const wrapper = await monter();
    const sortable = wrapper.findAll('button.th-sort-btn').map(b => b.text());
    expect(sortable.some(t => t.includes('Nom'))).toBe(true);
    expect(sortable.some(t => t.includes('Enseignants'))).toBe(false);
    expect(sortable.some(t => t.includes('Lignes'))).toBe(false);
    wrapper.unmount();
  });

  it('propose au regroupement les champs regroupables, champs techniques compris', async () => {
    const wrapper = await monter();
    await wrapper.find('.groupby-trigger-btn').trigger('click');
    await flushPromises();
    const keys = [...document.querySelectorAll('.groupby-add-select option:not([disabled])')]
      .map(o => (o as HTMLOptionElement).value).filter(Boolean);
    expect(keys).toEqual(['name', 'teacher_ids', 'create_date']);
    wrapper.unmount();
  });
});
