// Aide au placement (fetchHeatmap) : route serveur en mode `server`, calcul local (WASM) en mode
// `client`. Les appels réseau et le Worker sont simulés.
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';

const { getHeatmap } = vi.hoisted(() => ({ getHeatmap: vi.fn() }));
vi.mock('./useLocalHeatmap', () => ({
  useLocalHeatmap: () => ({ getHeatmap, invalidate: vi.fn(), recordOverride: vi.fn() }),
}));
vi.mock('./useClientSolve', () => ({ useClientSolve: () => ({}) }));
vi.mock('./api', () => ({
  fetchSolverMode: vi.fn(),
  fetchCourseHeatmap: vi.fn(),
  fetchTimetableScore: vi.fn(),
  fetchTimetableStatus: vi.fn(),
}));

import * as api from './api';
import { setupSolver } from './solver';

const host = { loading: ref(false), reloadData: vi.fn(), notify: vi.fn() };

describe('fetchHeatmap', () => {
  beforeEach(() => vi.clearAllMocks());

  it('interroge la route serveur en mode serveur', async () => {
    vi.mocked(api.fetchSolverMode).mockResolvedValue({ execution_mode: 'server' });
    vi.mocked(api.fetchCourseHeatmap).mockResolvedValue({ '5': { hard: 0, medium: 0, soft: -1 } });
    const hooks = setupSolver(host as any);
    expect(await hooks.fetchHeatmap!(42)).toEqual({ '5': { hard: 0, medium: 0, soft: -1 } });
    expect(api.fetchCourseHeatmap).toHaveBeenCalledWith(42);
    expect(getHeatmap).not.toHaveBeenCalled();
  });

  it('calcule localement en mode client', async () => {
    vi.mocked(api.fetchSolverMode).mockResolvedValue({ execution_mode: 'client' });
    getHeatmap.mockResolvedValue({ '7': { hard: -1, medium: 0, soft: 0 } });
    const hooks = setupSolver(host as any);
    expect(await hooks.fetchHeatmap!(42)).toEqual({ '7': { hard: -1, medium: 0, soft: 0 } });
    expect(getHeatmap).toHaveBeenCalledWith(42);
    expect(api.fetchCourseHeatmap).not.toHaveBeenCalled();
  });
});

describe('sondage du statut d\'une résolution serveur', () => {
  const solving = {
    status: 'SOLVING', progress: null, elapsed_seconds: 1, time_limit_seconds: null, queue_position: null,
    queue_length: 0, kind: 'COURSE_PLACEMENT', pipeline_step: 1, pipeline_total_steps: 1,
  };
  const idle = { ...solving, status: 'NOT_SOLVING', kind: null, elapsed_seconds: null };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
  });

  it('continue de sonder après une erreur passagère pendant un calcul (site qui redémarre)', async () => {
    vi.mocked(api.fetchTimetableStatus)
      .mockResolvedValueOnce(solving as any)
      .mockRejectedValueOnce(new Error('502'))
      .mockResolvedValueOnce(idle as any);
    const local = { loading: ref(false), reloadData: vi.fn(), notify: vi.fn() };
    const hooks = setupSolver(local as any);
    vi.spyOn(console, 'error').mockImplementation(() => {});

    await hooks.start!();
    expect(local.loading.value).toBe(true);
    await vi.advanceTimersByTimeAsync(3000); // erreur : le calcul reste affiché, le sondage continue
    expect(local.loading.value).toBe(true);
    await vi.advanceTimersByTimeAsync(3000); // le statut répond de nouveau : calcul terminé
    expect(local.loading.value).toBe(false);
    expect(local.reloadData).toHaveBeenCalled();
    vi.useRealTimers();
  });
});
