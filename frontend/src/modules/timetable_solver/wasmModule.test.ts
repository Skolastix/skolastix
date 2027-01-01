// Moteur WASM compilé une seule fois par page et transmis aux Workers (audit d'architecture FRONT-6
// point 5) : la compilation est simulée.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

describe('moteur compilé une fois par page', () => {
  const compileStreaming = vi.fn(async () => ({ compiled: true }) as unknown as WebAssembly.Module);

  beforeEach(() => {
    vi.resetModules();
    compileStreaming.mockClear();
    vi.spyOn(WebAssembly, 'compileStreaming').mockImplementation(compileStreaming);
    vi.stubGlobal('fetch', vi.fn(async () => new Response('')));
  });
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('compile en flux une seule fois, et donne le même module à chaque Worker', async () => {
    const { compiledSolverModule, createEngineWorker } = await import('./wasmModule');
    const first = await compiledSolverModule();
    const posted: unknown[] = [];
    const fakeWorker = { postMessage: (message: unknown) => posted.push(message) } as unknown as Worker;
    await createEngineWorker(() => fakeWorker);
    await createEngineWorker(() => fakeWorker);
    expect(compileStreaming).toHaveBeenCalledTimes(1);
    expect(posted).toEqual([{ type: 'init', module: first }, { type: 'init', module: first }]);
  });

  it('compilation impossible : les Workers compilent leur propre copie (module absent)', async () => {
    compileStreaming.mockRejectedValueOnce(new TypeError('Incorrect response MIME type'));
    vi.spyOn(WebAssembly, 'compile').mockRejectedValueOnce(new Error('invalide'));
    const { createEngineWorker } = await import('./wasmModule');
    const posted: unknown[] = [];
    await createEngineWorker(() => ({ postMessage: (message: unknown) => posted.push(message) }) as unknown as Worker);
    expect(posted).toEqual([{ type: 'init', module: null }]);
  });
});
