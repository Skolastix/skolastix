// Voile chez l'auteur, bandeau ailleurs (audit d'architecture SEP-1 point 8), dans les deux modes :
// `/status` dit si le calcul est celui de l'utilisateur courant (`is_mine`) et où il tourne (`mode`).
// Calcul serveur de l'utilisateur : voile et progression (tous ses onglets). Calcul d'un autre, ou
// calcul fait dans le navigateur (même le sien, dans un autre onglet) : bandeau, sans voile, sondé
// toutes les 45 s ; à sa fin, les données sont rechargées.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { ref } from 'vue';

vi.mock('./useLocalHeatmap', () => ({
  useLocalHeatmap: () => ({ getHeatmap: vi.fn(), invalidate: vi.fn(), recordOverride: vi.fn() }),
}));
vi.mock('./useClientSolve', () => ({ useClientSolve: () => ({ probeResume: async () => ({ state: 'none' }) }) }));
vi.mock('./api', () => ({
  fetchSolverMode: vi.fn(),
  fetchCourseHeatmap: vi.fn(),
  fetchTimetableScore: vi.fn(),
  fetchTimetableStatus: vi.fn(),
  stopTimetable: vi.fn(async () => ({ status: 'success', message: 'Résolution annulée.' })),
}));

import * as api from './api';
import { setupSolver, solverBanner, stopOthersSolve, BANNER_REFRESH_SECONDS } from './solver';
import type { AppHost } from '../registry';

const base = {
  progress: null, elapsed_seconds: null, time_limit_seconds: null, queue_position: null, queue_length: 0,
  kind: 'COURSE_PLACEMENT', pipeline_step: 1, pipeline_total_steps: 1,
  requested_by_name: 'Alice Dupont', requested_at: '2026-12-29T13:02:00+00:00', lease_stale: false, silent_seconds: null,
};

function makeHost() {
  return { loading: ref(false), reloadData: vi.fn(), notify: vi.fn() };
}

describe('voile chez l\'auteur, bandeau ailleurs', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
    solverBanner.value = null;
  });
  afterEach(() => vi.useRealTimers());

  it('calcul serveur de l\'utilisateur : voile', async () => {
    const host = makeHost();
    const hooks = setupSolver(host as unknown as AppHost);
    vi.mocked(api.fetchTimetableStatus).mockResolvedValueOnce({ ...base, status: 'SOLVING', mode: 'server', is_mine: true, can_stop: true });
    await hooks.start!();
    expect(host.loading.value).toBe(true);
    expect(solverBanner.value).toBeNull();
  });

  it('calcul serveur d\'un autre : bandeau sans voile, sondé toutes les 45 s, données rechargées à la fin', async () => {
    const host = makeHost();
    const hooks = setupSolver(host as unknown as AppHost);
    vi.mocked(api.fetchTimetableStatus).mockResolvedValueOnce({ ...base, status: 'SOLVING', mode: 'server', is_mine: false, can_stop: false });
    await hooks.start!();
    expect(host.loading.value).toBe(false);
    expect(solverBanner.value).toMatchObject({ mode: 'server', mine: false, byName: 'Alice Dupont', canStop: false, stale: false });

    vi.mocked(api.fetchTimetableStatus).mockResolvedValueOnce({ ...base, status: 'NOT_SOLVING', mode: null, is_mine: false });
    await vi.advanceTimersByTimeAsync(BANNER_REFRESH_SECONDS * 1000);
    expect(api.fetchTimetableStatus).toHaveBeenCalledTimes(2);
    expect(solverBanner.value).toBeNull();
    expect(host.reloadData).toHaveBeenCalledTimes(1);
    expect(host.loading.value).toBe(false);
  });

  it('calcul fait dans le navigateur, même le sien (autre onglet) : bandeau, bail échu signalé', async () => {
    const host = makeHost();
    const hooks = setupSolver(host as unknown as AppHost);
    vi.mocked(api.fetchTimetableStatus).mockResolvedValueOnce({
      ...base, status: 'SOLVING', mode: 'client', is_mine: true, can_stop: false, lease_stale: true, silent_seconds: 240,
    });
    await hooks.start!();
    expect(host.loading.value).toBe(false);
    expect(solverBanner.value).toMatchObject({ mode: 'client', mine: true, stale: true, silentSeconds: 240 });
  });

  it('un onglet qui suivait sa demande, refusée au profit du calcul d\'un autre, retire son voile', async () => {
    const host = makeHost();
    const hooks = setupSolver(host as unknown as AppHost);
    vi.mocked(api.fetchTimetableStatus).mockResolvedValue({ ...base, status: 'SOLVING', mode: 'server', is_mine: false });
    hooks.backgroundJobStarted!();
    expect(host.loading.value).toBe(true);
    await vi.waitFor(() => expect(solverBanner.value).not.toBeNull());
    expect(host.loading.value).toBe(false);
  });

  it('administrateur : arrêter le calcul d\'un autre passe par /stop', async () => {
    const host = makeHost();
    setupSolver(host as unknown as AppHost);
    vi.mocked(api.fetchTimetableStatus).mockResolvedValue({ ...base, status: 'NOT_SOLVING', mode: null });
    await stopOthersSolve();
    expect(api.stopTimetable).toHaveBeenCalledTimes(1);
    expect(host.notify).toHaveBeenCalledWith('success', 'Résolution annulée.');
  });
});
