import { describe, it, expect } from 'vitest';
import { evaluateDomain, type DomainNode } from './domain';
import {
  countKey, countMatching, donutData, fillTemplate, guidedPlan, menuTiles, recordsCountOf, screenBadge, sortCounters, statsRows, stepDetail,
  stepState, tileCountRequests, tileRecordResources, tileResources, trailLayout, trailPerRow,
  type GuidedMenuNode, type TileConfig,
} from './tiles';

const courses = [
  { id: 1, status: 'PLACED', teacher_ids: [1] },
  { id: 2, status: 'UNPLACED', teacher_ids: [] },
  { id: 3, status: 'UNPLACED', teacher_ids: [2] },
];

describe('tuiles du tableau de bord', () => {
  it('compte exactement les lignes que la liste filtrée afficherait', () => {
    const domain: DomainNode = [['status', '=', 'UNPLACED']];
    expect(countMatching(courses, domain)).toBe(courses.filter((c) => evaluateDomain(c, domain)).length);
    expect(countMatching(courses, [['teacher_ids', '=', false]])).toBe(1);
    expect(countMatching(courses, [])).toBe(3);
  });

  it('remplit un libellé à variables', () => {
    expect(fillTemplate('%{count} / %{total} cours placés', { count: 1, total: 3 })).toBe('1 / 3 cours placés');
    expect(fillTemplate('%{inconnu}', {})).toBe('%{inconnu}');
  });

  it("déduit l'état d'une étape de ses points à traiter", () => {
    const step: TileConfig = { id: 'placement', type: 'step', resourceKey: 'courses', startedDomain: [['status', '=', 'PLACED']] };
    const unplaced: TileConfig = { id: 'unplaced', type: 'counter', step: 'placement', severity: 'error' };
    const check: TileConfig = { id: 'check', type: 'counter', step: 'placement', severity: 'warning' };
    expect(stepState(step, recordsCountOf({ courses: [] }), [])).toBe('todo');
    expect(stepState(step, recordsCountOf({ courses }), [{ tile: unplaced, count: 2 }])).toBe('running');
    expect(stepState(step, recordsCountOf({ courses }), [{ tile: unplaced, count: 0 }, { tile: check, count: 5 }])).toBe('done');
    const detail: TileConfig = { ...step, detail: { label: '%{count} / %{total}', domain: [['status', '=', 'PLACED']] } };
    expect(stepDetail(detail, recordsCountOf({ courses }))).toBe('1 / 3');
  });

  it('une étape et un point à traiter ne demandent que des nombres de lignes (audit SEP-5 temps 2)', () => {
    const step: TileConfig = { id: 's', type: 'step', resourceKey: 'courses', startedDomain: [['status', '=', 'PLACED']],
      detail: { label: '%{count} / %{total}', domain: [['status', '=', 'PLACED']], totalDomain: [] } };
    // Le domaine de départ et celui du détail sont les mêmes : un seul comptage.
    expect(tileCountRequests(step)).toEqual([
      { resource: 'courses', domain: [['status', '=', 'PLACED']] },
      { resource: 'courses', domain: [] },
    ]);
    expect(tileCountRequests({ id: 'c', type: 'counter', resourceKey: 'services', domain: [['teacher_ids', '=', false]] }))
      .toEqual([{ resource: 'services', domain: [['teacher_ids', '=', false]] }]);
    expect(tileRecordResources(step)).toEqual([]);
    // Un anneau lit les enregistrements de sa ressource et de sa comparaison.
    expect(tileRecordResources({ id: 'd', type: 'donut', resourceKey: 'trmd_syntheses', compare: { resourceKey: 'schools' } as TileConfig['compare'] }))
      .toEqual(['trmd_syntheses', 'schools']);
    // Un nombre inconnu (pas encore chargé) n'est jamais pris pour zéro par l'appelant.
    expect(recordsCountOf({})('courses', [])).toBeUndefined();
    expect(countKey('courses', null)).toBe(countKey('courses', []));
  });

  it('trie les points à traiter par gravité puis par étape, sans ceux à zéro', () => {
    const tile = (id: string, severity: TileConfig['severity'], step: string): TileConfig => ({ id, type: 'counter', severity, step });
    const sorted = sortCounters([
      { tile: tile('a', 'warning', 'school'), count: 1 },
      { tile: tile('b', 'error', 'placement'), count: 3 },
      { tile: tile('c', 'error', 'school'), count: 2 },
      { tile: tile('d', 'blocking', 'placement'), count: 1 },
      { tile: tile('e', 'blocking', 'school'), count: 0 },
    ], ['school', 'placement']);
    expect(sorted.map((c) => c.tile.id)).toEqual(['d', 'c', 'b', 'a']);
  });

  it('range un point encore en calcul à sa place, et garde ceux à zéro sur demande', () => {
    const tile = (id: string, severity: TileConfig['severity'], step: string): TileConfig => ({ id, type: 'counter', severity, step });
    const counters = [
      { tile: tile('a', 'warning', 'school'), count: 1 },
      { tile: tile('b', 'error', 'placement'), count: 0, pending: true },
      { tile: tile('c', 'error', 'school'), count: 0 },
      { tile: tile('d', 'blocking', 'placement'), count: 1 },
    ];
    expect(sortCounters(counters, ['school', 'placement']).map((c) => c.tile.id)).toEqual(['d', 'b', 'a']);
    expect(sortCounters(counters, ['school', 'placement'], { keepZero: true }).map((c) => c.tile.id)).toEqual(['d', 'c', 'b', 'a']);
  });

  it("calcule l'anneau et la comparaison aux heures allouées", () => {
    const lines = [
      { covered: 600, hsa: 60, idle: 0 },
      { covered: 300, hsa: 0, idle: 90 },
    ];
    const tile: TileConfig = {
      id: 'dotation', type: 'donut', resourceKey: 'trmd_syntheses',
      segments: [{ field: 'covered', label: 'Postes' }, { field: 'hsa', label: 'HSA' }],
      outside: { field: 'idle', label: 'Non employées' },
      compare: { field: 'hsa', label: 'HSA', resourceKey: 'trmd_budgets', allowedField: 'allocated_hsa', allowedUnit: 'hours' },
    };
    const data = donutData(tile, lines, [{ allocated_hsa: 0.5 }]);
    expect(data.center).toBe(960);
    expect(data.segments.map((s) => s.value)).toEqual([900, 60]);
    expect(data.outside?.value).toBe(90);
    expect(data.compare).toMatchObject({ needed: 60, allowed: 30, exceeded: true });
    expect(tileResources(tile)).toEqual(['trmd_syntheses', 'trmd_budgets']);
  });

  it('fait la moyenne sur toute la population, y compris les lignes sans trou', () => {
    const lines = [
      { resource_type: 'student_profile', gap_minutes: 120, student_count: 10, over_tolerance: true },
      { resource_type: 'student_profile', gap_minutes: 0, student_count: 30, over_tolerance: false },
      { resource_type: 'teacher', gap_minutes: 60, student_count: 1, over_tolerance: false },
    ];
    const tile: TileConfig = {
      id: 'quality', type: 'stats', field: 'gap_minutes', weightField: 'student_count', groupBy: 'resource_type',
      categories: [{ value: 'student_profile', label: 'Élèves' }, { value: 'teacher', label: 'Enseignants' }],
      overDomain: [['over_tolerance', '=', true]],
    };
    const [students, teachers] = statsRows(tile, lines);
    expect(students.population).toBe(40);
    expect(students.mean).toBe(30); // 120 × 10 / 40 : les 30 élèves sans trou comptent au dénominateur
    expect(students.max).toBe(120);
    expect(students.overCount).toBe(10);
    expect(students.overDomain).toEqual([['resource_type', '=', 'student_profile'], ['over_tolerance', '=', true]]);
    expect(teachers.population).toBe(1);
    expect(teachers.mean).toBe(60);
  });
});

