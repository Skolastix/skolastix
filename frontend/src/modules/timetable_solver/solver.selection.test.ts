// Placement d'une sélection : l'assistant « Placement automatique », ouvert depuis la liste des
// cours, passe `course_ids` et ses réglages (rpcParams). En mode navigateur, rpcOverride les
// transmet au calcul local ; dans les deux modes, une photo des cours est prise avant le calcul et
// le bilan s'affiche à la fin (placementReport.ts). Sans sélection : rien de tout cela.
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';

const { runSolve, claim, takePlacementSnapshot, reportPlacement } = vi.hoisted(() => ({
  runSolve: vi.fn(async () => ({ cancelled: false })),
  claim: vi.fn(async () => {}),
  takePlacementSnapshot: vi.fn(async (ids: number[], softFreeze: boolean) => ({ selectedIds: ids, softFreeze, before: new Map() })),
  reportPlacement: vi.fn(async () => {}),
}));
vi.mock('./useLocalHeatmap', () => ({
  useLocalHeatmap: () => ({ getHeatmap: vi.fn(), invalidate: vi.fn(), recordOverride: vi.fn() }),
}));
vi.mock('./useClientSolve', () => ({ useClientSolve: () => ({ runSolve, claim }) }));
vi.mock('./placementReport', () => ({ takePlacementSnapshot, reportPlacement }));
vi.mock('./api', () => ({
  fetchSolverMode: vi.fn(async () => ({ execution_mode: 'client' })),
  fetchTimetableStatus: vi.fn(async () => ({ status: 'IDLE' })),
  fetchTimetableScore: vi.fn(async () => null),
  fetchCourseHeatmap: vi.fn(),
}));
vi.mock('../../services/pwa', () => ({ notifyLocally: vi.fn(async () => {}) }));

import * as api from './api';
import { setupSolver } from './solver';
import type { AppHost } from '../registry';

const host = { loading: ref(false), reloadData: vi.fn(), notify: vi.fn() };

describe('placement d\'une sélection', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    host.loading.value = false;
    vi.mocked(api.fetchSolverMode).mockResolvedValue({ execution_mode: 'client' });
  });

  it('navigateur : transmet la sélection et ses réglages, puis affiche le bilan', async () => {
    const hooks = setupSolver(host as unknown as AppHost);
    const result = await hooks.rpcOverride!('rpc_start_course_placement', { course_ids: [4, 9], max_no_progress_seconds: 20, soft_freeze: true });
    expect(result).toEqual({ status: 'success', mutated_resources: ['courses'] });
    expect(takePlacementSnapshot).toHaveBeenCalledWith([4, 9], true);
    expect(runSolve).toHaveBeenCalledWith('COURSE_PLACEMENT', undefined, [4, 9], { maxNoProgressSeconds: 20, softFreeze: true });
    await vi.waitFor(() => expect(reportPlacement).toHaveBeenCalledTimes(1));
  });

  // Mode exclusif (audit d'architecture SEP-1) : le verrou est pris avant de fermer l'assistant ; un
  // refus (calcul déjà en cours, moteur périmé) s'y affiche, et rien n'est lancé.
  it('navigateur : prend le verrou avant de fermer l\'assistant, et un refus y remonte', async () => {
    const hooks = setupSolver(host as unknown as AppHost);
    await hooks.rpcOverride!('rpc_start_course_placement', { course_ids: [4] });
    expect(claim).toHaveBeenCalledWith('COURSE_PLACEMENT', { course_ids: [4] });
    expect(claim.mock.invocationCallOrder[0]).toBeLessThan(runSolve.mock.invocationCallOrder[0]);

    vi.clearAllMocks();
    claim.mockRejectedValueOnce(new Error('Un calcul lancé par Alice Dupont est déjà en cours sur cette base.'));
    await expect(hooks.rpcOverride!('rpc_start_course_placement', { course_ids: [4] })).rejects.toThrow('Alice Dupont');
    expect(runSolve).not.toHaveBeenCalled();
  });

  it('navigateur, sans sélection : placement complet, ni photo ni bilan', async () => {
    const hooks = setupSolver(host as unknown as AppHost);
    await hooks.rpcOverride!('rpc_start_course_placement', { course_ids: undefined });
    expect(runSolve).toHaveBeenCalledWith('COURSE_PLACEMENT', undefined, undefined, { maxNoProgressSeconds: undefined, softFreeze: false });
    expect(takePlacementSnapshot).not.toHaveBeenCalled();
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(reportPlacement).not.toHaveBeenCalled();
  });

  it('serveur : photo avant l\'appel, bilan à la fin du calcul suivi', async () => {
    vi.mocked(api.fetchSolverMode).mockResolvedValue({ execution_mode: 'server' });
    // État réduit à son statut : le reste n'est pas lu ici.
    vi.mocked(api.fetchTimetableStatus).mockResolvedValue({ status: 'NOT_SOLVING' } as Awaited<ReturnType<typeof api.fetchTimetableStatus>>);
    const hooks = setupSolver(host as unknown as AppHost);
    expect(await hooks.rpcOverride!('rpc_start_course_placement', { course_ids: [4], soft_freeze: false })).toBeNull();
    expect(takePlacementSnapshot).toHaveBeenCalledWith([4], false);
    hooks.backgroundJobStarted!();
    await vi.waitFor(() => expect(reportPlacement).toHaveBeenCalledTimes(1));
  });
});
