/**
 * Tableau croisé : ligne de total (`showColumnTotals`) et colonnes figées (`frozenColumns`), les deux
 * options reprises de `listConfig` (architecture.md § 15.L). Le total compte chaque enregistrement
 * une fois par colonne, même quand une dimension de ligne est explosée.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { VueQueryPlugin, QueryClient } from '@tanstack/vue-query';

const readGroup = vi.fn();
const searchAllGenericList = vi.fn();
vi.mock('../services/api', () => ({
  // Compte courant (filtres personnalisés partagés du bouton « Filtrer »).
  fetchWhoAmICached: async () => ({ id: 1 }),
  deleteGenericItem: vi.fn(),
  readGroup: (...args: unknown[]) => readGroup(...args),
  searchAllGenericList: (...args: unknown[]) => searchAllGenericList(...args),
  fetchAllGenericItems: vi.fn(),
  fetchGenericActions: async () => [],
  callClassMethod: vi.fn(),
}));

import GenericPivot from './GenericPivot.vue';
import { RESOURCE_SCHEMA_KEY, createResourceSchema } from '../services/resourceSchema';

const spec = {
  paths: { '/api/generic/services/read_group': {} },
  components: {
    schemas: {
      services_CreatePayload: {
        properties: {
          discipline_id: { title: 'Discipline', resource: 'disciplines' },
          teacher_ids: { title: 'Enseignants', resource: 'teachers' },
          mef_id: { title: 'MEF', resource: 'mefs' },
          minutes: { title: 'Minutes' },
        },
      },
    },
  },
};

type Config = InstanceType<typeof GenericPivot>['$props']['pivotConfig'];

function monter(pivotConfig: Config) {
  return mount(GenericPivot, {
    props: { resourceKey: 'services', pivotConfig },
    global: {
      plugins: [[VueQueryPlugin, { queryClient: new QueryClient() }]],
      provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(ref(spec) as never) },
      stubs: { BaseIcon: true, GenericListModal: true },
    },
  });
}

const pied = (w: VueWrapper) => w.findAll('tfoot td').map((td) => td.text().trim());

const informatif: Config = {
  row: { field: 'discipline_id' },
  columns: [{ key: 'total', field: 'minutes', agg: 'sum' }],
  matrix: { field: 'mef_id', cell: { type: 'aggregate', field: 'minutes', agg: 'sum' } },
  allowSelection: false,
};

beforeEach(() => {
  readGroup.mockReset().mockImplementation(async (_resource: string, params: { groupby: string[] }) => {
    if (params.groupby.length === 2) {
      return { length: 2, groups: [
        { discipline_id: [1, 'Maths'], mef_id: [10, '6EME'], __count: 1, 'minutes:sum': 7, __domain: [] },
        { discipline_id: [2, 'Français'], mef_id: [11, '5EME'], __count: 1, 'minutes:sum': 5, __domain: [] },
      ] };
    }
    if (params.groupby[0] === 'mef_id') {
      // Totaux : un groupe sans MEF compte dans la colonne fixe, pas dans une colonne de MEF.
      return { length: 3, groups: [
        { mef_id: [10, '6EME'], __count: 1, 'minutes:sum': 7, __domain: [] },
        { mef_id: [11, '5EME'], __count: 1, 'minutes:sum': 5, __domain: [] },
        { mef_id: false, __count: 1, 'minutes:sum': 3, __domain: [] },
      ] };
    }
    return { length: 2, groups: [
      { discipline_id: [1, 'Maths'], __count: 2, 'minutes:sum': 10, __domain: [] },
      { discipline_id: [2, 'Français'], __count: 1, 'minutes:sum': 5, __domain: [] },
    ] };
  });
  searchAllGenericList.mockReset();
});

describe('GenericPivot — ligne de total', () => {
  it('absente sans showColumnTotals : pas de troisième requête', async () => {
    const w = monter(informatif);
    await flushPromises();
    expect(readGroup).toHaveBeenCalledTimes(2);
    expect(w.find('tfoot').exists()).toBe(false);
    w.unmount();
  });

  it('read_group : regroupée sur la colonne explosée, parmi les lignes du tableau', async () => {
    const w = monter({ ...informatif, showColumnTotals: true });
    await flushPromises();
    expect(readGroup).toHaveBeenCalledTimes(3);
    expect(readGroup.mock.calls[2][1]).toMatchObject({
      groupby: ['mef_id'], aggregates: ['minutes:sum'], domain: [['discipline_id', '!=', false]], lazy: false,
    });
    // Colonnes : Discipline, Minutes, 5EME, 6EME.
    expect(pied(w)).toEqual(['Total', '15', '5', '7']);
    w.unmount();
  });

  it('dimension explosée : un service à deux enseignants ne compte qu’une fois', async () => {
    searchAllGenericList.mockResolvedValue({ total: 2, items: [
      { id: 1, teacher_ids: [100, 101], mef_id: 10, minutes: 6, relation_names: { teacher_ids: [[100, 'Alice'], [101, 'Bruno']], mef_id: [10, '6EME'] } },
      { id: 2, teacher_ids: [100], mef_id: 10, minutes: 2, relation_names: { teacher_ids: [[100, 'Alice']], mef_id: [10, '6EME'] } },
      { id: 3, teacher_ids: [], mef_id: 10, minutes: 50, relation_names: { mef_id: [10, '6EME'] } },
    ] });
    const w = monter({
      row: { field: 'teacher_ids', explode: true },
      columns: [{ key: 'total', field: 'minutes', agg: 'sum' }],
      matrix: { field: 'mef_id', cell: { type: 'aggregate', field: 'minutes', agg: 'sum' } },
      showColumnTotals: true,
    });
    await flushPromises();
    expect(readGroup).not.toHaveBeenCalled();
    // Alice 8, Bruno 6 : 14 si l'on sommait les cases ; 8 en comptant chaque service une fois, le
    // service sans enseignant (absent du tableau) n'étant pas compté.
    expect(w.findAll('tbody tr').map((tr) => tr.findAll('td').map((td) => td.text().trim()).slice(0, 2)))
      .toEqual([['Alice', '8'], ['Bruno', '6']]);
    expect(pied(w)).toEqual(['Total', '8', '8']);
    w.unmount();
  });
});

describe('GenericPivot — colonnes figées', () => {
  it('les premières colonnes, jamais au-delà des en-têtes de ligne et des mesures fixes', async () => {
    const w = monter({ ...informatif, frozenColumns: 5, showColumnTotals: true });
    await flushPromises();
    const figees = (selector: string) => w.findAll(selector).map((cell) => cell.classes().includes('column-frozen'));
    expect(figees('thead th')).toEqual([true, true, false, false]);
    expect(figees('tbody tr:first-child td')).toEqual([true, true, false, false]);
    expect(figees('tfoot td')).toEqual([true, true, false, false]);
    expect(w.find('thead th:nth-child(2)').classes()).toContain('column-frozen-last');
    expect(w.find('thead th').attributes('style')).toContain('position: sticky');
    w.unmount();
  });

  it('aucune sans frozenColumns', async () => {
    const w = monter(informatif);
    await flushPromises();
    expect(w.findAll('.column-frozen')).toHaveLength(0);
    w.unmount();
  });
});
