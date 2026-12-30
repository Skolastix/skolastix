/**
 * « Rechercher plus… » : GenericListModal en mode sélection (architecture.md § 31.E) — liste en
 * lecture seule des enregistrements en cache, préfiltrée par la saisie, sans les valeurs exclues.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { ref } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import GenericListModal from './GenericListModal.vue';

vi.mock('../services/api', () => ({ fetchAllGenericItems: vi.fn(async () => ({ items: [] })) }));

const CACHE = ref({ groups: { items: [
  { value: 1, label: 'Élèves de 6A', rawData: { id: 1, display_name: 'Élèves de 6A' } },
  { value: 2, label: 'Latin', rawData: { id: 2, display_name: 'Latin' } },
  { value: 3, label: 'Eleves de 6B', rawData: { id: 3, display_name: 'Eleves de 6B' } },
] } });

function monter(props: Record<string, any>) {
  setActivePinia(createPinia());
  return mount(GenericListModal, {
    props: { resourceKey: 'groups', ...props },
    global: {
      provide: { fkOptionsCache: CACHE, openApiSpec: ref(null) },
      stubs: {
        BaseModal: { template: '<div><slot /><slot name="footer" /></div>' },
        GenericList: { name: 'GenericList', props: ['items', 'listConfig'], emits: ['row-click', 'selection-change'], template: '<ul><li v-for="i in items" :key="i.id">{{ i.display_name }}</li></ul>' },
      },
    },
  });
}

describe('GenericListModal — mode sélection', () => {
  it('préfiltre par la saisie (sans accents), exclut les valeurs choisies, en lecture seule', async () => {
    const w = monter({ selectMode: 'multiple', initialSearch: 'eleves', excludeIds: [3] });
    await flushPromises();
    expect(w.findAll('li').map(li => li.text())).toEqual(['Élèves de 6A']);
    const config = w.findComponent({ name: 'GenericList' }).props('listConfig') as any;
    expect(config).toMatchObject({ editableInline: false, disableAdd: true, disableDelete: true, allowMultiSelect: true });
  });

  it('multiple : « Ajouter (n) » émet les lignes cochées', async () => {
    const w = monter({ selectMode: 'multiple' });
    await flushPromises();
    w.findComponent({ name: 'GenericList' }).vm.$emit('selection-change', [1, 2]);
    await flushPromises();
    const add = w.findAll('button').find(b => b.text() === 'Ajouter (2)')!;
    await add.trigger('click');
    // Les identifiants, et les lignes choisies avec leur nom (libellé d'une valeur hors options).
    expect(w.emitted('select')?.[0]).toEqual([[1, 2], [{ id: 1, display_name: 'Élèves de 6A' }, { id: 2, display_name: 'Latin' }]]);
  });

  it('single : un clic sur une ligne la choisit ; « Créer… » seulement si permis', async () => {
    const w = monter({ selectMode: 'single', allowCreate: false });
    await flushPromises();
    w.findComponent({ name: 'GenericList' }).vm.$emit('row-click', { id: 2 });
    expect(w.emitted('select')?.[0]).toEqual([[2], [{ id: 2, display_name: 'Latin' }]]);
    expect(w.findAll('button').some(b => b.text() === 'Créer…')).toBe(false);
  });
});
