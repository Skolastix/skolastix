// Suivi d'un calcul serveur (architecture.md § 26.N) : `/status` remplit les chiffres de l'écran de
// calcul, puis le bilan s'affiche dans l'onglet qui suivait le calcul, à son retour au repos.
import { describe, it, expect, vi, beforeEach } from 'vitest';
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
}));

import * as api from './api';
import { setupSolver, solverMetrics, solverInitialMetrics, solverReport, solverStopRule, solverRefreshSeconds } from './solver';
import type { AppHost } from '../registry';
import type { SolverReport } from './progress';

const metrics = { to_place: 4, pinned: 0, placed: 2, conflicting: 1, avoided_slots: 0, teacher_gap_minutes: 60, student_gap_minutes: 30 };
const base = { progress: null, elapsed_seconds: 12, time_limit_seconds: 300, queue_position: null, queue_length: 0,
  kind: 'COURSE_PLACEMENT', pipeline_step: 1, pipeline_total_steps: 1 };

describe('suivi d\'un calcul serveur', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    solverReport.value = null;
  });

  it('expose les chiffres pendant le calcul, puis le bilan à la fin', async () => {
    const host = { loading: ref(false), reloadData: vi.fn(), notify: vi.fn() };
    const hooks = setupSolver(host as unknown as AppHost);
    vi.mocked(api.fetchTimetableStatus).mockResolvedValueOnce({
      ...base, status: 'SOLVING', metrics, initial_metrics: { ...metrics, placed: 0 },
      seconds_since_improvement: 2, stop_rule: { until_feasible: true, unimproved_seconds: null }, report: null,
    });
    await hooks.start!();
    expect(host.loading.value).toBe(true);
    expect(solverMetrics.value).toEqual(metrics);
    expect(solverInitialMetrics.value?.placed).toBe(0);
    expect(solverStopRule.value?.until_feasible).toBe(true);
    expect(solverRefreshSeconds.value).toBe(3);
    expect(solverReport.value).toBeNull();

    const report: SolverReport = { kind: 'COURSE_PLACEMENT', outcome: 'done', elapsed_seconds: 40, phases: [{ kind: 'COURSE_PLACEMENT', initial_metrics: null, metrics }] };
    vi.mocked(api.fetchTimetableStatus).mockResolvedValueOnce({ ...base, status: 'NOT_SOLVING', metrics: null, report });
    await hooks.start!();
    expect(host.loading.value).toBe(false);
    expect(solverReport.value).toEqual(report);
    expect(solverMetrics.value).toBeNull();
  });

  it('un onglet qui ne suivait pas le calcul n\'affiche pas de bilan', async () => {
    const host = { loading: ref(false), reloadData: vi.fn(), notify: vi.fn() };
    const hooks = setupSolver(host as unknown as AppHost);
    vi.mocked(api.fetchTimetableStatus).mockResolvedValueOnce({
      ...base, status: 'NOT_SOLVING', report: { kind: 'COURSE_PLACEMENT', outcome: 'done', elapsed_seconds: 1, phases: [] },
    });
    await hooks.start!();
    expect(solverReport.value).toBeNull();
  });
});
