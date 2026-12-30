/**
 * Fraîcheur des données d'une liste servie par le serveur (décision n° 19 du suivi de l'audit,
 * architecture.md § 15.AT) : comme Odoo, une vue relit ses données à chaque ouverture. Une liste
 * revisitée s'affiche aussitôt depuis le cache (sans tableau grisé), puis le serveur est relu et
 * l'écran mis à jour ; la page préchargée n'est pas relue au moment où elle s'affiche, sauf passé
 * son court délai.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';

const searchGenericList = vi.fn();
const readGroup = vi.fn();

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: true, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
  searchGenericList: (...args: unknown[]) => searchGenericList(...args),
  searchAllGenericList: async () => ({ items: [], total: 0 }),
  searchGenericIds: async () => [],
  readGroup: (...args: unknown[]) => readGroup(...args),
}));

import GenericList from './GenericList.vue';
import { QUERY_CLIENT_CONFIG } from '../services/queryClientConfig';
import { PREFETCHED_PAGE_STALE_TIME } from '../composables/useServerListData';

interface SearchParams { offset?: number; limit?: number }
type Row = { id: number; name: string };

let rows: Row[];
const page = (params: SearchParams) => {
  const offset = params.offset ?? 0;
  const limit = params.limit ?? 30;
  return { total: rows.length, items: rows.slice(offset, offset + limit).map((row) => ({ ...row })) };
};

const FIELDS = [
  { key: 'name', label: 'Nom', type: 'text', sortable: true, filterable: true, groupable: false },
  { key: 'subject_id', label: 'Matière', type: 'select', resource: 'subjects', sortable: true, filterable: true, groupable: true },
  { key: 'duration_minutes', label: 'Durée', type: 'number', sortable: true, filterable: true, groupable: true },
];

function mountList(client: QueryClient, listConfig: Record<string, unknown> = {}): VueWrapper {
  return mount(GenericList, {
    props: {
      title: 'courses',
      columns: [{ key: 'name', label: 'Nom' }],
      fields: FIELDS as InstanceType<typeof GenericList>['$props']['fields'],
      source: { resource: 'courses', fields: ['id', 'name'] },
      listConfig: { editableInline: false, ...listConfig },
    },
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

const names = (w: VueWrapper) => w.findAll('tr.body-tr .checkbox-td input').map((input) => input.attributes('aria-label'));
const offsets = () => searchGenericList.mock.calls.map(([, params]) => (params as SearchParams).offset);
const greyed = (w: VueWrapper) => w.find('.table-wrapper').classes().includes('is-fetching');

/** Une réponse du serveur tenue en attente, à libérer dans le test. */
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => { resolve = done; });
  return { promise, resolve };
}

let client: QueryClient;
beforeEach(() => {
  document.body.innerHTML = '';
  setActivePinia(createPinia());
  rows = Array.from({ length: 95 }, (_, index) => ({ id: index + 1, name: `Cours ${index + 1}` }));
  searchGenericList.mockReset().mockImplementation(async (_resource: string, params: SearchParams) => page(params));
  readGroup.mockReset();
  client = new QueryClient({ ...QUERY_CLIENT_CONFIG, defaultOptions: { queries: { ...QUERY_CLIENT_CONFIG.defaultOptions?.queries, retry: false } } });
});
afterEach(() => {
  vi.restoreAllMocks();
  client.clear();
});

