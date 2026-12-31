import { describe, it, expect, vi, beforeEach } from 'vitest';

const navigate = vi.fn();
const openRecordForm = vi.fn(async () => null);
vi.mock('../modules/registry', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../modules/registry')>()),
  getAppHost: () => ({ navigate, openRecordForm }),
}));
vi.mock('./screens', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./screens')>()),
  loadScreens: async () => [{ id: 'teachers_setting', path: ['ressources_root', 'teachers_setting'], title: 'Ressources › Enseignants', resources: ['teachers'], panels: [] }],
}));

import { isOpening, openingDomain, runOpening, screenTitleFor } from './openings';

beforeEach(() => { navigate.mockClear(); openRecordForm.mockClear(); });

describe('ouvertures (architecture.md § 33.E)', () => {
  it('ouvre l\'écran de la ressource filtré sur les enregistrements', async () => {
    expect(await runOpening({ resource: 'teachers', ids: [3, 5] })).toBe(true);
    const url = decodeURIComponent(navigate.mock.calls[0][0]);
    expect(url).toContain('teachers_setting');
    expect(url).toContain('[["id","in",[3,5]]]');
  });

  it('fiche en fenêtre pour target new et un seul enregistrement ; faux sans écran', async () => {
    await runOpening({ resource: 'teachers', ids: [3], target: 'new' });
    expect(openRecordForm).toHaveBeenCalledWith('teachers', { id: 3 });
    expect(await runOpening({ resource: 'rooms', ids: [1] })).toBe(false);
  });

  it('reconnaît une ouverture, calcule son domaine et le titre court de l\'écran', async () => {
    expect(isOpening({ resource: 'teachers' })).toBe(true);
    expect(isOpening({ mutated: ['x'] })).toBe(false);
    expect(openingDomain({ resource: 'x', domain: [['a', '=', 1]] })).toEqual([['a', '=', 1]]);
    expect(await screenTitleFor('teachers')).toBe('Enseignants');
  });
});
