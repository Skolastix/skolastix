// Fermeture et reprise d'un calcul fait dans le navigateur (audit d'architecture SEP-1, points 6 et 7) :
// confirmation du navigateur avant de fermer la page pendant un calcul, sauvegarde transmise au
// Worker et effacée au bon moment, reprise après réouverture (bail échangé, boucle relancée depuis le
// Schedule sauvegardé, suite du calcul enchaînée), reprise impossible, abandon, verrou du navigateur.
// Le Worker, le réseau et IndexedDB (stockage en mémoire) sont simulés.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { ref } from 'vue';
import { ApiError } from '../../services/apiError';

vi.mock('../../composables/useScreenWakeLock', () => ({ useScreenWakeLock: () => ({ acquire: vi.fn(async () => {}), release: vi.fn(async () => {}) }) }));
vi.mock('./wasmModule', () => ({
  createEngineWorker: async (create: () => Worker) => {
    const worker = create();
    worker.postMessage({ type: 'init', module: 'module-compilé' });
    return worker;
  },
}));
vi.mock('./api', async (importOriginal) => {
  const original = await importOriginal<typeof import('./api')>();
  return {
    leaseRenewRequest: original.leaseRenewRequest,
    claimSolve: vi.fn(async () => ({ lease_id: 'bail-1', lease_seconds: 180, renew_seconds: 60 })),
    fetchSolverProblem: vi.fn(async () => ({ schedule: { spent_limit_seconds: 30, courses: [] }, id_by_index: [7] })),
    postSolverResult: vi.fn(async () => ({ status: 'success', hard_score: 0, soft_score: 0 })),
    releaseSolveLease: vi.fn(async () => {}),
    markSolveLeaseStale: vi.fn(() => true),
    renewSolveLease: vi.fn(async () => {}),
    resumeSolveLease: vi.fn(async () => ({ status: 'resumed', lease_id: 'bail-2', lease_seconds: 180, renew_seconds: 60, kind: 'COURSE_PLACEMENT', params: {} })),
  };
});

import * as api from './api';
import { useClientSolve } from './useClientSolve';
import { memoryCheckpointStore, type SolveCheckpoint } from './solveCheckpoint';
import { confirmLeave, installBeforeUnloadGuard, resetUnsavedChangesForTests } from '../../composables/useUnsavedChanges';
import { newVersionAvailable } from '../../services/appVersion';

// Réponses du faux Worker à un calcul ; `hold` : la réponse attend que le test la libère.
let solveReplies: Record<string, unknown>[] = [];
let hold: Promise<void> | null = null;
// Messages envoyés au faux Worker, lus champ par champ.
type WorkerMessage = { type: string; checkpoint?: unknown; json?: string; lease?: { body: string } };
const solveMessages: WorkerMessage[] = [];
const initMessages: WorkerMessage[] = [];

class FakeWorker {
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: ((event: ErrorEvent) => void) | null = null;
  postMessage(message: WorkerMessage) {
    if (message.type === 'init') {
      initMessages.push(message);
      return;
    }
    if (message.type === 'cancel' || message.type === 'renew_now') return;
    if (message.type === 'version') {
      queueMicrotask(() => this.onmessage?.({ data: { type: 'version', version: 'moteur-1' } } as MessageEvent));
      return;
    }
    solveMessages.push(message);
    const reply = solveReplies.shift() ?? { type: 'done', result: '{"courses":[]}', cancelled: false };
    const waitFor = hold ?? Promise.resolve();
    void waitFor.then(() => this.onmessage?.({ data: reply } as MessageEvent));
  }
  terminate() {}
}

function makeRefs(): Parameters<typeof useClientSolve>[0] {
  return {
    loading: ref(false), solverProgress: ref(null), solverElapsedSeconds: ref(null), solverTimeLimitSeconds: ref(null),
    solverKind: ref(null), solverPipelineStep: ref(1), solverPipelineTotalSteps: ref(1), solverMetrics: ref(null),
    solverInitialMetrics: ref(null), solverSecondsSinceImprovement: ref(null), solverStopRule: ref(null),
    solverRefreshSeconds: ref(3), solverReport: ref(null), solverNotice: ref(null),
  };
}

// Verrou du navigateur simulé (un seul onglet : les noms tenus sont partagés entre « onglets »).
const heldLocks = new Set<string>();
const fakeLocks = {
  request: async (name: string, _options: unknown, callback: (lock: object | null) => unknown) => {
    if (heldLocks.has(name)) return callback(null);
    heldLocks.add(name);
    try {
      return await callback({ name });
    } finally {
      heldLocks.delete(name);
    }
  },
};

