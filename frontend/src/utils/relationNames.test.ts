/**
 * Nom des enregistrements liés lu dans la ligne (`relation_names`, architecture.md § 18.D) : une
 * paire `[id, nom]` pour une valeur simple, la liste des paires pour une valeur multiple.
 */
import { describe, it, expect } from 'vitest';
import { fallbackRelationLabel, relationNameOf, relationNamesOf } from './relationNames';

const ROW = {
  subject_id: 3,
  teacher_ids: [1, 2],
  relation_names: { subject_id: [3, 'Mathématiques'], teacher_ids: [[1, 'DUPONT Jean'], [2, 'MARTIN Léa']] },
};

describe('relationNames', () => {
  it('lit une paire (many2one) et une liste de paires (many2many)', () => {
    expect(relationNamesOf(ROW, 'subject_id')).toEqual({ '3': 'Mathématiques' });
    expect(relationNamesOf(ROW, 'teacher_ids')).toEqual({ '1': 'DUPONT Jean', '2': 'MARTIN Léa' });
  });

  it("ne donne le nom que pour l'identifiant de la paire", () => {
    expect(relationNameOf(ROW, 'subject_id', 3)).toBe('Mathématiques');
    expect(relationNameOf(ROW, 'subject_id', '3')).toBe('Mathématiques');
    // Valeur changée dans la fiche : jamais l'ancien nom pour la nouvelle valeur.
    expect(relationNameOf(ROW, 'subject_id', 4)).toBeUndefined();
  });

  it('tolère une ligne sans noms, un champ inconnu ou une valeur vide', () => {
    expect(relationNamesOf({ subject_id: 3 }, 'subject_id')).toEqual({});
    expect(relationNamesOf(null, 'subject_id')).toEqual({});
    expect(relationNamesOf(ROW, undefined)).toEqual({});
    expect(relationNameOf(ROW, 'subject_id', null)).toBeUndefined();
  });

  it('libellé de repli : « Élément n° 12 »', () => {
    expect(fallbackRelationLabel(12)).toBe('Élément n° 12');
  });
});
