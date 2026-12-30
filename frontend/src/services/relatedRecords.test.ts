/**
 * Options et enregistrements liés lus à la demande (audit FRONT-1, services/relatedRecords.ts) :
 * `name_search` pour les choix, lecture par identifiants en lot pour ce que le nom ne dit pas.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';

const apiFetch = vi.fn();
const fetchGenericList = vi.fn();
vi.mock('./api', () => ({
  apiFetch: (...args: unknown[]) => apiFetch(...args),
  fetchGenericList: (...args: unknown[]) => fetchGenericList(...args),
}));

import {
  invalidateRelatedRecords, nameSearch, relatedRecord, relatedRecordsVersion, requestRelatedRecords, resetRelatedRecords,
} from './relatedRecords';

const flush = () => new Promise(resolve => setTimeout(resolve, 0));

beforeEach(() => {
  apiFetch.mockReset();
  fetchGenericList.mockReset();
  resetRelatedRecords();
});

describe('nameSearch', () => {
  it('interroge name_search avec la saisie, la limite et le domaine', async () => {
    apiFetch.mockResolvedValue({ ok: true, json: async () => [[3, 'FRANCAIS']] });
    const pairs = await nameSearch('subjects', { query: 'fran', limit: 9, domain: [['id', 'not in', [1]]] });
    expect(pairs).toEqual([[3, 'FRANCAIS']]);
    const url = new URL(apiFetch.mock.calls[0][0], 'http://x');
    expect(url.pathname).toBe('/api/generic/subjects/name_search');
    expect(url.searchParams.get('q')).toBe('fran');
    expect(url.searchParams.get('limit')).toBe('9');
    expect(JSON.parse(url.searchParams.get('domain')!)).toEqual([['id', 'not in', [1]]]);
  });

  it('sans domaine, n\'envoie pas de paramètre domain ; une erreur du serveur est levée', async () => {
    apiFetch.mockResolvedValue({ ok: false, json: async () => ({}) });
    await expect(nameSearch('subjects')).rejects.toThrow();
    expect(apiFetch.mock.calls[0][0]).not.toContain('domain=');
  });
});

describe('enregistrements liés lus par identifiants', () => {
  it('regroupe les demandes d\'un même tour en une requête par ressource, avec les champs demandés', async () => {
    fetchGenericList.mockImplementation(async (resource: string, _skip: number, _limit: number, _s: unknown, filters: { ids: string }) => ({
      total: 0,
      items: filters.ids.split(',').map((id: string) => ({ id: Number(id), display_name: `${resource} ${id}`, color: '#123456' })),
    }));
    requestRelatedRecords('divisions', [1, 2], ['color']);
    requestRelatedRecords('divisions', [2, 3]);
    requestRelatedRecords('teachers', [7]);
    await flush();
    expect(fetchGenericList).toHaveBeenCalledTimes(2);
    const divisions = fetchGenericList.mock.calls.find(call => call[0] === 'divisions')!;
    expect(divisions[4]).toEqual({ ids: '1,2,3', fields: 'display_name,color' });
    expect(relatedRecord('divisions', 3)).toMatchObject({ display_name: 'divisions 3', color: '#123456' });
    expect(relatedRecord('teachers', '7')?.display_name).toBe('teachers 7');
  });

  it('ne redemande pas ce qui est lu ou en cours de lecture ; seulement les champs qui manquent', async () => {
    fetchGenericList.mockResolvedValue({ total: 1, items: [{ id: 1, display_name: 'A' }] });
    requestRelatedRecords('groups', [1]);
    requestRelatedRecords('groups', [1]);
    await flush();
    requestRelatedRecords('groups', [1]);
    await flush();
    expect(fetchGenericList).toHaveBeenCalledTimes(1);
    requestRelatedRecords('groups', [1], ['color']);
    await flush();
    expect(fetchGenericList).toHaveBeenCalledTimes(2);
    expect(fetchGenericList.mock.calls[1][4]).toEqual({ ids: '1', fields: 'color' });
  });

  it('oublie une ressource modifiée (resource:mutated) et ignore une réponse partie avant', async () => {
    let resolve: (value: unknown) => void = () => {};
    fetchGenericList.mockImplementationOnce(() => new Promise(r => { resolve = r; }));
    requestRelatedRecords('groups', [1]);
    await flush();
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: 'groups' } }));
    resolve({ total: 1, items: [{ id: 1, display_name: 'Ancien nom' }] });
    await flush();
    expect(relatedRecord('groups', 1)).toBeUndefined();

    fetchGenericList.mockResolvedValue({ total: 1, items: [{ id: 1, display_name: 'Nouveau nom' }] });
    const version = relatedRecordsVersion.value;
    requestRelatedRecords('groups', [1]);
    await flush();
    expect(relatedRecord('groups', 1)?.display_name).toBe('Nouveau nom');
    expect(relatedRecordsVersion.value).toBeGreaterThan(version);
    invalidateRelatedRecords('groups');
    expect(relatedRecord('groups', 1)).toBeUndefined();
  });

  it('découpe une longue liste d\'identifiants en plusieurs requêtes', async () => {
    fetchGenericList.mockResolvedValue({ total: 0, items: [] });
    requestRelatedRecords('students', Array.from({ length: 450 }, (_, i) => i + 1));
    await flush();
    expect(fetchGenericList).toHaveBeenCalledTimes(3);
  });
});
