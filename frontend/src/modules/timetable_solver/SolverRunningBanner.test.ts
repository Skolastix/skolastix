// Bandeau « calcul en cours » (audit d'architecture SEP-1 point 8) : qui calcule et depuis quand,
// calcul sans nouvelles, et, pour un administrateur de la base face au calcul serveur d'un autre,
// « Arrêter le calcul de … » après confirmation.
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';

vi.mock('./solver', async () => {
  const { ref } = await import('vue');
  return { solverBanner: ref(null), stopOthersSolve: vi.fn(async () => {}) };
});

import { solverBanner, stopOthersSolve } from './solver';
import SolverRunningBanner from './SolverRunningBanner.vue';
import { answerSaveConfirmation, saveConfirmationState } from '../../composables/useSaveConfirmation';

const running = {
  mode: 'server', mine: false, queued: false, kind: 'COURSE_PLACEMENT', byName: 'Alice Dupont',
  at: '2026-12-29T13:02:00+00:00', stale: false, silentSeconds: null, canStop: false,
};

describe('SolverRunningBanner', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    solverBanner.value = null;
  });

  it('rien sans calcul en cours', () => {
    expect(mount(SolverRunningBanner).text()).toBe('');
  });

  it('nomme l\'auteur et annonce la lecture seule, sans bouton d\'arrêt', async () => {
    solverBanner.value = { ...running } as any;
    const wrapper = mount(SolverRunningBanner);
    await flushPromises();
    expect(wrapper.text()).toContain('Calcul en cours, lancé par Alice Dupont à');
    expect(wrapper.text()).toContain('lecture seule');
    expect(wrapper.find('button').exists()).toBe(false);
  });

  it('signale le calcul sans nouvelles', async () => {
    solverBanner.value = { ...running, mode: 'client', stale: true, silentSeconds: 250 } as any;
    const wrapper = mount(SolverRunningBanner);
    await flushPromises();
    expect(wrapper.text()).toContain('Le calcul de Alice Dupont ne donne plus de nouvelles depuis 4 min.');
  });

  it('son propre calcul dans un autre onglet', async () => {
    solverBanner.value = { ...running, mode: 'client', mine: true } as any;
    const wrapper = mount(SolverRunningBanner);
    await flushPromises();
    expect(wrapper.text()).toContain('Votre calcul tourne dans un autre onglet');
  });

  it('administrateur : « Arrêter le calcul de … », après confirmation', async () => {
    solverBanner.value = { ...running, canStop: true } as any;
    const wrapper = mount(SolverRunningBanner);
    await flushPromises();
    const button = wrapper.find('button');
    expect(button.text()).toBe('Arrêter le calcul de Alice Dupont');
    await button.trigger('click');
    expect(saveConfirmationState.open).toBe(true);
    expect(saveConfirmationState.spec?.message).toContain('meilleur résultat');
    answerSaveConfirmation(true);
    await flushPromises();
    expect(stopOthersSolve).toHaveBeenCalledTimes(1);
  });

  it('administrateur qui renonce : rien n\'est arrêté', async () => {
    solverBanner.value = { ...running, canStop: true } as any;
    const wrapper = mount(SolverRunningBanner);
    await flushPromises();
    await wrapper.find('button').trigger('click');
    answerSaveConfirmation(false);
    await flushPromises();
    expect(stopOthersSolve).not.toHaveBeenCalled();
  });
});
