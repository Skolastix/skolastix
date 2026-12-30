/**
 * Schéma de l'interface chargé une fois et mis en cache (audit d'architecture FRONT-6 point 2,
 * architecture.md § 15.AQ) : adresse versionnée par `whoami`, une seule requête TanStack
 * (`['uiSchema']`) partagée par l'application et l'assistant IA (`AppHost.loadUiSchema`).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { QueryClient } from '@tanstack/vue-query';

vi.mock('./api', () => ({
  apiFetch: vi.fn(async () => ({ ok: true, status: 200, json: async () => ({ components: { schemas: { a: {} } } }) })),
  fetchWhoAmICached: vi.fn(async () => ({ id: 1, ui_schema_version: 'abc123' })),
}));

import * as api from './api';
import { loadUiSchema, uiSchemaUrl, UI_SCHEMA_QUERY_KEY } from './uiSchema';
import { setAppHost, type AppHost } from '../modules/registry';
import { loadSchema } from '../modules/llm_base/context';

let queryClient: QueryClient;
beforeEach(() => {
  vi.clearAllMocks();
  queryClient = new QueryClient();
});
afterEach(() => queryClient.clear());

describe('schéma de l\'interface', () => {
  it('adresse versionnée par whoami, sinon sans version', () => {
    expect(uiSchemaUrl('abc123')).toBe('/api/ui/schema?v=abc123');
    expect(uiSchemaUrl(undefined)).toBe('/api/ui/schema');
  });

  it('demande l\'adresse versionnée, une seule fois pour toute la page', async () => {
    const [a, b] = await Promise.all([loadUiSchema(queryClient), loadUiSchema(queryClient)]);
    await loadUiSchema(queryClient);
    expect(a).toBe(b);
    expect(api.apiFetch).toHaveBeenCalledTimes(1);
    expect(vi.mocked(api.apiFetch).mock.calls[0][0]).toBe('/api/ui/schema?v=abc123');
    expect(vi.mocked(api.apiFetch).mock.calls[0][1]?.signal).toBeInstanceOf(AbortSignal);
    expect(queryClient.getQueryData(UI_SCHEMA_QUERY_KEY)).toBe(a);
  });

  it('whoami indisponible : le schéma est demandé sans version', async () => {
    vi.mocked(api.fetchWhoAmICached).mockRejectedValueOnce(new Error('hors ligne'));
    await loadUiSchema(queryClient);
    expect(vi.mocked(api.apiFetch).mock.calls[0][0]).toBe('/api/ui/schema');
  });

  it('l\'assistant IA lit le schéma de l\'application, par l\'hôte', async () => {
    const shared = await loadUiSchema(queryClient);
    setAppHost({ loadUiSchema: () => loadUiSchema(queryClient) } as unknown as AppHost);
    expect(await loadSchema()).toBe(shared);
    expect(api.apiFetch).toHaveBeenCalledTimes(1);
  });
});
