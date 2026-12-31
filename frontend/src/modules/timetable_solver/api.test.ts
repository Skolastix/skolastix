// Appels aux routes du module timetable_solver : messages d'erreur. Le réseau est simulé.
import { describe, it, expect, vi, afterEach } from 'vitest';

function mockResponse(status: number, body: unknown) {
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
    await expect(api.stopTimetable()).rejects.toMatchObject({ code: 'X', message: 'La requête a échoué (500).' });
  });

  it('un moteur périmé annonce la nouvelle version, quel que soit l’appel', async () => {
    vi.resetModules();
    const api = await import('./api');
    const version = await import('../../services/appVersion');
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockResponse(409, { code: 'SOLVER_ENGINE_OUTDATED', message: 'Rechargez.', details: {} })));
    await expect(api.claimSolve('COURSE_PLACEMENT', 'ancien')).rejects.toMatchObject({ code: 'SOLVER_ENGINE_OUTDATED' });
    expect(version.newVersionAvailable.value).toBe(true);
  });
});

describe('placement d\'une sélection : course_ids', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('envoie la sélection au problème (forme compacte) et la renvoie avec le résultat', async () => {
    vi.resetModules();
    const api = await import('./api');
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(mockResponse(200, { schedule: {}, id_by_index: [] }))
      .mockResolvedValueOnce(mockResponse(200, { status: 'success', hard_score: 0, soft_score: 0 }));
    vi.stubGlobal('fetch', fetchMock);

    await api.fetchSolverProblem('COURSE_PLACEMENT', null, undefined, undefined, undefined, [4, 9, 12]);
    expect(String(fetchMock.mock.calls[0][0])).toContain('/api/solver/COURSE_PLACEMENT/problem?course_ids=4%2C9%2C12');

    await api.postSolverResult('COURSE_PLACEMENT', { schedule: {}, id_by_index: [], course_ids: [4, 9, 12] });
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ schedule: {}, id_by_index: [], course_ids: [4, 9, 12] });
  });

  it('sans sélection : aucun paramètre course_ids', async () => {
    vi.resetModules();
    const api = await import('./api');
    const fetchMock = vi.fn().mockResolvedValue(mockResponse(200, { schedule: {}, id_by_index: [] }));
    vi.stubGlobal('fetch', fetchMock);
    await api.fetchSolverProblem('COURSE_PLACEMENT', null);
    expect(String(fetchMock.mock.calls[0][0])).not.toContain('course_ids');
  });
});
