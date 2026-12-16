// Heatmap locale (mode client, WASM) — plan_migration_multi_solver.md §5.4. Le calcul lui-même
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
import * as api from '../services/api';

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

export function useLocalHeatmap() {
  let worker: Worker | null = null;
  let nextRequestId = 0;
  const pending = new Map<number, { resolve: (heatmapJson: string) => void; reject: (error: Error) => void }>();

  function ensureWorker(): Worker {
    if (worker) return worker;
    worker = new Worker(new URL('../workers/heatmap.worker.js', import.meta.url), { type: 'module' });
    worker.onmessage = (event: MessageEvent) => {
      const { id, type, heatmap, error } = event.data;
      const request = pending.get(id);
      if (!request) return; // Réponse d'une requête déjà périmée (voir callWorker) — ignorée.
      pending.delete(id);
      if (type === 'error') {
        request.reject(new Error(error));
      } else {
        request.resolve(heatmap);
      }
    };
    worker.onerror = (event: ErrorEvent) => {
      // Un onerror de Worker n'est pas corrélé à une requête précise — rejette tout ce qui est en
      // attente plutôt que de laisser des promesses jamais résolues.
      const error = new Error(event.message || 'Erreur du Worker heatmap');
      for (const request of pending.values()) request.reject(error);
      pending.clear();
    };
    return worker;
  }

  function callWorker(rawScheduleJson: string | undefined, courseId: number, overridesJson: string): Promise<string> {
    const id = nextRequestId++;
    return new Promise((resolve, reject) => {
      pending.set(id, { resolve, reject });
      ensureWorker().postMessage({ id, rawScheduleJson, courseId, overridesJson });
    });
  }

  let scheduleReady = false;
  let idByIndex: number[] | null = null;
  let indexById: Map<number, number> | null = null;
  const overrides = new Map<number, CourseOverride>();

  function invalidate() {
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

  async function getHeatmap(courseId: number): Promise<Record<string, HeatmapEntry>> {
    let rawScheduleJson: string | undefined;
    if (!scheduleReady) {
      // `schoolId` jamais transmis ici — même gap préexistant que `useClientSolve.ts::
      // fetchAndSolve` (plan_migration_multi_solver.md, annexe points 24/25), pas quelque chose à
      // résoudre pour cette seule fonctionnalité.
      const problem = await api.fetchSolverProblem('COURSE_PLACEMENT', null);
      idByIndex = problem.id_by_index;
      indexById = new Map(problem.id_by_index.map((id, idx) => [id, idx]));
      rawScheduleJson = JSON.stringify(problem.schedule);
      scheduleReady = true;
    }

    const overridesJson = JSON.stringify(Array.from(overrides.values()));
    const raw = await callWorker(rawScheduleJson, courseId, overridesJson);
    const entries: { timeslot_idx: number; hard: number; medium: number; soft: number; reasons: HeatmapEntry['reasons'] }[] = JSON.parse(raw);

    const heatmap: Record<string, HeatmapEntry> = {};
    for (const entry of entries) {
      const realTimeslotId = idByIndex![entry.timeslot_idx];
      heatmap[String(realTimeslotId)] = { hard: entry.hard, medium: entry.medium, soft: entry.soft, reasons: entry.reasons };
    }
    return heatmap;
  }

  return { getHeatmap, invalidate, recordOverride };
}
