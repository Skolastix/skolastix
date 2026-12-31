/**
 * GenericPivot : cellule « liste » sur une relation possédée (one2many, ex. `repartition_ids` d'un
 * service). Le serveur ne met pas les noms de ses lignes dans `relation_names` : le tableau les lit sur
 * la ressource enfant, en une requête (2026-12-31 — sinon « Élément n° … », puis le résumé
 * « N valeur(s) »). Sans effet sur une cellule dont les noms sont connus (many2many) ni sur une cellule
 * qui agrège. Chaque valeur s'affiche en étiquette, jamais résumée en « N valeur(s) ».
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';
import { mount, flushPromises } from '@vue/test-utils';
import { VueQueryPlugin, QueryClient } from '@tanstack/vue-query';

const searchAllGenericList = vi.fn();
vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchAllGenericItems: async () => ({ items: [
    { id: 1, subject_id: 10, class_id: 20, part_ids: [101, 102], teacher_ids: [7], hours: 3,
      relation_names: { subject_id: [10, 'Français'], class_id: [20, '6A'], teacher_ids: [[7, 'Marie Bernard']] } },
  ] }),
  fetchGenericActions: async () => [],
  searchAllGenericList: (...args: unknown[]) => searchAllGenericList(...args),
}));

import GenericPivot from './GenericPivot.vue';
import { RESOURCE_SCHEMA_KEY, createResourceSchema } from '../services/resourceSchema';

const spec = {
  components: {
    schemas: {
      lessons_CreatePayload: {
        properties: {
          subject_id: { title: 'Matière', resource: 'subjects' },
          class_id: { title: 'Classe', resource: 'classes' },
          part_ids: { title: 'Répartitions', resource: 'lesson_parts' },
          teacher_ids: { title: 'Professeurs', resource: 'teachers' },
          hours: { title: 'Heures' },
        },
      },
    },
  },
};

function monter(cell: Record<string, unknown>) {
  return mount(GenericPivot, {
    props: { resourceKey: 'lessons', pivotConfig: { row: { field: 'subject_id' }, matrix: { field: 'class_id', cell } } as never },
    global: {
      plugins: [[VueQueryPlugin, { queryClient: new QueryClient() }]],
      provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(ref(spec) as never) },
      stubs: { BaseIcon: true, GenericListModal: true },
    },
  });
}

describe('GenericPivot — noms des lignes d\'une relation possédée', () => {
  beforeEach(() => searchAllGenericList.mockReset());

  it('lit les noms manquants sur la ressource enfant, en une requête', async () => {
    searchAllGenericList.mockResolvedValue({ total: 2, items: [{ id: 101, display_name: '3×1h' }, { id: 102, display_name: '1×1h30' }] });
    const w = monter({ type: 'list', field: 'part_ids' });
    await flushPromises();
    expect(searchAllGenericList).toHaveBeenCalledTimes(1);
    expect(searchAllGenericList.mock.calls[0][0]).toBe('lesson_parts');
    expect(searchAllGenericList.mock.calls[0][1]).toMatchObject({ fields: ['id', 'display_name'], domain: [['id', 'in', [101, 102]]] });
    expect(w.findAll('.pivot-cell-tag').map((tag) => tag.text())).toEqual(['3×1h', '1×1h30']);
    w.unmount();
  });

  it('noms déjà dans les lignes (many2many) : aucune requête de plus', async () => {
    const w = monter({ type: 'list', field: 'teacher_ids' });
    await flushPromises();
    expect(searchAllGenericList).not.toHaveBeenCalled();
    expect(w.findAll('.pivot-cell-tag').map((tag) => tag.text())).toEqual(['Marie Bernard']);
    w.unmount();
  });

  it('beaucoup de valeurs : toutes en étiquettes, sans résumé', async () => {
    searchAllGenericList.mockResolvedValue({ total: 2, items: [
      { id: 101, display_name: 'Une répartition au nom très long' }, { id: 102, display_name: 'Une autre répartition au nom long' }] });
    const w = monter({ type: 'list', field: 'part_ids' });
    await flushPromises();
    expect(w.findAll('.pivot-cell-tag')).toHaveLength(2);
    expect(w.text()).not.toContain('valeur(s)');
    w.unmount();
  });

  it('cellule qui agrège : aucune requête de plus', async () => {
    const w = monter({ type: 'aggregate', field: 'hours', agg: 'sum' });
    await flushPromises();
    expect(searchAllGenericList).not.toHaveBeenCalled();
    w.unmount();
  });
});
