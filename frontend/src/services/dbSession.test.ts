// Tests unitaires pour dbSession.ts (voir architecture.md, lot 6) — petit module pur (lecture/
// écriture d'un seul cookie), mais dont apiFetch() (services/api.ts) dépend directement : une
// régression ici casserait silencieusement tout le mécanisme multi-base.
import { beforeEach, describe, expect, it } from 'vitest';
import {
  clearSelectedDatabase, databaseChangedElsewhere, getCookieDatabase, getSelectedDatabase, resetTabDatabaseForTests,
  restoreTabDatabase, setSelectedDatabase,
} from './dbSession';

function clearAllCookies() {
  document.cookie.split(';').forEach((c) => {
    const name = c.split('=')[0].trim();
    if (name) document.cookie = `${name}=; path=/; Max-Age=0`;
  });
}

describe('dbSession', () => {
  beforeEach(() => {
    clearAllCookies();
    resetTabDatabaseForTests(); // comme au chargement d'une page
  });

  it('getSelectedDatabase() retourne null sans cookie', () => {
    expect(getSelectedDatabase()).toBeNull();
  });

  it('setSelectedDatabase() pose le cookie, relu ensuite par getSelectedDatabase()', () => {
    setSelectedDatabase('timetable');
    expect(getSelectedDatabase()).toBe('timetable');
  });

  it('setSelectedDatabase() encode/décode correctement une valeur avec caractères spéciaux', () => {
    setSelectedDatabase('collège & fils');
    expect(getSelectedDatabase()).toBe('collège & fils');
  });

  it('clearSelectedDatabase() efface le cookie', () => {
    setSelectedDatabase('timetable');
    clearSelectedDatabase();
    expect(getSelectedDatabase()).toBeNull();
  });

  it("ne confond pas un cookie skolastix_db avec un autre cookie au nom préfixé similaire", () => {
    document.cookie = 'other_skolastix_db=intrus; path=/';
    expect(getSelectedDatabase()).toBeNull();
  });

  it("garde la base de l'onglet quand un autre onglet change le cookie", () => {
    document.cookie = 'skolastix_db=college-a; path=/';
    expect(getSelectedDatabase()).toBe('college-a');
    document.cookie = 'skolastix_db=college-b; path=/'; // un autre onglet
    expect(getSelectedDatabase()).toBe('college-a');
    expect(getCookieDatabase()).toBe('college-b');
    expect(databaseChangedElsewhere()).toBe(true);
  });

  it('restoreTabDatabase() remet le cookie sur la base de cet onglet', () => {
    setSelectedDatabase('college-a');
    document.cookie = 'skolastix_db=college-b; path=/';
    restoreTabDatabase();
    expect(getCookieDatabase()).toBe('college-a');
    expect(databaseChangedElsewhere()).toBe(false);
  });

  it("aucun écart signalé quand l'onglet n'a pas encore de base", () => {
    document.cookie = 'skolastix_db=college-b; path=/';
    clearSelectedDatabase();
    document.cookie = 'skolastix_db=college-b; path=/';
    expect(databaseChangedElsewhere()).toBe(false);
  });
});
