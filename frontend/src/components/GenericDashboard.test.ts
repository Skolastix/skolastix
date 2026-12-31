/**
 * Tableau de bord générique (architecture.md § 28.Q) : le panneau charge chaque ressource une fois,
 * calcule l'état des étapes et les points à traiter, filtre par étape, et isole une tuile en échec.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query';

const fetchAll = vi.fn();
const fetchList = vi.fn();
vi.mock('../services/api', () => ({ fetchAllGenericItems: (key: string) => fetchAll(key), fetchGenericList: (...args: unknown[]) => fetchList(...args) }));
vi.mock('../services/screens', () => ({
  loadScreens: async () => [{ id: 'courses_list_tab', path: ['timetable_root', 'courses_list_tab'], title: 'Cours', resources: ['courses'] }],
  screenById: (screens: Screen[], id: string) => screens.find((screen) => screen.id === id),
  screenUrl: (screen: Screen, options: { domain?: unknown }) => `/${screen.path.join('/')}?domain=${JSON.stringify(options.domain)}`,
}));
const navigate = vi.fn();
const triggerAction = vi.fn();
vi.mock('../modules/registry', () => ({ getAppHost: () => ({ navigate, triggerAction }), getModuleTile: () => null }));

import GenericDashboard from './GenericDashboard.vue';
import { QUERY_CLIENT_CONFIG } from '../services/queryClientConfig';
import type { Screen } from '../services/screens';
import type { TileConfig } from '../types/ui';

const DATA: Record<string, Array<Record<string, unknown>>> = {
  courses: [
    { id: 1, status: 'PLACED' },
    { id: 2, status: 'UNPLACED' },
    { id: 3, status: 'UNPLACED' },
  ],
  divisions: [{ id: 1 }],
};

const TILES: TileConfig[] = [
  { id: 'school', type: 'step', sequence: 10, title: 'Établissement', resourceKey: 'divisions',
    detail: { label: '%{count} classes' } },
  { id: 'placement', type: 'step', sequence: 40, title: 'Placement', resourceKey: 'courses',
    startedDomain: [['status', '=', 'PLACED']], detail: { label: '%{count} / %{total}', domain: [['status', '=', 'PLACED']] } },
  { id: 'unplaced', type: 'counter', sequence: 40, step: 'placement', severity: 'error', title: 'Cours non placés',
    resourceKey: 'courses', domain: [['status', '=', 'UNPLACED']], screen: 'courses_list_tab' },
  { id: 'never', type: 'counter', sequence: 41, step: 'placement', severity: 'blocking', title: 'Jamais',
    resourceKey: 'courses', domain: [['status', '=', 'NOPE']] },
  { id: 'mystery', type: 'sparkline', sequence: 90, title: 'Mystère' },
];

async function mountDashboard(tiles = TILES, queryClient = new QueryClient()) {
  const wrapper = mount(GenericDashboard, {
    props: { tiles },
    global: { plugins: [[VueQueryPlugin, { queryClient }]] },
  });
  for (let i = 0; i < 4; i += 1) await flushPromises();
  return wrapper;
}

describe('GenericDashboard', () => {
  beforeEach(() => {
    fetchAll.mockReset();
    navigate.mockReset();
    fetchAll.mockImplementation(async (key: string) => {
      if (!(key in DATA)) throw new Error('403');
      return { total: DATA[key].length, items: DATA[key] };
    });
  });

  it('charge chaque ressource une seule fois et dispose frise, points à traiter et encarts', async () => {
    const wrapper = await mountDashboard();
    expect(fetchAll.mock.calls.map(([key]) => key).sort()).toEqual(['courses', 'divisions']);
    const steps = wrapper.findAll('.step-tile');
    expect(steps.map((step) => step.find('.step-title').text())).toEqual(['Établissement', 'Placement']);
    expect(steps[0].classes()).toContain('state-done');
    expect(steps[0].find('.step-detail').text()).toBe('1 classes');
    expect(steps[1].classes()).toContain('state-running');
    expect(steps[1].find('.step-detail').text()).toBe('1 / 3');
    const counters = wrapper.findAll('.counter-tile');
    expect(counters).toHaveLength(1); // le point à zéro n'est pas affiché
    expect(counters[0].find('.counter-count').text()).toBe('2');
    expect(wrapper.text()).toContain('Type de tuile inconnu : sparkline');
  });

  it("ouvre l'écran de la tuile filtré sur son domaine", async () => {
    const wrapper = await mountDashboard();
    await wrapper.find('.counter-open').trigger('click');
    expect(navigate).toHaveBeenCalledWith('/timetable_root/courses_list_tab?domain=[["status","=","UNPLACED"]]');
  });

  it("filtre les points à traiter sur l'étape cliquée", async () => {
    const wrapper = await mountDashboard();
    await wrapper.findAll('.step-tile')[0].trigger('click');
    expect(wrapper.findAll('.counter-tile')).toHaveLength(0);
    expect(wrapper.text()).toContain('+ 1 point dans les autres étapes');
    await wrapper.findAll('.step-tile')[0].trigger('click');
    expect(wrapper.findAll('.counter-tile')).toHaveLength(1);
  });

  it('range un point en calcul à sa place et garde les points à zéro grisés jusqu\'à la fin', async () => {
    let release: () => void = () => {};
    const slow = new Promise<void>((resolve) => { release = resolve; });
    fetchAll.mockImplementation(async (key: string) => {
      if (key === 'slow') { await slow; return { total: 1, items: [{ id: 9 }] }; }
      return { total: DATA[key].length, items: DATA[key] };
    });
    const wrapper = await mountDashboard([
      ...TILES.slice(0, 4),
      { id: 'later', type: 'counter', sequence: 45, step: 'placement', severity: 'blocking', title: 'Plus tard',
        resourceKey: 'slow', deferred: true, screen: 'courses_list_tab' },
    ]);
    let counters = wrapper.findAll('.counter-tile');
    // Bloquants d'abord (« Jamais » à zéro, gardé grisé ; « Plus tard » en calcul), puis « à corriger ».
    expect(counters.map((c) => c.find('.counter-title').text())).toEqual(['Jamais', 'Plus tard', 'Cours non placés']);
    expect(counters[0].classes()).toContain('empty');
    expect(counters[1].classes()).toContain('pending');
    expect(counters[1].find('.counter-count').text()).toContain('…');
    expect(counters[1].find('.counter-open').attributes('disabled')).toBeDefined();
    expect(wrapper.text()).not.toContain('Rien à traiter');

    release();
    for (let i = 0; i < 4; i += 1) await flushPromises();
    counters = wrapper.findAll('.counter-tile');
    expect(counters.map((c) => c.find('.counter-title').text())).toEqual(['Plus tard', 'Cours non placés']);
    expect(counters[0].find('.counter-count').text()).toBe('1');
    expect(counters[0].find('.counter-open').attributes('disabled')).toBeUndefined();
  });

  it('isole une ressource illisible sans faire tomber le panneau', async () => {
    const wrapper = await mountDashboard([
      ...TILES.slice(0, 3),
      { id: 'secret', type: 'counter', step: 'placement', severity: 'error', title: 'Secret', resourceKey: 'secrets', domain: [] },
    ]);
    expect(wrapper.text()).toContain('« Secret » : chargement impossible.');
    expect(wrapper.findAll('.counter-tile')).toHaveLength(1);
  });

  it('revisité : les chiffres du cache s\'affichent aussitôt, puis sont relus au serveur (décision n° 19)', async () => {
    const client = new QueryClient({ ...QUERY_CLIENT_CONFIG });
    (await mountDashboard(TILES, client)).unmount();
    let release!: (value: unknown) => void;
    fetchAll.mockClear();
    fetchAll.mockImplementation(async (key: string) => {
      if (key === 'courses') return new Promise((resolve) => { release = resolve; });
      return { total: DATA[key].length, items: DATA[key] };
    });
    const wrapper = await mountDashboard(TILES, client);
    expect(fetchAll.mock.calls.map(([key]) => key).sort()).toEqual(['courses', 'divisions']);
    expect(wrapper.findAll('.counter-tile').map((tile) => tile.find('.counter-count').text())).toEqual(['2']);
    const courses = [...DATA.courses, { id: 4, status: 'UNPLACED' }];
    release({ total: courses.length, items: courses });
    for (let i = 0; i < 4; i += 1) await flushPromises();
    expect(wrapper.findAll('.counter-tile').map((tile) => tile.find('.counter-count').text())).toEqual(['3']);
  });

  it('une seule ligne et une action déclarée : l\'action s\'ouvre sur cette ligne au lieu de la liste', async () => {
    fetchList.mockResolvedValue({ total: 1, items: [{ id: 2 }] });
    const tiles: TileConfig[] = [{ id: 'one', type: 'counter', sequence: 40, severity: 'blocking', title: 'À décomposer',
      resourceKey: 'courses', domain: [['id', '=', 2]], screen: 'courses_list_tab', singleRecordAction: 'compose_course' }];
    const wrapper = await mountDashboard(tiles);
    await wrapper.find('.counter-open').trigger('click');
    for (let i = 0; i < 3; i += 1) await flushPromises();
    expect(triggerAction).toHaveBeenCalledWith({ resourceKey: 'courses', actionId: 'compose_course', recordId: 2 });
    expect(navigate).not.toHaveBeenCalled();
  });
});
