/**
 * Bouton « Supprimer » de la barre d'actions de la liste (voir architecture.md § 15.AJ) : présent
 * dès qu'une ligne est sélectionnée, seulement si le parent sait supprimer une sélection
 * (bulkDelete) et que la suppression n'est pas désactivée ; il émet les lignes sélectionnées.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<any>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

import GenericList from './GenericList.vue';

const ITEMS = [
  { id: 1, name: 'Salle 101' },
  { id: 2, name: 'Salle 102' },
  { id: 3, name: 'Salle 103' },
];

async function monter(props: any = {}) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'classrooms',
      columns: [{ key: 'name', label: 'Nom' }],
      fields: [{ key: 'name', label: 'Nom', type: 'text' }] as any,
      items: ITEMS,
      bulkDelete: true,
      ...props,
    },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true, BaseModal: { template: '<div><slot /></div>' } } },
  });
  await flushPromises();
  return wrapper;
}

async function selectionner(wrapper: any, indexes: number[]) {
  const rows = wrapper.findAll('tr.body-tr');
  await rows[indexes[0]].trigger('click');
  for (const index of indexes.slice(1)) await rows[index].trigger('click', { ctrlKey: true });
  await flushPromises();
}

beforeEach(() => { document.body.innerHTML = ''; });

describe('GenericList — supprimer la sélection', () => {
  it('absent sans sélection, présent dès une ligne sélectionnée, émet les lignes choisies', async () => {
    const w = await monter();
    expect(w.find('.bulk-delete-btn').exists()).toBe(false);
    await selectionner(w, [0, 2]);
    const bouton = w.find('.bulk-delete-btn');
    expect(bouton.exists()).toBe(true);
    await bouton.trigger('click');
    expect(w.emitted('delete-many')?.[0]?.[0]).toEqual([ITEMS[0], ITEMS[2]]);
    w.unmount();
  });

  it('absent si le parent ne gère pas la suppression groupée, ou si elle est désactivée', async () => {
    const sansParent = await monter({ bulkDelete: false });
    await selectionner(sansParent, [0, 1]);
    expect(sansParent.find('.bulk-delete-btn').exists()).toBe(false);
    sansParent.unmount();

    const lectureSeule = await monter({ listConfig: { disableDelete: true } });
    await selectionner(lectureSeule, [0, 1]);
    expect(lectureSeule.find('.bulk-delete-btn').exists()).toBe(false);
    lectureSeule.unmount();
  });
});
