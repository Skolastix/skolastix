// Heatmap et score locaux (mode client, WASM) — plan_migration_multi_solver.md §5.4 ;
// architecture.md § 26.I. Le score détaillé (`course_placement_score`, audit d'architecture BACK-1)
// passe par le même Worker et le même cache que la heatmap : un dépôt de cours ne coûte alors plus
// aucun calcul au serveur, en dehors de l'écriture du déplacement. Le calcul lui-même
// (`course_placement_heatmap`, un appel WASM synchrone) tourne dans `heatmap.worker.js`, PAS sur
// le thread principal — mesuré à ~1-2,5s pour une école réaliste (plan, annexe), un appel
// synchrone de cette durée gèlerait tout l'onglet (aucun repaint, aucun minuteur) si on
// l'exécutait ici directement. Un seul Worker créé paresseusement, réutilisé pour tous les appels
// (jamais recréé par clic) : le recréer à chaque fois rechargerait/recompilerait le module WASM
// (~8 Mio) inutilement.
//
// Le problème (`GET /api/solver/COURSE_PLACEMENT/problem`) n'est récupéré qu'UNE FOIS, mis en
// cache DANS LE WORKER (sous forme déjà convertie en `Schedule`) — jamais re-fetché à chaque clic.
// Deux mécanismes le tiennent à jour SANS jamais le reconstruire pour une simple consultation :
// - `recordOverride` : une édition locale déjà confirmée par le serveur (déplacement manuel, voir
//   `onMoveCourse`/`onUnassignCourse`/`onTogglePinCourse` dans App.vue) est appliquée
//   TRANSITOIREMENT par le WASM à chaque appel (`course_placement_heatmap`, jamais persistée dans
//   le cache lui-même) — zéro ré-sérialisation du `Schedule` complet à chaque édition.
// - `invalidate` : toute mutation SANS delta exploitable (CRUD sur une autre ressource, wizard de
//   génération/grille horaire...) vide le cache ; le prochain `getHeatmap` le reconstruit alors
//   une seule fois, paresseusement (renvoie `rawScheduleJson` au Worker). Volontairement
//   inconditionnel (n'importe quel `resource:mutated`, quel que soit le nom de la ressource) —
//   maintenir une liste des ressources qui "comptent vraiment" pour COURSE_PLACEMENT recréerait
//   le risque de divergence silencieuse que ce design cherche justement à éviter (cette liste
//   pourrait un jour désynchroniser de ce que lit réellement `gather_course_placement_data`, côté
//   serveur). Le coût (un rebuild complet) est déjà celui payé par CHAQUE clic côté serveur
//   aujourd'hui — jamais une régression.
import * as api from './api';
import type { TimetableScore } from '../registry';
import { timetableScoreFromDetail, type ScoreDetail } from './scoreDetail';
import { createEngineWorker } from './wasmModule';

interface CourseOverride {
  course_id: number;
  timeslot_idx: number | null;
  week_type: string | null;
}

interface HeatmapEntry {
  hard: number;
  medium: number;
  soft: number;
  reasons: { name: string; impact_hard: number; impact_medium: number; impact_soft: number }[];
}

// Message envoyé au Worker : `heatmap` d'un cours, ou `score` de tout l'emploi du temps.
type WorkerRequest = { type: 'heatmap'; courseId: number } | { type: 'score' };

