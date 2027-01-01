/**
 * Volet des cours à placer virtualisé (audit d'architecture FRONT-5, architecture.md § 15.AQ) : avant
 * le premier calcul, il compte des milliers de cours ; seules les cartes visibles, plus une marge,
 * sont rendues, et le `padding` tient la place des autres. Petite liste : tout est rendu.
 */
import { describe, it, expect, beforeEach } from 'vitest';
import { nextTick } from 'vue';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import Sidebar from './Sidebar.vue';
import type { Course } from '../types';
import { computeVirtualWindow } from '../../../composables/useVirtualList';
import { gridCellHeightPx, DEFAULT_GRID_CELL_HEIGHT } from '../../../composables/gridCellHeight';

const course = (id: number, duration_minutes = 60) => ({
  id, timeslot_id: null, parent_id: null, duration_minutes, teacher_ids: [], division_ids: [],
});

const CourseCardStub = { name: 'CourseCard', props: ['course', 'isSelected'], template: '<div class="card" :class="{ \'is-selected-card\': isSelected }" :data-id="course.id" />' };

function monter(courses: ReturnType<typeof course>[], selectedCourseIds: number[] = []) {
  return mount(Sidebar, {
    props: { courses: courses as unknown as Course[], teachers: [], divisions: [], selectedCourseIds },
    global: { stubs: { CourseCard: CourseCardStub, BaseIcon: true } },
    attachTo: document.body,
  });
}

/** Simule la taille de la zone qui défile (happy-dom ne calcule pas la mise en page). */
function setViewport(w: ReturnType<typeof monter>, height: number, scrollTop = 0) {
  const list = w.find('.courses-list').element as HTMLElement;
  Object.defineProperty(list, 'clientHeight', { configurable: true, value: height });
  list.scrollTop = scrollTop;
  list.dispatchEvent(new Event('scroll'));
  return nextTick();
}

const renderedIds = (w: ReturnType<typeof monter>) => w.findAll('.card').map(c => Number(c.attributes('data-id')));
const padding = (w: ReturnType<typeof monter>) => {
  const style = (w.find('.courses-window').element as HTMLElement).style;
  return { top: parseFloat(style.paddingTop), bottom: parseFloat(style.paddingBottom) };
};

beforeEach(() => {
  setActivePinia(createPinia());
  gridCellHeightPx.value = DEFAULT_GRID_CELL_HEIGHT;
});

describe('computeVirtualWindow', () => {
  // Dix éléments de 100 px, espacés de 10 : hauts à 0, 110, 220…
  const tops = Array.from({ length: 10 }, (_, i) => i * 110);
  const heights = Array(10).fill(100);

  it('rend la zone visible et sa marge, et garde la place du reste', () => {
    expect(computeVirtualWindow(tops, heights, 330, 200, 0)).toEqual({ start: 3, end: 5, paddingTop: 330, paddingBottom: 1090 - 540 });
    expect(computeVirtualWindow(tops, heights, 330, 200, 120)).toEqual({ start: 2, end: 6, paddingTop: 220, paddingBottom: 1090 - 650 });
  });

  it('en haut, en bas, et liste vide', () => {
    expect(computeVirtualWindow(tops, heights, 0, 150, 0)).toMatchObject({ start: 0, end: 2, paddingTop: 0 });
    expect(computeVirtualWindow(tops, heights, 2000, 150, 0)).toMatchObject({ start: 9, end: 10, paddingBottom: 0 });
    expect(computeVirtualWindow([], [], 0, 150, 0)).toEqual({ start: 0, end: 0, paddingTop: 0, paddingBottom: 0 });
  });
});

describe('Sidebar — volet virtualisé', () => {
  it('une petite liste est rendue en entier, sans marge', () => {
    const w = monter(Array.from({ length: 20 }, (_, i) => course(i + 1)));
    expect(renderedIds(w)).toHaveLength(20);
    expect(padding(w)).toEqual({ top: 0, bottom: 0 });
  });

  it('2 000 cours : seules les cartes visibles sont rendues, la hauteur totale est gardée', async () => {
    const courses = Array.from({ length: 2_000 }, (_, i) => course(i + 1));
    const w = monter(courses);
    await setViewport(w, 600, 0);
    // Carte d'une heure : 75 − 9 = 66 px (même hauteur qu'un cours posé), plus 9 px d'espacement
    // (celui de la grille) : une carte par case, 75 px.
    const rendered = renderedIds(w);
    expect(rendered.length).toBeGreaterThan(5);
    expect(rendered.length).toBeLessThan(30);
    expect(rendered[0]).toBe(1);
    const total = 2_000 * 75 - 9;
    const renderedHeight = rendered.length * 75 - 9;
    expect(padding(w).top + renderedHeight + padding(w).bottom).toBeCloseTo(total, 5);

    // Au milieu de la liste : les cartes de cette zone, et une marge au-dessus.
    await setViewport(w, 600, 75 * 1_000);
    const middle = renderedIds(w);
    expect(middle).toContain(1_001);
    expect(middle[0]).toBeGreaterThan(900);
    expect(padding(w).top).toBe((middle[0] - 1) * 75);
    w.unmount();
  });

  it('la hauteur suit la durée du cours et l\'échelle de la grille', async () => {
    gridCellHeightPx.value = 60; // 1 px par minute
    const courses = Array.from({ length: 200 }, (_, i) => course(i + 1, i % 2 ? 120 : 60));
    const w = monter(courses);
    await setViewport(w, 300, 10_000);
    const first = renderedIds(w)[0];
    // Hauteurs alternées 51 et 111 px, espacement 9 : deux cartes = 180 px.
    const before = first - 1;
    const expected = Math.floor(before / 2) * 180 + (before % 2 ? 60 : 0);
    expect(padding(w).top).toBe(expected);
    w.unmount();
  });

  it('un cours sélectionné hors de vue fait défiler la liste jusqu\'à lui', async () => {
    const courses = Array.from({ length: 500 }, (_, i) => course(i + 1));
    const w = monter(courses);
    await setViewport(w, 600, 0);
    await w.setProps({ selectedCourseIds: [400] });
    await nextTick();
    const list = w.find('.courses-list').element as HTMLElement;
    // Bas de la carte 400 aligné sur le bas de la zone visible.
    expect(list.scrollTop).toBe(399 * 75 + 66 - 600);
    await nextTick();
    expect(renderedIds(w)).toContain(400);
    w.unmount();
  });
});
