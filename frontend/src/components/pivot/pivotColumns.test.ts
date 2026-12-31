/**
 * Colonnes d'un tableau croisé (pivotColumns.ts) : ordre, groupes pliés ou dépliés avec sous-total,
 * colonnes masquées (comptées dans le sous-total : masquer n'est pas filtrer) et colonnes vides.
 */
import { describe, it, expect } from 'vitest';
import { buildColumns, orderedValues, type BuildColumnsInput, type PivotColumnMeta } from './pivotColumns';

const LABELS: Record<string, string> = { 1: '6EME', 9: '6ème musique', 5: '6ESPOR', 2: '5EME', 13: '2NDE GT' };
const labelOf = (value: string) => LABELS[value] ?? value;

// Ordre rendu par le serveur (niveau puis MEF) et groupes : 6e = {1, 9, 5}, 5e = {2}, 2nde = {13}.
const meta: PivotColumnMeta = {
  order: ['1', '9', '5', '2', '13'],
  groupOf: new Map([['1', 'g6'], ['9', 'g6'], ['5', 'g6'], ['2', 'g5'], ['13', 'g2']]),
  groupLabels: new Map([['g6', '6EME'], ['g5', '5EME'], ['g2', '2NDE']]),
};

function build(overrides: Partial<BuildColumnsInput> = {}) {
  return buildColumns({
    values: ['13', '2', '5', '1', '9'], meta, grouped: true, labelOf,
    hidden: new Set(), folded: new Set(), isEmpty: () => false, hideEmpty: false, ...overrides,
  });
}

const summary = (input: Partial<BuildColumnsInput> = {}) => {
  const { columns, headerGroups } = build(input);
  return {
    columns: columns.map((col) => `${col.kind}:${col.label}:${col.values.join('+')}`),
    groups: headerGroups?.map((group) => `${group.label}/${group.span}${group.folded ? '/plié' : ''}`),
  };
};

describe('orderedValues', () => {
  it("suit l'ordre du serveur, puis le libellé pour les valeurs qu'il ne range pas", () => {
    expect(orderedValues(['13', 'x', '2', '1'], meta, labelOf)).toEqual(['1', '2', '13', 'x']);
    expect(orderedValues(['13', '2', '9'], null, labelOf)).toEqual(['13', '9', '2'].sort((a, b) => labelOf(a).localeCompare(labelOf(b))));
  });
});

describe('buildColumns', () => {
  it('sans regroupement : les valeurs dans l’ordre, sans sur-en-tête', () => {
    const { columns, headerGroups } = build({ grouped: false });
    expect(columns.map((col) => col.label)).toEqual(['6EME', '6ème musique', '6ESPOR', '5EME', '2NDE GT']);
    expect(headerGroups).toBeNull();
  });

  it('groupes dépliés : leurs valeurs puis un sous-total, sauf pour un groupe d’une seule valeur', () => {
    expect(summary()).toEqual({
      columns: ['value:6EME:1', 'value:6ème musique:9', 'value:6ESPOR:5', 'subtotal:Σ 6EME:1+9+5', 'value:5EME:2', 'value:2NDE GT:13'],
      groups: ['6EME/4', '5EME/1', '2NDE/1'],
    });
  });

  it('groupe plié : une seule colonne, la somme de toutes ses valeurs', () => {
    expect(summary({ folded: new Set(['g6']) })).toEqual({
      columns: ['folded:6EME:1+9+5', 'value:5EME:2', 'value:2NDE GT:13'],
      groups: ['6EME/1/plié', '5EME/1', '2NDE/1'],
    });
  });

  it('colonne masquée : retirée de l’écran, comptée dans le sous-total ; groupe entièrement masqué : retiré', () => {
    expect(summary({ hidden: new Set(['5', '13']) })).toEqual({
      columns: ['value:6EME:1', 'value:6ème musique:9', 'subtotal:Σ 6EME:1+9+5', 'value:5EME:2'],
      groups: ['6EME/3', '5EME/1'],
    });
  });

  it('cases qui ne s’additionnent pas : pas de « Σ » dans un groupe déplié, mais le groupe se plie', () => {
    expect(summary({ subtotals: false })).toEqual({
      columns: ['value:6EME:1', 'value:6ème musique:9', 'value:6ESPOR:5', 'value:5EME:2', 'value:2NDE GT:13'],
      groups: ['6EME/3', '5EME/1', '2NDE/1'],
    });
    expect(summary({ subtotals: false, folded: new Set(['g6']) }).columns[0]).toBe('folded:6EME:1+9+5');
  });

  it('colonnes vides masquées seulement quand on le demande', () => {
    const isEmpty = (value: string) => value === '9' || value === '2';
    expect(summary({ isEmpty }).columns).toHaveLength(6);
    expect(summary({ isEmpty, hideEmpty: true })).toEqual({
      columns: ['value:6EME:1', 'value:6ESPOR:5', 'subtotal:Σ 6EME:1+9+5', 'value:2NDE GT:13'],
      groups: ['6EME/3', '2NDE/1'],
    });
  });
});
