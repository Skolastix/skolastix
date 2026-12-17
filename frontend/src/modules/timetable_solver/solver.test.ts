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