export function useLocalHeatmap() {
  let nextRequestId = 0;
  const pending = new Map<number, { resolve: (resultJson: string) => void; reject: (error: Error) => void }>();

  // Créé une fois, au premier besoin, avec le moteur compilé une seule fois pour la page
  // (wasmModule.ts, audit d'architecture FRONT-6 point 5) : le même que celui des Workers de calcul.
  let workerReady: Promise<Worker> | null = null;

  function ensureWorker(): Promise<Worker> {
    workerReady ??= createEngineWorker(() => new Worker(new URL('./workers/heatmap.worker.js', import.meta.url), { type: 'module' }))
      .then((created) => {
        created.onmessage = (event: MessageEvent) => {
          const { id, type, result, error } = event.data;
          const request = pending.get(id);
          if (!request) return; // Réponse d'une requête déjà périmée (voir callWorker) — ignorée.
          pending.delete(id);
          if (type === 'error') {
            request.reject(new Error(error));
          } else {
            request.resolve(result);
          }
        };
        created.onerror = (event: ErrorEvent) => {
          // Un onerror de Worker n'est pas corrélé à une requête précise — rejette tout ce qui est en
          // attente plutôt que de laisser des promesses jamais résolues.
          const error = new Error(event.message || 'Erreur du Worker heatmap');
          for (const request of pending.values()) request.reject(error);
          pending.clear();
        };
        return created;
      });
    return workerReady;
  }

  // `cacheSchedule` : le Worker garde `rawScheduleJson` (converti) pour les appels suivants ; faux
  // pour un problème devenu périmé pendant sa requête, qui ne sert qu'à cet appel.
  function callWorker(request: WorkerRequest, rawScheduleJson: string | undefined, cacheSchedule: boolean, overridesJson: string): Promise<string> {
    const id = nextRequestId++;
    return new Promise((resolve, reject) => {
      pending.set(id, { resolve, reject });
      void ensureWorker().then((ready) => ready.postMessage({ id, ...request, rawScheduleJson, cacheSchedule, overridesJson }));
    });
  }

  let scheduleReady = false;
  // Incrémenté à chaque `invalidate` : un problème demandé AVANT une invalidation (requête encore en
  // vol pendant qu'une autre action modifie les données) ne doit pas être pris pour le problème à
  // jour — il servirait au calcul en cours, mais le suivant le redemandera.
  let generation = 0;
  let problemRequest: { generation: number; promise: ReturnType<typeof api.fetchSolverProblem> } | null = null;
  let idByIndex: number[] | null = null;
  let indexById: Map<number, number> | null = null;
  const overrides = new Map<number, CourseOverride>();

  function invalidate() {
    generation++;
    scheduleReady = false;
    idByIndex = null;
    indexById = null;
    overrides.clear();
  }

  // `timeslotId` : `null` pour un cours désassigné (voir onUnassignCourse) — reste `null` côté
  // override, jamais traduit. Un id sans correspondance dans `indexById` (cache pas encore chargé,
  // ou créneau créé APRÈS ce fetch — régénération de grille, toujours accompagnée d'un
  // `resource:mutated` qui invalide déjà tout le cache, voir plus haut) est silencieusement ignoré
  // : la prochaine reconstruction du cache le verra de toute façon.
  function recordOverride(courseId: number, timeslotId: number | null, weekType: string | null) {
    if (!indexById) return;
    const timeslotIdx = timeslotId != null ? indexById.get(timeslotId) ?? null : null;
    overrides.set(courseId, { course_id: courseId, timeslot_idx: timeslotIdx, week_type: weekType });
  }

  // Appel au Worker sur le problème en cache ; au premier appel (ou après une invalidation), le
  // problème est demandé au serveur et envoyé au Worker avec la requête.
  async function run(request: WorkerRequest): Promise<{ resultJson: string; idByIndex: number[] }> {
    let rawScheduleJson: string | undefined;
    let cacheSchedule = false;
    let ids = idByIndex;
    if (!scheduleReady || !ids) {
      const requestedGeneration = generation;
      // Une seule requête du problème à la fois (le score au chargement de la grille et une
      // heatmap demandée aussitôt la partagent) : elle coûte cher au serveur.
      if (!problemRequest || problemRequest.generation !== generation) {
        // `schoolId` jamais transmis ici — même gap préexistant que `useClientSolve.ts::
        // fetchAndSolve` (plan_migration_multi_solver.md, annexe points 24/25), pas quelque chose
        // à résoudre pour cette seule fonctionnalité. `preview` : lecture sans bail (rien n'est
        // enregistré d'après ce problème), contrairement au problème d'un calcul (useClientSolve.ts).
        problemRequest = {
          generation,
          promise: api.fetchSolverProblem('COURSE_PLACEMENT', null, undefined, undefined, undefined, undefined, undefined, { preview: true }),
        };
      }
      const shared = problemRequest;
      let problem: Awaited<ReturnType<typeof api.fetchSolverProblem>>;
      try {
        problem = await shared.promise;
      } finally {
        if (problemRequest === shared) problemRequest = null;
      }
      if (requestedGeneration === generation && scheduleReady && idByIndex) {
        // Déjà envoyé au Worker par l'appel qui partageait la requête (messages traités dans
        // l'ordre) : le cache suffit.
        ids = idByIndex;
      } else {
        ids = problem.id_by_index;
        rawScheduleJson = JSON.stringify(problem.schedule);
        if (requestedGeneration === generation) {
          idByIndex = ids;
          indexById = new Map(ids.map((id, idx) => [id, idx]));
          scheduleReady = true;
          cacheSchedule = true;
        }
      }
    }
    const overridesJson = JSON.stringify(Array.from(overrides.values()));
    const resultJson = await callWorker(request, rawScheduleJson, cacheSchedule, overridesJson);
    return { resultJson, idByIndex: ids };
  }

  async function getHeatmap(courseId: number): Promise<Record<string, HeatmapEntry>> {
    const { resultJson, idByIndex: ids } = await run({ type: 'heatmap', courseId });
    const entries: { timeslot_idx: number; hard: number; medium: number; soft: number; reasons: HeatmapEntry['reasons'] }[] = JSON.parse(resultJson);

    const heatmap: Record<string, HeatmapEntry> = {};
    for (const entry of entries) {
      const realTimeslotId = ids[entry.timeslot_idx];
      heatmap[String(realTimeslotId)] = { hard: entry.hard, medium: entry.medium, soft: entry.soft, reasons: entry.reasons };
    }
    return heatmap;
  }

  // Score détaillé, dans la forme de `GET /api/timetable/score` (voir scoreDetail.ts).
  async function getScore(): Promise<TimetableScore> {
    const { resultJson } = await run({ type: 'score' });
    return timetableScoreFromDetail(JSON.parse(resultJson) as ScoreDetail);
  }

  return { getHeatmap, getScore, invalidate, recordOverride };
}
