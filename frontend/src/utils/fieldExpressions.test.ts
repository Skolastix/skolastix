/**
 * Options calculées des widgets relationnels (utils/fieldExpressions.ts, architecture.md § 31.E) :
 * `domain`, `context`, drapeaux `create` / `edit` / `delete`, `decorations`, `defaultOrder` ; et les
 * conditions déclaratives des écrans, sans `eval` (audit SEP-2, architecture.md § 5.F, « Conditions d'interface déclaratives »).
 */
import { describe, it, expect, vi } from 'vitest';
import {
  contextDefaults, evalFlag, evaluateCondition, filterOptionsByDomain, parseOrder, resolveDomain, rowDecorationClasses,
  selectionConditionMet, sortByOrder, type UiCondition,
} from './fieldExpressions';

describe('resolveDomain / filterOptionsByDomain', () => {
  const options = [
    { value: 1, label: 'P1', rawData: { id: 1, student_id: 10 } },
    { value: 2, label: 'P2', rawData: { id: 2, student_id: 11 } },
    { value: 3, label: 'P3', rawData: { id: 3, student_id: 10 } },
  ];

  it('calcule les valeurs { field } sur la fiche (parent) et garde les autres', () => {
    const domain = resolveDomain([['student_id', '=', { field: 'parent.id' }], ['active', '=', true]], { model: {}, parent: { id: 10 } });
    expect(domain).toEqual([['student_id', '=', 10], ['active', '=', true]]);
  });

  it('lit encore l\'ancienne forme { expr } quand c\'est un simple chemin, sans l\'évaluer', () => {
    expect(resolveDomain([['student_id', '=', { expr: 'parent.id' }]], { parent: { id: 10 } })).toEqual([['student_id', '=', 10]]);
  });

  it('ne retient que les options qui satisfont le domaine', () => {
    const domain = resolveDomain([['student_id', '=', { expr: 'model.student_id' }]], { model: { student_id: 10 } });
    expect(filterOptionsByDomain(options, domain).map(o => o.value)).toEqual([1, 3]);
  });

  it('une valeur calculée absente vaut false (fiche pas encore enregistrée : rien ne correspond)', () => {
    const domain = resolveDomain([['student_id', '=', { expr: 'parent.id' }]], { parent: {} });
    expect(domain).toEqual([['student_id', '=', false]]);
    expect(filterOptionsByDomain(options, domain)).toEqual([]);
  });

  it('sans domaine, garde toutes les options', () => {
    expect(resolveDomain(undefined, {})).toBeNull();
    expect(filterOptionsByDomain(options, null)).toHaveLength(3);
  });

  it('une expression JavaScript n\'est jamais évaluée : signalée, elle vaut false', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    expect(resolveDomain([['x', '=', { expr: 'model.(' }]], {})).toEqual([['x', '=', false]]);
    expect(resolveDomain([['x', '=', { expr: 'globalThis.pwned = 1' }]], {})).toEqual([['x', '=', false]]);
    expect(Reflect.get(globalThis, 'pwned')).toBeUndefined();
    expect(warn).toHaveBeenCalled();
    warn.mockRestore();
  });
});

describe('contextDefaults', () => {
  it('transforme default_<champ> en valeur du champ, calculée ou fixe', () => {
    expect(contextDefaults({ default_last_name: { field: 'parent.last_name' }, default_active: true, other: 1 }, { parent: { last_name: 'Martin' } }))
      .toEqual({ last_name: 'Martin', active: true });
  });

  it('une valeur calculée vide ne préremplit rien', () => {
    expect(contextDefaults({ default_last_name: { field: 'parent.last_name' } }, { parent: {} })).toEqual({});
  });
});

describe('evalFlag', () => {
  it('booléen, domaine sur la fiche, ou valeur par défaut', () => {
    expect(evalFlag(undefined, {}, true)).toBe(true);
    expect(evalFlag(false, {}, true)).toBe(false);
    expect(evalFlag([['state', '!=', 'closed']], { model: { state: 'closed' } }, true)).toBe(false);
    expect(evalFlag([['state', '!=', 'closed']], { model: { state: 'open' } }, true)).toBe(true);
  });
});

describe('rowDecorationClasses', () => {
  it('ajoute la classe de chaque décoration dont la condition est vraie', () => {
    const decorations: Record<string, UiCondition> = { muted: [['state', '=', 'past']], bf: [['parent.highlight', '=', true]], danger: false };
    expect(rowDecorationClasses(decorations, { model: { state: 'past' }, parent: { highlight: true } }))
      .toEqual(['decoration-muted', 'decoration-bf']);
    expect(rowDecorationClasses(undefined, {})).toEqual([]);
  });
});

describe('defaultOrder', () => {
  it('lit les clés et leur sens', () => {
    expect(parseOrder('begin_date desc, id')).toEqual([{ key: 'begin_date', desc: true }, { key: 'id', desc: false }]);
  });

  it('trie de façon stable, vides en dernier quel que soit le sens', () => {
    const rows = [{ id: 1, d: '2026-09-01' }, { id: 2, d: null }, { id: 3, d: '2027-01-05' }, { id: 4, d: '2026-09-01' }];
    expect(sortByOrder(rows, 'd desc').map(r => r.id)).toEqual([3, 1, 4, 2]);
    expect(sortByOrder(rows, 'd').map(r => r.id)).toEqual([1, 4, 3, 2]);
    expect(sortByOrder(rows, undefined)).toBe(rows);
  });
});

