/**
 * Alertes après une action manuelle sur la grille (solver.ts::scoreChangeNotification) — régression
 * réelle : seuls hard et soft étaient comparés, jamais medium, alors que les objectifs y vivent
 * depuis le passage à trois niveaux ; et le `||` entre niveaux signalait comme dégradation un
 * déplacement qui levait un conflit hard au prix d'un peu de stabilité.
 */
import { describe, it, expect } from 'vitest';
import { compareScore, mostDegradedConstraint, scoreLevels, UNASSIGNED_CONSTRAINT } from './scoreComparison';

const s = (hard: number, medium: number, soft: number) => ({ hard, medium, soft });

describe('compareScore', () => {
  it('détecte une dégradation du medium seul (objectif dégradé)', () => {
    expect(compareScore(s(0, -5, 0), s(0, -3, 0))).toBeLessThan(0);
  });

  it('ordre lexicographique : lever un conflit hard prime sur la stabilité (soft)', () => {
    expect(compareScore(s(0, 0, -2), s(-1000, 0, 0))).toBeGreaterThan(0);
  });

  it('ordre lexicographique : le medium prime sur le soft', () => {
    expect(compareScore(s(0, -1, 0), s(0, 0, -50))).toBeLessThan(0);
    expect(compareScore(s(0, 0, -50), s(0, -1, 0))).toBeGreaterThan(0);
  });

  it('égalité', () => {
    expect(compareScore(s(-1, -2, -3), s(-1, -2, -3))).toBe(0);
  });
});

describe('scoreLevels', () => {
  it('lit les trois niveaux, champ absent = 0', () => {
    expect(scoreLevels({ hard_score: -1, soft_score: -3 })).toEqual(s(-1, 0, -3));
  });
});

describe('mostDegradedConstraint', () => {
  it('nomme une contrainte dégradée au niveau medium', () => {
    const before = { 'Teacher gap minimization': { hard: 0, medium: -2, soft: 0, count: 1 } };
    const after = { 'Teacher gap minimization': { hard: 0, medium: -4, soft: 0, count: 2 } };
    expect(mostDegradedConstraint(after, before)).toBe('Teacher gap minimization');
  });

  it('choisit la plus grave, quel que soit l\'ordre des clés', () => {
    const after = {
      'Minimize timetable disruption': { hard: 0, medium: 0, soft: -1, count: 1 },
      'Resource preference undesirable': { hard: 0, medium: -10, soft: 0, count: 1 },
      'Teacher conflict': { hard: -1000, medium: 0, soft: 0, count: 1 },
    };
    expect(mostDegradedConstraint(after, {})).toBe('Teacher conflict');
  });

  it('une contrainte absente de la nouvelle réponse (plus déclenchée) n\'est pas une dégradation', () => {
    const before = { 'Teacher conflict': { hard: -1000, medium: 0, soft: 0, count: 1 } };
    expect(mostDegradedConstraint({}, before)).toBeNull();
  });

  it('ignore les cours non assignés (retirer un cours n\'enfreint aucune règle)', () => {
    const after = { [UNASSIGNED_CONSTRAINT]: { hard: -5, medium: 0, soft: 0, count: 5 } };
    const before = { [UNASSIGNED_CONSTRAINT]: { hard: -4, medium: 0, soft: 0, count: 4 } };
    expect(mostDegradedConstraint(after, before)).toBeNull();
  });

  it('se fonde sur l\'impact, pas sur le nombre d\'occurrences', () => {
    // Même nombre de matches, mais impact plus lourd : c'est bien une dégradation.
    const before = { 'Division gap minimization': { hard: 0, medium: -1, soft: 0, count: 1 } };
    const after = { 'Division gap minimization': { hard: 0, medium: -3, soft: 0, count: 1 } };
    expect(mostDegradedConstraint(after, before)).toBe('Division gap minimization');
  });
});
