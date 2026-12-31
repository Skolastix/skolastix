/**
 * Durée à la souris (specs/archive/proposition_visualiseur_evolutions.md § 8) : tirer le bord bas ou haut
 * d'un cours redimensionnable émet le changement en minutes, arrondi au pas de la grille, sans
 * jamais descendre sous un pas ; un cours non redimensionnable n'a pas de poignée.
 */
import { describe, it, expect } from 'vitest';
import { mount, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import CourseCard from './CourseCard.vue';
import type { Course } from '../types';

const COURSE = { id: 4, subject_id: null, duration_minutes: 60, week_type: 'W', timeslot_id: 3, is_pinned: false } as unknown as Course;

function monter(resizable = true) {
  setActivePinia(createPinia());
  const w = mount(CourseCard, {
    props: { course: COURSE, isPlaced: true, height: '100px', resizable, stepMinutes: 30, startMinutes: 540 },
    global: { stubs: { BaseIcon: true } },
    attachTo: document.body,
  });
  // jsdom ne calcule pas la mise en page : 2 pas pour 100 px, soit 50 px par pas.
  Object.defineProperty(w.element, 'offsetHeight', { configurable: true, value: 100 });
  return w;
}

async function tirer(w: VueWrapper, edge: 'top' | 'bottom', dy: number) {
  await w.find(`.resize-handle.is-${edge}`).trigger('mousedown', { clientY: 200 });
  document.dispatchEvent(new MouseEvent('mousemove', { clientY: 200 + dy }));
  await w.vm.$nextTick();
  const label = w.find('.resize-label').exists() ? w.find('.resize-label').text() : '';
  document.dispatchEvent(new MouseEvent('mouseup'));
  await w.vm.$nextTick();
  return label;
}

describe('CourseCard — durée à la souris', () => {
  it('bord bas tiré de deux pas : +60 min, avec l\'étiquette de la nouvelle plage', async () => {
    const w = monter();
    const label = await tirer(w, 'bottom', 100);
    expect(label).toContain('9h00 – 11h00');
    expect(w.emitted('resize')).toEqual([[4, 'bottom', 60]]);
    w.unmount();
  });

  it('bord haut remonté d\'un pas : le début avance de 30 min', async () => {
    const w = monter();
    await tirer(w, 'top', -50);
    expect(w.emitted('resize')).toEqual([[4, 'top', -30]]);
    w.unmount();
  });

  it('jamais moins d\'un pas : le bord bas remonté de trois pas s\'arrête à 30 min', async () => {
    const w = monter();
    await tirer(w, 'bottom', -150);
    expect(w.emitted('resize')).toEqual([[4, 'bottom', -30]]);
    w.unmount();
  });

  it('sans réglage ou sur un cours verrouillé : pas de poignée', () => {
    const w = monter(false);
    expect(w.find('.resize-handle').exists()).toBe(false);
    w.unmount();
  });
});

describe('CourseCard — morceau d\'un élève', () => {
  it('affiche la mention « partiel » seulement pour un morceau partiel', async () => {
    setActivePinia(createPinia());
    const w = mount(CourseCard, { props: { course: COURSE, isPlaced: true, partial: true }, global: { stubs: { BaseIcon: true } } });
    expect(w.find('.partial-badge').text()).toBe('partiel');
    await w.setProps({ partial: false });
    expect(w.find('.partial-badge').exists()).toBe(false);
  });
});
