/**
 * Mode exclusif du calcul fait dans le navigateur (audit d'architecture SEP-1) et nouvelle version
 * (SEP-3, avancé avec SEP-1), côté apiFetch :
 * - une écriture qui reçoit 409 `SOLVE_LEASE_STALE` (calcul sans nouvelles) ouvre la boîte de
 *   confirmation ; confirmer rejoue la même requête avec `X-Skolastix-Take-Over-Solve`, annuler lève
 *   l'erreur 409 telle quelle ;
 * - `X-Skolastix-Build` différent de `__SKOLASTIX_BUILD_ID__` fait afficher le bandeau « Recharger ».
 */
import { afterEach, describe, expect, it, vi } from 'vitest';

function mockResponse(status: number, body: unknown = {}, headers: Record<string, string> = {}) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(headers),
    clone() { return this; },
    json: async () => body,
  } as Response;
}

const STALE = { detail: { code: 'SOLVE_LEASE_STALE', message: 'Le calcul de Alice Dupont ne donne plus de nouvelles depuis 4 min. Continuer annulera ce calcul.' } };

async function fresh() {
  vi.resetModules();
  const api = await import('./api');
  const confirmation = await import('../composables/useSaveConfirmation');
  const version = await import('./appVersion');
  return { api, confirmation, version };
}

afterEach(() => { vi.unstubAllGlobals(); });

describe('apiFetch — calcul sans nouvelles (SOLVE_LEASE_STALE)', () => {
  it('demande confirmation, puis rejoue la même écriture avec l’en-tête de reprise', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(mockResponse(409, STALE))
      .mockResolvedValueOnce(mockResponse(200, { id: 3 }));
    vi.stubGlobal('fetch', fetchMock);
    const { api, confirmation } = await fresh();

    const pending = api.apiFetch('/api/generic/classrooms', { method: 'POST', body: '{"code":"S1"}' });
    await vi.waitFor(() => expect(confirmation.saveConfirmationState.open).toBe(true));
    expect(confirmation.saveConfirmationState.spec?.message).toContain('Alice Dupont');
    expect(confirmation.saveConfirmationState.spec?.confirmLabel).toBe('Continuer et annuler ce calcul');
    confirmation.answerSaveConfirmation(true);

    const response = await pending;
    expect(response.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const retried = fetchMock.mock.calls[1][1] as RequestInit;
    expect(new Headers(retried.headers).get('X-Skolastix-Take-Over-Solve')).toBe('1');
    expect(retried.body).toBe('{"code":"S1"}');
    expect(new Headers((fetchMock.mock.calls[0][1] as RequestInit).headers).has('X-Skolastix-Take-Over-Solve')).toBe(false);
  });

  it('annuler rend le refus sans rien rejouer', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(mockResponse(409, STALE));
    vi.stubGlobal('fetch', fetchMock);
    const { api, confirmation } = await fresh();

    const pending = api.apiFetch('/api/generic/classrooms', { method: 'POST', body: '{}' });
    await vi.waitFor(() => expect(confirmation.saveConfirmationState.open).toBe(true));
    confirmation.answerSaveConfirmation(false);

    await expect(pending).rejects.toMatchObject({ status: 409, code: 'SOLVE_LEASE_STALE' });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('un autre 409 ne demande rien', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(mockResponse(409, { detail: { code: 'SOLVE_LEASE_LOST', message: 'x' } }));
    vi.stubGlobal('fetch', fetchMock);
    const { api, confirmation } = await fresh();
    await expect(api.apiFetch('/api/solver/lease/renew', { method: 'POST' })).rejects.toMatchObject({ status: 409, code: 'SOLVE_LEASE_LOST' });
    expect(confirmation.saveConfirmationState.open).toBe(false);
  });
});

describe('apiFetch — nouvelle version (X-Skolastix-Build)', () => {
  it('signale une autre compilation de l’interface', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockResponse(200, {}, { 'X-Skolastix-Build': 'autre-compilation' })));
    const { api, version } = await fresh();
    expect(version.newVersionAvailable.value).toBe(false);
    await api.apiFetch('/api/ui/menus');
    expect(version.newVersionAvailable.value).toBe(true);
  });

  it('ne dit rien pour la même compilation, ni sans en-tête (développement)', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(mockResponse(200, {}, { 'X-Skolastix-Build': __SKOLASTIX_BUILD_ID__ }))
      .mockResolvedValueOnce(mockResponse(200, {}));
    vi.stubGlobal('fetch', fetchMock);
    const { api, version } = await fresh();
    await api.apiFetch('/api/ui/menus');
    await api.apiFetch('/api/ui/menus');
    expect(version.newVersionAvailable.value).toBe(false);
  });
});
