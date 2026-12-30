// Sauvegarde d'un calcul pour sa reprise après fermeture (solveCheckpoint.ts, audit d'architecture
// SEP-1 point 7) : rythme des écritures (score amélioré, 30 s au plus), effacement conditionnel, et
// verrou du navigateur (Web Locks) simulé. happy-dom n'a pas d'IndexedDB : le stockage en mémoire
// suit la même interface que celui d'IndexedDB.
import { describe, it, expect, vi, afterEach } from 'vitest';
import {
  createCheckpointWriter, memoryCheckpointStore, solveLockName, tryHoldSolveLock, type CheckpointMeta,
} from './solveCheckpoint';

const meta: CheckpointMeta = {
  database: 'college', userId: 7, leaseId: 'bail-1', engineVersion: 'v1',
  launch: { entry: 'solve', kind: 'COURSE_PLACEMENT', selection: {} },
  step: 1, totalSteps: 1, kind: 'COURSE_PLACEMENT', passSoftFreeze: false, idByIndex: [10, 20],
};
const limits = { totalSeconds: 300, unimprovedLimit: null, bestScoreFeasible: true };
const counters = (elapsed: number) => ({ elapsed, bestScore: { hard: -1, soft: 0 }, secondsSinceImprovement: 0, lastScore: { hard: -1, soft: 0 } });

describe('écriture des sauvegardes', () => {
  it('sauvegarde à la première amélioration, puis au plus toutes les 30 s, et seulement si le score progresse', async () => {
    const store = memoryCheckpointStore();
    let now = 1_000;
    const save = createCheckpointWriter(store, meta, () => now);

    expect(await save('S1', counters(5), limits, true)).toBe(true);
    expect(store.records.get('college')).toMatchObject({ schedule: 'S1', counters: { elapsed: 5 }, leaseId: 'bail-1', savedAt: 1_000, limits });

    now += 10_000;
    expect(await save('S2', counters(15), limits, true)).toBe(false); // amélioré, mais 10 s seulement
    now += 25_000;
    expect(await save('S3', counters(40), limits, false)).toBe(false); // 35 s, mais pas d'amélioration
    expect(await save('S4', counters(45), limits, true)).toBe(true);
    expect(store.records.get('college')?.schedule).toBe('S4');
  });

  it('une écriture en échec n\'arrête pas le calcul', async () => {
    const store = memoryCheckpointStore();
    store.put = vi.fn(async () => { throw new Error('QuotaExceededError'); });
    const save = createCheckpointWriter(store, meta, () => 0);
    await expect(save('S1', counters(5), limits, true)).resolves.toBe(false);
  });

  it('efface la sauvegarde, ou seulement si elle porte encore le bail donné', async () => {
    const store = memoryCheckpointStore();
    await createCheckpointWriter(store, meta, () => 0)('S1', counters(5), limits, true);
    await store.delete('college', 'autre-bail');
    expect(await store.get('college')).not.toBeNull();
    await store.delete('college', 'bail-1');
    expect(await store.get('college')).toBeNull();
  });
});

describe('verrou du navigateur (Web Locks)', () => {
  afterEach(() => vi.unstubAllGlobals());

  // Un gestionnaire de verrous minimal : `ifAvailable` rend `null` si le nom est tenu.
  function fakeLocks() {
    const held = new Set<string>();
    return {
      held,
      request: vi.fn(async (name: string, _options: { ifAvailable: boolean }, callback: (lock: object | null) => unknown) => {
        if (held.has(name)) return callback(null);
        held.add(name);
        try {
          return await callback({ name });
        } finally {
          held.delete(name);
        }
      }),
    };
  }

  it('libre : pris et gardé jusqu\'à ce qu\'on le rende ; tenu : « held »', async () => {
    const locks = fakeLocks();
    vi.stubGlobal('navigator', { locks });
    const first = await tryHoldSolveLock('college');
    expect(typeof first).toBe('function');
    expect(locks.held.has(solveLockName('college'))).toBe(true);
    expect(await tryHoldSolveLock('college')).toBe('held'); // un autre onglet calcule
    expect(typeof await tryHoldSolveLock('lycee')).toBe('function'); // une autre base
    (first as () => void)();
    await Promise.resolve();
    await Promise.resolve();
    expect(locks.held.has(solveLockName('college'))).toBe(false);
    expect(locks.request.mock.calls[0][1]).toEqual({ ifAvailable: true });
  });

  it('navigateur sans Web Locks : « unsupported »', async () => {
    vi.stubGlobal('navigator', {});
    expect(await tryHoldSolveLock('college')).toBe('unsupported');
  });
});