describe('evaluateCondition — conditions déclaratives des écrans (audit SEP-2)', () => {
  it('booléen, domaine, ou absente (valeur par défaut)', () => {
    expect(evaluateCondition(undefined, {})).toBe(false);
    expect(evaluateCondition(undefined, {}, true)).toBe(true);
    expect(evaluateCondition(true, {})).toBe(true);
    expect(evaluateCondition([['kind', '=', 'free']], { model: { kind: 'free' } })).toBe(true);
    expect(evaluateCondition([['kind', '=', 'free']], { model: { kind: 'paid' } })).toBe(false);
  });

  it('vide : null, texte vide ou liste vide valent « faux » ; 0 est une valeur', () => {
    expect(evaluateCondition([['exit_date', '=', false]], { model: { exit_date: null } })).toBe(true);
    expect(evaluateCondition([['exit_date', '=', false]], { model: { exit_date: '' } })).toBe(true);
    expect(evaluateCondition([['exit_date', '=', false]], { model: {} })).toBe(true);
    expect(evaluateCondition([['tags', '!=', false]], { model: { tags: [] } })).toBe(false);
    expect(evaluateCondition([['start', '!=', false]], { model: { start: 0 } })).toBe(true);
  });

  it('id d\'une ligne pas encore enregistrée (« new_… ») : faux', () => {
    expect(evaluateCondition([['id', '!=', false]], { model: { id: 'new_3' } })).toBe(false);
    expect(evaluateCondition([['id', '!=', false]], { model: { id: 12 } })).toBe(true);
    expect(evaluateCondition([['id', '=', false]], { model: {} })).toBe(true);
  });

  it('`parent.<champ>`, `<champ>.count` et une valeur lue dans un autre champ', () => {
    expect(evaluateCondition([['parent.closed', '=', true]], { model: {}, parent: { closed: true } })).toBe(true);
    expect(evaluateCondition([['subject_ids.count', '=', 1]], { model: { subject_ids: [4] } })).toBe(true);
    expect(evaluateCondition([['subject_ids.count', '=', 1]], { model: { subject_ids: [4, 5] } })).toBe(false);
    const same = [['a', '!=', false], ['b', '!=', false], ['a', '=', { field: 'model.b' }]];
    expect(evaluateCondition(same, { model: { a: 3, b: 3 } })).toBe(true);
    expect(evaluateCondition(same, { model: { a: 3, b: 4 } })).toBe(false);
    expect(evaluateCondition(same, { model: { a: null, b: null } })).toBe(false);
  });

  it('OU, NON, et domaine invalide (signalé, faux)', () => {
    const intro = ['|', ['active_ids', '=', false], ['origin', '!=', 'unplaced_panel']];
    expect(evaluateCondition(intro, { model: { active_ids: null } })).toBe(true);
    expect(evaluateCondition(intro, { model: { active_ids: [1], origin: 'unplaced_panel' } })).toBe(false);
    expect(evaluateCondition(['!', ['x', '=', 1]], { model: { x: 2 } })).toBe(true);
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    expect(evaluateCondition([['x', 'bogus', 1]], { model: { x: 1 } })).toBe(false);
    warn.mockRestore();
  });

  it('une ancienne expression JavaScript n\'est jamais évaluée : signalée, elle vaut false', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    expect(evaluateCondition('true', { model: {} })).toBe(false);
    expect(evaluateCondition("(globalThis.pwned = 1) || true", { model: {} })).toBe(false);
    expect(Reflect.get(globalThis, 'pwned')).toBeUndefined();
    expect(warn).toHaveBeenCalled();
    warn.mockRestore();
  });
});

describe('selectionConditionMet — condition d\'une action sur la sélection', () => {
  const rows = [{ id: 1, is_pinned: true }, { id: 2, is_pinned: false, alignment_id: 7 }];
  it('absente : proposée ; domaine : au moins un enregistrement le vérifie', () => {
    expect(selectionConditionMet(undefined, rows)).toBe(true);
    expect(selectionConditionMet([['is_pinned', '=', false]], rows)).toBe(true);
    expect(selectionConditionMet([['is_pinned', '=', false]], [rows[0]])).toBe(false);
    expect(selectionConditionMet([['alignment_id', '!=', false]], [rows[0]])).toBe(false);
  });

  it('nombre d\'enregistrements, seul ou avec un domaine', () => {
    expect(selectionConditionMet({ min_records: 2 }, rows)).toBe(true);
    expect(selectionConditionMet({ min_records: 2 }, [rows[0]])).toBe(false);
    expect(selectionConditionMet({ max_records: 1 }, rows)).toBe(false);
    expect(selectionConditionMet({ min_records: 1, domain: [['id', '=', 2]] }, rows)).toBe(true);
  });

  it('ancienne expression JavaScript : jamais évaluée, l\'action n\'est pas proposée', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    expect(selectionConditionMet('records.length >= 2', rows)).toBe(false);
    warn.mockRestore();
  });
});