describe('serpentin des étapes', () => {
  it('répartit les étapes en lignes aussi égales que possible', () => {
    expect(trailPerRow(6, 3)).toBe(3);
    expect(trailPerRow(4, 3)).toBe(2); // 2 + 2, pas 3 + 1
    expect(trailPerRow(5, 3)).toBe(3);
    expect(trailPerRow(2, 3)).toBe(2);
    expect(trailPerRow(6, 2)).toBe(2);
  });

  it('alterne le sens des lignes, place les virages et colore le trait jusqu\'à la première étape non terminée', () => {
    const layout = trailLayout(['done', 'done', 'done', 'running', 'done', 'running'], 3);
    expect(layout.perRow).toBe(3);
    expect(layout.rows.map((row) => row.cells.map((cell) => `${cell.index}@${cell.col}`)))
      .toEqual([['0@0', '1@1', '2@2'], ['3@2', '4@1', '5@0']]);
    expect(layout.rows[0].lines).toEqual([{ index: 0, done: true, fromCol: 0 }, { index: 1, done: true, fromCol: 1 }]);
    expect(layout.rows[0].turn).toEqual({ index: 2, done: true, side: 'right' }); // vers « Placement », en cours
    expect(layout.rows[1].lines).toEqual([{ index: 3, done: false, fromCol: 1 }, { index: 4, done: false, fromCol: 0 }]);
    expect(layout.rows[1].turn).toBeNull();
  });

  it('tourne à gauche au bout d\'une ligne impaire', () => {
    const layout = trailLayout(['done', 'done', 'done', 'done', 'done'], 2);
    expect(layout.rows.map((row) => row.turn?.side ?? null)).toEqual(['right', 'left', null]);
    expect(layout.rows[2].cells).toEqual([{ index: 4, col: 0 }]);
  });
});