describe('GenericList — fraîcheur des données (staleTime 0)', () => {
  it('réglage de l\'application : données périmées dès leur lecture, pas de relecture au retour sur l\'onglet', () => {
    expect(QUERY_CLIENT_CONFIG.defaultOptions?.queries).toMatchObject({ staleTime: 0, refetchOnWindowFocus: false });
  });

  it('liste revisitée : affichée aussitôt depuis le cache, sans grisé, puis relue et mise à jour', async () => {
    const first = mountList(client);
    await settle();
    expect(names(first)[0]).toContain('Cours 1');
    first.unmount();

    // Un autre utilisateur a renommé le premier cours ; la relecture reste en attente.
    rows[0] = { id: 1, name: 'Cours 1 renommé' };
    const pending = deferred<ReturnType<typeof page>>();
    searchGenericList.mockClear().mockImplementationOnce(() => pending.promise);
    const second = mountList(client);
    await flushPromises();
    // Le cache s'affiche tout de suite : pas de chargement, pas de tableau grisé…
    expect(names(second)).toHaveLength(30);
    expect(names(second)[0]).toBe('Sélectionner « Cours 1 »');
    expect(greyed(second)).toBe(false);
    // … et le serveur est relu (une seule requête pour la page, malgré les observateurs du montage).
    expect(offsets().filter((offset) => offset === 0)).toHaveLength(1);
    pending.resolve(page({ offset: 0, limit: 30 }));
    await settle();
    expect(names(second)[0]).toBe('Sélectionner « Cours 1 renommé »');
    second.unmount();
  });

  it('autre vue de la même ressource : les lignes de la vue précédente restent, grisées, jusqu\'à la réponse', async () => {
    const w = mountList(client);
    await settle();
    const pending = deferred<ReturnType<typeof page>>();
    searchGenericList.mockClear().mockImplementationOnce(() => pending.promise);
    // Tri : une autre clé, sans cache.
    await w.findAll('.th-content')[0].trigger('click');
    await flushPromises();
    expect(names(w)[0]).toBe('Sélectionner « Cours 1 »');
    expect(greyed(w)).toBe(true);
    pending.resolve(page({ offset: 0, limit: 30 }));
    await settle();
    expect(greyed(w)).toBe(false);
    w.unmount();
  });

  it('page suivante préchargée : pas relue si l\'on clique aussitôt, relue passé son délai', async () => {
    const w = mountList(client);
    await settle();
    expect(offsets()).toEqual([0, 30]);
    searchGenericList.mockClear();
    await w.find('button[aria-label="Page suivante"]').trigger('click');
    await settle();
    expect(names(w)[0]).toBe('Sélectionner « Cours 31 »');
    // Seule la page d'après est préchargée : la page 2 n'est pas relue.
    expect(offsets()).toEqual([60]);

    // Retour à la page 1 : relue (périmée) ; la réponse est identique, rien n'est préchargé de nouveau.
    searchGenericList.mockClear();
    await w.find('button[aria-label="Page précédente"]').trigger('click');
    await settle();
    expect(offsets()).toEqual([0]);

    // Passé le délai de la page préchargée, la page 2 s'affiche depuis le cache et se relit.
    const now = Date.now();
    vi.spyOn(Date, 'now').mockReturnValue(now + PREFETCHED_PAGE_STALE_TIME + 1000);
    searchGenericList.mockClear();
    await w.find('button[aria-label="Page suivante"]').trigger('click');
    await flushPromises();
    expect(names(w)[0]).toBe('Sélectionner « Cours 31 »');
    await settle();
    expect(offsets()).toContain(30);
    w.unmount();
  });

  it('sous-groupes dépliés d\'office : revisités, ils s\'affichent depuis le cache pendant leur relecture', async () => {
    const subgroups = () => ({ length: 1, groups: [{ duration_minutes: 60, __count: 2, __domain: [['subject_id', '=', 1], ['duration_minutes', '=', 60]], __records: rows.slice(0, 2) }] });
    readGroup.mockImplementation(async (_resource: string, params: { groupby: string[] }) => (
      params.groupby[0] === 'subject_id'
        ? { length: 1, groups: [{ subject_id: [1, 'Maths'], __count: 2, __domain: [['subject_id', '=', 1]] }] }
        : subgroups()
    ));
    const listConfig = { groupBy: ['subject_id', 'duration_minutes'], autoExpandLevel: 2 };
    const first = mountList(client, listConfig);
    await settle();
    expect(names(first)).toEqual(['Sélectionner « Cours 1 »', 'Sélectionner « Cours 2 »']);
    first.unmount();

    // Relecture des sous-groupes tenue en attente.
    const pending = deferred<ReturnType<typeof subgroups>>();
    const topLevel = readGroup.getMockImplementation()!;
    readGroup.mockImplementation((resource: string, params: { groupby: string[] }) => (
      params.groupby[0] === 'subject_id' ? topLevel(resource, params) : pending.promise
    ));
    const second = mountList(client, listConfig);
    await settle();
    expect(readGroup.mock.calls.filter(([, params]) => (params as { groupby: string[] }).groupby[0] === 'duration_minutes')).toHaveLength(2);
    expect(names(second)).toEqual(['Sélectionner « Cours 1 »', 'Sélectionner « Cours 2 »']);
    rows[0] = { id: 1, name: 'Cours 1 renommé' };
    pending.resolve(subgroups());
    await settle();
    expect(names(second)[0]).toBe('Sélectionner « Cours 1 renommé »');
    second.unmount();
  });
});
