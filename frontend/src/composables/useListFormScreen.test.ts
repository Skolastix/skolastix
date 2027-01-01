/**
 * Contrôleur des écrans génériques (audit d'architecture GEN-1, composables/useListFormScreen.ts) :
 * sorti d'App.vue, il se teste seul — classement de la feuille, maître/détail, suppression avec
 * confirmation, duplication, état d'URL.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { defineComponent, h, nextTick, ref, shallowRef } from 'vue';
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  fetchAllGenericItems: vi.fn(async () => ({ total: 0, items: [] })),
  searchGenericList: vi.fn(async (_resource: string, params: { filters?: { ids?: string } }) => ({
    total: 1,
    items: (params.filters?.ids || '').split(',').filter(Boolean).map((id) => ({ id: Number(id), name: `Fiche ${id}`, service_ids: [7, 8] })),
  })),
  fetchDefaults: vi.fn(async () => ({ school_id: 1 })),
  deleteGenericItem: vi.fn(async () => ({ status: 'success' })),
  deleteGenericItems: vi.fn(async () => ({ status: 'success', deleted: 2 })),
  copyGenericItems: vi.fn(async (_resource: string, ids: number[]) => ids.map((id) => ({ id: id + 100 }))),
  updateGenericItem: vi.fn(),
}));

import * as api from '../services/api';
import { createResourceSchema, type OpenApiSpec } from '../services/resourceSchema';
import { activateModules, resetModuleRegistry } from '../modules/registry';
import { useListFormScreen, type ListFormScreen } from './useListFormScreen';
import { useNotificationStore } from '../stores/notifications';
import { ApiError } from '../services/apiError';

const SPEC: OpenApiSpec = {
  components: {
    schemas: {
      teachers_CreatePayload: { properties: { name: { type: 'string', title: 'Nom' }, service_ids: { type: 'array', title: 'Services' } } },
      teachers_ReadPayload: { properties: { id: { type: 'integer' }, name: { type: 'string', title: 'Nom' }, create_date: { type: 'string', format: 'date-time', title: 'Créé le' } } },
      services_CreatePayload: { properties: { label: { type: 'string', title: 'Libellé' } } },
      services_ReadPayload: { properties: { id: { type: 'integer' }, label: { type: 'string', title: 'Libellé' } } },
    },
  },
  paths: { '/api/generic/teachers/read_group': {}, '/api/generic/services/read_group': {} },
};

const listLeaf = {
  id: 'teachers', title: 'Enseignants',
  panels: [{ id: 'teachers_list', component: 'GenericList', resourceKey: 'teachers' }, { id: 'teachers_form', component: 'GenericForm', resourceKey: 'teachers' }],
};
const masterDetailLeaf = {
  id: 'services_by_teacher', title: 'Services par enseignant',
  panels: [
    { id: 'teachers_list', component: 'GenericList', resourceKey: 'teachers' },
    { id: 'services_list', component: 'GenericList', role: 'detail' as const, resourceKey: 'services', listConfig: { filterFromMasterField: 'service_ids', filterByField: 'id' } },
  ],
};

let screen: ListFormScreen;
const reloadModuleData = vi.fn();

function mountScreen(spec: OpenApiSpec | null = SPEC) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const Host = defineComponent({
    setup() {
      screen = useListFormScreen({ resourceSchema: createResourceSchema(shallowRef(spec)), modulesActivated: ref(true), reloadModuleData });
      return () => h('div');
    },
  });
  return mount(Host, { global: { plugins: [createPinia(), [VueQueryPlugin, { queryClient }]] } });
}

beforeEach(() => {
  vi.clearAllMocks();
  resetModuleRegistry();
  window.history.replaceState({}, '', '/');
});
afterEach(() => resetModuleRegistry());

describe('contrôleur des écrans génériques', () => {
  it('classe la feuille : écran générique, ou page de module déclarée par son module', async () => {
    await activateModules(['grid'], { './grid/index.ts': async () => ({ default: { panels: { GridPage: async () => ({}) }, pages: ['GridPage'] } }) });
    mountScreen();
    await screen.onLeafChange(listLeaf, ['teachers']);
    expect(screen.activeTab.value).toBe('admin');
    expect(screen.activeAdminModel.value).toBe('teachers');
    await screen.onLeafChange({ id: 'grid', title: 'Grille', panels: [{ id: 'g', component: 'GridPage' }] }, ['grid']);
    expect(screen.activeTab.value).toBe('page');
  });

  it('liste maître servie par le serveur, avec ses colonnes et ses champs tirés du schéma', async () => {
    mountScreen();
    await screen.onLeafChange(listLeaf, ['teachers']);
    expect(screen.masterListSource.value).toMatchObject({ resource: 'teachers' });
    expect(screen.columnsConfig.value.map((c) => c.key)).toEqual(['name']);
    const fields = screen.formFieldsConfig.value;
    expect(fields.find((f) => f.key === 'name')).toMatchObject({ label: 'Nom', type: 'text' });
    // Champ d'audit : toujours dans les champs du modèle, en lecture seule.
    expect(fields.find((f) => f.key === 'create_date')).toMatchObject({ technical: true, readOnly: true, dateTime: true });
  });

  it('maître/détail : la liste détail est filtrée par les valeurs du maître choisi', async () => {
    mountScreen();
    await screen.onLeafChange(masterDetailLeaf, ['services_by_teacher']);
    expect(screen.detailListSource.value).toEqual({ resource: 'services', domain: [['id', 'in', []]] });
    // La ligne du maître n'est pas chargée : relue par son identifiant.
    await screen.onSelectionChangeGeneric([3]);
    await flushPromises();
    expect(api.searchGenericList).toHaveBeenCalledWith('teachers', expect.objectContaining({ filters: { ids: '3' } }));
    expect(screen.detailListSource.value).toEqual({ resource: 'services', domain: [['id', 'in', [7, 8]]] });
  });

  it('ouvre la fiche relue depuis une ligne, puis crée avec les valeurs par défaut du serveur', async () => {
    mountScreen();
    await screen.onLeafChange(listLeaf, ['teachers']);
    await screen.onSelectionChangeGeneric([5]);
    await flushPromises();
    expect(screen.formModel.value).toMatchObject({ id: 5, name: 'Fiche 5' });
    expect(screen.isEditing.value).toBe(true);
    await screen.onAddGeneric();
    expect(api.fetchDefaults).toHaveBeenCalledWith('teachers', {});
    // Liste éditable en ligne (défaut) : un brouillon en tête de la page.
    expect(screen.mainDraftRows.value[0]).toMatchObject({ school_id: 1 });
    expect(String(screen.mainDraftRows.value[0].id)).toMatch(/^new_/);
  });

  it('supprime après confirmation, et annonce la modification de la ressource', async () => {
    mountScreen();
    await screen.onLeafChange(listLeaf, ['teachers']);
    const mutated = vi.fn();
    window.addEventListener('resource:mutated', mutated);
    await screen.onDeleteManyGeneric([{ id: 1, name: 'A' }, { id: 2, name: 'B' }]);
    expect(screen.showDeleteConfirmModal.value).toBe(true);
    expect(screen.deleteConfirmMessage.value).toContain('2');
    expect(api.deleteGenericItems).not.toHaveBeenCalled();
    await screen.onConfirmPendingDelete();
    expect(api.deleteGenericItems).toHaveBeenCalledWith('teachers', [1, 2]);
    expect(mutated).toHaveBeenCalledTimes(1);
    expect(useNotificationStore().notifications.at(-1)?.type).toBe('success');
    window.removeEventListener('resource:mutated', mutated);
  });

  it('un brouillon se retire sans confirmation ni appel au serveur', async () => {
    mountScreen();
    await screen.onLeafChange(listLeaf, ['teachers']);
    screen.mainDraftRows.value = [{ id: 'new_1' }];
    await screen.onDeleteGeneric({ id: 'new_1' });
    expect(screen.mainDraftRows.value).toEqual([]);
    expect(screen.showDeleteConfirmModal.value).toBe(false);
  });

  it('suppression demandée par un module : la promesse dit si elle a eu lieu', async () => {
    mountScreen();
    const refused = screen.deleteRecordsFor('courses', [{ id: 9 }]);
    await nextTick();
    screen.onCancelPendingDelete();
    expect(await refused).toBe(false);
    const accepted = screen.deleteRecordsFor('courses', [{ id: 9 }]);
    await nextTick();
    await screen.onConfirmPendingDelete();
    expect(await accepted).toBe(true);
    expect(api.deleteGenericItem).toHaveBeenCalledWith('courses', 9);
  });

  it('duplique en une requête et sélectionne les copies (fiche en panneau)', async () => {
    mountScreen();
    await screen.onLeafChange(listLeaf, ['teachers']);
    expect(screen.isDuplicable('teachers', listLeaf.panels[0])).toBe(true);
    expect(screen.isDuplicable('teachers', { access: { create: false } })).toBe(false);
    await screen.duplicateRecords([{ id: 1 }, { id: 2 }]);
    expect(api.copyGenericItems).toHaveBeenCalledWith('teachers', [1, 2]);
    expect(screen.urlSelectedIds.value).toEqual([101, 102]);
  });

  it('reflète l\'écran dans l\'URL et le restaure au retour navigateur', async () => {
    mountScreen();
    await screen.onLeafChange(listLeaf, ['annuaire', 'teachers']);
    await screen.onSelectionChangeGeneric([5]);
    await flushPromises();
    expect(window.location.pathname).toBe('/annuaire/teachers');
    expect(new URLSearchParams(window.location.search).get('id')).toBe('5');
    window.history.pushState({}, '', '/annuaire/rooms?id=8');
    await screen.onPopState();
    expect(screen.urlPathIds.value).toEqual(['annuaire', 'rooms']);
    expect(screen.urlSelectedIds.value).toEqual(['8']);
  });

  it('édition en ligne refusée : la liste montre le refus dans ses cellules, sinon la notification', async () => {
    mountScreen();
    await screen.onLeafChange(listLeaf, ['teachers']);
    const refusal = new ApiError('Données invalides.', {
      status: 422, code: 'VALIDATION_ERROR', details: { fields: [{ field: 'name', label: 'Nom', message: 'Nom requis.' }] },
    });
    vi.mocked(api.updateGenericItem).mockRejectedValue(refusal);
    const notifications = useNotificationStore();
    const shownInCells = vi.fn(() => true);
    await screen.onUpdateGenericInline({ id: 4, name: '' }, { rejected: shownInCells });
    expect(shownInCells).toHaveBeenCalledWith(refusal);
    expect(notifications.notifications).toHaveLength(0);
    await screen.onUpdateGenericInline({ id: 4, name: '' }, { rejected: () => false });
    expect(notifications.notifications.map((n) => n.message)).toEqual(['Données invalides.']);
  });
});
