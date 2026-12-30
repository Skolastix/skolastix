/**
 * Calendrier des périodes (audit d'architecture GEN-6 point 1) : le calendrier part en UN appel
 * (`PeriodType.set_calendar`), plus en N suppressions, créations et modifications ; les messages
 * passent par les notifications de l'application, plus par `alert()`.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { computed, ref } from 'vue';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

const periods = ref<Array<Record<string, unknown>>>([]);
const callInstanceMethod = vi.fn();
const createGenericItem = vi.fn();
const updateGenericItem = vi.fn();
const deleteGenericItem = vi.fn();
vi.mock('../../services/api', () => ({
  callInstanceMethod: (...args: unknown[]) => callInstanceMethod(...args),
  createGenericItem: (...args: unknown[]) => createGenericItem(...args),
  updateGenericItem: (...args: unknown[]) => updateGenericItem(...args),
  deleteGenericItem: (...args: unknown[]) => deleteGenericItem(...args),
}));
vi.mock('../../composables/useGenericCache', () => ({
  useGenericCache: () => ({ items: computed(() => periods.value) }),
}));

import PeriodTransitionManager from './PeriodTransitionManager.vue';
import { useNotificationStore } from '../../stores/notifications';

const school = { id: 1, name: 'Collège', uai: '0750001A', student_start_date: '2026-09-02', student_end_date: '2027-07-04' };

function monter() {
  setActivePinia(createPinia());
  return mount(PeriodTransitionManager, {
    props: { periodTypeId: 4, schools: [school] },
    global: { stubs: { BaseIcon: true } },
  });
}

const button = (w: VueWrapper, text: string) => w.findAll('button').find((b) => b.text().includes(text))!;

describe('PeriodTransitionManager', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    periods.value = [{ id: 11, period_type_id: 4, school_id: 1, code: 'P1', name: 'Année', start_date: '2026-09-02', end_date: '2027-07-04' }];
  });

  it('enregistre tout le calendrier en un seul appel, sans écrire ligne à ligne', async () => {
    callInstanceMethod.mockResolvedValue({ period_ids: [11, 12] });
    const w = monter();
    await flushPromises();
    await button(w, 'Ajouter une période').trigger('click');
    await button(w, 'Enregistrer').trigger('click');
    await flushPromises();

    expect(callInstanceMethod).toHaveBeenCalledTimes(1);
    const [resource, id, method, payload] = callInstanceMethod.mock.calls[0];
    expect([resource, id, method]).toEqual(['period_types', 4, 'set_calendar']);
    expect(payload.kwargs.school_id).toBe(1);
    expect(payload.kwargs.periods).toHaveLength(2);
    expect(payload.kwargs.periods[0]).toMatchObject({ id: 11, code: 'P1', start_date: '2026-09-02' });
    expect(payload.kwargs.periods[1]).toMatchObject({ id: null, code: 'P2', end_date: '2027-07-04' });
    expect(createGenericItem).not.toHaveBeenCalled();
    expect(updateGenericItem).not.toHaveBeenCalled();
    expect(deleteGenericItem).not.toHaveBeenCalled();
    const store = useNotificationStore();
    expect(store.notifications.map((n) => n.type)).toEqual(['success']);
    w.unmount();
  });

  it('ne modifie pas les lignes du cache partagé avant l\'enregistrement', async () => {
    const w = monter();
    await flushPromises();
    await button(w, 'Ajouter une période').trigger('click');
    expect(periods.value[0].end_date).toBe('2027-07-04');
    w.unmount();
  });

  it('affiche le refus du serveur dans une notification, pas dans alert()', async () => {
    const alertSpy = vi.fn();
    vi.stubGlobal('alert', alertSpy);
    callInstanceMethod.mockRejectedValue(new Error('Trou dans le calendrier des périodes'));
    const w = monter();
    await flushPromises();
    await button(w, 'Enregistrer').trigger('click');
    await flushPromises();

    const store = useNotificationStore();
    expect(store.notifications).toHaveLength(1);
    expect(store.notifications[0].type).toBe('error');
    expect(store.notifications[0].message).toContain('Trou dans le calendrier');
    expect(alertSpy).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
    w.unmount();
  });
});
