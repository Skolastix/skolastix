/**
 * L'assistant IA lit le schéma de l'application par l'hôte (`AppHost.loadUiSchema`, audit FRONT-6
 * point 2) : une seule requête pour toute la page. Déplacé de services/uiSchema.test.ts : le socle
 * n'importe aucun module (audit MOD-2, src/architecture.test.ts).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { QueryClient } from '@tanstack/vue-query';

vi.mock('../../services/api', () => ({
  apiFetch: vi.fn(async () => ({ ok: true, status: 200, json: async () => ({ components: { schemas: { a: {} } } }) })),
  fetchWhoAmICached: vi.fn(async () => ({ id: 1, ui_schema_version: 'abc123' })),
  fetchAllGenericItems: vi.fn(async () => ({ total: 0, items: [] })),
}));

import * as api from '../../services/api';
import { loadUiSchema } from '../../services/uiSchema';
import { setAppHost, type AppHost } from '../registry';
import { loadSchema } from './context';

let queryClient: QueryClient;
beforeEach(() => {
  vi.clearAllMocks();
  queryClient = new QueryClient();
});
afterEach(() => queryClient.clear());

describe('schéma lu par l\'assistant', () => {
  it('l\'assistant IA lit le schéma de l\'application, par l\'hôte', async () => {
    const shared = await loadUiSchema(queryClient);
    setAppHost({ loadUiSchema: () => loadUiSchema(queryClient) } as unknown as AppHost);
    expect(await loadSchema()).toBe(shared);
    expect(api.apiFetch).toHaveBeenCalledTimes(1);
  });
});
