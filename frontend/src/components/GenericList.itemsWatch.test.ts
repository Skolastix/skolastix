/**
 * Sélection purgée des lignes disparues, sans `watch` profond sur les lignes (audit d'architecture
 * FRONT-2, architecture.md § 15.AQ : 363 à 436 ms à chaque remplacement de la liste des cours) : le
 * remplacement du tableau, ou une ligne retirée sur place, suffit.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { reactive } from 'vue';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

import GenericList from './GenericList.vue';

const row = (id: number) => ({ id, name: `Salle ${id}`, details: { photo: 'x'.repeat(100) } });

type Row = ReturnType<typeof row>;

async function monter(items: Row[]) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: { title: 'classrooms', columns: [{ key: 'name', label: 'Nom' }], fields: [{ key: 'name', label: 'Nom', type: 'text' as const }], items },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true, BaseModal: { template: '<div><slot /></div>' } } },
  });
  await flushPromises();
  const rows = wrapper.findAll('tr.body-tr');
  await rows[0].trigger('click');
  await rows[2].trigger('click', { ctrlKey: true });
  await flushPromises();
  return wrapper;
}

type Mounted = Awaited<ReturnType<typeof monter>>;
const selectionEvents = (w: Mounted) => (w.emitted('selection-change') ?? []) as unknown[][];
const lastSelection = (w: Mounted) => selectionEvents(w).at(-1)?.[0];

beforeEach(() => { document.body.innerHTML = ''; });

describe('GenericList — sélection et lignes remplacées', () => {
  it('une liste remplacée sans une ligne sélectionnée la retire de la sélection', async () => {
    const w = await monter([row(1), row(2), row(3)]);
    expect(lastSelection(w)).toEqual([1, 3]);
    await w.setProps({ items: [row(1), row(2)] });
    await flushPromises();
    expect(lastSelection(w)).toEqual([1]);
    w.unmount();
  });

  it('une ligne retirée sur place du même tableau aussi', async () => {
    const items = reactive([row(1), row(2), row(3)]);
    const w = await monter(items);
    items.splice(2, 1);
    await flushPromises();
    expect(lastSelection(w)).toEqual([1]);
    w.unmount();
  });

  it('un champ modifié à l\'intérieur d\'une ligne ne touche pas la sélection', async () => {
    const items = reactive([row(1), row(2), row(3)]);
    const w = await monter(items);
    const emitted = selectionEvents(w).length;
    items[0].details.photo = 'y';
    await flushPromises();
    expect(selectionEvents(w).length).toBe(emitted);
    w.unmount();
  });
});
