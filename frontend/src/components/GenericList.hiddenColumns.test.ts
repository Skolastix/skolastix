/**
 * Colonnes retirées (`listConfig.columns[clé].hidden`, architecture.md § 15.J) : une config qui ne
 * fait que retirer des colonnes garde toutes les autres ; mêlée à des colonnes décrites, elle reste
 * une liste blanche, sans la colonne retirée. Avant, `{course_ids: {hidden: true}}` affichait la
 * seule colonne qu'on voulait cacher (écrans Modalités de cours, Académies).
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
import type { FieldDef, ListConfig } from '../types/ui';

async function headers(listConfig: ListConfig): Promise<string[]> {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'modalities',
      columns: [{ key: 'code', label: 'Code' }, { key: 'name', label: 'Libellé' }, { key: 'course_ids', label: 'Cours' }],
      fields: [
        { key: 'code', label: 'Code', type: 'text' },
        { key: 'name', label: 'Libellé', type: 'text' },
        { key: 'course_ids', label: 'Cours', type: 'multiselect', resource: 'courses' },
      ] as FieldDef[],
      items: [{ id: 1, code: 'CG', name: 'Cours général', course_ids: [] }],
      listConfig,
    },
    global: { stubs: { GenericWizard: true, DataExportDialog: true } },
  });
  await flushPromises();
  const texts = wrapper.findAll('thead th').map((th) => th.text().trim()).filter(Boolean);
  wrapper.unmount();
  return texts;
}

describe('GenericList — colonnes retirées', () => {
  it('une config faite seulement de colonnes retirées garde toutes les autres', async () => {
    const texts = await headers({ columns: { course_ids: { hidden: true } } });
    expect(texts).toEqual(expect.arrayContaining(['Code', 'Libellé']));
    expect(texts).not.toContain('Cours');
  });

  it('mêlée à des colonnes décrites, la config reste une liste blanche', async () => {
    const texts = await headers({ columns: { name: {}, course_ids: { hidden: true } } });
    expect(texts).toContain('Libellé');
    expect(texts).not.toContain('Code');
    expect(texts).not.toContain('Cours');
  });
});
