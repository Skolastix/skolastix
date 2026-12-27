// Placement d'une sélection en mode navigateur : l'assistant « Placement automatique », ouvert
// depuis la liste des cours, passe `course_ids` (ses rpcParams) ; rpcOverride le transmet au calcul
// local. Ouvert depuis le menu, il n'y a pas de sélection : rien n'est transmis.
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref } from 'vue';

const { runSolve } = vi.hoisted(() => ({ runSolve: vi.fn(async () => ({ cancelled: false })) }));
vi.mock('./useLocalHeatmap', () => ({
  useLocalHeatmap: () => ({ getHeatmap: vi.fn(), invalidate: vi.fn(), recordOverride: vi.fn() }),
}));
vi.mock('./useClientSolve', () => ({ useClientSolve: () => ({ runSolve }) }));
vi.mock('./api', () => ({
  fetchSolverMode: vi.fn(async () => ({ execution_mode: 'client' })),
  fetchTimetableStatus: vi.fn(async () => ({ status: 'IDLE' })),
  fetchTimetableScore: vi.fn(async () => null),
  fetchCourseHeatmap: vi.fn(),
}));
vi.mock('../../services/pwa', () => ({ notifyLocally: vi.fn(async () => {}) }));

import { setupSolver } from './solver';

const host = { loading: ref(false), reloadData: vi.fn(), notify: vi.fn() };

describe('rpcOverride — placement d\'une sélection', () => {
  beforeEach(() => runSolve.mockClear());

  it('transmet la sélection au calcul dans le navigateur', async () => {
    const hooks = setupSolver(host as any);
    const result = await hooks.rpcOverride!('rpc_start_course_placement', { course_ids: [4, 9] });
    expect(result).toEqual({ status: 'success', mutated_resources: ['courses'] });
    expect(runSolve).toHaveBeenCalledWith('COURSE_PLACEMENT', undefined, [4, 9]);
  });

  it('sans sélection : placement complet', async () => {
    const hooks = setupSolver(host as any);
    await hooks.rpcOverride!('rpc_start_course_placement', { course_ids: undefined });
    expect(runSolve).toHaveBeenCalledWith('COURSE_PLACEMENT', undefined, undefined);
  });
});
