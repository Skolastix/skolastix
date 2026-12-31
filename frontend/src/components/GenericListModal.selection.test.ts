/**
 * « Rechercher plus… » : GenericListModal en mode sélection (architecture.md § 31.E) — liste en
 * lecture seule des enregistrements, lus à l'ouverture (plus de cache d'options préchargé, audit
 * FRONT-1), préfiltrée par la saisie, sans les valeurs exclues, restreinte par le domaine du champ.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { ref } from 'vue';
import GenericListModal from './GenericListModal.vue';
import { RESOURCE_SCHEMA_KEY, createResourceSchema } from '../services/resourceSchema';
import type { ListConfig } from '../types/ui';

const ROWS = [
  { id: 1, display_name: 'Élèves de 6A', kind: 'class' },
  { id: 2, display_name: 'Latin', kind: 'option' },
  { id: 3, display_name: 'Eleves de 6B', kind: 'class' },
];
const fetchAllGenericItems = vi.fn<(...args: unknown[]) => Promise<{ total: number; items: typeof ROWS }>>(async () => ({ total: ROWS.length, items: ROWS.map(row => ({ ...row })) }));
vi.mock('../services/api', () => ({ fetchAllGenericItems: (...args: unknown[]) => fetchAllGenericItems(...args) }));

function monter(props: Record<string, unknown>, searchable = false) {
  setActivePinia(createPinia());
  // Ressource que le serveur sait chercher (route `read_group` publiée) : liste servie par lui.
  const spec = searchable ? { paths: { '/api/generic/groups/read_group': {} }, components: { schemas: {} } } : { components: { schemas: {} } };
  return mount(GenericListModal, {
    props: { resourceKey: 'groups', ...props },
    global: {
      provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(ref(spec) as never) },
      stubs: {
        BaseModal: { template: '<div><slot /><slot name="footer" /></div>' },
        GenericList: { name: 'GenericList', props: ['items', 'listConfig', 'source'], emits: ['row-click', 'selection-change', 'rows-change'], template: '<ul><li v-for="i in items" :key="i.id">{{ i.display_name }}</li></ul>' },
      },
    },
  });
}

describe('GenericListModal — mode sélection', () => {
  it('préfiltre par la saisie (sans accents), exclut les valeurs choisies, en lecture seule', async () => {
    const w = monter({ selectMode: 'multiple', initialSearch: 'eleves', excludeIds: [3] });
    await flushPromises();
    expect(w.findAll('li').map(li => li.text())).toEqual(['Élèves de 6A']);
    const config = w.findComponent({ name: 'GenericList' }).props('listConfig') as ListConfig;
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
    expect(w.emitted('select')?.[0]).toEqual([[1, 2], [ROWS[0], ROWS[1]]]);
  });

  it('single : un clic sur une ligne la choisit ; « Créer… » seulement si permis', async () => {
    const w = monter({ selectMode: 'single', allowCreate: false });
    await flushPromises();
    w.findComponent({ name: 'GenericList' }).vm.$emit('row-click', { id: 2 });
    expect(w.emitted('select')?.[0]).toEqual([[2], [ROWS[1]]]);
    expect(w.findAll('button').some(b => b.text() === 'Créer…')).toBe(false);
  });

  it('sans colonnes d\'écran, ne demande que le nom ; le domaine du champ restreint les lignes', async () => {
    fetchAllGenericItems.mockClear();
    monter({ selectMode: 'single' });
    await flushPromises();
    expect(fetchAllGenericItems).toHaveBeenLastCalledWith('groups', undefined, { fields: 'display_name' });
    // Avec un domaine, l'enregistrement complet est lu (le domaine s'évalue dessus).
    const w = monter({ selectMode: 'single', domain: [['kind', '=', 'class']] });
    await flushPromises();
    expect(fetchAllGenericItems).toHaveBeenLastCalledWith('groups', undefined, {});
    expect(w.findAll('li').map(li => li.text())).toEqual(['Élèves de 6A', 'Eleves de 6B']);
  });

  it('ressource cherchée au serveur : domaine du champ, exclusions et recherche (après une pause de frappe) dans la source', async () => {
    fetchAllGenericItems.mockClear();
    const w = monter({ selectMode: 'multiple', domain: [['kind', '=', 'class']], excludeIds: [3], initialSearch: 'élè' }, true);
    await flushPromises();
    expect(fetchAllGenericItems).not.toHaveBeenCalled();
    const list = w.findComponent({ name: 'GenericList' });
    expect(list.props('source')).toEqual({
      resource: 'groups',
      domain: [['kind', '=', 'class'], ['id', 'not in', [3]], ['display_name', 'ilike', 'élè']],
      fields: ['display_name'],
    });
    await w.find('input[type="search"]').setValue('lat');
    // Pas de requête à chaque touche : la source change après la pause.
    expect((list.props('source') as { domain: unknown[] }).domain.at(-1)).toEqual(['display_name', 'ilike', 'élè']);
    await new Promise(resolve => setTimeout(resolve, 350));
    await flushPromises();
    expect((list.props('source') as { domain: unknown[] }).domain.at(-1)).toEqual(['display_name', 'ilike', 'lat']);
    // Les lignes vues (page affichée) donnent le nom des lignes choisies.
    list.vm.$emit('rows-change', [ROWS[1]]);
    list.vm.$emit('selection-change', [2]);
    await flushPromises();
    await w.findAll('button').find(b => b.text() === 'Ajouter (1)')!.trigger('click');
    expect(w.emitted('select')?.[0]).toEqual([[2], [ROWS[1]]]);
  });
});
