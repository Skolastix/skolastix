// Tests unitaires pour apiFetch() (voir architecture.md, lot 6 "Tests end-to-end frontend" et
// §16.D "Frontend — cookie, écho d'en-tête, sélecteur de base") : le cœur du mécanisme multi-base/
// jeton d'écriture, entièrement en mémoire (pas de serveur nécessaire, contrairement aux parcours
// Playwright qui couvrent les mêmes flux en conditions réelles).
//
// `apiFetch()` garde son état (jeton d'écriture courant) dans une variable de module — chaque test
// réimporte le module à neuf (`vi.resetModules()` + `import()` dynamique) pour ne jamais hériter de
// l'état d'un test précédent.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

function mockResponse(init: { status?: number; headers?: Record<string, string>; body?: any } = {}) {
  const headers = new Headers(init.headers || {});
  const status = init.status ?? 200;
  return {
    ok: status >= 200 && status < 300,
    status,
    headers,
    clone() { return this; },
    json: async () => init.body ?? {},
  } as Response;
}

async function freshApiFetch() {
  vi.resetModules();
  return (await import('./api')).apiFetch;
}

describe('apiFetch', () => {
  let originalLocation: Location;
  let locationAssignments: string[];

  beforeEach(() => {
    document.cookie = 'skolastix_db=; path=/; SameSite=Lax; Max-Age=0';
    document.cookie = 'skolastix_session=; path=/; SameSite=Lax; Max-Age=0';
    locationAssignments = [];
    originalLocation = window.location;
    // window.location.href = ... déclenche une vraie navigation en environnement DOM simulé — on
    // remplace l'objet entier par un espion pour observer les assignations sans effet de bord.
    // @ts-expect-error redéfinition volontaire pour le test
    delete window.location;
    // (window as any) : le setter de Window.location n'accepte qu'une string dans lib.dom.d.ts
    // (accesseur asymétrique get Location / set string) — cast nécessaire pour lui assigner
    // l'objet espion ci-dessous, indépendamment du cast déjà présent sur la valeur assignée.
    (window as any).location = {
      pathname: '/emplois-du-temps',
      search: '',
      reload: vi.fn(),
      set href(value: string) { locationAssignments.push(value); },
      get href() { return locationAssignments.at(-1) ?? ''; },
    } as unknown as Location;
  });

  afterEach(() => {
    (window as any).location = originalLocation;
    vi.unstubAllGlobals();
  });

  it("attache l'en-tête X-Skolastix-Database depuis le cookie skolastix_db", async () => {
    document.cookie = 'skolastix_db=timetable; path=/; SameSite=Lax';
    const fetchMock = vi.fn().mockResolvedValue(mockResponse());
    vi.stubGlobal('fetch', fetchMock);

    const apiFetch = await freshApiFetch();
    await apiFetch('/api/ui/menus');

    const [, init] = fetchMock.mock.calls[0];
    expect((init.headers as Headers).get('X-Skolastix-Database')).toBe('timetable');
  });

  it("garde la base de l'onglet dans l'en-tête quand un autre onglet change le cookie", async () => {
    document.cookie = 'skolastix_db=college-a; path=/; SameSite=Lax';
    const fetchMock = vi.fn().mockResolvedValue(mockResponse({ headers: { 'X-Skolastix-Database': 'college-a' } }));
    vi.stubGlobal('fetch', fetchMock);
    const apiFetch = await freshApiFetch();
    await apiFetch('/api/a');
    document.cookie = 'skolastix_db=college-b; path=/; SameSite=Lax'; // un autre onglet
    await apiFetch('/api/b');
    expect(new Headers(fetchMock.mock.calls[1][1].headers).get('X-Skolastix-Database')).toBe('college-a');
  });

  it("refuse une écriture quand un autre onglet a ouvert une autre base, sans rien envoyer", async () => {
    document.cookie = 'skolastix_db=college-a; path=/; SameSite=Lax';
    const fetchMock = vi.fn().mockResolvedValue(mockResponse({ headers: { 'X-Skolastix-Database': 'college-a' } }));
    vi.stubGlobal('fetch', fetchMock);
    const apiFetch = await freshApiFetch();
    await apiFetch('/api/a');
    document.cookie = 'skolastix_db=college-b; path=/; SameSite=Lax';
    const signalled = vi.fn();
    window.addEventListener('database:changed-elsewhere', signalled);

    const error = await apiFetch('/api/generic/teachers', { method: 'POST', body: '{}' }).catch((caught) => caught);

    window.removeEventListener('database:changed-elsewhere', signalled);
    expect(error.status).toBe(409);
    expect(error.code).toBe('DATABASE_CHANGED_ELSEWHERE');
    expect(typeof error.message).toBe('string');
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(signalled).toHaveBeenCalledTimes(1);
  });

  it("n'attache aucun en-tête de base sans cookie skolastix_db", async () => {
    const fetchMock = vi.fn().mockResolvedValue(mockResponse());
    vi.stubGlobal('fetch', fetchMock);

    const apiFetch = await freshApiFetch();
    await apiFetch('/api/ui/menus');

    const [, init] = fetchMock.mock.calls[0];
    expect((init.headers as Headers).get('X-Skolastix-Database')).toBeNull();
  });

  it('401 NOT_AUTHENTICATED redirige vers /login en portant la page et la base courantes', async () => {
    document.cookie = 'skolastix_db=timetable; path=/; SameSite=Lax';
    const fetchMock = vi.fn().mockResolvedValue(
      mockResponse({ status: 401, body: { code: 'NOT_AUTHENTICATED', message: 'Vous n’êtes pas connecté.', details: {} } }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const apiFetch = await freshApiFetch();
    await expect(apiFetch('/api/ui/menus')).rejects.toMatchObject({ code: 'NOT_AUTHENTICATED', status: 401 });

    expect(locationAssignments).toHaveLength(1);
    const redirectUrl = new URL(locationAssignments[0], 'http://localhost');
    expect(redirectUrl.pathname).toBe('/login');
    expect(redirectUrl.searchParams.get('next')).toBe('/emplois-du-temps');
    expect(redirectUrl.searchParams.get('db')).toBe('timetable');
  });

  it('403 MASTER_IDENTITY_FORBIDDEN redirige vers /login (mot de passe maître, pas un vrai compte)', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      mockResponse({ status: 403, body: { detail: { code: 'MASTER_IDENTITY_FORBIDDEN' } } }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const apiFetch = await freshApiFetch();
    // Ancienne forme (`detail: {code}`) : lue de la même façon.
    await expect(apiFetch('/api/ui/menus')).rejects.toMatchObject({ code: 'MASTER_IDENTITY_FORBIDDEN' });

    expect(locationAssignments).toHaveLength(1);
    expect(new URL(locationAssignments[0], 'http://localhost').pathname).toBe('/login');
  });

  it("403 sur un autre code d'erreur ne redirige PAS (ex: droit refusé sur une ressource)", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      mockResponse({ status: 403, body: { detail: 'Droit « write » refusé sur courses.' } }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const apiFetch = await freshApiFetch();
    const error = await apiFetch('/api/generic/courses/1', { method: 'PATCH' }).catch((caught) => caught);

    expect(error.message).toBe('Droit « write » refusé sur courses.');
    expect(locationAssignments).toHaveLength(0);
  });

  it("401 sur un autre code d'erreur ne redirige PAS (pas une session expirée)", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      mockResponse({ status: 401, body: { detail: 'Identifiant ou mot de passe incorrect.' } }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const apiFetch = await freshApiFetch();
    await apiFetch('/api/auth/login/local', { method: 'POST' }).catch(() => {});

    expect(locationAssignments).toHaveLength(0);
  });

  it('DATABASE_UNKNOWN (404) avec un cookie de base présent redirige vers /select-database', async () => {
    document.cookie = 'skolastix_db=base-supprimee; path=/; SameSite=Lax';
    const fetchMock = vi.fn().mockResolvedValue(
      mockResponse({ status: 404, body: { code: 'DATABASE_UNKNOWN', message: 'Base introuvable.', details: {} } }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const apiFetch = await freshApiFetch();
    await apiFetch('/api/ui/menus').catch(() => {});

    expect(locationAssignments).toHaveLength(1);
    expect(new URL(locationAssignments[0], 'http://localhost').pathname).toBe('/select-database');
    // Le cookie de base périmé est effacé, pas seulement ignoré (voir dbSession.ts::clearSelectedDatabase).
    expect(document.cookie).not.toMatch(/skolastix_db=base-supprimee/);
  });

  it('un 404 QUELCONQUE (pas un code structuré) ne déclenche PAS la redirection de sélection de base', async () => {
    // Distingue un vrai 404 applicatif (ex: /api/instance/admin/databases/xyz, "Base introuvable.",
    // detail en simple chaîne) du code structuré {code: DATABASE_UNKNOWN} — voir instance_endpoints.py.
    document.cookie = 'skolastix_db=timetable; path=/; SameSite=Lax';
    const fetchMock = vi.fn().mockResolvedValue(
      mockResponse({ status: 404, body: { detail: 'Base introuvable.' } }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const apiFetch = await freshApiFetch();
    await expect(apiFetch('/api/instance/admin/databases/xyz')).rejects.toMatchObject({ code: 'NOT_FOUND', message: 'Base introuvable.' });

    expect(locationAssignments).toHaveLength(0);
  });

  it("un écho d'en-tête de base différent du cookie déclenche un rechargement forcé", async () => {
    document.cookie = 'skolastix_db=timetable; path=/; SameSite=Lax';
    const fetchMock = vi.fn().mockResolvedValue(
      mockResponse({ status: 200, headers: { 'X-Skolastix-Database': 'autre-base' } }),
    );
    vi.stubGlobal('fetch', fetchMock);
    const dispatchSpy = vi.spyOn(window, 'dispatchEvent');

    const apiFetch = await freshApiFetch();
    await apiFetch('/api/ui/menus');

    expect((window.location.reload as any)).toHaveBeenCalled();
    const mismatchEvent = dispatchSpy.mock.calls.map(c => c[0]).find(e => e.type === 'database:mismatch');
    expect(mismatchEvent).toBeTruthy();
    expect((mismatchEvent as CustomEvent).detail).toEqual({ expected: 'timetable', echoed: 'autre-base' });
  });

  it('un jeton X-Write-Token nouvellement connu (première réponse) ne déclenche PAS write-token:stale', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      mockResponse({ headers: { 'X-Write-Token': 'jeton-1' } }),
    );
    vi.stubGlobal('fetch', fetchMock);
    const dispatchSpy = vi.spyOn(window, 'dispatchEvent');

    const apiFetch = await freshApiFetch();
    await apiFetch('/api/ui/menus');

    expect(dispatchSpy.mock.calls.map(c => c[0]).some(e => e.type === 'write-token:stale')).toBe(false);
  });

  it('un jeton X-Write-Token qui CHANGE après avoir déjà été connu déclenche write-token:stale', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(mockResponse({ headers: { 'X-Write-Token': 'jeton-1' } }))
      .mockResolvedValueOnce(mockResponse({ status: 409, headers: { 'X-Write-Token': 'jeton-2' }, body: { code: 'WRITE_TOKEN_STALE', message: 'Rechargez.', details: {} } }));
    vi.stubGlobal('fetch', fetchMock);

    const apiFetch = await freshApiFetch();
    await apiFetch('/api/ui/menus'); // connaît jeton-1

    const dispatchSpy = vi.spyOn(window, 'dispatchEvent');
    // reçoit jeton-2, rejeté 409 `WRITE_TOKEN_STALE`
    await expect(apiFetch('/api/generic/courses/1/call/set_placement', { method: 'POST' })).rejects.toMatchObject({ code: 'WRITE_TOKEN_STALE' });

    const staleEvent = dispatchSpy.mock.calls.map(c => c[0]).find(e => e.type === 'write-token:stale') as CustomEvent;
    expect(staleEvent).toBeTruthy();
    // Écriture refusée pour jeton périmé (`WRITE_TOKEN_STALE`) : l'appelant doit distinguer "ma
    // propre écriture vient d'être rejetée" (notification explicite, comportement du code) de "une
    // lecture est simplement périmée" (silencieux) — voir App.vue, écouteur de cet évènement.
    expect(staleEvent.detail).toEqual({ wasWriteAttempt: true });
  });

  it('getWriteToken() reflète le dernier jeton connu', async () => {
    const fetchMock = vi.fn().mockResolvedValue(mockResponse({ headers: { 'X-Write-Token': 'jeton-abc' } }));
    vi.stubGlobal('fetch', fetchMock);

    const apiModule = await (async () => { vi.resetModules(); return import('./api'); })();
    expect(apiModule.getWriteToken()).toBeNull();
    await apiModule.apiFetch('/api/ui/menus');
    expect(apiModule.getWriteToken()).toBe('jeton-abc');
  });
});

describe('downloadReport', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  const PRINT_CODES: Record<number, string> = { 503: 'PRINT_QUEUE_FULL', 504: 'PRINT_TIMEOUT', 500: 'PRINT_ENGINE_ERROR' };

  async function failingDownload(status: number, message: string) {
    vi.resetModules();
    const api = await import('./api');
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockResponse({ status, body: { code: PRINT_CODES[status], message, details: {} } })));
    const error = await api.downloadReport('course_list').catch((caught) => caught);
    return { api, error };
  }

  it("503 (file d'impression pleine) lève PrintBusyError avec le message du serveur", async () => {
    const { api, error } = await failingDownload(503, "Trop d'impressions en cours : réessayez dans un instant.");
    expect(error).toBeInstanceOf(api.PrintBusyError);
    expect(error.message).toBe("Trop d'impressions en cours : réessayez dans un instant.");
  });

  it("504 (délai dépassé) et 500 restent des erreurs ordinaires : les relancer n'y changerait rien", async () => {
    for (const status of [504, 500]) {
      const { api, error } = await failingDownload(status, 'Le document a pris trop de temps à générer.');
      expect(error).toBeInstanceOf(Error);
      expect(error).not.toBeInstanceOf(api.PrintBusyError);
    }
  });
});
