/**
 * Colonnes d'une fenêtre de liste (GenericListModal) : une colonne déclarée (`listConfig.columns`)
 * sur un champ calculé, absent du schéma de création, le prend dans le schéma de lecture, en lecture
 * seule (loupes du TRMD, lot 6 de proposition_pre_rentree.md) ; sans colonnes déclarées, rien ne
 * change.
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { ref } from 'vue';
import GenericListModal from './GenericListModal.vue';
import { RESOURCE_SCHEMA_KEY, createResourceSchema } from '../services/resourceSchema';

vi.mock('../services/api', () => ({ fetchAllGenericItems: async () => ({ total: 0, items: [] }) }));

const SPEC = { components: { schemas: {
  teachers_CreatePayload: { type: 'object', properties: { last_name: { type: 'string', title: 'Nom' }, code: { type: 'string', title: 'Code' } } },
  teachers_ReadPayload: { type: 'object', properties: {
    last_name: { type: 'string', title: 'Nom' }, code: { type: 'string', title: 'Code' },
    hsa_duration_minutes: { type: 'integer', title: 'HSA', format: 'duration' }, secret_total: { type: 'integer', title: 'Autre' },
  } },
} } };

function monter(listConfig?: Record<string, unknown>) {
  setActivePinia(createPinia());
  return mount(GenericListModal, {
    props: { resourceKey: 'teachers', readOnly: true, ...(listConfig ? { listConfig } : {}) },
    global: {
      provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(ref(SPEC) as never) },
      stubs: {
        BaseModal: { template: '<div><slot /><slot name="footer" /></div>' },
        GenericList: { name: 'GenericList', props: ['items', 'listConfig', 'source', 'fields', 'columns'], template: '<ul></ul>' },
      },
    },
  });
}

const fieldKeys = (w: any) => (w.findComponent({ name: 'GenericList' }).props('fields') as any[]).map((f) => f.key);

describe('GenericListModal — colonnes déclarées', () => {
  it('prend un champ calculé déclaré dans le schéma de lecture, en lecture seule', async () => {
    const w = monter({ columns: { last_name: { visibleByDefault: true }, hsa_duration_minutes: { visibleByDefault: true } } });
    await flushPromises();
    expect(fieldKeys(w)).toEqual(['last_name', 'code', 'hsa_duration_minutes']);
    const hsa = (w.findComponent({ name: 'GenericList' }).props('fields') as any[]).find((f) => f.key === 'hsa_duration_minutes');
    expect(hsa.readOnly).toBe(true);
  });

  it('sans colonnes déclarées, garde les champs du schéma de création', async () => {
    const w = monter();
    await flushPromises();
    expect(fieldKeys(w)).toEqual(['last_name', 'code']);
  });
});
