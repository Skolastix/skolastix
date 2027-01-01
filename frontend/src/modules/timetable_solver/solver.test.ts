// Aide au placement (fetchHeatmap) et score (fetchScore) : route serveur en mode `server`, calcul
// local (WASM) en mode `client`. Les appels réseau et le Worker sont simulés.
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';

const { getHeatmap, getScore } = vi.hoisted(() => ({ getHeatmap: vi.fn(), getScore: vi.fn() }));
vi.mock('./useLocalHeatmap', () => ({
  useLocalHeatmap: () => ({ getHeatmap, getScore, invalidate: vi.fn(), recordOverride: vi.fn() }),
}));
vi.mock('./useClientSolve', () => ({ useClientSolve: () => ({ probeResume: async () => ({ state: 'none' }) }) }));
vi.mock('./api', () => ({
  fetchSolverMode: vi.fn(),
  fetchCourseHeatmap: vi.fn(),
  fetchTimetableScore: vi.fn(),
  fetchTimetableStatus: vi.fn(),
}));

import * as api from './api';
import { setupSolver } from './solver';
import type { AppHost } from '../registry';

const host = { loading: ref(false), reloadData: vi.fn(), notify: vi.fn() };

describe('fetchHeatmap', () => {
  beforeEach(() => vi.clearAllMocks());

  it('interroge la route serveur en mode serveur', async () => {
    vi.mocked(api.fetchSolverMode).mockResolvedValue({ execution_mode: 'server' });
    vi.mocked(api.fetchCourseHeatmap).mockResolvedValue({ '5': { hard: 0, medium: 0, soft: -1 } });
    const hooks = setupSolver(host as unknown as AppHost);
    expect(await hooks.fetchHeatmap!(42)).toEqual({ '5': { hard: 0, medium: 0, soft: -1, reasons: [] } });
    expect(api.fetchCourseHeatmap).toHaveBeenCalledWith(42);
    expect(getHeatmap).not.toHaveBeenCalled();
  });

  it('calcule localement en mode client', async () => {
    vi.mocked(api.fetchSolverMode).mockResolvedValue({ execution_mode: 'client' });
    getHeatmap.mockResolvedValue({ '7': { hard: -1, medium: 0, soft: 0 } });
    const hooks = setupSolver(host as unknown as AppHost);
    expect(await hooks.fetchHeatmap!(42)).toEqual({ '7': { hard: -1, medium: 0, soft: 0, reasons: [] } });
    expect(getHeatmap).toHaveBeenCalledWith(42);
    expect(api.fetchCourseHeatmap).not.toHaveBeenCalled();
  });

  // Infobulle du placement assisté (architecture.md § 15.AL) : chaque raison reçoit un libellé et,
  // pour un conflit de ressource, le champ du cours en cause ; une contrainte inconnue garde son nom.
  it('complète chaque raison de son libellé et de la ressource en conflit', async () => {
    vi.mocked(api.fetchSolverMode).mockResolvedValue({ execution_mode: 'server' });
    vi.mocked(api.fetchCourseHeatmap).mockResolvedValue({
      '3': {
        hard: -1000, medium: -5, soft: 0,
        reasons: [
          { name: 'Teacher conflict', impact_hard: -1000, impact_medium: 0, impact_soft: 0 },
          { name: 'Unknown rule', impact_hard: 0, impact_medium: -5, impact_soft: 0 },
        ],
      },
    });
    const hooks = setupSolver(host as unknown as AppHost);
    const data = await hooks.fetchHeatmap!(42);
    expect(data!['3'].reasons).toEqual([
      { name: 'Teacher conflict', impact_hard: -1000, impact_medium: 0, impact_soft: 0, label: "Conflit d'enseignant", resource: 'teacher_ids' },
      { name: 'Unknown rule', impact_hard: 0, impact_medium: -5, impact_soft: 0, label: 'Unknown rule', resource: undefined },
    ]);
  });

  // Demi-pension (spec.md BR-006) : les deux contraintes ont un libellé lisible.
  it('nomme les contraintes de demi-pension', async () => {
    vi.mocked(api.fetchSolverMode).mockResolvedValue({ execution_mode: 'server' });
    vi.mocked(api.fetchCourseHeatmap).mockResolvedValue({
      '4': {
        hard: -3000, medium: 0, soft: 0,
        reasons: [
          { name: 'Division half board', impact_hard: -2000, impact_medium: 0, impact_soft: 0 },
          { name: 'Teacher half board', impact_hard: -1000, impact_medium: 0, impact_soft: 0 },
        ],
      },
    });
    const hooks = setupSolver(host as unknown as AppHost);
    const labels = (await hooks.fetchHeatmap!(42))!['4'].reasons.map((r) => r.label);
    expect(labels).toEqual(['Demi-pension : aucun service libre (classe)', 'Demi-pension : aucun service libre (enseignant)']);
  });
});

// Score (audit d'architecture BACK-1 ; architecture.md § 26.I) : en mode client, plus aucune
// requête de score au serveur à chaque dépôt.
describe('fetchScore', () => {
  beforeEach(() => vi.clearAllMocks());

  const serverScore = {
    hard_score: -1, medium_score: 0, soft_score: 0,
    summary: 'Résumé rédigé par le serveur',
    matches: { 'Teacher conflict': { hard: -1, medium: 0, soft: 0, count: 1 } },
  };

  it('interroge la route serveur en mode serveur, et rédige le résumé dans la langue de l\'interface', async () => {
    vi.mocked(api.fetchSolverMode).mockResolvedValue({ execution_mode: 'server' });
    vi.mocked(api.fetchTimetableScore).mockResolvedValue(serverScore);
    const hooks = setupSolver(host as unknown as AppHost);
    expect(await hooks.fetchScore!()).toEqual({
      ...serverScore,
      summary: 'Score : -1H / 0M / 0S\n  -1H/0M/0S : Teacher conflict (1 occurrence)',
    });
    expect(getScore).not.toHaveBeenCalled();
  });

  it('calcule localement en mode client, sans requête de score au serveur', async () => {
    vi.mocked(api.fetchSolverMode).mockResolvedValue({ execution_mode: 'client' });
    const localScore = { ...serverScore, summary: 'local' };
    getScore.mockResolvedValue(localScore);
    const hooks = setupSolver(host as unknown as AppHost);
    expect(await hooks.fetchScore!()).toBe(localScore);
    expect(api.fetchTimetableScore).not.toHaveBeenCalled();
  });

  it('se replie sur la route serveur si le calcul local échoue', async () => {
    vi.mocked(api.fetchSolverMode).mockResolvedValue({ execution_mode: 'client' });
    getScore.mockRejectedValue(new Error('409 demi-pension'));
    vi.mocked(api.fetchTimetableScore).mockResolvedValue(serverScore);
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    const hooks = setupSolver(host as unknown as AppHost);
    expect((await hooks.fetchScore!())!.hard_score).toBe(-1);
    expect(api.fetchTimetableScore).toHaveBeenCalledTimes(1);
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
      .mockResolvedValueOnce(solving)
      .mockRejectedValueOnce(new Error('502'))
      .mockResolvedValueOnce(idle);
    const local = { loading: ref(false), reloadData: vi.fn(), notify: vi.fn() };
    const hooks = setupSolver(local as unknown as AppHost);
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
