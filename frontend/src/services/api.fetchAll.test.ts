/**
 * `fetchAllGenericItems` (audit d'architecture FRONT-4, court terme ; architecture.md § 15.AQ) : la
 * première page donne le total, les suivantes partent ensemble ; le `signal` de TanStack Query est
 * transmis à chaque `fetch`, pour annuler les pages en vol.
 */
import { afterEach, describe, expect, it, vi } from 'vitest';

function mockResponse(body: unknown) {
  return { ok: true, status: 200, headers: new Headers(), clone() { return this; }, json: async () => body } as Response;
}

/** `fetch` simulé : répond à la demande (`release`), pour observer ce qui part en même temps. */
function deferredFetch(total: number) {
  const pending: { url: string; init: RequestInit; release: () => void }[] = [];
  const fetchMock = vi.fn((url: string, init: RequestInit) => new Promise<Response>((resolve, reject) => {
    const skip = Number(new URL(url, 'http://x').searchParams.get('skip'));
    const limit = Number(new URL(url, 'http://x').searchParams.get('limit'));
    const items = Array.from({ length: Math.max(0, Math.min(limit, total - skip)) }, (_, i) => ({ id: skip + i }));
    init.signal?.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')));
    pending.push({ url, init, release: () => resolve(mockResponse({ total, items })) });
  }));
  return { fetchMock, pending };
}

afterEach(() => { vi.unstubAllGlobals(); });

describe('fetchAllGenericItems — pages en parallèle et annulation', () => {
  it('demande la première page, puis toutes les suivantes en même temps', async () => {
    const { fetchMock, pending } = deferredFetch(1_234);
    vi.stubGlobal('fetch', fetchMock);
    const { fetchAllGenericItems, GENERIC_PAGE_SIZE } = await import('./api');

    const result = fetchAllGenericItems('courses');
    await vi.waitFor(() => expect(pending).toHaveLength(1));
    pending[0].release();
    // Les pages 2 et 3 sont parties ensemble, avant qu'aucune n'ait répondu.
    await vi.waitFor(() => expect(pending).toHaveLength(3));
    expect(pending.map(p => new URL(p.url, 'http://x').searchParams.get('skip'))).toEqual(['0', String(GENERIC_PAGE_SIZE), String(2 * GENERIC_PAGE_SIZE)]);
    pending[2].release();
    pending[1].release();

    const { total, items } = await result;
    expect(total).toBe(1_234);
    // Assemblées dans l'ordre des pages, quel que soit l'ordre des réponses.
    expect(items.map(item => item.id)).toEqual(Array.from({ length: 1_234 }, (_, i) => i));
  });

  it('une seule requête quand tout tient dans la première page', async () => {
    const { fetchMock, pending } = deferredFetch(42);
    vi.stubGlobal('fetch', fetchMock);
    const { fetchAllGenericItems } = await import('./api');
    const result = fetchAllGenericItems('teachers');
    await vi.waitFor(() => expect(pending).toHaveLength(1));
    pending[0].release();
    expect((await result).items).toHaveLength(42);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('transmet le signal à chaque page : l\'abandon interrompt les téléchargements', async () => {
    const { fetchMock, pending } = deferredFetch(1_200);
    vi.stubGlobal('fetch', fetchMock);
    const { fetchAllGenericItems } = await import('./api');
    const controller = new AbortController();

    const result = fetchAllGenericItems('students', undefined, { active: true }, { signal: controller.signal });
    await vi.waitFor(() => expect(pending).toHaveLength(1));
    pending[0].release();
    await vi.waitFor(() => expect(pending).toHaveLength(3));
    expect(pending.every(p => p.init.signal === controller.signal)).toBe(true);
    expect(pending[1].url).toContain('active=true');

    controller.abort();
    await expect(result).rejects.toThrow('aborted');
  });
});
