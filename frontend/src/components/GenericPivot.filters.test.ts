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
const searchAllGenericList = vi.fn();
vi.mock('../services/api', () => ({
  fetchWhoAmICached: async () => ({ id: 1 }),
  deleteGenericItem: vi.fn(),
  readGroup: (...args: unknown[]) => readGroup(...args),
  searchAllGenericList: (...args: unknown[]) => searchAllGenericList(...args),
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
          school_id: { title: 'Établissement', resource: 'schools' },
          teacher_ids: { title: 'Professeurs', resource: 'teachers' },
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

describe('GenericPivot — bouton « Regrouper les colonnes »', () => {
  const choices: Config = {
    ...base,
    matrix: { ...base.matrix, groupBy: 'ref_grade_id', groupByChoices: ['ref_grade_id', 'school_id'], orderBy: ['ref_grade_id'] },
  };

  it('absent sans choix dans le ui.json', async () => {
    const w = monter({ ...base, matrix: { ...base.matrix, groupBy: 'ref_grade_id' } });
    await flushPromises();
    expect(w.findAll('.pivot-tool-btn').map((b) => b.text())).not.toContain('Regrouper les colonnes');
    w.unmount();
  });

  it('« Aucun regroupement » : colonnes relues sans groupe, un seul en-tête', async () => {
    const w = monter(choices);
    await flushPromises();
    expect(entetes(w)).toHaveLength(2);
    const bouton = w.findAll('.pivot-tool-btn').find((b) => b.text().includes('Regrouper les colonnes'))!;
    expect(bouton.text()).toContain('Niveau');
    await bouton.trigger('click');
    const radios = Array.from(document.body.querySelectorAll<HTMLInputElement>('.pivot-groupby-popover input[type="radio"]'));
    expect(radios.map((radio) => radio.parentElement!.textContent!.trim())).toEqual(['Aucun regroupement', 'Niveau', 'Établissement']);
    readGroup.mockClear();
    radios[0].click();
    await flushPromises();
    expect(readGroup.mock.calls.find(([, params]) => params.orderby)?.[1]).toMatchObject({ groupby: ['mef_id', 'ref_grade_id'], orderby: 'ref_grade_id,mef_id' });
    expect(entetes(w)).toEqual([['Discipline', 'Minutes', '6EME', '6ESPOR', '5EME']]);
    w.unmount();
  });
});

describe('GenericPivot — groupe plié de cases « liste »', () => {
  it('réunit les valeurs de ses cases, sans doublon', async () => {
    searchAllGenericList.mockResolvedValue({ total: 3, items: [
      { id: 1, discipline_id: 1, mef_id: 10, ref_grade_id: 1, teacher_ids: [7], minutes: 4,
        relation_names: { discipline_id: MATHS, mef_id: MEF.m6, ref_grade_id: GRADE.g6, teacher_ids: [[7, 'Alice']] } },
      { id: 2, discipline_id: 1, mef_id: 11, ref_grade_id: 1, teacher_ids: [7, 8], minutes: 1,
        relation_names: { discipline_id: MATHS, mef_id: MEF.m6b, ref_grade_id: GRADE.g6, teacher_ids: [[7, 'Alice'], [8, 'Bruno']] } },
      { id: 3, discipline_id: 1, mef_id: 12, ref_grade_id: 2, teacher_ids: [], minutes: 3,
        relation_names: { discipline_id: MATHS, mef_id: MEF.m5, ref_grade_id: GRADE.g5 } },
    ] });
    const w = monter({
      row: { field: 'discipline_id' },
      matrix: { field: 'mef_id', groupBy: 'ref_grade_id', orderBy: ['ref_grade_id'], groupsFolded: true, cell: { type: 'list', field: 'teacher_ids' } },
    });
    await flushPromises();
    expect(entetes(w)).toEqual([['Discipline', '6e', '5e']]);
    const cases = w.findAll('tbody tr:first-child td').slice(1);
    expect(cases.map((td) => td.findAll('.pivot-cell-tag').map((tag) => tag.text()))).toEqual([['Alice', 'Bruno'], []]);
    expect(cases[1].text()).toBe('—');
    // Crayon du groupe plié : les services de toutes ses colonnes, et la colonne MEF pour les distinguer.
    await cases[0].find('.btn-edit-cell').trigger('click');
    const fenetre = w.findComponent({ name: 'GenericListModal' });
    expect(fenetre.props('ids')).toEqual([1, 2]);
    expect(Object.keys(fenetre.props('listConfig').columns)).toEqual(['mef_id', 'teacher_ids']);
    // Groupe dont les services n'ont encore rien : crayon quand même, pour les remplir (comme une case).
    expect(cases[1].find('.btn-edit-cell').exists()).toBe(true);
    // Déplié : une colonne par MEF, sans « Σ » (des noms ne s'additionnent pas).
    await w.find('.pivot-group-toggle').trigger('click');
    expect(entetes(w)).toEqual([['Discipline', '6e', '5e'], ['6EME', '6ESPOR']]);
    w.unmount();
  });
});
