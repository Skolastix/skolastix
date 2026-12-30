// Heatmap et score locaux (mode client, WASM) — plan_migration_multi_solver.md §5.4. `course_placement_
// heatmap` est un appel SYNCHRONE côté WASM (~1-2,5s mesurés, voir le diagnostic du plan : le
// scoring reste incrémental mais pas instantané) — l'exécuter sur le thread principal gèle
// l'onglet entier pendant tout ce temps (aucun repaint, aucun minuteur ne peut se déclencher, voir
// `useLocalHeatmap.ts`). Même motif que `solver.worker.js` (JS brut, pas .ts — `self.postMessage`/
// `onmessage` exigent la lib TypeScript "webworker", en conflit avec "dom" déjà posée pour le
// reste de l'appli).
//
// Le `Schedule` déjà converti (voir `course_placement_schedule_from_raw`) est mis en cache DANS CE
// WORKER, pas dans le thread principal qui le pilote — `rawScheduleJson` n'est envoyé qu'une fois
// par écran/invalidation (voir `useLocalHeatmap.ts::run`), jamais à chaque clic.
//
// Deux requêtes (`type`) sur le même `Schedule` en cache et les mêmes surcharges (déplacements
// confirmés depuis la mise en cache) : `heatmap` d'un cours, et `score` de tout l'emploi du temps
// (`course_placement_score`, le même code Rust que `GET /api/timetable/score` — audit
// d'architecture BACK-1, architecture.md § 26.I).
//
// Moteur : instancié depuis le module déjà compilé par la page (message `init`, audit d'architecture
// FRONT-6 point 5, wasmModule.ts), le même que celui des Workers de calcul ; à défaut, ce Worker
// compile sa propre copie.
import init, { course_placement_heatmap, course_placement_schedule_from_raw, course_placement_score } from '../wasm-solver/pkg/klepsydrix_solver_wasm.js';

let ready = null;
const engine = () => (ready ??= init());
let cachedScheduleJson = null;

self.onmessage = async (event) => {
  if (event.data.type === 'init') {
    ready = event.data.module ? init({ module_or_path: event.data.module }) : init();
    return;
  }
  const { id, type, rawScheduleJson, cacheSchedule, courseId, overridesJson } = event.data;
  try {
    await engine();
    let scheduleJson = cachedScheduleJson;
    if (rawScheduleJson) {
      scheduleJson = course_placement_schedule_from_raw(rawScheduleJson);
      // Un problème devenu périmé pendant sa requête (voir useLocalHeatmap.ts) ne sert qu'à cet appel.
      if (cacheSchedule) cachedScheduleJson = scheduleJson;
    }
    if (!scheduleJson) {
      throw new Error('Heatmap Worker : aucun schedule en cache et aucun rawScheduleJson fourni.');
    }
    const result = type === 'score'
      ? course_placement_score(scheduleJson, overridesJson)
      : course_placement_heatmap(scheduleJson, courseId, overridesJson);
    self.postMessage({ id, type: 'result', result });
  } catch (error) {
    self.postMessage({ id, type: 'error', error: String(error && error.message ? error.message : error) });
  }
};
