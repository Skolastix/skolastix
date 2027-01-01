/**
 * Actions par ligne des listes (architecture.md, « Actions par ligne des listes ») : un bouton par
 * action déclarée dans listConfig.rowActions, montré seulement pour les lignes qui satisfont son
 * domaine ; un clic appelle la méthode sur l'enregistrement de la ligne, ou passe par le
 * gestionnaire du parent (liste intégrée).
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

const callInstanceMethod = vi.fn<(...args: unknown[]) => Promise<Record<string, unknown>>>(async () => ({ status: 'ok' }));

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
  callInstanceMethod: (...args: unknown[]) => callInstanceMethod(...args),
}));

const navigate = vi.fn();
const openRecordForm = vi.fn(async () => null);
vi.mock('../modules/registry', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../modules/registry')>()),
  getAppHost: () => ({ navigate, openRecordForm }),
}));
vi.mock('../services/screens', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/screens')>()),
  loadScreens: async () => [{ id: 'teachers_setting', path: ['ressources_root', 'teachers_setting'], title: 'Enseignants', resources: ['teachers'], panels: [] }],
}));

import GenericList from './GenericList.vue';
import type { FieldDef, GenericListProps } from './list/listTypes';
import type { RowAction } from '../types/ui';

const FIELDS: FieldDef[] = [{ key: 'name', label: 'Nom', type: 'text' }];

const ITEMS = [
  { id: 1, name: 'Maths 4B', placed: true },
  { id: 2, name: 'ULIS', placed: false },
];

const ACTION: RowAction = { id: 'assign', label: 'Affecter', method: 'rpc_assign', domain: [['placed', '=', true]] };

async function monter(props: Partial<GenericListProps> = {}) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'courses',
      columns: [{ key: 'name', label: 'Nom' }],
      fields: FIELDS,
      items: ITEMS,
      listConfig: { disableDelete: true, rowActions: [ACTION] },
      ...props,
    },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true, BaseModal: { template: '<div><slot /></div>' } } },
  });
  await flushPromises();
  return wrapper;
}

beforeEach(() => { document.body.innerHTML = ''; callInstanceMethod.mockClear(); });

describe('GenericList — actions par ligne', () => {
  it('un bouton seulement pour les lignes qui satisfont le domaine', async () => {
    const w = await monter();
    const rows = w.findAll('tr.body-tr');
    expect(rows[0].find('.btn-row-action').text()).toBe('Affecter');
    expect(rows[1].find('.btn-row-action').exists()).toBe(false);
  });

  it('appelle la méthode sur l’enregistrement de la ligne et signale la ressource modifiée', async () => {
    const mutated = vi.fn();
    window.addEventListener('resource:mutated', mutated);
    const w = await monter();
    await w.find('.btn-row-action').trigger('click');
    await flushPromises();
    expect(callInstanceMethod).toHaveBeenCalledWith('courses', 1, 'rpc_assign');
    expect(mutated).toHaveBeenCalled();
    window.removeEventListener('resource:mutated', mutated);
  });

  it('passe par le gestionnaire du parent quand il est fourni (liste intégrée)', async () => {
    const handler = vi.fn(async () => {});
    const w = await monter({ rowActionHandler: handler });
    await w.find('.btn-row-action').trigger('click');
    await flushPromises();
    expect(handler).toHaveBeenCalledWith(ACTION, ITEMS[0]);
    expect(callInstanceMethod).not.toHaveBeenCalled();
  });

  it('ouvre l’enregistrement de la ligne sur l’écran de sa ressource (open: current)', async () => {
    // Loupes du TRMD (proposition_pre_rentree.md, lot 6) : « Ouvrir la fiche », sans code serveur.
    navigate.mockClear(); openRecordForm.mockClear();
    const open: RowAction = { id: 'open', label: 'Ouvrir la fiche', open: 'current' };
    const w = await monter({ title: 'teachers', listConfig: { disableDelete: true, rowActions: [open] } });
    await w.find('.btn-row-action').trigger('click');
    await flushPromises();
    expect(navigate).toHaveBeenCalledTimes(1);
    expect(navigate.mock.calls[0][0]).toContain('teachers_setting');
    expect(navigate.mock.calls[0][0]).toContain('id=1');
    expect(callInstanceMethod).not.toHaveBeenCalled();
  });

  it('ouvre la ligne en fenêtre (open: new), ou à défaut d’écran', async () => {
    navigate.mockClear(); openRecordForm.mockClear();
    const w = await monter({ title: 'courses', listConfig: { disableDelete: true, rowActions: [{ id: 'open', label: 'Voir', open: 'current' }] } });
    await w.find('.btn-row-action').trigger('click');
    await flushPromises();
    expect(navigate).not.toHaveBeenCalled();
    expect(openRecordForm).toHaveBeenCalledWith('courses', { id: 1, wide: true });
  });

  it('exécute l’ouverture renvoyée par la méthode (écran de la ressource, filtré)', async () => {
    navigate.mockClear();
    callInstanceMethod.mockResolvedValueOnce({ open: { resource: 'teachers', ids: [4, 6] } });
    const w = await monter();
    await w.find('.btn-row-action').trigger('click');
    await flushPromises();
    expect(callInstanceMethod).toHaveBeenCalledWith('courses', 1, 'rpc_assign');
    expect(decodeURIComponent(navigate.mock.calls[0][0])).toContain('[["id","in",[4,6]]]');
  });

  it('élargit la colonne d’actions pour les libellés des actions par ligne', async () => {
    const sans = await monter({ listConfig: { disableDelete: true } });
    const avec = await monter({ listConfig: { disableDelete: true, rowActions: [ACTION, { id: 'b', label: 'Services', method: 'x' }] } });
    const width = (w: Awaited<ReturnType<typeof monter>>) => parseInt(w.findAll('colgroup col').at(-1)!.attributes('style')!.match(/width: (\d+)px/)![1], 10);
    expect(width(sans)).toBe(40);
    expect(width(avec)).toBeGreaterThan(100);
  });
});
