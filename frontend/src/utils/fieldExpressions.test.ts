/**
 * Options calculées des widgets relationnels (utils/fieldExpressions.ts, architecture.md § 31.E) :
 * `domain`, `context`, drapeaux `create` / `edit` / `delete`, `decorations`, `defaultOrder`.
 */
import { describe, it, expect, vi } from 'vitest';
import {
  contextDefaults, evalFlag, filterOptionsByDomain, parseOrder, resolveDomain, rowDecorationClasses, sortByOrder,
} from './fieldExpressions';

describe('resolveDomain / filterOptionsByDomain', () => {
  const options = [
    { value: 1, label: 'P1', rawData: { id: 1, student_id: 10 } },
    { value: 2, label: 'P2', rawData: { id: 2, student_id: 11 } },
    { value: 3, label: 'P3', rawData: { id: 3, student_id: 10 } },
  ];

  it('calcule les valeurs { expr } sur la fiche (parent) et garde les autres', () => {
    const domain = resolveDomain([['student_id', '=', { expr: 'parent.id' }], ['active', '=', true]], { model: {}, parent: { id: 10 } });
    expect(domain).toEqual([['student_id', '=', 10], ['active', '=', true]]);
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

  it('une expression invalide est signalée et ne casse rien', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    expect(resolveDomain([['x', '=', { expr: 'model.(' }]], {})).toEqual([['x', '=', false]]);
    expect(warn).toHaveBeenCalled();
    warn.mockRestore();
  });
});

describe('contextDefaults', () => {
  it('transforme default_<champ> en valeur du champ, calculée ou fixe', () => {
    expect(contextDefaults({ default_last_name: { expr: 'parent.last_name' }, default_active: true, other: 1 }, { parent: { last_name: 'Martin' } }))
      .toEqual({ last_name: 'Martin', active: true });
  });

  it('une valeur calculée vide ne préremplit rien', () => {
    expect(contextDefaults({ default_last_name: { expr: 'parent.last_name' } }, { parent: {} })).toEqual({});
  });
});

describe('evalFlag', () => {
  it('booléen, expression sur la fiche, ou valeur par défaut', () => {
    expect(evalFlag(undefined, {}, true)).toBe(true);
    expect(evalFlag(false, {}, true)).toBe(false);
    expect(evalFlag('model.state !== "closed"', { model: { state: 'closed' } }, true)).toBe(false);
    expect(evalFlag('model.state !== "closed"', { model: { state: 'open' } }, true)).toBe(true);
  });
});

describe('rowDecorationClasses', () => {
  it('ajoute la classe de chaque décoration dont l\'expression est vraie', () => {
    const decorations = { muted: "model.state === 'past'", bf: 'parent.highlight', danger: 'false' };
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
