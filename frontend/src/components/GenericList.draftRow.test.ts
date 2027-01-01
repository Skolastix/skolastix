/**
 * Ligne ajoutée en saisie directe mais pas encore enregistrée (id provisoire « new_… ») : à la place
 * de la corbeille, un bouton « Annuler l'ajout » (flèche de retour), qui émet la même demande que
 * la corbeille ; le parent retire alors la ligne de la page (App.vue, deleteRecords). Les lignes
 * enregistrées gardent la corbeille.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { isDraftRecord } from '../utils/draftRecords';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

import GenericList from './GenericList.vue';
import type { FieldDef, ListConfig } from '../types/ui';

async function monter(listConfig: ListConfig = {}) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'sites',
      columns: [{ key: 'name', label: 'Nom' }],
      fields: [{ key: 'name', label: 'Nom', type: 'text' }] as FieldDef[],
      items: [{ id: 'new_1', name: '' }, { id: 2, name: 'Annexe' }],
      listConfig: { editableInline: true, ...listConfig },
    },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true, BaseModal: { template: '<div><slot /></div>' } } },
  });
  await flushPromises();
  return wrapper;
}

describe('ligne pas encore enregistrée', () => {
  it('reconnaît une ligne provisoire', () => {
    expect(isDraftRecord({ id: 'new_1798' })).toBe(true);
    expect(isDraftRecord({ id: 12 })).toBe(false);
    expect(isDraftRecord(null)).toBe(false);
  });

  it("propose « Annuler l'ajout » au lieu de la corbeille, et la corbeille sur une ligne enregistrée", async () => {
    const wrapper = await monter();
    const discard = wrapper.findAll('button.btn-discard');
    const remove = wrapper.findAll('button.btn-delete');
    expect(discard).toHaveLength(1);
    expect(discard[0].attributes('aria-label')).toBe("Annuler l'ajout de cette ligne");
    expect(remove).toHaveLength(1);
    expect(remove[0].attributes('aria-label')).toContain('Annexe');
    await discard[0].trigger('click');
    expect(wrapper.emitted('delete')?.[0]?.[0]).toMatchObject({ id: 'new_1' });
    wrapper.unmount();
  });

  it('reste proposé quand la suppression est désactivée', async () => {
    const wrapper = await monter({ disableDelete: true });
    expect(wrapper.findAll('button.btn-discard')).toHaveLength(1);
    expect(wrapper.findAll('button.btn-delete')).toHaveLength(0);
    wrapper.unmount();
  });
});
