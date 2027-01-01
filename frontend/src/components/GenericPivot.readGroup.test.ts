/**
 * Tableau croisé par `read_group` (audit SEP-5 temps 2) : un pivot purement informatif (cellules
 * agrégées, ni sélection ni couleur) sur une ressource que le serveur sait regrouper ne télécharge
 * aucun enregistrement — deux requêtes groupées (croisements, lignes), les noms viennent des groupes.
 * Un pivot qui sélectionne lit les seules colonnes utiles (`?fields=`), les noms dans les lignes.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { VueQueryPlugin, QueryClient } from '@tanstack/vue-query';

const readGroup = vi.fn();
const searchAllGenericList = vi.fn();
const fetchAllGenericItems = vi.fn();
vi.mock('../services/api', () => ({
  // Compte courant (filtres personnalisés partagés du bouton « Filtrer »).
  fetchWhoAmICached: async () => ({ id: 1 }),
  deleteGenericItem: vi.fn(),
  readGroup: (...args: unknown[]) => readGroup(...args),
  searchAllGenericList: (...args: unknown[]) => searchAllGenericList(...args),
  fetchAllGenericItems: (...args: unknown[]) => fetchAllGenericItems(...args),
  fetchGenericActions: async () => [],
  callClassMethod: vi.fn(),
}));

import GenericPivot from './GenericPivot.vue';
import { RESOURCE_SCHEMA_KEY, createResourceSchema } from '../services/resourceSchema';
import { QUERY_CLIENT_CONFIG } from '../services/queryClientConfig';

const spec = {
  paths: { '/api/generic/services/read_group': {} },
  components: {
    schemas: {
      services_CreatePayload: {
        properties: {
          discipline_id: { title: 'Discipline', resource: 'disciplines' },
          mef_id: { title: 'MEF', resource: 'mefs' },
          minutes: { title: 'Minutes' },
        },
      },
    },
  },
};

function monter(pivotConfig: InstanceType<typeof GenericPivot>['$props']['pivotConfig'], queryClient = new QueryClient()) {
  return mount(GenericPivot, {
    props: { resourceKey: 'services', pivotConfig },
    global: {
      plugins: [[VueQueryPlugin, { queryClient }]],
      provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(ref(spec) as never) },
      stubs: { BaseIcon: true, GenericListModal: true },
    },
  });
}

const cellules = (w: VueWrapper) => w.findAll('tbody tr').map((tr) => tr.findAll('td').map((td) => td.text().trim()));

beforeEach(() => {
  readGroup.mockReset().mockImplementation(async (_resource: string, params: { groupby: string[] }) => (params.groupby.length === 2
    ? { length: 3, groups: [
      { discipline_id: [1, 'Maths'], mef_id: [10, '6EME'], __count: 2, 'minutes:sum': 7, __domain: [] },
      { discipline_id: [1, 'Maths'], mef_id: [11, '5EME'], __count: 1, 'minutes:sum': 4, __domain: [] },
      { discipline_id: [2, 'Français'], mef_id: [10, '6EME'], __count: 1, 'minutes:sum': 5, __domain: [] },
    ] }
    : { length: 2, groups: [
      { discipline_id: [1, 'Maths'], __count: 3, 'minutes:sum': 11, __domain: [] },
      { discipline_id: [2, 'Français'], __count: 1, 'minutes:sum': 5, __domain: [] },
    ] }));
  searchAllGenericList.mockReset().mockResolvedValue({ total: 2, items: [
    { id: 1, discipline_id: 1, mef_id: 10, minutes: 7, relation_names: { discipline_id: [1, 'Maths'], mef_id: [10, '6EME'] } },
    { id: 2, discipline_id: 2, mef_id: 10, minutes: 5, relation_names: { discipline_id: [2, 'Français'], mef_id: [10, '6EME'] } },
  ] });
  fetchAllGenericItems.mockReset();
});

describe('GenericPivot — agrégats au serveur', () => {
  it('pivot informatif : read_group seulement, aucun enregistrement ni ressource liée lus', async () => {
    const w = monter({
      row: { field: 'discipline_id' },
      columns: [{ key: 'total', field: 'minutes', agg: 'sum' }],
      matrix: { field: 'mef_id', cell: { type: 'aggregate', field: 'minutes', agg: 'sum' } },
      allowSelection: false,
    });
    await flushPromises();
    expect(readGroup).toHaveBeenCalledTimes(2);
    expect(readGroup.mock.calls.map(([, p]) => p.groupby)).toEqual([['discipline_id', 'mef_id'], ['discipline_id']]);
    expect(readGroup.mock.calls[0][1]).toMatchObject({ aggregates: ['minutes:sum'], lazy: false });
    expect(searchAllGenericList).not.toHaveBeenCalled();
    // Seuls les filtres personnalisés enregistrés (bouton « Filtrer ») sont lus, jamais les services.
    expect(fetchAllGenericItems.mock.calls.map(([resource]) => resource)).toEqual(['custom_filters']);
    expect(w.findAll('thead th').map((th) => th.text())).toEqual(['Discipline', 'Minutes', '5EME', '6EME']);
    expect(cellules(w)).toEqual([
      ['Français', '5', '0', '5'],
      ['Maths', '11', '4', '7'],
    ]);
    w.unmount();
  });

  it('pivot avec sélection : les seules colonnes utiles, noms lus dans les lignes', async () => {
    const w = monter({
      row: { field: 'discipline_id' },
      matrix: { field: 'mef_id', cell: { type: 'aggregate', field: 'minutes', agg: 'sum' } },
    });
    await flushPromises();
    expect(readGroup).not.toHaveBeenCalled();
    expect(searchAllGenericList).toHaveBeenCalledWith('services', expect.objectContaining({ fields: ['discipline_id', 'id', 'mef_id', 'minutes'] }));
    expect(cellules(w).map((row: string[]) => row[0])).toEqual(['Français', 'Maths']);
    expect(w.findAll('thead th').map((th) => th.text())).toEqual(['Discipline', '6EME']);
    w.unmount();
  });

  it('tableau croisé revisité : affiché aussitôt depuis le cache, puis relu au serveur (décision n° 19)', async () => {
    const config = { row: { field: 'discipline_id' }, matrix: { field: 'mef_id', cell: { type: 'aggregate' as const, field: 'minutes', agg: 'sum' as const } } };
    const client = new QueryClient({ ...QUERY_CLIENT_CONFIG });
    const first = monter(config, client);
    await flushPromises();
    first.unmount();
    let release!: (value: unknown) => void;
    searchAllGenericList.mockClear().mockReturnValueOnce(new Promise((resolve) => { release = resolve; }));
    const second = monter(config, client);
    await flushPromises();
    expect(second.find('.loader-container').exists()).toBe(false);
    expect(cellules(second).map((row: string[]) => row[0])).toEqual(['Français', 'Maths']);
    expect(searchAllGenericList).toHaveBeenCalledTimes(1);
    release({ total: 1, items: [{ id: 3, discipline_id: 3, mef_id: 10, minutes: 2, relation_names: { discipline_id: [3, 'Anglais'], mef_id: [10, '6EME'] } }] });
    await flushPromises();
    expect(cellules(second).map((row: string[]) => row[0])).toEqual(['Anglais']);
    second.unmount();
  });
});

