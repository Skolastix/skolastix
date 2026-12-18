// Appels aux routes du module timetable_solver : messages d'erreur. Le réseau est simulé.
import { describe, it, expect, vi, afterEach } from 'vitest';

function mockResponse(status: number, body: any) {
  return { ok: status >= 200 && status < 300, status, headers: new Headers(), clone() { return this; }, json: async () => body } as Response;
}

describe('stopTimetable', () => {
  afterEach(() => vi.unstubAllGlobals());

  it("reprend le message du serveur (service de calcul injoignable, 503)", async () => {
    vi.resetModules();
    const api = await import('./api');
    const detail = "Le service de calcul ne répond pas : le calcul en cours n'a pas pu être arrêté.";
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockResponse(503, { detail })));
    await expect(api.stopTimetable()).rejects.toThrow(detail);
  });

  it('garde un message générique quand le serveur n\'en donne pas', async () => {
    vi.resetModules();
    const api = await import('./api');
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockResponse(500, { detail: { code: 'X' } })));
    await expect(api.stopTimetable()).rejects.toThrow("Erreur lors de l'interruption du solveur");
  });
});
