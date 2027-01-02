/**
 * Section « Importer / Exporter » du menu « Actions » (voir architecture.md § 29 et § AK) et Ctrl+C
 * de la liste générique.
 *
 * - la section n'apparaît qu'à qui a la capacité `export` (groupe « Export de données », annoncé par
 *   whoami) et sur une vraie ressource (pas une liste transitoire) ;
 * - l'export envoie les colonnes visibles, leurs libellés, et les lignes dans l'ordre affiché : la
 *   sélection, sinon toute la liste filtrée ;
 * - Ctrl+C copie les lignes sélectionnées en texte séparé par des tabulations.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

const whoami = vi.fn();
const downloadExport = vi.fn();
const fetchImportWizard = vi.fn();

vi.mock('../services/api', async (importOriginal) => {
  const original = await importOriginal<typeof import('../services/api')>();
  return {
    ...original,
    fetchWhoAmICached: () => whoami(),
    fetchGenericActions: async () => [],
    fetchAllGenericItems: async () => ({ items: [], total: 0 }),
    downloadExport: (...args: unknown[]) => downloadExport(...args),
    fetchImportWizard: (...args: unknown[]) => fetchImportWizard(...args),
  };
});

import GenericList from './GenericList.vue';
import type { FieldDef } from '../types/ui';

const FIELDS: FieldDef[] = [
  { key: 'last_name', label: 'Nom', type: 'text' },
  { key: 'first_name', label: 'Prénom', type: 'text' },
];
const COLUMNS = [
  { key: 'last_name', label: 'Nom' },
  { key: 'first_name', label: 'Prénom' },
];
const ITEMS = [
  { id: 1, last_name: 'Martin', first_name: 'Léa' },
  { id: 2, last_name: 'Petit', first_name: 'Jean' },
  { id: 3, last_name: 'Durand', first_name: '=Paul' },
];

async function mountList(
  capabilities: { export: boolean; import: boolean }, title = 'teachers', columns = COLUMNS, fields = FIELDS,
) {
  setActivePinia(createPinia());
  whoami.mockResolvedValue({ id: 7, capabilities });
  const wrapper = mount(GenericList, {
    props: { title, columns, fields, items: ITEMS },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true, BaseModal: { template: '<div><slot /></div>' } } },
  });
  await flushPromises();
  return wrapper;
}

// Ouvre le menu « Actions » et rend l'intitulé de la section export / import, ou undefined si le
// menu ou la section est absent.
async function dataSection(wrapper: VueWrapper): Promise<string | undefined> {
  const menu = wrapper.find('.list-actions-menu');
  if (!menu.exists()) return undefined;
  await menu.find('button').trigger('click');
  return Array.from(document.querySelectorAll('.dropdown-menu-section'))
    .map((section) => section.textContent?.trim() || '')
    .find((label) => /Importer|Exporter/.test(label));
}

async function openMenu(wrapper: VueWrapper) {
  await wrapper.find('.list-actions-menu button').trigger('click');
}

beforeEach(() => {
  whoami.mockReset();
  downloadExport.mockReset();
  fetchImportWizard.mockReset();
  document.body.innerHTML = '';
});

describe('menu « Importer / Exporter »', () => {
  it('porte le libellé de ce que le compte peut faire', async () => {
    // Chaque liste est démontée avant la suivante : son menu ouvert est téléporté dans <body>.
    for (const [capabilities, label] of [
      [{ export: true, import: true }, 'Importer / Exporter'],
      [{ export: true, import: false }, 'Exporter'],
      [{ export: false, import: true }, 'Importer'],
    ] as const) {
      const wrapper = await mountList(capabilities);
      expect(await dataSection(wrapper)).toBe(label);
      wrapper.unmount();
      document.body.innerHTML = '';
    }
  });

  it("est absent sans aucun des deux droits", async () => {
    const wrapper = await mountList({ export: false, import: false });
    expect(await dataSection(wrapper)).toBeUndefined();
  });

  it("est absent d'une liste transitoire, même avec la capacité", async () => {
    const wrapper = await mountList({ export: true, import: false }, '');
    expect(await dataSection(wrapper)).toBeUndefined();
  });

  it('exporte toute la liste affichée, colonnes visibles et libellés compris', async () => {
    const wrapper = await mountList({ export: true, import: false });
    await openMenu(wrapper);
    const entry = Array.from(document.querySelectorAll('.dropdown-menu-item'))
      .find((button) => button.textContent?.includes('.xlsx')) as HTMLButtonElement;
    entry.click();
    await flushPromises();
    expect(downloadExport).toHaveBeenCalledWith('teachers', {
      format: 'xlsx',
      fields: ['last_name', 'first_name'],
      labels: { last_name: 'Nom', first_name: 'Prénom' },
      ids: [1, 2, 3],
    });
  });

  it("n'envoie pas une colonne photo, que le serveur n'exporte pas", async () => {
    const wrapper = await mountList(
      { export: true, import: false }, 'teachers',
      [...COLUMNS, { key: 'photo', label: 'Photo' }],
      [...FIELDS, { key: 'photo', label: 'Photo', type: 'binary', widget: 'image' }],
    );
    await openMenu(wrapper);
    const entry = Array.from(document.querySelectorAll('.dropdown-menu-item'))
      .find((button) => button.textContent?.includes('CSV')) as HTMLButtonElement;
    entry.click();
    await flushPromises();
    expect(downloadExport).toHaveBeenCalledWith('teachers', expect.objectContaining({ fields: ['last_name', 'first_name'] }));
  });
});

describe('Ctrl+C', () => {
  it('copie les lignes sélectionnées en texte séparé par des tabulations', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    const wrapper = await mountList({ export: true, import: false });
    const rows = wrapper.findAll('tr.body-tr');
    // Sélection des lignes 1 et 3 (Ctrl+clic), comme le ferait l'utilisateur.
    rows[0].element.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }));
    await rows[0].trigger('click');
    await rows[2].trigger('click', { ctrlKey: true });
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'c', ctrlKey: true }));
    await flushPromises();
    expect(writeText).toHaveBeenCalledWith("Nom\tPrénom\r\nMartin\tLéa\r\nDurand\t'=Paul");
  });

  it("ne fait rien sans la capacité d'export", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    const wrapper = await mountList({ export: false, import: false });
    const rows = wrapper.findAll('tr.body-tr');
    rows[0].element.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }));
    await rows[0].trigger('click');
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'c', ctrlKey: true }));
    await flushPromises();
    expect(writeText).not.toHaveBeenCalled();
  });
});

describe('lot 3 : choix des colonnes et Ctrl+V', () => {
  it("ouvre la fenêtre de choix des colonnes avec les lignes et colonnes de l'écran", async () => {
    const wrapper = await mountList({ export: true, import: false });
    await openMenu(wrapper);
    const entry = Array.from(document.querySelectorAll('.dropdown-menu-item'))
      .find((button) => button.textContent?.includes('choisissant')) as HTMLButtonElement;
    entry.click();
    await flushPromises();
    const dialog = wrapper.findComponent({ name: 'DataExportDialog' });
    expect(dialog.exists()).toBe(true);
    expect(dialog.props('ids')).toEqual([1, 2, 3]);
    expect(dialog.props('defaultColumns')).toEqual([
      { path: 'last_name', label: 'Nom' }, { path: 'first_name', label: 'Prénom' },
    ]);
  });

  it("Ctrl+V ouvre l'assistant d'import avec le collage comme fichier", async () => {
    fetchImportWizard.mockResolvedValue({ action: { steps: [{ id: 'upload', title: '1', fields: [] }] }, model: { id: 1, target_resource: 'teachers' } });
    const wrapper = await mountList({ export: false, import: true });
    const rows = wrapper.findAll('tr.body-tr');
    rows[0].element.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }));
    const event = Object.assign(new Event('paste', { bubbles: true }), { clipboardData: { getData: () => 'Martin\tLéa\r\nPetit\tJean' } });
    document.dispatchEvent(event);
    await flushPromises();
    expect(fetchImportWizard).toHaveBeenCalledWith('teachers');
    const wizard = wrapper.findComponent({ name: 'GenericWizard' });
    expect(wizard.props('model').data_file.filename).toBe('presse-papiers.txt');
    expect(wizard.props('resourceKey')).toBe('wizard_data_imports');
  });

  it("Ctrl+V ne fait rien sans la capacité d'import", async () => {
    const wrapper = await mountList({ export: true, import: false });
    wrapper.findAll('tr.body-tr')[0].element.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }));
    const event = Object.assign(new Event('paste', { bubbles: true }), { clipboardData: { getData: () => 'Martin\tLéa' } });
    document.dispatchEvent(event);
    await flushPromises();
    expect(fetchImportWizard).not.toHaveBeenCalled();
  });
});
