/**
 * Verrou d'écran pendant un calcul dans le navigateur (architecture.md § 26.H, « Mise en veille ») :
 * pris à la demande, rendu à la fin, repris au retour sur la page après un relâchement par le
 * navigateur, sans effet quand l'API manque.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { useScreenWakeLock, isScreenWakeLockSupported } from './useScreenWakeLock';

class FakeSentinel {
  released = false;
  private listeners: Array<() => void> = [];
  release = vi.fn(async () => { this.released = true; this.listeners.forEach((l) => l()); });
  addEventListener(_type: 'release', listener: () => void) { this.listeners.push(listener); }
  /** Relâchement par le navigateur (page masquée). */
  browserRelease() { this.released = true; this.listeners.forEach((l) => l()); }
}

let sentinels: FakeSentinel[];
let request: ReturnType<typeof vi.fn>;
let visibility: DocumentVisibilityState;

function setVisibility(value: DocumentVisibilityState) {
  visibility = value;
  document.dispatchEvent(new Event('visibilitychange'));
}

beforeEach(() => {
  sentinels = [];
  visibility = 'visible';
  request = vi.fn(async () => { const s = new FakeSentinel(); sentinels.push(s); return s; });
  Object.defineProperty(navigator, 'wakeLock', { value: { request }, configurable: true });
  Object.defineProperty(document, 'visibilityState', { get: () => visibility, configurable: true });
});

afterEach(() => {
  Reflect.deleteProperty(navigator, 'wakeLock');
  Reflect.deleteProperty(document, 'visibilityState');
});

const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

describe('useScreenWakeLock', () => {
  it('prend le verrou puis le rend', async () => {
    const lock = useScreenWakeLock();
    await lock.acquire();
    expect(request).toHaveBeenCalledWith('screen');
    expect(sentinels).toHaveLength(1);
    await lock.release();
    expect(sentinels[0].release).toHaveBeenCalledOnce();
  });

  it('reprend le verrou au retour sur la page, tant qu\'il est tenu', async () => {
    const lock = useScreenWakeLock();
    await lock.acquire();
    sentinels[0].browserRelease();
    setVisibility('hidden');
    await flush();
    expect(request).toHaveBeenCalledTimes(1);
    setVisibility('visible');
    await flush();
    expect(request).toHaveBeenCalledTimes(2);
    await lock.release();
    expect(sentinels[1].release).toHaveBeenCalledOnce();
    // Rendu : un retour sur la page ne le reprend plus.
    setVisibility('hidden');
    setVisibility('visible');
    await flush();
    expect(request).toHaveBeenCalledTimes(2);
  });

  it('ne demande rien quand la page est masquée', async () => {
    visibility = 'hidden';
    const lock = useScreenWakeLock();
    await lock.acquire();
    expect(request).not.toHaveBeenCalled();
    await lock.release();
  });

  it('rend un verrou accordé après coup quand il a été rendu entre-temps', async () => {
    let resolveRequest!: (s: FakeSentinel) => void;
    request.mockImplementationOnce(() => new Promise((resolve) => { resolveRequest = resolve; }));
    const lock = useScreenWakeLock();
    void lock.acquire();
    const released = lock.release();
    const late = new FakeSentinel();
    resolveRequest(late);
    await released;
    expect(late.release).toHaveBeenCalledOnce();
  });

  it('avale un refus du navigateur', async () => {
    request.mockRejectedValueOnce(new DOMException('refusé', 'NotAllowedError'));
    const lock = useScreenWakeLock();
    await expect(lock.acquire()).resolves.toBeUndefined();
    await expect(lock.release()).resolves.toBeUndefined();
  });

  it('est sans effet quand l\'API manque', async () => {
    Reflect.deleteProperty(navigator, 'wakeLock');
    expect(isScreenWakeLockSupported()).toBe(false);
    const lock = useScreenWakeLock();
    await expect(lock.acquire()).resolves.toBeUndefined();
    await expect(lock.release()).resolves.toBeUndefined();
  });
});
