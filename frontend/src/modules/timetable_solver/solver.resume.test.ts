// Proposition de reprise à l'ouverture de l'application (audit d'architecture SEP-1 point 7) : la
// sauvegarde trouvée donne le bandeau SolverResumeBanner.vue ; tant qu'il propose la reprise, le
// bandeau « calcul en cours » n'apparaît pas (c'est le calcul de cet onglet) ; « Reprendre » relance
// le calcul avec le voile, « Abandonner » rend le verrou, « Relancer » refait le même calcul.
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ref, nextTick } from 'vue';
import { mount } from '@vue/test-utils';

const { probeResume, resume, abandon, claim, runSolve } = vi.hoisted(() => ({
  probeResume: vi.fn(),
  resume: vi.fn(async () => ({ cancelled: false })),
  abandon: vi.fn(async () => {}),
  claim: vi.fn(async () => {}),
  runSolve: vi.fn(async () => ({ cancelled: false })),
}));

vi.mock('./useLocalHeatmap', () => ({
  useLocalHeatmap: () => ({ getHeatmap: vi.fn(), invalidate: vi.fn(), recordOverride: vi.fn() }),
}));
vi.mock('./useClientSolve', () => ({ useClientSolve: () => ({ probeResume, resume, abandon, claim, runSolve }) }));
vi.mock('./placementReport', () => ({ takePlacementSnapshot: vi.fn(async () => ({ snapshot: true })), reportPlacement: vi.fn() }));
vi.mock('../../services/pwa', () => ({ notifyLocally: vi.fn(async () => {}) }));
vi.mock('./api', () => ({
  fetchSolverMode: vi.fn(),
  fetchTimetableStatus: vi.fn(async () => ({ status: 'SOLVING', mode: 'client', is_mine: true, kind: 'COURSE_PLACEMENT' })),
}));

import * as api from './api';
import { setupSolver, solverBanner, solverResumeOffer, clientSolveActive } from './solver';
import SolverResumeBanner from './SolverResumeBanner.vue';
import type { AppHost } from '../registry';

const checkpoint = {
  database: 'college', userId: 7, leaseId: 'bail-2', engineVersion: 'moteur-1',
  launch: { entry: 'solve', kind: 'COURSE_PLACEMENT', courseIds: [4, 9], selection: { softFreeze: true } },
  step: 1, totalSteps: 2, kind: 'COURSE_PLACEMENT', passSoftFreeze: false, idByIndex: [100],
  schedule: '{}', limits: { totalSeconds: 600, unimprovedLimit: null, bestScoreFeasible: true },
  counters: { elapsed: 400, bestScore: null, secondsSinceImprovement: 0, lastScore: null }, savedAt: 0,
};

function makeHost() {
  return { loading: ref(false), reloadData: vi.fn(), notify: vi.fn() };
}

async function flush() {
  for (let i = 0; i < 5; i += 1) await Promise.resolve();
  await nextTick();
}

describe('reprise d\'un calcul à l\'ouverture', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    solverBanner.value = null;
    solverResumeOffer.value = null;
    clientSolveActive.value = false;
  });

  it('reprise possible : le message s\'affiche, sans bandeau « calcul en cours » ; « Reprendre » relance le calcul', async () => {
    probeResume.mockResolvedValueOnce({ state: 'ready', checkpoint });
    const host = makeHost();
    const hooks = setupSolver(host as unknown as AppHost);
    await hooks.start!();
    expect(solverResumeOffer.value).toMatchObject({ state: 'ready', elapsedSeconds: 400, kind: 'COURSE_PLACEMENT' });
    expect(api.fetchTimetableStatus).not.toHaveBeenCalled();
    expect(solverBanner.value).toBeNull();

    const wrapper = mount(SolverResumeBanner);
    expect(wrapper.text()).toContain('Votre calcul a été interrompu à 6 min 40 s (onglet fermé). Personne n\'a modifié la grille depuis.');
    const buttons = wrapper.findAll('button');
    expect(buttons.map((button) => button.text())).toEqual(['Reprendre le calcul', 'Abandonner']);
    await buttons[0].trigger('click');
    expect(resume).toHaveBeenCalledWith(checkpoint);
    expect(solverResumeOffer.value).toBeNull();
    expect(clientSolveActive.value).toBe(true);
    await flush();
    expect(clientSolveActive.value).toBe(false);
    expect(host.reloadData).toHaveBeenCalled();
  });

  it('« Abandonner » rend le verrou, puis le statut est relu', async () => {
    probeResume.mockResolvedValueOnce({ state: 'ready', checkpoint });
    const hooks = setupSolver(makeHost() as unknown as AppHost);
    await hooks.start!();
    const wrapper = mount(SolverResumeBanner);
    await wrapper.findAll('button')[1].trigger('click');
    await flush();
    expect(abandon).toHaveBeenCalled();
    expect(solverResumeOffer.value).toBeNull();
    expect(api.fetchTimetableStatus).toHaveBeenCalled();
  });

  it('grille modifiée entre-temps : qui et quand, avec « Relancer » qui refait le même calcul', async () => {
    probeResume.mockResolvedValueOnce({
      state: 'impossible', reason: 'taken', checkpoint, takenByName: 'Claire Martin', takenAt: '2026-12-29T13:07:00Z', message: '',
    });
    const hooks = setupSolver(makeHost() as unknown as AppHost);
    await hooks.start!();
    expect(api.fetchTimetableStatus).toHaveBeenCalled(); // pas de reprise : le statut est lu comme d'habitude
    const wrapper = mount(SolverResumeBanner);
    expect(wrapper.text()).toContain('Claire Martin a modifié la grille à');
    expect(wrapper.text()).toContain('le calcul ne peut pas reprendre');
    const buttons = wrapper.findAll('button');
    expect(buttons.map((button) => button.text())).toEqual(['Relancer', 'Fermer']);
    await buttons[0].trigger('click');
    await flush();
    expect(claim).toHaveBeenCalledWith('COURSE_PLACEMENT', { optimize_target: undefined, course_ids: [4, 9], soft_freeze: true });
    expect(runSolve).toHaveBeenCalledWith('COURSE_PLACEMENT', undefined, [4, 9], { softFreeze: true });
    expect(solverResumeOffer.value).toBeNull();
  });

  it('nouvelle version du moteur : le message le dit, sans « Relancer »', async () => {
    probeResume.mockResolvedValueOnce({ state: 'impossible', reason: 'outdated', checkpoint, takenByName: null, takenAt: null, message: '' });
    const hooks = setupSolver(makeHost() as unknown as AppHost);
    await hooks.start!();
    const wrapper = mount(SolverResumeBanner);
    expect(wrapper.text()).toContain('une nouvelle version est disponible');
    expect(wrapper.findAll('button').map((button) => button.text())).toEqual(['Fermer']);
  });
});
