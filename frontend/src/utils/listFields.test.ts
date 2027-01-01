/**
 * Champs qu'une liste demande (`?fields=`, audit SEP-5 temps 1 / FRONT-1, utils/listFields.ts) : ses
 * colonnes et tout ce qu'elle lit d'une ligne en dehors d'elles.
 */
import { describe, it, expect } from 'vitest';
import { initialListProjection, listReadFields, restrictToAvailable } from './listFields';
import { domainFieldNames } from './fieldExpressions';

describe('domainFieldNames', () => {
  it('lit le premier segment des chemins et les valeurs `model.<champ>`, pas `parent.` ni un `any`', () => {
    expect(domainFieldNames([
      '|', ['status', '=', 'PLACED'], ['teacher_ids.count', '>', 1],
      ['period_type_id', '=', { field: 'model.school_id' }],
      ['student_id', '=', { field: 'parent.id' }],
      ['parent.kind', '=', 'x'],
      ['tag_ids', 'any', [['color', '=', 'bleu']]],
    ])).toEqual(['status', 'teacher_ids', 'period_type_id', 'school_id', 'student_id', 'tag_ids']);
    expect(domainFieldNames({ domain: [['state', '=', 'draft']], min_records: 2 })).toEqual(['state']);
    expect(domainFieldNames(true)).toEqual([]);
    expect(domainFieldNames('model.x === 1')).toEqual([]);
  });
});

describe('listReadFields', () => {
  it('colonnes, conditions des champs et des colonnes, vignette, configuration, état, actions', () => {
    const names = listReadFields({
      columnKeys: ['name', 'photo', 'subject_id'],
      fields: [
        { key: 'name', readOnlyExpr: [['is_locked', '=', true]] },
        { key: 'photo', type: 'binary', widget: 'image' },
        { key: 'subject_id', invisibleExpr: [['kind', '=', 'free']] },
      ],
      listConfig: {
        columns: { name: { readOnly: [['archived', '=', true]] } },
        treeBy: 'parent_id',
        groupBy: ['create_date:month'],
        defaultOrder: 'start_date desc, id',
        decorations: { muted: [['state', '=', 'past']] },
        rowActions: [{ id: 'split', label: 'Scinder', method: 'split', domain: [['can_split', '=', true]] }],
      },
      state: { domain: [['division_ids', 'in', [1]]], groupBy: ['week_type'], order: [{ key: 'duration_minutes' }] },
      conditions: [[['status', '!=', 'PLACED']]],
    });
    expect([...names].sort()).toEqual([
      'archived', 'can_split', 'create_date', 'display_name', 'division_ids', 'duration_minutes', 'id', 'is_locked', 'kind',
      'name', 'parent_id', 'photo', 'photo_128_version', 'start_date', 'state', 'status', 'subject_id', 'week_type',
    ].sort());
  });
});

describe('initialListProjection', () => {
  const available = ['id', 'display_name', 'name', 'subject_id', 'teacher_ids', 'memo', 'status', 'parent_id', 'division_ids'];

  it('sans colonnes déclarées : pas de projection (tous les champs)', () => {
    expect(initialListProjection({ listConfig: {}, available })).toBeNull();
    expect(initialListProjection({ listConfig: null, available })).toBeNull();
  });

  it('toutes les colonnes déclarées, visibles ou non, ce que lit l\'écran, triées ; jamais un champ inconnu', () => {
    expect(initialListProjection({
      listConfig: { columns: { subject_id: { visibleByDefault: true }, memo: { visibleByDefault: false }, label: {} }, treeBy: 'parent_id' },
      state: { domain: [['status', '=', 'PLACED']], groupBy: [], order: null },
      extra: ['division_ids', 'inconnu'],
      available,
    })).toEqual(['display_name', 'division_ids', 'id', 'memo', 'parent_id', 'status', 'subject_id']);
  });

  it('restrictToAvailable : sans doublon, trié', () => {
    expect(restrictToAvailable(['b', 'a', 'b', 'z'], ['a', 'b'])).toEqual(['a', 'b']);
  });
});
