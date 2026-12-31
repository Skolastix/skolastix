/**
 * Options de sous-liste d'Odoo portées par la liste générique (architecture.md § 31.E) : texte du
 * bouton d'ajout (`addLabel`), ordre par défaut (`defaultOrder`), décorations de ligne
 * (`decorations`) et moyenne en pied de colonne (`aggregator: 'avg'`).
 */
import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

import GenericList from './GenericList.vue';
import { clearSelectedDatabase, resetTabDatabaseForTests, setSelectedDatabase } from '../services/dbSession';
import type { FieldDef, ListConfig } from '../types/ui';

const items = [
  { id: 1, name: 'B', hours: 2, state: 'current' },
  { id: 2, name: 'A', hours: 5, state: 'past' },
  { id: 3, name: 'C', hours: null, state: 'current' },
];

async function monter(listConfig: ListConfig = {}, fieldExtra: Partial<FieldDef> = {}) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'lines',
      columns: [{ key: 'name', label: 'Nom' }, { key: 'hours', label: 'Heures' }],
      fields: [{ key: 'name', label: 'Nom', type: 'text' }, { key: 'hours', label: 'Heures', type: 'number', ...fieldExtra }] as FieldDef[],
      items,
      listConfig: { editableInline: false, ...listConfig },
    },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true, BaseModal: { template: '<div><slot /></div>' } } },
  });
  await flushPromises();
  return wrapper;
}

const names = (w: VueWrapper) => w.findAll('tr.body-tr').map((tr) => (tr.find('td input[type=text]').element as HTMLInputElement | undefined)?.value ?? tr.text());

describe('options de sous-liste', () => {
  it("remplace le texte du bouton d'ajout", async () => {
    const w = await monter({ addLabel: 'Ajouter un responsable' });
    expect(w.find('.add-row-btn').text()).toBe('Ajouter un responsable');
    w.unmount();
  });

  it("range les lignes selon l'ordre par défaut tant qu'aucun tri n'est choisi", async () => {
    const w = await monter({ defaultOrder: 'name desc' });
    expect(names(w)).toEqual(['C', 'B', 'A']);
    w.unmount();
  });

  it("ajoute aux lignes les classes des décorations dont la condition est vraie", async () => {
    const w = await monter({ decorations: { muted: [['state', '=', 'past']] } });
    const rows = w.findAll('tr.body-tr');
    expect(rows.map(r => r.classes().includes('decoration-muted'))).toEqual([false, true, false]);
    w.unmount();
  });

  it('calcule la moyenne des valeurs renseignées en pied de colonne', async () => {
    const w = await monter({ showColumnTotals: true, columns: { hours: { aggregator: 'avg' } } });
    const cell = w.findAll('td.footer-total-td').find(td => td.text() !== '');
    expect(cell?.text()).toBe('3.5');
    expect(cell?.attributes('title')).toBe('Moyenne');
    w.unmount();
  });

  it('lit aussi l\'agrégat déclaré sur la colonne (liste intégrée), et la somme par défaut', async () => {
    const avg = await monter({ showColumnTotals: true }, { aggregator: 'avg' });
    expect(avg.findAll('td.footer-total-td').map(td => td.text()).filter(Boolean)).toEqual(['3.5']);
    avg.unmount();
    const sum = await monter({ showColumnTotals: true });
    expect(sum.findAll('td.footer-total-td').map(td => td.text()).filter(Boolean)).toEqual(['7']);
    sum.unmount();
  });
});

describe('photo dans une cellule de liste', () => {
  it('montre la vignette de la ligne (photo, sinon initiales) au lieu du badge « Fichier »', async () => {
    // La ligne ne porte que l'empreinte de la vignette (architecture.md § 15.AR) : l'image est
    // demandée à sa propre adresse, base comprise.
    resetTabDatabaseForTests();
    setSelectedDatabase('college');
    setActivePinia(createPinia());
    const w = mount(GenericList, {
      props: {
        title: 'teachers',
        columns: [{ key: 'photo', label: 'Photo' }, { key: 'name', label: 'Nom' }],
        fields: [{ key: 'photo', label: 'Photo', type: 'binary', widget: 'image' }, { key: 'name', label: 'Nom', type: 'text' }] as FieldDef[],
        items: [
          { id: 1, display_name: 'Ada Lovelace', name: 'Ada Lovelace', photo_128_version: 'abc123abc123' },
          { id: 2, display_name: 'Bob Martin', name: 'Bob Martin', photo_128_version: null },
        ],
        listConfig: { editableInline: false },
      },
      attachTo: document.body,
      global: { stubs: { GenericWizard: true, DataExportDialog: true, BaseModal: { template: '<div><slot /></div>' } } },
    });
    await flushPromises();
    const cells = w.findAll('.inline-photo');
    expect(cells).toHaveLength(2);
    expect(cells[0].find('img').attributes('src')).toBe('/api/avatar/college/teachers/1/photo?v=abc123abc123');
    expect(cells[0].find('img').attributes('loading')).toBe('lazy');
    expect(cells[0].attributes('aria-label')).toBe('Photo de « Ada Lovelace »');
    expect(cells[1].text()).toBe('BM');
    expect(w.find('.inline-binary-badge').exists()).toBe(false);
    w.unmount();
    clearSelectedDatabase();
    resetTabDatabaseForTests();
  });
});
