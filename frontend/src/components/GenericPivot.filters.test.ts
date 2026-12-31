/**
 * Tableau croisé : filtres (domaine fixe, bouton « Filtrer » des listes), barre d'outils masquable
 * depuis le ui.json (`showFilterWidget`, `showColumnPicker`), colonnes ordonnées et regroupées par le
 * serveur (`matrix.orderBy`, `matrix.groupBy`), groupes pliés ou dépliés (architecture.md § 15.L).
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { VueQueryPlugin, QueryClient } from '@tanstack/vue-query';

const readGroup = vi.fn();
vi.mock('../services/api', () => ({
  fetchWhoAmICached: async () => ({ id: 1 }),
  deleteGenericItem: vi.fn(),
  readGroup: (...args: unknown[]) => readGroup(...args),
  searchAllGenericList: vi.fn(),
  fetchAllGenericItems: async () => ({ items: [] }),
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
          mef_id: { title: 'MEF', resource: 'mefs' },
          ref_grade_id: { title: 'Niveau', resource: 'ref_grades' },
          minutes: { title: 'Minutes' },
        },
      },
    },
  },
};

type Config = InstanceType<typeof GenericPivot>['$props']['pivotConfig'];

const MATHS: [number, string] = [1, 'Maths'];
const MEF = { m6: [10, '6EME'], m6b: [11, '6ESPOR'], m5: [12, '5EME'] } as const;
const GRADE = { g6: [1, '6e'], g5: [2, '5e'] } as const;

beforeEach(() => {
  readGroup.mockReset().mockImplementation(async (_resource: string, params: { groupby: string[] }) => {
    const key = params.groupby.join(',');
    if (key === 'discipline_id,mef_id') {
      return { length: 3, groups: [
        { discipline_id: MATHS, mef_id: MEF.m6, __count: 1, 'minutes:sum': 4 },
        { discipline_id: MATHS, mef_id: MEF.m6b, __count: 1, 'minutes:sum': 1 },
        { discipline_id: MATHS, mef_id: MEF.m5, __count: 1, 'minutes:sum': 3 },
      ] };
    }
    if (key === 'discipline_id') return { length: 1, groups: [{ discipline_id: MATHS, __count: 3, 'minutes:sum': 8 }] };
    // Colonnes : ordre du serveur (niveau, puis MEF) et groupe de chacune.
    return { length: 3, groups: [
      { mef_id: MEF.m6, ref_grade_id: GRADE.g6, __count: 1, 'minutes:sum': 4 },
      { mef_id: MEF.m6b, ref_grade_id: GRADE.g6, __count: 1, 'minutes:sum': 1 },
      { mef_id: MEF.m5, ref_grade_id: GRADE.g5, __count: 1, 'minutes:sum': 3 },
    ] };
  });
});

const base: Config = {
  row: { field: 'discipline_id' },
  columns: [{ key: 'total', field: 'minutes', agg: 'sum' }],
  matrix: { field: 'mef_id', cell: { type: 'aggregate', field: 'minutes', agg: 'sum' } },
  allowSelection: false,
};

function monter(pivotConfig: Config) {
  return mount(GenericPivot, {
    props: { resourceKey: 'services', pivotConfig },
    attachTo: document.body,
    global: {
      plugins: [[VueQueryPlugin, { queryClient: new QueryClient() }]],
      provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(ref(spec) as never) },
      stubs: { BaseIcon: true, GenericListModal: true, GenericListCustomFilterModal: true },
    },
  });
}

const entetes = (w: VueWrapper) => w.findAll('thead tr').map((tr) => tr.findAll('th').map((th) => th.text().trim()));
const premiereLigne = (w: VueWrapper) => w.findAll('tbody tr:first-child td').map((td) => td.text().trim());
const domaines = () => readGroup.mock.calls.map(([, params]) => params.domain);

describe('GenericPivot — filtres', () => {
  it('domaine fixe dans chaque lecture, puis le filtre coché ajouté et le tableau relu', async () => {
    const w = monter({
      ...base,
      domain: [['school_id', '=', 1]],
      predefinedFilters: [{ name: 'Sans enseignant', group: 'Enseignants', domain: [['teacher_ids', '=', false]] }],
    });
    await flushPromises();
    expect(domaines()).toEqual([[['school_id', '=', 1]], [['school_id', '=', 1]]]);
    readGroup.mockClear();
    await w.find('.filter-trigger-btn').trigger('click');
    const filtre = document.body.querySelector<HTMLInputElement>('.filter-popover input[type="checkbox"]')!;
    filtre.click();
    await flushPromises();
    expect(domaines()).toEqual([
      [['school_id', '=', 1], ['teacher_ids', '=', false]],
      [['school_id', '=', 1], ['teacher_ids', '=', false]],
    ]);
    w.unmount();
  });

  it('barre d’outils masquable depuis le ui.json', async () => {
    const complete = monter(base);
    await flushPromises();
    expect(complete.find('.filter-trigger-btn').exists()).toBe(true);
    expect(complete.find('.pivot-tool-btn').exists()).toBe(true);
    complete.unmount();

    const sansFiltre = monter({ ...base, showFilterWidget: false });
    await flushPromises();
    expect(sansFiltre.find('.filter-trigger-btn').exists()).toBe(false);
    expect(sansFiltre.find('.pivot-tool-btn').exists()).toBe(true);
    sansFiltre.unmount();

    const sansBarre = monter({ ...base, showFilterWidget: false, showColumnPicker: false });
    await flushPromises();
    expect(sansBarre.find('.pivot-toolbar').exists()).toBe(false);
    sansBarre.unmount();
  });
});

describe('GenericPivot — colonnes ordonnées et regroupées', () => {
  const grouped: Config = {
    ...base,
    showColumnTotals: true,
    matrix: { ...base.matrix, groupBy: 'ref_grade_id', orderBy: ['ref_grade_id'] },
  };

  it('ordre et groupes lus au serveur, sous-total en fin de groupe', async () => {
    const w = monter(grouped);
    await flushPromises();
    expect(readGroup.mock.calls[2][1]).toMatchObject({
      groupby: ['mef_id', 'ref_grade_id'], orderby: 'ref_grade_id,mef_id', domain: [['discipline_id', '!=', false]],
    });
    expect(entetes(w)).toEqual([
      ['Discipline', 'Minutes', '6e', '5e'],
      ['6EME', '6ESPOR', 'Σ 6e', '5EME'],
    ]);
    expect(premiereLigne(w)).toEqual(['Maths', '8', '4', '1', '5', '3']);
    expect(w.findAll('tfoot td').map((td) => td.text().trim())).toEqual(['Total', '8', '4', '1', '5', '3']);
    w.unmount();
  });

  it('groupes pliés au chargement : une colonne par groupe, qui se déplie d’un clic', async () => {
    const w = monter({ ...grouped, matrix: { ...grouped.matrix, groupsFolded: true } });
    await flushPromises();
    expect(entetes(w)).toEqual([['Discipline', 'Minutes', '6e', '5e']]);
    expect(premiereLigne(w)).toEqual(['Maths', '8', '5', '3']);
    await w.find('.pivot-group-toggle').trigger('click');
    expect(entetes(w)).toEqual([['Discipline', 'Minutes', '6e', '5e'], ['6EME', '6ESPOR', 'Σ 6e']]);
    w.unmount();
  });
});
