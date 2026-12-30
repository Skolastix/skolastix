/**
 * Réglages de la grille du visualiseur mémorisés dans le navigateur (stores/grid.ts, architecture.md
 * § 15.AL) : une clé par base, valeur illisible ou inconnue ramenée au défaut, réécriture à chaque
 * changement, « Rétablir les réglages par défaut ».
 */
import { describe, it, expect, beforeEach } from 'vitest';
import { nextTick } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { setSelectedDatabase } from '../../../services/dbSession';
import { useGridStore, gridPreferencesKey, readGridPreferences, writeGridPreferences, GRID_PREFERENCE_DEFAULTS } from './grid';

describe('réglages mémorisés de la grille', () => {
  beforeEach(() => {
    localStorage.clear();
    setSelectedDatabase('college-a');
    setActivePinia(createPinia());
  });

  it('range les réglages sous une clé par base', () => {
    expect(gridPreferencesKey()).toBe('skolastix.timetableGrid.college-a');
    setSelectedDatabase('lycee-b');
    expect(gridPreferencesKey()).toBe('skolastix.timetableGrid.lycee-b');
  });

  it('relit les réglages valides et ramène au défaut les valeurs inconnues', () => {
    localStorage.setItem(gridPreferencesKey(), JSON.stringify({
      layoutMode: 'resource_columns', isDetailedView: true, unplacedPanel: 'n-importe', placementAssistantActive: 'oui',
    }));
    const store = useGridStore();
    expect(store.layoutMode).toBe('resource_columns');
    expect(store.isDetailedView).toBe(true);
    expect(store.unplacedPanel).toBe(GRID_PREFERENCE_DEFAULTS.unplacedPanel);
    expect(store.placementAssistantActive).toBe(GRID_PREFERENCE_DEFAULTS.placementAssistantActive);
  });

  it('ignore un contenu illisible', () => {
    localStorage.setItem(gridPreferencesKey(), '{pas du json');
    expect(readGridPreferences()).toEqual({});
    expect(useGridStore().layoutMode).toBe('merged');
  });

  it('réécrit les réglages à chaque changement, sans effacer ceux du module (semaine, période)', async () => {
    writeGridPreferences({ weekType: 'B' });
    const store = useGridStore();
    store.unplacedPanel = 'never';
    await nextTick();
    expect(readGridPreferences()).toMatchObject({ weekType: 'B', unplacedPanel: 'never' });
  });

  it('rétablit les réglages par défaut', () => {
    const store = useGridStore();
    store.layoutMode = 'resource_grids';
    store.autoTarget = true;
    store.hiddenDays = [3, 6];
    store.resetDisplayPreferences();
    expect(store.layoutMode).toBe(GRID_PREFERENCE_DEFAULTS.layoutMode);
    expect(store.autoTarget).toBe(GRID_PREFERENCE_DEFAULTS.autoTarget);
    expect(store.hiddenDays).toEqual([]);
  });

  it('jours masqués : relus (entiers seulement), réécrits à chaque changement', async () => {
    localStorage.setItem(gridPreferencesKey(), JSON.stringify({ hiddenDays: [3, 'samedi', 6.5, 6] }));
    const store = useGridStore();
    expect(store.hiddenDays).toEqual([3, 6]);
    store.hiddenDays = [3];
    await nextTick();
    expect(readGridPreferences().hiddenDays).toEqual([3]);
  });

  it('jours masqués : aucun par défaut, une valeur illisible retombe sur le défaut', () => {
    localStorage.setItem(gridPreferencesKey(), JSON.stringify({ hiddenDays: 'mercredi' }));
    expect(useGridStore().hiddenDays).toEqual([]);
  });
});
