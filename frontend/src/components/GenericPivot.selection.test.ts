/**
 * GenericPivot : sélection et compteur neutres (audit d'architecture GEN-6 point 5). Le pivot peut
 * porter sur n'importe quelle ressource : le compteur dit « N lignes sélectionnées », ou le libellé
 * fourni par le ui.json (`pivotConfig.selectionLabel`, `%{count}` remplacé) ; une action groupée
 * reçoit les identifiants des enregistrements couverts par les cellules cochées.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { VueQueryPlugin, QueryClient } from '@tanstack/vue-query';

const callClassMethod = vi.fn();
vi.mock('../services/api', () => ({
  // Compte courant (filtres personnalisés partagés du bouton « Filtrer »).
  fetchWhoAmICached: async () => ({ id: 1 }),
  deleteGenericItem: vi.fn(),
  fetchAllGenericItems: async (resource: string) => (resource === 'widgets'
    ? { items: [
        { id: 1, family_id: 10, place_id: 20, weight: 2 },
        { id: 2, family_id: 10, place_id: 20, weight: 3 },
        { id: 3, family_id: 11, place_id: 21, weight: 1 },
      ] }
    : resource === 'families'
      ? { items: [{ id: 10, display_name: 'A' }, { id: 11, display_name: 'B' }] }
      : { items: [{ id: 20, display_name: 'X' }, { id: 21, display_name: 'Y' }] }),
  fetchGenericActions: async () => [{ id: 'do_bulk', label: 'Agir', type: 'bulk_api' }],
  callClassMethod: (...args: unknown[]) => callClassMethod(...args),
}));

import GenericPivot from './GenericPivot.vue';
import { RESOURCE_SCHEMA_KEY, createResourceSchema } from '../services/resourceSchema';

const spec = {
  components: {
    schemas: {
      widgets_Read: {
        properties: {
          family_id: { title: 'Famille', resource: 'families' },
          place_id: { title: 'Lieu', resource: 'places' },
          weight: { title: 'Poids' },
        },
      },
    },
  },
};

function monter(selectionLabel?: string) {
  const pivotConfig = {
    row: { field: 'family_id' },
    matrix: { field: 'place_id', cell: { type: 'aggregate' as const, field: 'weight', agg: 'sum' } },
    ...(selectionLabel ? { selectionLabel } : {}),
  };
  return mount(GenericPivot, {
    props: { resourceKey: 'widgets', pivotConfig },
    global: {
      plugins: [[VueQueryPlugin, { queryClient: new QueryClient() }]],
      provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(ref(spec) as never) },
      stubs: { BaseIcon: true, GenericListModal: true },
    },
  });
}

async function cocherToutes(w: VueWrapper) {
  for (const box of w.findAll('.pivot-cell-checkbox')) await box.setValue(true);
}

describe('GenericPivot — sélection', () => {
  beforeEach(() => callClassMethod.mockReset());

  it('compteur neutre par défaut, et l\'action reçoit les enregistrements couverts', async () => {
    callClassMethod.mockResolvedValue({});
    const w = monter();
    await flushPromises();
    await cocherToutes(w);
    expect(w.find('.selection-badge').text()).toBe('3 lignes sélectionnées');
    await w.findAll('.pivot-toolbar button').find((b) => b.text().includes('Agir'))!.trigger('click');
    await flushPromises();
    expect(callClassMethod).toHaveBeenCalledWith('widgets', 'do_bulk', { kwargs: { ids: [1, 2, 3] } });
    w.unmount();
  });

  it('libellé fourni par le ui.json, nombre remplacé', async () => {
    const w = monter('Services sélectionnés : %{count}');
    await flushPromises();
    await w.findAll('.pivot-cell-checkbox')[0].setValue(true);
    expect(w.find('.selection-badge').text()).toBe('Services sélectionnés : 2');
    w.unmount();
  });
});
