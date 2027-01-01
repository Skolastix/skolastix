/**
 * Tri d'une colonne de relation (audit d'architecture du 2026-12-29, section 1.4) : sur le nom de
 * l'enregistrement lié, comme la cellule l'affiche, et non sur son identifiant. Les options du champ
 * peuvent manquer (grande ressource pas encore chargée, droit de lecture restreint) : le nom est lu
 * dans la ligne (`relation_names`). Avant, « Professeur » se triait par identifiant (« 12 » avant
 * « 3 »), et une colonne many2many pas du tout.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  apiFetch: async () => ({ ok: true, json: async () => ({}) }),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

import GenericList from './GenericList.vue';
import type { FieldDef, ListConfig } from '../types/ui';

// Identifiants dans l'ordre inverse des noms : un tri par identifiant donnerait Zoé, Bob, Ada.
const ROWS = [
  { id: 1, teacher_id: 3, teacher_ids: [3], relation_names: { teacher_id: [3, 'ZOLA Zoé'], teacher_ids: [[3, 'ZOLA Zoé']] } },
  { id: 2, teacher_id: 12, teacher_ids: [12], relation_names: { teacher_id: [12, 'ADAM Ada'], teacher_ids: [[12, 'ADAM Ada']] } },
  { id: 3, teacher_id: 7, teacher_ids: [7], relation_names: { teacher_id: [7, 'BERT Bob'], teacher_ids: [[7, 'BERT Bob']] } },
];

function monter(listConfig: ListConfig = {}) {
  setActivePinia(createPinia());
  return mount(GenericList, {
    props: {
      title: 'courses',
      columns: [{ key: 'teacher_id', label: 'Professeur' }, { key: 'teacher_ids', label: 'Professeurs' }],
      fields: [
        { key: 'teacher_id', label: 'Professeur', type: 'select', resource: 'teachers', options: [] },
        { key: 'teacher_ids', label: 'Professeurs', type: 'multiselect', resource: 'teachers', options: [] },
      ] as FieldDef[],
      items: ROWS,
      listConfig,
    },
    global: { stubs: { GenericWizard: true, DataExportDialog: true } },
  });
}

const rowIds = (wrapper: VueWrapper) => wrapper.findAll('tbody tr[data-row-id], tbody tr')
  .map((tr) => tr.text().replace(/\s+/g, ' ').trim())
  .filter((text: string) => /[A-Z]{3,}/.test(text))
  .map((text: string) => text.split(' ')[0]);

async function sortOn(wrapper: VueWrapper, index: number) {
  await wrapper.findAll('.th-sort-btn')[index].trigger('click');
  await flushPromises();
}

describe('GenericList — tri d\'une colonne de relation', () => {
  it('many2one : par nom, pas par identifiant', async () => {
    const wrapper = monter();
    await flushPromises();
    await sortOn(wrapper, 0);
    expect(rowIds(wrapper)).toEqual(['ADAM', 'BERT', 'ZOLA']);
    await sortOn(wrapper, 0);
    expect(rowIds(wrapper)).toEqual(['ZOLA', 'BERT', 'ADAM']);
    wrapper.unmount();
  });

  it('many2many : par noms aussi', async () => {
    const wrapper = monter();
    await flushPromises();
    await sortOn(wrapper, 1);
    expect(rowIds(wrapper)).toEqual(['ADAM', 'BERT', 'ZOLA']);
    wrapper.unmount();
  });

  it('ordre par défaut de la liste sur une relation : par nom', async () => {
    const wrapper = monter({ defaultOrder: 'teacher_id' });
    await flushPromises();
    expect(rowIds(wrapper)).toEqual(['ADAM', 'BERT', 'ZOLA']);
    wrapper.unmount();
  });
});
