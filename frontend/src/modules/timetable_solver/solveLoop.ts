// Boucle de paquets du calcul dans le navigateur (workers/solver.worker.js), sortie du Worker pour être
// testée sans moteur WASM : le Worker lui fournit les fonctions du moteur et ses canaux (message,
// renouvellement du bail, sauvegarde), et la boucle ne sait rien d'autre.
//
// Chaque paquet (`solveChunk`) est un appel Rust SYNCHRONE de quelques secondes, qui reçoit le
// `Schedule` complet laissé par le précédent et repart de là. La boucle peut donc démarrer d'un
// `Schedule` sauvegardé, avec les compteurs atteints alors (temps écoulé, meilleur score, temps sans
// amélioration) : c'est la reprise d'un calcul après la fermeture de son onglet (audit
// d'architecture SEP-1 point 7, architecture.md § 26.H), qui consomme le budget RESTANT.

export interface LoopScore {
  hard: number;
  medium?: number;
  soft: number;
}

/** Où en est la boucle : de quoi la reprendre exactement là où elle s'est arrêtée. */
export interface LoopCounters {
  elapsed: number;
  bestScore: LoopScore | null;
  secondsSinceImprovement: number;
  lastScore: LoopScore | null;
}

/** Règles d'arrêt, lues sur le problème envoyé par le serveur (`GET .../problem`). */
export interface LoopLimits {
  // Budget TOTAL du calcul (`spent_limit_seconds`), posé par le serveur.
  totalSeconds: number;
  // Arrêt « sans amélioration » (`unimproved_spent_limit_seconds`), suivi ici à travers les paquets.
  unimprovedLimit: number | null;
  // Arrêt à la première solution faisable (`best_score_feasible`).
  bestScoreFeasible: boolean;
}

export interface LoopIO {
  solveChunk: (schedule: string, seconds: number) => string;
  measure: (schedule: string) => unknown;
  post: (message: Record<string, unknown>) => void;
  isCancelled: () => boolean;
  /** Renouvelle le bail si son heure est venue ; `lost` : il a été repris, le calcul s'arrête. */
  renewLease: () => Promise<'ok' | 'lost'>;
  /** Après chaque paquet : sauvegarde éventuelle (`improved` : le meilleur score vient de progresser). */
  checkpoint?: (schedule: string, counters: LoopCounters, limits: LoopLimits, improved: boolean) => Promise<void>;
  /** Rend la main à la boucle d'événements du Worker (pour lire un « cancel » arrivé entre-temps). */
  yieldToEvents: () => Promise<void>;
}

export type LoopOutcome =
  | { type: 'done'; result: string; cancelled: boolean; elapsed: number }
  | { type: 'lease_lost' };

export function newCounters(): LoopCounters {
  return { elapsed: 0, bestScore: null, secondsSinceImprovement: 0, lastScore: null };
}

/** Règles d'arrêt d'un problème encore « brut » (JSON du serveur). */
export function limitsOf(initial: { spent_limit_seconds?: number; unimproved_spent_limit_seconds?: number | null; best_score_feasible?: boolean }): LoopLimits {
  return {
    totalSeconds: Number(initial.spent_limit_seconds ?? 0),
    unimprovedLimit: initial.unimproved_spent_limit_seconds ?? null,
    bestScoreFeasible: initial.best_score_feasible === true,
  };
}

// Ordre lexicographique standard (hard d'abord, medium si présent, soft en dernier départage) — même
// convention que `course_placement_solver_config::best_score_limit` côté Rust. COURSE_PLACEMENT a un
// score à trois niveaux (`medium` présent), CLASSROOM_ASSIGNMENT à deux (`medium` absent) : d'où le
// test de présence plutôt qu'une comparaison qui traiterait `undefined` comme `0` des deux côtés.
export function isBetter(a: LoopScore, b: LoopScore): boolean {
  if (a.hard !== b.hard) return a.hard > b.hard;
  if (a.medium !== undefined && a.medium !== b.medium) return a.medium > (b.medium ?? 0);
  return a.soft > b.soft;
}

/**
 * Boucle de paquets, depuis `schedule` (déjà converti par `*_schedule_from_raw`) et `start` (compteurs
 * d'un calcul repris ; par défaut, un calcul neuf). Le budget consommé est `limits.totalSeconds -
 * start.elapsed`. `unimprovedLimit` est suivi ICI, à travers les paquets : chaque paquet est une
 * recherche locale indépendante, coupée par son propre budget avant d'atteindre un seuil « sans
 * amélioration » plus long que lui (constaté : sans ce suivi, la boucle ne s'arrêtait jamais avant le
 * budget complet).
 */
export async function runSolveLoop(
  schedule: string, limits: LoopLimits, chunkSeconds: number, io: LoopIO, start: LoopCounters = newCounters(),
): Promise<LoopOutcome> {
  let current = schedule;
  const counters: LoopCounters = { ...start };

  while (counters.elapsed < limits.totalSeconds && !io.isCancelled()) {
    const thisChunk = Math.min(chunkSeconds, limits.totalSeconds - counters.elapsed);
    current = io.solveChunk(current, thisChunk);
    counters.elapsed += thisChunk;

    const parsed = JSON.parse(current);
    counters.lastScore = parsed.score ?? null;
    let improved = false;
    if (counters.lastScore) {
      if (counters.bestScore === null || isBetter(counters.lastScore, counters.bestScore)) {
        counters.bestScore = counters.lastScore;
        counters.secondsSinceImprovement = 0;
        improved = true;
      } else {
        counters.secondsSinceImprovement += thisChunk;
      }
    }
    io.post({
      type: 'progress', elapsed: counters.elapsed, totalSeconds: limits.totalSeconds, score: counters.lastScore,
      cancelled: io.isCancelled(), metrics: io.measure(current), sinceImprovement: counters.secondsSinceImprovement,
    });

    if (limits.bestScoreFeasible && counters.lastScore && counters.lastScore.hard >= 0) break;
    if (counters.lastScore && limits.unimprovedLimit != null && counters.secondsSinceImprovement >= limits.unimprovedLimit) break;

    // Bail repris pendant une coupure (quelqu'un a écrit) : le résultat ne serait pas enregistré,
    // inutile de calculer plus longtemps.
    if (await io.renewLease() === 'lost') return { type: 'lease_lost' };

    // Sauvegarde pour une reprise après fermeture : le Worker décide (score amélioré, 30 s au plus).
    if (io.checkpoint) await io.checkpoint(current, { ...counters }, limits, improved);

    // Sans ce point de cession explicite, `solveChunk` étant synchrone, toute la boucle s'exécuterait
    // d'une seule traite : un message « cancel » resterait en file jusqu'à la fin du calcul.
    await io.yieldToEvents();
  }

  return { type: 'done', result: current, cancelled: io.isCancelled(), elapsed: counters.elapsed };
}
