/**
 * Jours affichés (spec.md, « Filtres Cumulatifs » § 5) : les créneaux des jours masqués ne sont pas
 * donnés à la grille (dont les jours viennent des créneaux) ; la barre reçoit tous les jours ; si
 * tous les jours étaient masqués, la grille les montre tous.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GridContainer from './GridContainer.vue';
import { useGridStore } from '../stores/grid';

const ts = (id: number, day: number) => ({ id, day_of_week: day, minutes_from_midnight: 480 });
const TIMESLOTS = [ts(1, 1), ts(2, 2), ts(3, 3), ts(4, 3)];
const DAYS = [{ value: 1, label: 'Lundi' }, { value: 2, label: 'Mardi' }, { value: 3, label: 'Mercredi' }];

function monter(hiddenDays?: number[]) {
  setActivePinia(createPinia());
  useGridStore().layoutMode = 'merged';
  return mount(GridContainer, {
    props: { timeslots: TIMESLOTS, days: DAYS, ...(hiddenDays ? { hiddenDays } : {}) },
    global: { stubs: {
      GridFilterBar: { name: 'GridFilterBar', props: ['days'], template: '<div class="gfb"></div>' },
      BaseGrid: { name: 'BaseGrid', props: ['timeslots'], template: '<div class="bg"></div>' },
      ResizeHandle: true, BaseIcon: true, SearchableSelect: true,
    } },
  });
}

const gridDays = (w: ReturnType<typeof monter>) =>
  [...new Set((w.findComponent({ name: 'BaseGrid' }).props('timeslots') as typeof TIMESLOTS).map((t) => t.day_of_week))];

describe('GridContainer — jours affichés', () => {
  it('sans jour masqué : tous les créneaux, comme avant', () => {
    const w = monter();
    expect(w.findComponent({ name: 'BaseGrid' }).props('timeslots')).toEqual(TIMESLOTS);
  });

  it('un jour masqué : ses créneaux ne sont pas donnés à la grille', () => {
    expect(gridDays(monter([3]))).toEqual([1, 2]);
  });

  it('tous les jours masqués : la grille les montre tous', () => {
    expect(gridDays(monter([1, 2, 3]))).toEqual([1, 2, 3]);
  });

  it('la barre reçoit tous les jours, masqués compris', () => {
    expect(monter([3]).findComponent({ name: 'GridFilterBar' }).props('days')).toEqual(DAYS);
  });
});
