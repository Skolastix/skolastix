// Heatmap locale (mode client, WASM) — plan_migration_multi_solver.md §5.4. `course_placement_
// heatmap` est un appel SYNCHRONE côté WASM (~1-2,5s mesurés, voir le diagnostic du plan : le
// scoring reste incrémental mais pas instantané) — l'exécuter sur le thread principal gèle
// l'onglet entier pendant tout ce temps (aucun repaint, aucun minuteur ne peut se déclencher, voir
// `useLocalHeatmap.ts`). Même motif que `solver.worker.js` (JS brut, pas .ts — `self.postMessage`/
// `onmessage` exigent la lib TypeScript "webworker", en conflit avec "dom" déjà posée pour le
// reste de l'appli).
//
// Le `Schedule` déjà converti (voir `course_placement_schedule_from_raw`) est mis en cache DANS CE
// WORKER, pas dans le thread principal qui le pilote — `rawScheduleJson` n'est envoyé qu'une fois
// par écran/invalidation (voir `useLocalHeatmap.ts::ensureSchedule`), jamais à chaque clic.
import init, { course_placement_heatmap, course_placement_schedule_from_raw } from '../wasm-solver/pkg/klepsydrix_solver_wasm.js';

const ready = init();
let cachedScheduleJson = null;

self.onmessage = async (event) => {
  const { id, rawScheduleJson, courseId, overridesJson } = event.data;
  try {
    await ready;
    if (rawScheduleJson) {
      cachedScheduleJson = course_placement_schedule_from_raw(rawScheduleJson);
    }
    if (!cachedScheduleJson) {
      throw new Error('Heatmap Worker : aucun schedule en cache et aucun rawScheduleJson fourni.');
    }
    const heatmap = course_placement_heatmap(cachedScheduleJson, courseId, overridesJson);
    self.postMessage({ id, type: 'result', heatmap });
  } catch (error) {
    self.postMessage({ id, type: 'error', error: String(error && error.message ? error.message : error) });
  }
};
