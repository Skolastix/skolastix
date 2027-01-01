/**
 * Filtres prédéfinis groupés (`listConfig.predefinedFilters[].group`, séparateurs de filtres
 * d'Odoo) : les filtres cochés d'un même groupe se combinent en OU, les groupes entre eux en ET ;
 * sans groupe, tous les filtres cochés restent en OU, comme avant.
 */
import { describe, it, expect } from 'vitest';
import { computed, defineComponent, h } from 'vue';
import { mount } from '@vue/test-utils';
import { useListFilters } from './useListFilters';
import type { ListConfig } from './listTypes';

const SIMPLE = [['is_composed', '=', false]];
const PARENTS = [['is_composed', '=', true]];
const INCOMPLETE = [['decomposition_status', '!=', 'FULLY_VENTILATED']];

function filters(predefinedFilters: { name: string; domain: unknown; group?: string }[]) {
  let api: ReturnType<typeof useListFilters> | undefined;
  mount(defineComponent({
    setup() {
      api = useListFilters({ title: '', listConfig: { predefinedFilters } as ListConfig }, computed(() => false));
      return () => h('div');
    },
  }));
  return api!;
}

describe('useListFilters — filtres prédéfinis groupés', () => {
  it('combine en OU les filtres cochés d’un même groupe', () => {
    const api = filters([
      { name: 'Simples', group: 'structure', domain: SIMPLE },
      { name: 'Parents', group: 'structure', domain: PARENTS },
    ]);
    api.activePredefinedNames.value = new Set(['Simples', 'Parents']);
    expect(api.activeDomain.value).toEqual(['|', ...SIMPLE, ...PARENTS]);
  });

  it('combine en ET les groupes entre eux', () => {
    const api = filters([
      { name: 'Simples', group: 'structure', domain: SIMPLE },
      { name: 'Parents', group: 'structure', domain: PARENTS },
      { name: 'Incomplets', group: 'decomposition', domain: INCOMPLETE },
    ]);
    api.activePredefinedNames.value = new Set(['Parents', 'Incomplets']);
    expect(api.activeDomain.value).toEqual([...PARENTS, ...INCOMPLETE]);
  });

  it('garde le OU pour des filtres sans groupe', () => {
    const api = filters([
      { name: 'Parents', domain: PARENTS },
      { name: 'Incomplets', domain: INCOMPLETE },
    ]);
    api.activePredefinedNames.value = new Set(['Parents', 'Incomplets']);
    expect(api.activeDomain.value).toEqual(['|', ...PARENTS, ...INCOMPLETE]);
  });
});
