/**
 * Adresse de l'avatar (utils/avatarUrl.ts, architecture.md § 15.AR) : base, ressource, enregistrement,
 * champ et empreinte de la vignette ; rien sans photo.
 */
import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import { avatarUrl, recordAvatarUrl, thumbnailVersionKey } from './avatarUrl';
import { clearSelectedDatabase, resetTabDatabaseForTests, setSelectedDatabase } from '../services/dbSession';

beforeEach(() => {
  resetTabDatabaseForTests();
  setSelectedDatabase('college-x');
});
afterEach(() => {
  clearSelectedDatabase();
  resetTabDatabaseForTests();
});

describe('avatarUrl', () => {
  it('met la base dans l\'adresse (une balise <img> n\'envoie pas d\'en-tête) et l\'empreinte en version', () => {
    expect(avatarUrl('teachers', 12, 'photo', 'a1b2c3d4e5f6')).toBe('/api/avatar/college-x/teachers/12/photo?v=a1b2c3d4e5f6');
  });

  it('ne donne rien sans empreinte (pas de photo), sans enregistrement, sans ressource ou sans base', () => {
    expect(avatarUrl('teachers', 12, 'photo', null)).toBeNull();
    expect(avatarUrl('teachers', undefined, 'photo', 'abc')).toBeNull();
    expect(avatarUrl(undefined, 12, 'photo', 'abc')).toBeNull();
    clearSelectedDatabase();
    expect(avatarUrl('teachers', 12, 'photo', 'abc')).toBeNull();
  });

  it('lit l\'empreinte dans le champ de support d\'une ligne de liste', () => {
    expect(thumbnailVersionKey('photo')).toBe('photo_128_version');
    expect(recordAvatarUrl('students', { id: 7, photo_128_version: 'fff' }, 'photo')).toBe('/api/avatar/college-x/students/7/photo?v=fff');
    expect(recordAvatarUrl('students', { id: 7, photo_128_version: null }, 'photo')).toBeNull();
    expect(recordAvatarUrl('students', undefined, 'photo')).toBeNull();
  });
});
