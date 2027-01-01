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
import { QUERY_CLIENT_CONFIG } from './queryClientConfig';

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

  it('métadonnée : jamais relue pendant la session, même avec les données périmées dès leur lecture (décision n° 19)', async () => {
    const appClient = new QueryClient(QUERY_CLIENT_CONFIG);
    await loadUiSchema(appClient);
    await new Promise((resolve) => setTimeout(resolve, 5));
    await loadUiSchema(appClient);
    expect(api.apiFetch).toHaveBeenCalledTimes(1);
    appClient.clear();
  });

  it('whoami indisponible : le schéma est demandé sans version', async () => {
    vi.mocked(api.fetchWhoAmICached).mockRejectedValueOnce(new Error('hors ligne'));
    await loadUiSchema(queryClient);
    expect(vi.mocked(api.apiFetch).mock.calls[0][0]).toBe('/api/ui/schema');
  });
  // L'assistant IA lit ce même schéma par l'hôte : modules/llm_base/context.test.ts (le socle
  // n'importe aucun module, audit MOD-2).
});
