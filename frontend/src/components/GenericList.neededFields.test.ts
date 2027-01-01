/**
 * Projection `?fields=` des listes (audit SEP-5 temps 1, FRONT-1 ; utils/listFields.ts) : la liste
 * annonce ce qu'elle lit d'une ligne (`needed-fields`) — colonnes visibles, tri, conditions des
 * actions du modèle — pour que l'écran redemande les lignes avec un champ qui manque.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  apiFetch: async () => ({ ok: true, json: async () => ({}) }),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [{ id: 'split', type: 'wizard', label: 'Scinder', condition: [['status', '!=', 'PLACED']] }],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

import GenericList from './GenericList.vue';

function monter() {
  setActivePinia(createPinia());
  return mount(GenericList, {
    props: {
      title: 'courses',
      columns: [{ key: 'name', label: 'Nom' }, { key: 'memo', label: 'Mémo', visible: false }],
      fields: [
        { key: 'name', label: 'Nom', type: 'text', readOnlyExpr: [['is_locked', '=', true]] },
        { key: 'memo', label: 'Mémo', type: 'text' },
      ] as never,
      items: [{ id: 1, name: 'Cours', memo: 'x', relation_names: {} }],
      listConfig: { treeBy: 'parent_id' },
    },
    global: { stubs: { GenericWizard: true, DataExportDialog: true } },
  });
}

describe('GenericList — champs lus annoncés', () => {
  it('colonnes visibles, arbre, conditions des champs et des actions ; puis une colonne montrée', async () => {
    const wrapper = monter();
    await flushPromises();
    const last = () => wrapper.emitted('needed-fields')!.at(-1)![0] as string[];
    expect(last()).toEqual(['display_name', 'id', 'is_locked', 'name', 'parent_id', 'status']);
    // Colonne « Mémo » montrée : le champ est annoncé.
    (wrapper.vm as unknown as { toggleColumnVisibility: (key: string) => void }).toggleColumnVisibility('memo');
    await flushPromises();
    expect(last()).toContain('memo');
    wrapper.unmount();
  });
});
