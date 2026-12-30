// Boucle de paquets du Worker de calcul (solveLoop.ts), sans moteur WASM : un « moteur » simulé note
// le budget de chaque paquet et renvoie un score choisi par le test. Vérifie surtout qu'un calcul
// repris depuis sa sauvegarde (audit d'architecture SEP-1 point 7) consomme le budget RESTANT, pas
// le budget complet, et garde ses compteurs (meilleur score, temps sans amélioration).
import { describe, it, expect, vi } from 'vitest';
import { isBetter, limitsOf, runSolveLoop, type LoopCounters, type LoopIO, type LoopScore } from './solveLoop';

function fakeIO(scores: (LoopScore | null)[], overrides: Partial<LoopIO> = {}) {
  const chunks: number[] = [];
  const posts: any[] = [];
  let call = 0;
  const io: LoopIO = {
    solveChunk: (_schedule, seconds) => {
      chunks.push(seconds);
      const score = scores[Math.min(call, scores.length - 1)];
      call += 1;
      return JSON.stringify({ score, step: call });
    },
    measure: () => null,
    post: (message) => posts.push(message),
    isCancelled: () => false,
    renewLease: async () => 'ok',
    yieldToEvents: async () => {},
    ...overrides,
  };
  return { io, chunks, posts };
}

const limits = { totalSeconds: 30, unimprovedLimit: null, bestScoreFeasible: false };

describe('boucle de paquets', () => {
  it('un calcul neuf consomme tout son budget, par paquets de 5 s', async () => {
    const { io, chunks, posts } = fakeIO([{ hard: -3, soft: 0 }, { hard: -2, soft: 0 }]);
    const outcome = await runSolveLoop('{}', limits, 5, io);
    expect(chunks).toEqual([5, 5, 5, 5, 5, 5]);
    expect(outcome).toMatchObject({ type: 'done', elapsed: 30, cancelled: false });
    expect(posts.map((post) => post.elapsed)).toEqual([5, 10, 15, 20, 25, 30]);
  });

  it('un calcul repris ne consomme que le budget restant, depuis le Schedule sauvegardé', async () => {
    const { io, chunks, posts } = fakeIO([{ hard: -1, soft: 0 }]);
    const solveChunk = vi.spyOn(io, 'solveChunk');
    const saved: LoopCounters = { elapsed: 22, bestScore: { hard: -1, soft: 0 }, secondsSinceImprovement: 0, lastScore: { hard: -1, soft: 0 } };
    const outcome = await runSolveLoop('{"saved":true}', limits, 5, io, saved);
    expect(solveChunk.mock.calls[0][0]).toBe('{"saved":true}'); // repart du Schedule sauvegardé, sans conversion
    expect(chunks).toEqual([5, 3]); // 8 s restantes sur 30, et non 30
    expect(posts.map((post) => post.elapsed)).toEqual([27, 30]);
    expect(outcome).toMatchObject({ type: 'done', elapsed: 30 });
    expect(saved.elapsed).toBe(22); // les compteurs reçus ne sont pas modifiés en place
  });

  it('un calcul repris garde son temps sans amélioration et son meilleur score', async () => {
    // Sauvegardé après 15 s sans amélioration ; arrêt à 20 s sans amélioration : un seul paquet.
    const { io, chunks, posts } = fakeIO([{ hard: -2, soft: 0 }]);
    const saved: LoopCounters = { elapsed: 40, bestScore: { hard: -1, soft: 0 }, secondsSinceImprovement: 15, lastScore: { hard: -2, soft: 0 } };
    await runSolveLoop('{}', { totalSeconds: 300, unimprovedLimit: 20, bestScoreFeasible: false }, 5, io, saved);
    expect(chunks).toEqual([5]);
    expect(posts[0]).toMatchObject({ elapsed: 45, sinceImprovement: 20 });
  });

  it('un calcul repris dont le budget est déjà consommé s\'arrête aussitôt, avec la sauvegarde', async () => {
    const { io, chunks } = fakeIO([{ hard: 0, soft: 0 }]);
    const outcome = await runSolveLoop('{"saved":true}', limits, 5, io, {
      elapsed: 30, bestScore: null, secondsSinceImprovement: 0, lastScore: null,
    });
    expect(chunks).toEqual([]);
    expect(outcome).toMatchObject({ type: 'done', result: '{"saved":true}', elapsed: 30 });
  });

  it('s\'arrête à la première solution faisable quand le problème le demande', async () => {
    const { io, chunks } = fakeIO([{ hard: -1, soft: 0 }, { hard: 0, soft: -4 }]);
    await runSolveLoop('{}', { ...limits, bestScoreFeasible: true }, 5, io);
    expect(chunks).toEqual([5, 5]);
  });

  it('bail perdu : le calcul s\'arrête sans résultat', async () => {
    const { io, chunks } = fakeIO([{ hard: -1, soft: 0 }], { renewLease: async () => 'lost' });
    expect(await runSolveLoop('{}', limits, 5, io)).toEqual({ type: 'lease_lost' });
    expect(chunks).toEqual([5]);
  });

  it('propose une sauvegarde après chaque paquet, en disant si le score a progressé', async () => {
    const checkpoint = vi.fn(async (_schedule: string, _counters: LoopCounters, _limits: unknown, _improved: boolean) => {});
    const { io } = fakeIO([{ hard: -3, soft: 0 }, { hard: -3, soft: 0 }, { hard: -2, soft: 0 }], { checkpoint });
    await runSolveLoop('{}', { ...limits, totalSeconds: 15 }, 5, io);
    expect(checkpoint.mock.calls.map((call) => call[3])).toEqual([true, false, true]);
    expect(checkpoint.mock.calls[2][1]).toMatchObject({ elapsed: 15, bestScore: { hard: -2, soft: 0 }, secondsSinceImprovement: 0 });
  });
});

describe('règles d\'arrêt et comparaison des scores', () => {
  it('lit les règles d\'arrêt du problème du serveur', () => {
    expect(limitsOf({ spent_limit_seconds: 120, unimproved_spent_limit_seconds: 20, best_score_feasible: true }))
      .toEqual({ totalSeconds: 120, unimprovedLimit: 20, bestScoreFeasible: true });
    expect(limitsOf({ spent_limit_seconds: 60 })).toEqual({ totalSeconds: 60, unimprovedLimit: null, bestScoreFeasible: false });
  });

  it('compare hard, puis medium s\'il existe, puis soft', () => {
    expect(isBetter({ hard: -1, medium: -9, soft: -9 }, { hard: -2, medium: 0, soft: 0 })).toBe(true);
    expect(isBetter({ hard: 0, medium: -1, soft: 0 }, { hard: 0, medium: -2, soft: -5 })).toBe(true);
    expect(isBetter({ hard: 0, soft: -1 }, { hard: 0, soft: -2 })).toBe(true);
    expect(isBetter({ hard: 0, soft: -2 }, { hard: 0, soft: -2 })).toBe(false);
  });
});
