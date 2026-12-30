/**
 * Chiffres du tableau de bord et du menu guidé (audit SEP-5 temps 2) : un nombre de lignes se demande
 * au serveur ; repli sur les seules colonnes du domaine quand le serveur ne filtre pas un champ
 * (champ calculé, ou 400), sur la ressource entière pour une ressource virtuelle.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { QueryClient } from '@tanstack/vue-query';

const countGenericList = vi.fn();
const searchAllGenericList = vi.fn();
const fetchAllGenericItems = vi.fn();
vi.mock('./api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./api')>()),
  countGenericList: (...args: unknown[]) => countGenericList(...args),
  searchAllGenericList: (...args: unknown[]) => searchAllGenericList(...args),
  fetchAllGenericItems: (...args: unknown[]) => fetchAllGenericItems(...args),
}));

import { countQueryOptions, serverCanCount, type CountSchema } from './tileData';
import { ApiError } from './apiError';
import type { DomainNode } from '../utils/domain';

const schema: CountSchema = {
  isSearchable: (resource) => resource !== 'trmd_syntheses',
  listProperties: (resource) => (resource === 'teachers'
    ? { id: {}, name: {}, hsa_duration_minutes: { filterable: false } }
    : { id: {}, status: {}, is_composed: {} }) as ReturnType<CountSchema['listProperties']>,
};

async function count(resource: string, domain: DomainNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return client.fetchQuery(countQueryOptions(client, schema, resource, domain));
}

beforeEach(() => {
  countGenericList.mockReset().mockResolvedValue(320);
  searchAllGenericList.mockReset().mockResolvedValue({ total: 3, items: [
    { id: 1, hsa_duration_minutes: -60 }, { id: 2, hsa_duration_minutes: 0 }, { id: 3, hsa_duration_minutes: 30 },
  ] });
  fetchAllGenericItems.mockReset().mockResolvedValue({ total: 2, items: [{ id: 1, hsa_over_budget: true }, { id: 2, hsa_over_budget: false }] });
});

describe('comptage d\'une tuile', () => {
  it('au serveur quand il sait filtrer chaque champ du domaine', async () => {
    expect(serverCanCount(schema, 'courses', [['status', '=', 'UNPLACED'], ['is_composed', '=', false]])).toBe(true);
    expect(await count('courses', [['status', '=', 'UNPLACED']])).toBe(320);
    expect(countGenericList).toHaveBeenCalledWith('courses', expect.objectContaining({ domain: [['status', '=', 'UNPLACED']] }));
    expect(searchAllGenericList).not.toHaveBeenCalled();
    expect(fetchAllGenericItems).not.toHaveBeenCalled();
  });

  it('champ calculé non filtrable : seules les colonnes du domaine, comptées ici', async () => {
    expect(serverCanCount(schema, 'teachers', [['hsa_duration_minutes', '<', 0]])).toBe(false);
    expect(await count('teachers', [['hsa_duration_minutes', '<', 0]])).toBe(1);
    expect(countGenericList).not.toHaveBeenCalled();
    expect(searchAllGenericList).toHaveBeenCalledWith('teachers', expect.objectContaining({ fields: ['hsa_duration_minutes', 'id'] }));
  });

  it('le serveur refuse (400) : même repli, le chiffre reste juste', async () => {
    countGenericList.mockRejectedValue(new ApiError('non filtrable', { status: 400, code: 'VALIDATION_ERROR' }));
    searchAllGenericList.mockResolvedValue({ total: 2, items: [{ id: 1, status: 'UNPLACED' }, { id: 2, status: 'PLACED' }] });
    expect(await count('courses', [['status', '=', 'UNPLACED']])).toBe(1);
  });

  it('une autre erreur n\'est pas masquée', async () => {
    countGenericList.mockRejectedValue(new ApiError('interdit', { status: 403, code: 'ACCESS_DENIED' }));
    await expect(count('courses', [])).rejects.toThrow('interdit');
  });

  it('ressource virtuelle : lue entière, une fois, comptée ici', async () => {
    expect(serverCanCount(schema, 'trmd_syntheses', [])).toBe(false);
    expect(await count('trmd_syntheses', [['hsa_over_budget', '=', true]])).toBe(1);
    expect(fetchAllGenericItems).toHaveBeenCalledTimes(1);
    expect(countGenericList).not.toHaveBeenCalled();
  });
});
