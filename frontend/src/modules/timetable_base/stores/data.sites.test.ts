/**
 * Sites distants, lot 5 (spec.md BR-007) : le site d'un cours affiché sur la grille et dans la
 * Fiche T est celui de ses salles — même règle que la collecte du calcul (sites_collection.py) — et
 * les réglages « Couleur des cours » et « Afficher le site sur les cours » sont mémorisés.
 */
import { describe, it, expect, beforeEach } from 'vitest';
import { createPinia, setActivePinia } from 'pinia';
import { setSelectedDatabase } from '../../../services/dbSession';
import { useDataStore } from './data';
import { useGridStore, GRID_PREFERENCE_DEFAULTS, gridPreferencesKey } from './grid';
import type { Classroom, CourseClassroomRequirement } from '../types';

describe('site d\'un cours', () => {
  beforeEach(() => setActivePinia(createPinia()));

  it('est le site commun de ses salles, inconnu sinon', () => {
    const store = useDataStore();
    store.setSites([{ id: 1, code: 'P', name: 'Principal', color: '#0F766E' }, { id: 2, code: 'A', name: 'Annexe' }]);
    store.setClassrooms([
      { id: 10, site_id: 1 }, { id: 11, site_id: 1 }, { id: 20, site_id: 2 }, { id: 30, site_id: null },
    ] as unknown as Classroom[]);
    store.setCourseClassroomRequirements([
      { id: 1, course_id: 100, classroom_id: 10, quantity: 1 },
      { id: 2, course_id: 100, classroom_id: 11, quantity: 1 },
      { id: 3, course_id: 101, classroom_id: 10, quantity: 1 },
      { id: 4, course_id: 101, classroom_id: 20, quantity: 1 },
      { id: 5, course_id: 102, classroom_id: 30, quantity: 1 },
    ] as CourseClassroomRequirement[]);
    expect(store.courseSiteId(100)).toBe(1);
    expect(store.courseSiteId(101)).toBeNull(); // deux sites
    expect(store.courseSiteId(102)).toBeNull(); // salle sans site
    expect(store.courseSiteId(103)).toBeNull(); // aucune salle
    expect(store.siteMap[1].color).toBe('#0F766E');
  });
});

describe('réglages d\'affichage des sites', () => {
  beforeEach(() => {
    localStorage.clear();
    setSelectedDatabase('college-a');
    setActivePinia(createPinia());
  });

  it('couleur par matière et site masqué par défaut, puis mémorisés et rétablis', async () => {
    const store = useGridStore();
    expect(store.courseColorMode).toBe('subject');
    expect(store.showSiteOnCards).toBe(false);
    store.courseColorMode = 'site';
    store.showSiteOnCards = true;
    await Promise.resolve();
    await new Promise((r) => setTimeout(r, 0));
    expect(JSON.parse(localStorage.getItem(gridPreferencesKey()) || '{}')).toMatchObject({ courseColorMode: 'site', showSiteOnCards: true });
    store.resetDisplayPreferences();
    expect(store.courseColorMode).toBe(GRID_PREFERENCE_DEFAULTS.courseColorMode);
    expect(store.showSiteOnCards).toBe(false);
  });
});