function savedCheckpoint(overrides: Partial<SolveCheckpoint> = {}): SolveCheckpoint {
  return {
    database: 'college', userId: 7, leaseId: 'bail-1', engineVersion: 'moteur-1',
    launch: { entry: 'solve', kind: 'COURSE_PLACEMENT', courseIds: [4, 9], selection: { maxNoProgressSeconds: 20, softFreeze: true } },
    step: 1, totalSteps: 2, kind: 'COURSE_PLACEMENT', passSoftFreeze: false, idByIndex: [100, 200],
    schedule: '{"courses":[{"id":4,"timeslot_idx":0}]}',
    limits: { totalSeconds: 300, unimprovedLimit: 20, bestScoreFeasible: true },
    counters: { elapsed: 400, bestScore: { hard: -1, medium: 0, soft: -3 }, secondsSinceImprovement: 5, lastScore: { hard: -1, medium: 0, soft: -3 } },
    savedAt: Date.UTC(2026, 11, 29, 13, 10),
    ...overrides,
  };
}

function setup(store = memoryCheckpointStore(), userId: number | null = 7) {
  const refs = makeRefs();
  const solve = useClientSolve(refs, { store, database: () => 'college', currentUserId: async () => userId });
  return { refs, solve, store };
}

describe('fermeture et reprise d\'un calcul fait dans le navigateur', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetUnsavedChangesForTests();
    vi.stubGlobal('Worker', FakeWorker);
    vi.stubGlobal('navigator', { locks: fakeLocks, sendBeacon: () => true });
    heldLocks.clear();
    solveReplies = [];
    hold = null;
    solveMessages.length = 0;
    initMessages.length = 0;
    newVersionAvailable.value = false;
  });
  afterEach(() => vi.unstubAllGlobals());

  it('pendant un calcul, fermer la page demande confirmation ; changer d\'écran, non', async () => {
    installBeforeUnloadGuard();
    let release!: () => void;
    hold = new Promise((resolve) => { release = resolve; });
    const { solve } = setup();
    const pending = solve.runSolve('COURSE_PLACEMENT');
    await vi.waitFor(() => expect(solveMessages).toHaveLength(1));

    const during = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(during);
    expect(during.defaultPrevented).toBe(true);
    await expect(confirmLeave()).resolves.toBe(true); // le calcul survit à un changement d'écran

    release();
    await pending;
    const after = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(after);
    expect(after.defaultPrevented).toBe(false);
  });

  it('le moteur compilé par la page est transmis au Worker, avant tout autre message', async () => {
    const { solve } = setup();
    await solve.runSolve('COURSE_PLACEMENT');
    expect(initMessages[0]).toEqual({ type: 'init', module: 'module-compilé' });
  });

  it('le Worker reçoit de quoi sauvegarder le calcul ; la sauvegarde est effacée une fois le résultat enregistré', async () => {
    let release!: () => void;
    hold = new Promise((resolve) => { release = resolve; });
    const { solve, store } = setup();
    const pending = solve.runSolve('COURSE_PLACEMENT', undefined, [4, 9], { maxNoProgressSeconds: 20, softFreeze: false });
    await vi.waitFor(() => expect(solveMessages).toHaveLength(1));
    expect(solveMessages[0].checkpoint).toMatchObject({
      database: 'college', userId: 7, leaseId: 'bail-1', engineVersion: 'moteur-1', step: 1, totalSteps: 1,
      kind: 'COURSE_PLACEMENT', passSoftFreeze: false, idByIndex: [7],
      launch: { entry: 'solve', kind: 'COURSE_PLACEMENT', courseIds: [4, 9], selection: { maxNoProgressSeconds: 20, softFreeze: false } },
    });
    // Le Worker a sauvegardé entre-temps (simulé).
    await store.put(savedCheckpoint({ leaseId: 'bail-1' }));
    release();
    await pending;
    expect(await store.get('college')).toBeNull();
    expect(heldLocks.size).toBe(0); // verrou du navigateur rendu
  });

  it('pendant le calcul, l\'onglet tient le verrou du navigateur : un autre onglet voit le calcul ailleurs', async () => {
    let release!: () => void;
    hold = new Promise((resolve) => { release = resolve; });
    const tab = setup();
    const pending = tab.solve.runSolve('COURSE_PLACEMENT');
    await vi.waitFor(() => expect(solveMessages).toHaveLength(1));
    const other = setup(tab.store);
    expect(await other.solve.probeResume()).toEqual({ state: 'elsewhere' });
    release();
    await pending;
  });

  it('échec du calcul : la sauvegarde est effacée avec le verrou rendu', async () => {
    solveReplies = [{ type: 'error', error: 'panne du moteur' }];
    const { solve, store } = setup();
    await store.put(savedCheckpoint()); // écrite par le Worker avant sa panne (simulé)
    await expect(solve.runSolve('COURSE_PLACEMENT')).rejects.toThrow('panne du moteur');
    expect(api.releaseSolveLease).toHaveBeenCalledWith('bail-1', 'failed');
    expect(await store.get('college')).toBeNull();
  });

  it('rien à reprendre sans sauvegarde', async () => {
    const { solve } = setup();
    expect(await solve.probeResume()).toEqual({ state: 'none' });
    expect(api.resumeSolveLease).not.toHaveBeenCalled();
    expect(heldLocks.size).toBe(0);
  });

  it('réouverture : le bail est échangé, puis « Reprendre » relance la boucle depuis la sauvegarde et enchaîne la passe suivante', async () => {
    const { solve, store, refs } = setup();
    await store.put(savedCheckpoint());

    const probe = await solve.probeResume();
    expect(api.resumeSolveLease).toHaveBeenCalledWith('bail-1', 'moteur-1');
    expect(probe.state).toBe('ready');
    expect((await store.get('college'))?.leaseId).toBe('bail-2'); // la sauvegarde porte le nouveau bail
    expect(heldLocks.size).toBe(1); // verrou du navigateur gardé pendant la proposition

    // La passe stricte reprise laisse un cours sélectionné non placé : la passe souple suit.
    solveReplies = [{ type: 'done', result: '{"courses":[{"id":9,"timeslot_idx":null}]}', cancelled: false }];
    const checkpoint = (probe as { checkpoint: SolveCheckpoint }).checkpoint;
    await expect(solve.resume(checkpoint)).resolves.toEqual({ cancelled: false });

    expect(api.renewSolveLease).toHaveBeenCalledWith('bail-2'); // bail vérifié avant de relancer
    expect(api.claimSolve).not.toHaveBeenCalled();
    // Passe reprise : pas de nouveau problème, le Worker repart du Schedule et des compteurs sauvegardés.
    expect(solveMessages[0]).toMatchObject({
      resume: { schedule: checkpoint.schedule, counters: { elapsed: 400, secondsSinceImprovement: 5 } },
      limits: { totalSeconds: 300, unimprovedLimit: 20, bestScoreFeasible: true },
      checkpoint: { leaseId: 'bail-2', step: 1, idByIndex: [100, 200] },
    });
    expect(solveMessages[0].json).toBeUndefined();
    expect(solveMessages[0].lease?.body).toBe('{"lease_id":"bail-2"}');
    expect(api.postSolverResult).toHaveBeenNthCalledWith(1, 'COURSE_PLACEMENT', expect.objectContaining({
      lease_id: 'bail-2', id_by_index: [100, 200], course_ids: [4, 9], soft_freeze: false, keep_lease: true, step: 1,
    }));
    // Passe souple : neuve, sous le même bail.
    expect(api.fetchSolverProblem).toHaveBeenCalledTimes(1);
    expect(vi.mocked(api.fetchSolverProblem).mock.calls[0][6]).toBe(true);
    expect(solveMessages[1].json).toBeDefined();
    expect(api.postSolverResult).toHaveBeenNthCalledWith(2, 'COURSE_PLACEMENT', expect.objectContaining({ lease_id: 'bail-2', step: 2, keep_lease: false }));
    expect(refs.solverReport.value?.outcome).toBe('done');
    expect(await store.get('college')).toBeNull();
    expect(heldLocks.size).toBe(0);
  });

  it('reprise de la phase « salles » d\'« Optimiser » : seule cette phase est relancée', async () => {
    const { solve, store } = setup();
    await store.put(savedCheckpoint({
      launch: { entry: 'optimize', maxComputeSeconds: 600, maxNoProgressSeconds: 60, replaceRoomsWithGroups: true },
      step: 2, kind: 'OPTIMIZE_CLASSROOM_ASSIGNMENT', idByIndex: [31, 32],
    }));
    const probe = await solve.probeResume();
    await solve.resume((probe as { checkpoint: SolveCheckpoint }).checkpoint);
    expect(api.fetchSolverProblem).not.toHaveBeenCalled();
    expect(api.postSolverResult).toHaveBeenCalledTimes(1);
    expect(api.postSolverResult).toHaveBeenCalledWith('OPTIMIZE_CLASSROOM_ASSIGNMENT', expect.objectContaining({ step: 2, id_by_index: [31, 32], lease_id: 'bail-2' }));
  });

  it('bail repris pendant que la proposition était affichée : bilan « interrompu », rien d\'enregistré', async () => {
    vi.mocked(api.renewSolveLease).mockRejectedValueOnce(new ApiError('Claire Martin a repris la main.', { status: 409, code: 'SOLVE_LEASE_LOST' }));
    const { solve, store, refs } = setup();
    await store.put(savedCheckpoint());
    const probe = await solve.probeResume();
    await expect(solve.resume((probe as { checkpoint: SolveCheckpoint }).checkpoint)).rejects.toMatchObject({ code: 'SOLVE_LEASE_LOST' });
    expect(solveMessages).toHaveLength(0);
    expect(api.postSolverResult).not.toHaveBeenCalled();
    expect(refs.solverReport.value).toMatchObject({ outcome: 'interrupted' });
    expect(await store.get('college')).toBeNull();
  });

  it('grille modifiée entre-temps : reprise impossible, avec qui et quand ; sauvegarde effacée', async () => {
    vi.mocked(api.resumeSolveLease).mockRejectedValueOnce(new ApiError('interrompu', {
      status: 409, code: 'SOLVE_LEASE_LOST', details: { taken_by_name: 'Claire Martin', taken_at: '2026-12-29T13:07:00Z' },
    }));
    const { solve, store } = setup();
    await store.put(savedCheckpoint());
    const probe = await solve.probeResume();
    expect(probe).toMatchObject({ state: 'impossible', reason: 'taken', takenByName: 'Claire Martin', takenAt: '2026-12-29T13:07:00Z' });
    expect(await store.get('college')).toBeNull();
    expect(heldLocks.size).toBe(0);
  });

  it('nouvelle version du moteur : reprise impossible', async () => {
    vi.mocked(api.resumeSolveLease).mockRejectedValueOnce(new ApiError('nouvelle version', { status: 409, code: 'SOLVER_ENGINE_OUTDATED' }));
    const { solve, store } = setup();
    await store.put(savedCheckpoint());
    expect(await solve.probeResume()).toMatchObject({ state: 'impossible', reason: 'outdated' });
    expect(await store.get('college')).toBeNull();
  });

  it('résultat déjà enregistré avant la fermeture : la sauvegarde est effacée', async () => {
    vi.mocked(api.resumeSolveLease).mockResolvedValueOnce({ status: 'already_saved' });
    const { solve, store } = setup();
    await store.put(savedCheckpoint());
    expect(await solve.probeResume()).toEqual({ state: 'already_saved' });
    expect(await store.get('college')).toBeNull();
  });

  it('sauvegarde d\'un autre compte dans ce navigateur : rien n\'est proposé, rien n\'est effacé', async () => {
    const { solve, store } = setup(memoryCheckpointStore(), 8);
    await store.put(savedCheckpoint());
    expect(await solve.probeResume()).toEqual({ state: 'none' });
    expect(api.resumeSolveLease).not.toHaveBeenCalled();
    expect(await store.get('college')).not.toBeNull();
  });

  it('serveur injoignable : rien n\'est proposé maintenant, la sauvegarde est gardée', async () => {
    vi.mocked(api.resumeSolveLease).mockRejectedValueOnce(new TypeError('Failed to fetch'));
    const { solve, store } = setup();
    await store.put(savedCheckpoint());
    expect(await solve.probeResume()).toEqual({ state: 'none' });
    expect(await store.get('college')).not.toBeNull();
    expect(heldLocks.size).toBe(0);
  });

  it('« Abandonner » rend le verrou (calcul interrompu) et efface la sauvegarde', async () => {
    const { solve, store } = setup();
    await store.put(savedCheckpoint());
    await solve.probeResume();
    await solve.abandon();
    expect(api.releaseSolveLease).toHaveBeenCalledWith('bail-2', 'interrupted');
    expect(await store.get('college')).toBeNull();
    expect(heldLocks.size).toBe(0);
  });

  it('fermeture de la page pendant la proposition : le nouveau bail est marqué échu', async () => {
    const { solve, store } = setup();
    await store.put(savedCheckpoint());
    await solve.probeResume();
    window.dispatchEvent(new Event('pagehide'));
    expect(api.markSolveLeaseStale).toHaveBeenCalledWith('bail-2');
    await solve.abandon();
  });
});
