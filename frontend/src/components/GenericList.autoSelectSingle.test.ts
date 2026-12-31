/**
 * Sélection d'office de l'unique ligne (architecture.md § 15.E, décision 12 de
 * proposition_pre_rentree.md) : une liste principale qui pilote un détail ou une fiche
 * (`autoSelectSingle`), qui n'affiche qu'une ligne et où rien n'est sélectionné, la sélectionne ;
 * une désélection de l'utilisateur tient jusqu'au prochain rechargement des lignes.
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
import type { FieldDef, GenericListProps } from './list/listTypes';

const FIELDS: FieldDef[] = [{ key: 'name', label: 'Nom', type: 'text' }];

async function monter(props: Partial<GenericListProps>) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: { title: 'schools', columns: [{ key: 'name', label: 'Nom' }], fields: FIELDS, ...props },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true } },
  });
  await flushPromises();
  return wrapper;
}

const lastSelection = (wrapper: Awaited<ReturnType<typeof monter>>) => wrapper.emitted('selection-change')?.at(-1)?.[0];

describe('sélection d\'office de l\'unique ligne', () => {
  it('sélectionne l\'unique ligne d\'une liste qui pilote d\'autres panneaux', async () => {
    const wrapper = await monter({ items: [{ id: 4, name: 'Lycée' }], autoSelectSingle: true });
    expect(lastSelection(wrapper)).toEqual([4]);
  });

  it('ne fait rien sans autoSelectSingle, ni avec plusieurs lignes', async () => {
    expect(lastSelection(await monter({ items: [{ id: 4, name: 'Lycée' }] }))).toBeUndefined();
    expect(lastSelection(await monter({ items: [{ id: 4, name: 'Lycée' }, { id: 5, name: 'Collège' }], autoSelectSingle: true }))).toBeUndefined();
  });

  it('cède la place à une sélection demandée, et ignore une ligne en cours d\'ajout', async () => {
    const wrapper = await monter({ items: [{ id: 4, name: 'Lycée' }], autoSelectSingle: true, initialSelectedIds: [99] });
    expect(lastSelection(wrapper) ?? []).toEqual([]);
    expect(lastSelection(await monter({ items: [{ id: 'new_1', name: '' }], autoSelectSingle: true }))).toBeUndefined();
  });

  it('se réapplique au rechargement des lignes quand rien n\'est sélectionné', async () => {
    const wrapper = await monter({ items: [{ id: 4, name: 'Lycée' }, { id: 5, name: 'Collège' }], autoSelectSingle: true });
    expect(lastSelection(wrapper)).toBeUndefined();
    await wrapper.setProps({ items: [{ id: 5, name: 'Collège' }] });
    await flushPromises();
    expect(lastSelection(wrapper)).toEqual([5]);
  });

  it('respecte une désélection de l\'utilisateur jusqu\'au prochain rechargement', async () => {
    const wrapper = await monter({ items: [{ id: 4, name: 'Lycée' }], autoSelectSingle: true, listConfig: { allowMultiSelect: true } });
    expect(lastSelection(wrapper)).toEqual([4]);
    await wrapper.find('tr.body-tr .checkbox-td').trigger('click');
    await flushPromises();
    expect(lastSelection(wrapper)).toEqual([]);
    await wrapper.setProps({ listConfig: { allowMultiSelect: true, columns: {} } });
    await flushPromises();
    expect(lastSelection(wrapper)).toEqual([]);
    await wrapper.setProps({ items: [{ id: 4, name: 'Lycée (renommé)' }] });
    await flushPromises();
    expect(lastSelection(wrapper)).toEqual([4]);
  });

  it('compte les lignes affichées, filtre appliqué, pas les lignes reçues', async () => {
    const items = [{ id: 4, name: 'Lycée' }, { id: 5, name: 'Collège' }];
    const wrapper = await monter({ items, autoSelectSingle: true, initialListState: { domain: [['name', '=', 'Collège']] } });
    expect(lastSelection(wrapper)).toEqual([5]);
  });
});
