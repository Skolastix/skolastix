/**
 * Puce des jours masqués dans la barre du visualiseur (spec.md, « Filtres Cumulatifs » § 5) : elle
 * nomme les jours encore affichés, abrégés ; sa croix réaffiche tous les jours.
 */
import { describe, it, expect, beforeEach } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GridFilterBar from './GridFilterBar.vue';
import { useGridStore } from '../stores/grid';

const DAYS = [{ value: 1, label: 'Lundi' }, { value: 2, label: 'Mardi' }, { value: 3, label: 'Mercredi' }, { value: 4, label: 'Jeudi' }];

function monter() {
  return mount(GridFilterBar, {
    props: { days: DAYS },
    global: { stubs: { GridSettingsPanel: true, ResourceFilterPicker: true, BaseIcon: true } },
  });
}

describe('GridFilterBar — puce des jours masqués', () => {
  beforeEach(() => {
    localStorage.clear();
    setActivePinia(createPinia());
  });

  it('aucun jour masqué : pas de puce', () => {
    expect(monter().text()).not.toContain('Lun.');
  });

  it('un jour masqué : la puce nomme les jours affichés, et sa croix les réaffiche tous', async () => {
    const store = useGridStore();
    store.hiddenDays = [3];
    const w = monter();
    const chip = w.findAll('.filter-chip').find(c => c.text().includes('Lun.'));
    expect(chip?.text()).toContain('Lun., mar., jeu.');
    await chip!.find('.filter-chip-x').trigger('click');
    expect(store.hiddenDays).toEqual([]);
  });

  it('un jour masqué qui n\'existe plus dans la grille est ignoré', () => {
    useGridStore().hiddenDays = [6];
    expect(monter().text()).not.toContain('Lun.');
  });
});
