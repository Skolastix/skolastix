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
import type { FieldDef } from '../types/ui';

vi.mock('../services/api', () => ({ fetchAllGenericItems: async () => ({ total: 0, items: [] }) }));
const runOpening = vi.fn(async () => true);
vi.mock('../services/openings', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/openings')>()),
  runOpening: (...args: unknown[]) => runOpening(...(args as [])),
  screenTitleFor: async (resource: string) => (resource === 'teachers' ? 'Enseignants' : null),
}));

const SPEC = { components: { schemas: {
  teachers_CreatePayload: { type: 'object', properties: { last_name: { type: 'string', title: 'Nom' }, code: { type: 'string', title: 'Code' } } },
  teachers_ReadPayload: { type: 'object', properties: {
    last_name: { type: 'string', title: 'Nom' }, code: { type: 'string', title: 'Code' },
    hsa_duration_minutes: { type: 'integer', title: 'HSA', format: 'duration' }, secret_total: { type: 'integer', title: 'Autre' },
  } },
} } };

function monter(listConfig?: Record<string, unknown>, extra: Record<string, unknown> = {}) {
  setActivePinia(createPinia());
  return mount(GenericListModal, {
    props: { resourceKey: 'teachers', readOnly: true, ...(listConfig ? { listConfig } : {}), ...extra },
    global: {
      provide: { [RESOURCE_SCHEMA_KEY as symbol]: createResourceSchema(ref(SPEC) as never) },
      stubs: {
        BaseModal: { template: '<div><slot /><slot name="footer" /></div>' },
        GenericList: { name: 'GenericList', props: ['items', 'listConfig', 'source', 'fields', 'columns'], template: '<ul></ul>' },
      },
    },
  });
}

// Champs reçus par la liste (bouchon sans types : ses props sont lues telles quelles).
const listFieldsOf = (w: ReturnType<typeof monter>) => w.findComponent({ name: 'GenericList' }).props('fields') as FieldDef[];
const fieldKeys = (w: ReturnType<typeof monter>) => listFieldsOf(w).map((f) => f.key);

describe('GenericListModal — colonnes déclarées', () => {
  it('prend un champ calculé déclaré dans le schéma de lecture, en lecture seule', async () => {
    const w = monter({ columns: { last_name: { visibleByDefault: true }, hsa_duration_minutes: { visibleByDefault: true } } });
    await flushPromises();
    expect(fieldKeys(w)).toEqual(['last_name', 'code', 'hsa_duration_minutes']);
    const hsa = listFieldsOf(w).find((f) => f.key === 'hsa_duration_minutes');
    expect(hsa?.readOnly).toBe(true);
  });

  it('sans colonnes déclarées, garde les champs du schéma de création', async () => {
    const w = monter();
    await flushPromises();
    expect(fieldKeys(w)).toEqual(['last_name', 'code']);
  });

  it('« Ouvrir dans l\'écran » ouvre l\'écran de la ressource sur les enregistrements de la fenêtre', async () => {
    runOpening.mockClear();
    const w = monter(undefined, { draftItems: [{ id: 3, last_name: 'Bernard' }, { id: 'new_1', last_name: '' }, { id: 5, last_name: 'Henry' }] });
    await flushPromises();
    const button = w.find('.open-in-screen');
    expect(button.text()).toBe('Ouvrir dans l\'écran « Enseignants »');
    await button.trigger('click');
    await flushPromises();
    expect(runOpening).toHaveBeenCalledWith({ resource: 'teachers', ids: [3, 5] });
    expect(w.emitted('close')).toBeTruthy();
  });

  it('pas de bouton sans écran pour la ressource, ni en mode sélection', async () => {
    const sans = monter(undefined, { resourceKey: 'rooms', draftItems: [{ id: 1 }] });
    await flushPromises();
    expect(sans.find('.open-in-screen').exists()).toBe(false);
    const selection = monter(undefined, { selectMode: 'single' });
    await flushPromises();
    expect(selection.find('.open-in-screen').exists()).toBe(false);
  });
});
