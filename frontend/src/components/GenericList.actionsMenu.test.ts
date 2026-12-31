/**
 * Menu « Actions » unique de la barre de la liste (voir architecture.md § AK) : actions groupées
 * métier (`bulk_api`, `bulk_wizard`) sur la sélection, puis les rapports (section « Imprimer »), puis export /
 * import, et Supprimer la sélection en dernière entrée.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

const callClassMethod = vi.fn();
const downloadReport = vi.fn();
const triggerAction = vi.fn();

vi.mock('../modules/registry', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../modules/registry')>()),
  getAppHost: () => ({ triggerAction }),
}));

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: true, import: false } }),
  fetchGenericActions: async () => [
    { id: 'align_bulk', type: 'bulk_api', label: 'Aligner', condition: { min_records: 2 } },
    { id: 'archive_bulk', type: 'bulk_api', label: 'Archiver' },
    {
      id: 'plan_rooms', type: 'bulk_wizard', label: 'Planifier', condition: { domain: [['id', '!=', 2]], min_records: 1 },
      resourceKey: 'wizard_room_plannings', actionId: 'start_room_planning',
    },
    { id: 'add_missing', type: 'bulk_api', label: 'Compléter', selection: 'optional' },
    { id: 'roster', type: 'report', report: 'room_roster', label: 'Fiche de salle' },
    { id: 'single', type: 'api', label: 'Action unitaire' },
  ],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
  callClassMethod: (...args: unknown[]) => callClassMethod(...args),
  downloadReport: (...args: unknown[]) => downloadReport(...args),
}));

import GenericList from './GenericList.vue';
import type { FieldDef } from './list/listTypes';

const ITEMS = [
  { id: 1, name: 'Salle 101' },
  { id: 2, name: 'Salle 102' },
  { id: 3, name: 'Salle 103' },
];

async function monter() {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'classrooms',
      columns: [{ key: 'name', label: 'Nom' }],
      fields: [{ key: 'name', label: 'Nom', type: 'text' }] as FieldDef[],
      items: ITEMS,
      bulkDelete: true,
    },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true, BaseModal: { template: '<div><slot /></div>' } } },
  });
  await flushPromises();
  return wrapper;
}

async function selectionner(wrapper: VueWrapper, indexes: number[]) {
  const rows = wrapper.findAll('tr.body-tr');
  await rows[indexes[0]].trigger('click');
  for (const index of indexes.slice(1)) await rows[index].trigger('click', { ctrlKey: true });
  await flushPromises();
}

// Ouvre le menu et rend ses lignes dans l'ordre : intitulés de section et entrées.
async function ouvrir(wrapper: VueWrapper): Promise<string[]> {
  await wrapper.find('.list-actions-menu button').trigger('click');
  return Array.from(document.querySelectorAll('.dropdown-menu-section, .dropdown-menu-item'))
    .map((node) => node.textContent?.trim() || '');
}

function entree(label: string): HTMLButtonElement {
  return Array.from(document.querySelectorAll<HTMLButtonElement>('.dropdown-menu-item'))
    .find((button) => button.textContent?.trim() === label)!;
}

beforeEach(() => {
  callClassMethod.mockReset();
  downloadReport.mockReset();
  triggerAction.mockReset();
  document.body.innerHTML = '';
});

describe('GenericList — menu « Actions »', () => {
  it("sans sélection : seulement les actions groupées à sélection facultative, ni Supprimer, impression et export de toute la liste", async () => {
    const w = await monter();
    const lignes = await ouvrir(w);
    expect(lignes).toEqual([
      'Compléter',
      'Imprimer', 'Fiche de salle',
      'Exporter', 'Exporter (Excel, .xlsx)', 'Exporter (LibreOffice, .ods)', 'Exporter (CSV)',
      'Exporter en choisissant les colonnes…', 'Exporter pour réimporter (Excel, .xlsx)',
    ]);
    w.unmount();
  });

  it('avec une sélection : actions groupées (selon leur condition) en tête, Supprimer en dernier', async () => {
    const w = await monter();
    await selectionner(w, [0, 2]);
    const lignes = await ouvrir(w);
    expect(lignes.slice(0, 6)).toEqual(['Aligner', 'Archiver', 'Planifier', 'Compléter', 'Imprimer (2)', 'Fiche de salle']);
    expect(lignes).toContain('Exporter (2)');
    expect(lignes).not.toContain('Action unitaire');
    expect(lignes[lignes.length - 1]).toBe('Supprimer les 2 lignes sélectionnées');
    w.unmount();
    document.body.innerHTML = '';

    // Une seule ligne : la condition de « Aligner » (min_records: 2) l'écarte.
    const seule = await monter();
    await selectionner(seule, [1]);
    const lignesSeule = await ouvrir(seule);
    expect(lignesSeule).not.toContain('Aligner');
    // La ligne 2 est sélectionnée : la condition de « Planifier » l'écarte aussi.
    expect(lignesSeule).not.toContain('Planifier');
    expect(lignesSeule[0]).toBe('Archiver');
    seule.unmount();
  });

  it("lance sans sélection une action à sélection facultative, avec ids vide", async () => {
    const w = await monter();
    await ouvrir(w);
    entree('Compléter').click();
    await flushPromises();
    expect(callClassMethod).toHaveBeenCalledWith('classrooms', 'add_missing', { kwargs: { ids: [] } });
    w.unmount();
  });

  it("lance l'action groupée sur les ids sélectionnés (kwargs.ids) et imprime la sélection", async () => {
    const w = await monter();
    await selectionner(w, [0, 2]);
    await ouvrir(w);
    entree('Archiver').click();
    await flushPromises();
    expect(callClassMethod).toHaveBeenCalledWith('classrooms', 'archive_bulk', { kwargs: { ids: [1, 3] } });

    await ouvrir(w);
    entree('Fiche de salle').click();
    await flushPromises();
    expect(downloadReport).toHaveBeenCalledWith('room_roster', [1, 3]);
    w.unmount();
  });

  it("ouvre l'assistant d'une action bulk_wizard avec la sélection en contexte, sans appel serveur", async () => {
    const w = await monter();
    await selectionner(w, [0, 2]);
    await ouvrir(w);
    entree('Planifier').click();
    await flushPromises();
    expect(triggerAction).toHaveBeenCalledWith({
      resourceKey: 'wizard_room_plannings',
      actionId: 'start_room_planning',
      context: { active_model: 'classrooms', active_ids: [1, 3] },
    });
    expect(callClassMethod).not.toHaveBeenCalled();
    w.unmount();
  });
});
