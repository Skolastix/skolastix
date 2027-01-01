/**
 * Chargement des données de l'application (composables/appDataLoading.ts, architecture.md § 15.AT,
 * « Fraîcheur des données ») : au démarrage, la liste affichée n'est lue qu'une fois — le premier
 * chargement ne lit que les données des modules, sans invalider la liste que l'écran vient de lire ou
 * lit — ; un rechargement après un jeton d'écriture périmé relit toujours la liste affichée.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { defineComponent, h, ref, shallowRef } from 'vue';
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';

const searchGenericList = vi.fn();

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: true, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
  searchGenericList: (...args: unknown[]) => searchGenericList(...args),
  searchAllGenericList: async () => ({ items: [], total: 0 }),
  searchGenericIds: async () => [],
}));

import GenericList from '../components/GenericList.vue';
import { QUERY_CLIENT_CONFIG } from '../services/queryClientConfig';
import { createResourceSchema, type OpenApiSpec } from '../services/resourceSchema';
import { resetModuleRegistry } from '../modules/registry';
import { useListFormScreen, type ListFormScreen } from './useListFormScreen';
import { createAppDataLoading, type AppDataLoading } from './appDataLoading';

const SPEC: OpenApiSpec = {
  components: {
    schemas: {
      teachers_CreatePayload: { properties: { name: { type: 'string', title: 'Nom' } } },
      teachers_ReadPayload: { properties: { id: { type: 'integer' }, name: { type: 'string', title: 'Nom' } } },
    },
  },
  paths: {},
};
const listLeaf = {
  id: 'teachers', title: 'Enseignants',
  panels: [{ id: 'teachers_list', component: 'GenericList', resourceKey: 'teachers' }],
};

interface SearchParams { offset?: number; limit?: number }
const rows = Array.from({ length: 40 }, (_, index) => ({ id: index + 1, name: `Enseignant ${index + 1}` }));
const page = (params: SearchParams) => {
  const offset = params.offset ?? 0;
  const limit = params.limit ?? 30;
  return { total: rows.length, items: rows.slice(offset, offset + limit).map((row) => ({ ...row })) };
};
/** Lectures de la première page de la liste affichée. */
const firstPageReads = () => searchGenericList.mock.calls.filter(([resource, params]) => (
  resource === 'teachers' && ((params as SearchParams).offset ?? 0) === 0
));

let client: QueryClient;
let screen: ListFormScreen;
let dataLoading: AppDataLoading;
const reloadModuleData = vi.fn();

// Ce que fait App.vue : le contrôleur des écrans génériques, la liste de la feuille affichée une fois
// celle-ci classée, et le chargement des données branché sur les deux.
function mountApp(): VueWrapper {
  const Host = defineComponent({
    setup() {
      screen = useListFormScreen({ resourceSchema: createResourceSchema(shallowRef(SPEC)), modulesActivated: ref(true), reloadModuleData });
      dataLoading = createAppDataLoading({ reloadModuleData, refreshActiveGenericPanel: screen.refreshActiveGenericPanel });
      return () => (screen.activeTab.value === 'admin'
        ? h(GenericList, {
          title: 'teachers',
          columns: [{ key: 'name', label: 'Nom' }],
          fields: [{ key: 'name', label: 'Nom', type: 'text', sortable: true, filterable: true, groupable: false }],
          source: { resource: 'teachers', fields: ['id', 'name'] },
          listConfig: { editableInline: false },
        })
        : h('div'));
    },
  });
  return mount(Host, {
    attachTo: document.body,
    global: {
      plugins: [[VueQueryPlugin, { queryClient: client }]],
      stubs: { GenericWizard: true, DataExportDialog: true, BaseModal: { template: '<div><slot /></div>' } },
    },
  });
}

async function settle() {
  for (let i = 0; i < 6; i += 1) {
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => { resolve = done; });
  return { promise, resolve };
}

beforeEach(() => {
  document.body.innerHTML = '';
  setActivePinia(createPinia());
  resetModuleRegistry();
  reloadModuleData.mockReset();
  searchGenericList.mockReset().mockImplementation(async (_resource: string, params: SearchParams) => page(params));
  client = new QueryClient({ ...QUERY_CLIENT_CONFIG, defaultOptions: { queries: { ...QUERY_CLIENT_CONFIG.defaultOptions?.queries, retry: false } } });
});
afterEach(() => {
  resetModuleRegistry();
  client.clear();
});

describe('chargement des données de l\'application', () => {
  it('au démarrage, la liste affichée est lue une seule fois (sa première page déjà revenue)', async () => {
    const w = mountApp();
    await screen.onLeafChange(listLeaf, ['teachers']);
    await settle();
    expect(firstPageReads()).toHaveLength(1);

    dataLoading.loadAtStartup();
    await settle();
    expect(firstPageReads()).toHaveLength(1);
    // Les données des modules sont lues, en premier chargement (sans invalidation).
    expect(reloadModuleData).toHaveBeenCalledWith({ initial: true });
    expect(w.findAll('tr.body-tr')).toHaveLength(30);
    w.unmount();
  });

  it('au démarrage, la lecture en vol de la liste n\'est pas relancée', async () => {
    const pending = deferred<ReturnType<typeof page>>();
    searchGenericList.mockImplementationOnce(() => pending.promise);
    const w = mountApp();
    await screen.onLeafChange(listLeaf, ['teachers']);
    await flushPromises();
    expect(firstPageReads()).toHaveLength(1);

    dataLoading.loadAtStartup();
    await flushPromises();
    pending.resolve(page({ offset: 0, limit: 30 }));
    await settle();
    expect(firstPageReads()).toHaveLength(1);
    expect(w.findAll('tr.body-tr')).toHaveLength(30);
    w.unmount();
  });

  it('un rechargement après un jeton d\'écriture périmé relit la liste affichée et les données des modules', async () => {
    const w = mountApp();
    await screen.onLeafChange(listLeaf, ['teachers']);
    await settle();
    dataLoading.loadAtStartup();
    await settle();
    expect(firstPageReads()).toHaveLength(1);

    dataLoading.reloadAll();
    await settle();
    expect(firstPageReads()).toHaveLength(2);
    expect(reloadModuleData).toHaveBeenLastCalledWith();
    w.unmount();
  });
});
