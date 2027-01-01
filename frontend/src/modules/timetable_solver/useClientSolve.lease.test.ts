// Mode exclusif du calcul fait dans le navigateur (audit d'architecture SEP-1) : prise du verrou avec
// la version du moteur du Worker, bail présenté au problème et au résultat, renouvellement confié au
// Worker, calcul interrompu quand le bail a été repris, résultat renvoyé au retour du réseau,
// « déjà enregistré », verrou rendu sur un échec, bail marqué échu à la fermeture de la page.
// Le Worker et le réseau sont simulés.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { ref } from 'vue';

vi.mock('../../composables/useScreenWakeLock', () => ({ useScreenWakeLock: () => ({ acquire: vi.fn(async () => {}), release: vi.fn(async () => {}) }) }));
vi.mock('./api', async (importOriginal) => {
  const original = await importOriginal<typeof import('./api')>();
  return {
    leaseRenewRequest: original.leaseRenewRequest,
    claimSolve: vi.fn(async () => ({ lease_id: 'bail-1', lease_seconds: 180, renew_seconds: 60 })),
    fetchSolverProblem: vi.fn(async () => ({ schedule: { spent_limit_seconds: 30, courses: [] }, id_by_index: [7] })),
    postSolverResult: vi.fn(async () => ({ status: 'success', hard_score: 0, soft_score: 0 })),
    releaseSolveLease: vi.fn(async () => {}),
    markSolveLeaseStale: vi.fn(() => true),
  };
});

import * as api from './api';
import { useClientSolve } from './useClientSolve';
import { newVersionAvailable } from '../../services/appVersion';

// Ce que le faux Worker répond à un calcul : un résultat, ou un bail perdu.
let solveReply: Record<string, unknown> = { type: 'done', result: '{"courses":[]}', cancelled: false };
// Messages envoyés au faux Worker, lus champ par champ.
type WorkerMessage = { type: string; lease?: unknown };
const solveMessages: WorkerMessage[] = [];

class FakeWorker {
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: ((event: ErrorEvent) => void) | null = null;
  postMessage(message: WorkerMessage) {
    if (message.type === 'cancel' || message.type === 'renew_now' || message.type === 'init') return;
    const reply = message.type === 'version' ? { type: 'version', version: '0.1.0+moteur' } : solveReply;
    if (message.type !== 'version') solveMessages.push(message);
    queueMicrotask(() => this.onmessage?.({ data: reply } as MessageEvent));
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

describe('calcul dans le navigateur sous bail', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal('Worker', FakeWorker);
    solveReply = { type: 'done', result: '{"courses":[]}', cancelled: false };
    solveMessages.length = 0;
    newVersionAvailable.value = false;
  });
  afterEach(() => vi.unstubAllGlobals());

  it('prend le verrou avec la version du moteur, puis présente le bail au problème, au Worker et au résultat', async () => {
    const refs = makeRefs();
    const solve = useClientSolve(refs);
    await solve.runSolve('COURSE_PLACEMENT');

    expect(api.claimSolve).toHaveBeenCalledWith('COURSE_PLACEMENT', '0.1.0+moteur', expect.any(Object));
    expect(vi.mocked(api.fetchSolverProblem).mock.calls[0][7]).toEqual({ lease: 'bail-1' });
    expect(solveMessages[0].lease).toMatchObject({ url: '/api/solver/lease/renew', everySeconds: 60, body: '{"lease_id":"bail-1"}' });
    expect(api.postSolverResult).toHaveBeenCalledWith('COURSE_PLACEMENT', expect.objectContaining({
      lease_id: 'bail-1', engine_version: '0.1.0+moteur', step: 1, keep_lease: false, cancelled: false,
    }));
    expect(refs.solverReport.value?.outcome).toBe('done');
    expect(api.releaseSolveLease).not.toHaveBeenCalled();
  });

