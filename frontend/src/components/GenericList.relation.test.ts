/**
 * Relations dans les cellules de liste (architecture.md § 31.E) : le many2one d'une cellule reçoit
 * les fonctions de la fiche, et une valeur choisie par une fenêtre (« Rechercher plus… », création)
 * est enregistrée tout de suite — le focus a déjà quitté la ligne, l'envoi au départ du focus ne
 * viendrait plus.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
  apiFetch: async () => ({ ok: true, json: async () => ({ subjects: { read: true, write: true, create: true, unlink: true } }) }),
}));

import GenericList from './GenericList.vue';
import SearchableSelect from './SearchableSelect.vue';
import type { FieldDef } from '../types/ui';

const SUBJECTS = [{ value: 10, label: 'Mathématiques' }, { value: 11, label: 'Français' }];
// `noCreate` n'est pas déclaré par le schéma des ui.json : la liste le passe tel quel au widget.
const WIDGET_PARAMS = { noCreate: true } as FieldDef['widgetParams'];

async function mountList() {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'courses',
      columns: [{ key: 'subject_id', label: 'Matière' }],
      fields: [{ key: 'subject_id', label: 'Matière', type: 'select', resource: 'subjects', options: SUBJECTS, widgetParams: WIDGET_PARAMS }],
      items: [{ id: 1, subject_id: 10 }],
    },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true, GenericListModal: true, BaseModal: { template: '<div><slot /></div>' } } },
  });
  await flushPromises();
  return wrapper;
}

describe('GenericList — relations dans les cellules', () => {
  it('passe la relation (ressource, options du widget, libellé) au many2one de la cellule', async () => {
    const w = await mountList();
    const select = w.findComponent(SearchableSelect);
    expect(select.props('relation')).toEqual({ resource: 'subjects', params: { noCreate: true }, label: 'Matière' });
    w.unmount();
  });

  it('enregistre tout de suite une valeur choisie par une fenêtre', async () => {
    const w = await mountList();
    const select = w.findComponent(SearchableSelect);
    select.vm.$emit('update:modelValue', 11);
    // Sans commit : la valeur attend le départ du focus de la ligne.
    expect(w.emitted('update-item')).toBeUndefined();
    select.vm.$emit('commit');
    expect(w.emitted('update-item')?.[0]?.[0]).toEqual({ id: 1, subject_id: 11 });
    w.unmount();
  });
});
