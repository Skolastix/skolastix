/**
 * Comparaison de deux scores d'emploi du temps pour les alertes après une action manuelle
 * (solver.ts::scoreChangeNotification : déplacement, verrouillage, retrait de la grille).
 *
 * Ordre LEXICOGRAPHIQUE hard > medium > soft, le même que le solveur (HardMediumSoftScore) : un
 * niveau inférieur ne compte que si les niveaux supérieurs sont à égalité. Ni `||` ni somme :
 * - les objectifs (préférences, trous, poids pédagogique…) sont en MEDIUM depuis le passage à trois
 *   niveaux, et `soft` ne porte plus que la stabilité (écart au créneau d'origine) — ignorer le
 *   medium, c'était ne jamais signaler la dégradation d'un objectif ;
 * - un déplacement qui lève un conflit hard en éloignant le cours de son créneau d'origine (soft)
 *   est une AMÉLIORATION, pas une dégradation.
 */

export type ScoreLevels = { hard: number; medium: number; soft: number };

export type ConstraintDetail = { hard?: number; medium?: number; soft?: number; count?: number };

/** Négatif si `a` est pire que `b`, positif s'il est meilleur, 0 à égalité. */
export function compareScore(a: ScoreLevels, b: ScoreLevels): number {
  return (a.hard - b.hard) || (a.medium - b.medium) || (a.soft - b.soft);
}

/** Les trois niveaux d'une réponse de `GET /api/timetable/score` (champ absent = 0). */
export function scoreLevels(score: { hard_score?: number; medium_score?: number; soft_score?: number }): ScoreLevels {
  return { hard: score.hard_score ?? 0, medium: score.medium_score ?? 0, soft: score.soft_score ?? 0 };
}

export const UNASSIGNED_CONSTRAINT = 'Pénaliser les cours non assignés (Overconstrained Planning)';

const ZERO: ScoreLevels = { hard: 0, medium: 0, soft: 0 };

/**
 * La contrainte qui s'est le PLUS dégradée entre deux `matches` (même ordre lexicographique), pour
 * nommer la règle enfreinte — indépendant de l'ordre des clés renvoyé par le moteur. Une
 * contrainte absente d'un côté vaut zéro (le moteur SolverForge n'envoie que les contraintes
 * déclenchées). Ignore les cours non assignés : retirer un cours de la grille n'enfreint aucune
 * règle. `null` si aucune contrainte nommable ne s'est dégradée.
 */
export function mostDegradedConstraint(
  newMatches: Record<string, ConstraintDetail> = {},
  oldMatches: Record<string, ConstraintDetail> = {},
): string | null {
  const names = new Set([...Object.keys(newMatches), ...Object.keys(oldMatches)]);
  let worst: { name: string; delta: ScoreLevels } | null = null;
  for (const name of names) {
    if (name === UNASSIGNED_CONSTRAINT) continue;
    const n = newMatches[name] || {};
    const o = oldMatches[name] || {};
    const delta = {
      hard: (n.hard ?? 0) - (o.hard ?? 0),
      medium: (n.medium ?? 0) - (o.medium ?? 0),
      soft: (n.soft ?? 0) - (o.soft ?? 0),
    };
    if (compareScore(delta, ZERO) >= 0) continue;
    if (!worst || compareScore(delta, worst.delta) < 0) worst = { name, delta };
  }
  return worst?.name ?? null;
}
