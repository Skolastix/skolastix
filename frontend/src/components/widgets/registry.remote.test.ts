/**
 * Widgets de relation du registre (widgets/registry.ts) : une relation sans options fournies cherche
 * ses choix au serveur (`remote`, audit FRONT-1), avec le domaine du champ résolu sur la fiche, et
 * sans la fiche elle-même pour un champ qui désigne sa propre ressource (`excludeValues`). Avec des
 * options fournies, le domaine les filtre sur place, comme avant.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import { h } from 'vue';

vi.mock('../../services/api', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  apiFetch: async () => ({ ok: true, json: async () => ({}) }),
}));

import { resolveWidget } from './registry';
import SearchableSelect from '../SearchableSelect.vue';

import type { RelationConfig } from '../../composables/useRelationAutocomplete';
import type { WidgetField } from './fields/fieldWidget';
function relationOf(attrs: Record<string, unknown> & { field: WidgetField }) {
  const widget = resolveWidget(undefined, attrs.field, 'form')!.component;
  const wrapper = mount({ render: () => h(widget, attrs) }, { global: { stubs: { GenericListModal: true } } });
  const select = wrapper.findComponent(SearchableSelect);
  return { relation: select.props('relation') as RelationConfig, options: select.props('options') as Array<{ value: unknown }>, wrapper };
}

describe('registre — many2one sans options fournies', () => {
  it('cherche au serveur, domaine résolu sur la fiche, la fiche elle-même exclue', () => {
    const { relation, options, wrapper } = relationOf({
      field: { key: 'parent_id', resource: 'courses', label: 'Parent', widgetParams: { domain: [['school_id', '=', { field: 'model.school_id' }]] } },
      parentRecord: { id: 5, school_id: 2 },
      modelValue: null,
      options: [],
      excludeValues: [5],
    });
    expect(options).toEqual([]);
    expect(relation).toMatchObject({ resource: 'courses', remote: true, domain: [['school_id', '=', 2], ['id', 'not in', [5]]] });
    expect(relation.allowedIds).toBeUndefined();
    wrapper.unmount();
  });

  it('avec des options fournies : filtrées sur place par le domaine, pas de recherche au serveur', () => {
    const { relation, options, wrapper } = relationOf({
      field: { key: 'kind_id', resource: 'kinds', domain: [['active', '=', true]] },
      parentRecord: {},
      modelValue: null,
      options: [
        { value: 1, label: 'Actif', rawData: { id: 1, active: true } },
        { value: 2, label: 'Archivé', rawData: { id: 2, active: false } },
      ],
    });
    expect(relation.remote).toBeUndefined();
    expect(options.map((o) => o.value)).toEqual([1]);
    expect(relation.allowedIds).toEqual([1]);
    wrapper.unmount();
  });
});