describe('menu guidé (rubrique `guided`)', () => {
  const tiles: TileConfig[] = [
    { id: 'mefs', type: 'step', resourceKey: 'mefs' },
    { id: 'services', type: 'step', resourceKey: 'services' },
    { id: 'placement', type: 'step', resourceKey: 'courses' },
    { id: 'divisions_without_mef', type: 'counter', step: 'mefs', severity: 'error', resourceKey: 'divisions', screen: 'divisions_setting' },
    { id: 'services_without_teacher', type: 'counter', step: 'services', severity: 'error', resourceKey: 'services', screen: 'services_list_setting' },
    { id: 'teachers_under_service', type: 'counter', step: 'services', severity: 'warning', resourceKey: 'teachers', screen: 'teachers_setting' },
    { id: 'hsa', type: 'counter', step: 'services', severity: 'warning', resourceKey: 'trmd_syntheses', screen: 'trmd_setting' },
    { id: 'violations', type: 'counter', step: 'services', severity: 'blocking', resourceKey: 'placement_issues', deferred: true },
  ];
  const root: GuidedMenuNode = {
    id: 'prerentree_root', guided: true, children: [
      { id: 'structure', step: 'mefs', children: [{ id: 'mefs_setting' }] },
      { id: 'services_group', step: 'services', children: [{ id: 'services_list_setting' }, { id: 'assign_teachers_action', action: { resourceKey: 'services', actionId: 'assign_teachers' } }] },
      { id: 'controls', children: [{ id: 'trmd_setting' }] },
      { id: 'students', step: 'inconnue', children: [{ id: 'students_setting' }] },
    ],
  };

  it('rassemble les tuiles de tous les tableaux de bord du menu, sans doublon', () => {
    const menu: GuidedMenuNode[] = [
      { id: 'dashboard', panels: [{ component: 'GenericDashboard', tiles: tiles.slice(0, 2) }] },
      { id: 'timetable', children: [{ id: 'quality', panels: [{ component: 'GenericList' }, { component: 'GenericDashboard', tiles: [tiles[0], tiles[2]] }] }] },
    ];
    expect(menuTiles(menu).map((tile) => tile.id)).toEqual(['mefs', 'services', 'placement']);
  });

  it("relie chaque sous-groupe à son étape et ne garde que les compteurs utiles", () => {
    const plan = guidedPlan(root, tiles);
    expect(Object.fromEntries(Object.entries(plan.steps).map(([group, tile]) => [group, tile.id])))
      .toEqual({ structure: 'mefs', services_group: 'services' });
    // Pèse sur l'état (error d'une étape du menu) ou ouvre un écran de la rubrique ; jamais un différé ;
    // pas « teachers_under_service » (à vérifier, écran hors de la rubrique).
    expect(plan.counters.map((tile) => tile.id)).toEqual(['divisions_without_mef', 'services_without_teacher', 'hsa']);
    expect(Object.keys(plan.screenCounters)).toEqual(['services_list_setting', 'trmd_setting']);
    expect([...new Set(plan.counts.map((request) => request.resource))].sort()).toEqual(['divisions', 'mefs', 'services', 'trmd_syntheses']);
  });

  it("donne le même état d'étape que le tableau de bord", () => {
    const plan = guidedPlan(root, tiles);
    const services = [{ id: 1, teacher_ids: [3] }, { id: 2, teacher_ids: [] }];
    const counters = [{ tile: plan.counters[1], count: countMatching(services, [['teacher_ids', '=', false]]) }];
    expect(stepState(plan.steps.services_group, recordsCountOf({ services }), counters)).toBe('running');
  });

  it('un point badge: false reste un compteur sans compter dans le compteur du menu de son écran', () => {
    const quiet: TileConfig = { id: 'ventilation', type: 'counter', severity: 'warning', resourceKey: 'trmd_syntheses', screen: 'trmd_setting', badge: false };
    const plan = guidedPlan(root, [...tiles, quiet]);
    expect(plan.counters.map((tile) => tile.id)).toContain('ventilation');
    expect(plan.screenCounters.trmd_setting.map((tile) => tile.id)).toEqual(['hsa']);
  });

  it("additionne les points d'un écran et garde la plus forte gravité", () => {
    const warning: TileConfig = { id: 'w', type: 'counter', severity: 'warning', title: 'Enseignants en sous-service' };
    const error: TileConfig = { id: 'e', type: 'counter', severity: 'error', title: 'Services sans enseignant' };
    expect(screenBadge([{ tile: warning, count: 0 }])).toBeNull();
    expect(screenBadge([{ tile: warning, count: 2 }, { tile: error, count: 14 }])).toEqual({
      count: 16, severity: 'error', labels: ['Enseignants en sous-service : 2 (à vérifier)', 'Services sans enseignant : 14 (à corriger)'],
    });
  });
});