  it('bail repris pendant le calcul : arrêt sans résultat, bilan « interrompu »', async () => {
    solveReply = { type: 'lease_lost', body: { code: 'SOLVE_LEASE_LOST', message: 'Le calcul a été interrompu : Claire Martin a repris la main.', details: {} } };
    const refs = makeRefs();
    const solve = useClientSolve(refs);
    await expect(solve.runSolve('COURSE_PLACEMENT')).rejects.toMatchObject({ code: 'SOLVE_LEASE_LOST' });
    expect(api.postSolverResult).not.toHaveBeenCalled();
    expect(api.releaseSolveLease).not.toHaveBeenCalled();
    expect(refs.solverReport.value).toMatchObject({ outcome: 'interrupted', message: 'Le calcul a été interrompu : Claire Martin a repris la main.' });
  });

  it('réseau coupé à l\'envoi : le résultat repart au retour du réseau, « déjà enregistré » vaut succès', async () => {
    vi.mocked(api.postSolverResult)
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce({ status: 'already_saved' });
    const refs = makeRefs();
    const solve = useClientSolve(refs);
    const pending = solve.runSolve('COURSE_PLACEMENT');
    await vi.waitFor(() => expect(refs.solverNotice.value).toContain('Connexion perdue'));
    window.dispatchEvent(new Event('online'));
    await expect(pending).resolves.toEqual({ cancelled: false });
    expect(api.postSolverResult).toHaveBeenCalledTimes(2);
    expect(refs.solverReport.value?.outcome).toBe('done');
    expect(refs.solverNotice.value).toBeNull();
  });

  it('échec : le verrou est rendu', async () => {
    vi.mocked(api.fetchSolverProblem).mockRejectedValueOnce(new Error('Services de demi-pension non conformes'));
    const solve = useClientSolve(makeRefs());
    await expect(solve.runSolve('COURSE_PLACEMENT')).rejects.toThrow('demi-pension');
    expect(api.releaseSolveLease).toHaveBeenCalledWith('bail-1', 'failed');
  });

  it('fermeture de la page pendant le calcul : le bail est marqué échu', async () => {
    let finish!: () => void;
    vi.mocked(api.postSolverResult).mockImplementationOnce(() => new Promise((resolve) => {
      finish = () => resolve({ status: 'success' });
    }));
    const solve = useClientSolve(makeRefs());
    const pending = solve.runSolve('COURSE_PLACEMENT');
    await vi.waitFor(() => expect(api.postSolverResult).toHaveBeenCalled());
    window.dispatchEvent(new Event('pagehide'));
    expect(api.markSolveLeaseStale).toHaveBeenCalledWith('bail-1');
    finish();
    await pending;
    window.dispatchEvent(new Event('pagehide'));
    expect(api.markSolveLeaseStale).toHaveBeenCalledTimes(1);
  });

  it('placement d\'une sélection en deux passes : un seul bail, gardé par la première', async () => {
    vi.mocked(api.postSolverResult).mockResolvedValue({ status: 'success' });
    solveReply = { type: 'done', result: '{"courses":[{"id":4,"timeslot_idx":null}]}', cancelled: false };
    const solve = useClientSolve(makeRefs());
    await solve.runSolve('COURSE_PLACEMENT', undefined, [4], { softFreeze: true });
    expect(api.claimSolve).toHaveBeenCalledTimes(1);
    const posts = vi.mocked(api.postSolverResult).mock.calls.map((call) => call[1]);
    expect(posts.map((body) => [body.step, body.keep_lease])).toEqual([[1, true], [2, false]]);
  });

  it('nouvelle version disponible : rien n\'est lancé', async () => {
    newVersionAvailable.value = true;
    const solve = useClientSolve(makeRefs());
    await expect(solve.claim('COURSE_PLACEMENT')).rejects.toThrow('rechargez la page');
    expect(api.claimSolve).not.toHaveBeenCalled();
  });
});
