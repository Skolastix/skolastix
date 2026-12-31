// Cache local du mode client (heatmap et score, architecture.md § 26.I) : le problème est demandé
// une fois au serveur puis gardé par le Worker ; les déplacements confirmés suivent en surcharges ;
// une invalidation le fait redemander. Le Worker est simulé : il renvoie au thread principal ce
// qu'il a reçu, sous la forme d'un détail de score.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

vi.mock('./api', () => ({ fetchSolverProblem: vi.fn() }));

import * as api from './api';
import { useLocalHeatmap } from './useLocalHeatmap';

// Messages envoyés au faux Worker, lus champ par champ.
type WorkerMessage = { type: string; id?: number; rawScheduleJson?: string; overridesJson?: string; cacheSchedule?: boolean };
const posted: WorkerMessage[] = [];

class FakeWorker {
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: ((event: ErrorEvent) => void) | null = null;
  postMessage(message: WorkerMessage) {
    if (message.type === 'init') return; // moteur compilé transmis par la page (wasmModule.ts)
    posted.push(message);
    const result = message.type === 'score'
      ? JSON.stringify({ hard: -1, medium: 0, soft: 0, constraints: [{ name: 'Teacher conflict', hard: -1, medium: 0, soft: 0, count: 1 }] })
      : JSON.stringify([{ timeslot_idx: 1, hard: 0, medium: 0, soft: 0, reasons: [] }]);
    queueMicrotask(() => this.onmessage?.({ data: { id: message.id, type: 'result', result } } as MessageEvent));
  }
}

beforeEach(() => {
  posted.length = 0;
  vi.stubGlobal('Worker', FakeWorker);
  vi.mocked(api.fetchSolverProblem).mockReset();
  vi.mocked(api.fetchSolverProblem).mockResolvedValue({ schedule: { courses: [] }, id_by_index: [100, 200] });
});

afterEach(() => vi.unstubAllGlobals());

describe('useLocalHeatmap', () => {
  it('calcule le score sur le problème en cache, avec les déplacements confirmés', async () => {
    const local = useLocalHeatmap();
    const first = await local.getScore();
    expect(first.hard_score).toBe(-1);
    expect(first.matches).toEqual({ 'Teacher conflict': { hard: -1, medium: 0, soft: 0, count: 1 } });
    expect(posted[0]).toMatchObject({ type: 'score', cacheSchedule: true, overridesJson: '[]' });
    expect(posted[0].rawScheduleJson).toBeDefined();

    // Déplacement confirmé : le problème n'est pas redemandé, le Worker reçoit la surcharge.
    local.recordOverride(7, 200, 'A');
    await local.getScore();
    expect(api.fetchSolverProblem).toHaveBeenCalledTimes(1);
    expect(posted[1].rawScheduleJson).toBeUndefined();
    expect(JSON.parse(String(posted[1].overridesJson))).toEqual([{ course_id: 7, timeslot_idx: 1, week_type: 'A' }]);

    // La heatmap partage le même cache.
    expect(await local.getHeatmap(7)).toEqual({ '200': { hard: 0, medium: 0, soft: 0, reasons: [] } });
    expect(posted[2]).toMatchObject({ type: 'heatmap', courseId: 7 });
    expect(api.fetchSolverProblem).toHaveBeenCalledTimes(1);
  });

  it('redemande le problème après une invalidation, et oublie les surcharges', async () => {
    const local = useLocalHeatmap();
    await local.getScore();
    local.recordOverride(7, 200, 'A');
    local.invalidate();
    await local.getScore();
    expect(api.fetchSolverProblem).toHaveBeenCalledTimes(2);
    expect(posted[1].rawScheduleJson).toBeDefined();
    expect(posted[1].overridesJson).toBe('[]');
  });

  it('partage une seule requête du problème entre deux appels simultanés', async () => {
    const local = useLocalHeatmap();
    const [score, heatmap] = await Promise.all([local.getScore(), local.getHeatmap(7)]);
    expect(score.hard_score).toBe(-1);
    expect(heatmap).toEqual({ '200': { hard: 0, medium: 0, soft: 0, reasons: [] } });
    expect(api.fetchSolverProblem).toHaveBeenCalledTimes(1);
    expect(posted[0].rawScheduleJson).toBeDefined();
    expect(posted[1].rawScheduleJson).toBeUndefined();
  });

  it('ne garde pas un problème invalidé pendant sa requête', async () => {
    const local = useLocalHeatmap();
    let release!: () => void;
    vi.mocked(api.fetchSolverProblem).mockImplementationOnce(() => new Promise((resolve) => {
      release = () => resolve({ schedule: { courses: [] }, id_by_index: [100, 200] });
    }));
    const pending = local.getScore();
    await Promise.resolve();
    local.invalidate(); // une autre action modifie les données pendant la requête
    release();
    await pending;
    expect(posted[0].cacheSchedule).toBe(false);
    await local.getScore();
    expect(api.fetchSolverProblem).toHaveBeenCalledTimes(2);
    expect(posted[1].cacheSchedule).toBe(true);
  });
});
