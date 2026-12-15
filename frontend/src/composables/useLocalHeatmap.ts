// Heatmap locale (mode client, WASM) — plan_migration_multi_solver.md §5.4. Contrairement à
// useClientSolve.ts (résolution complète, forcément dans un Worker — un seul `solve_*_chunk` dure
// plusieurs secondes et bloquerait le thread principal), la heatmap reste un `analyze()` ponctuel
// par créneau candidat, assez rapide pour tourner directement sur le thread principal : pas de
// Worker, pas de protocole postMessage pour cette fonctionnalité.
//
// Le problème (`GET /api/solver/COURSE_PLACEMENT/problem`) n'est récupéré qu'UNE FOIS, mis en
// cache en mémoire (sous forme déjà convertie en `Schedule`, voir `course_placement_schedule_
// from_raw`) — jamais re-fetché à chaque clic. Deux mécanismes le tiennent à jour SANS jamais le
// reconstruire pour une simple consultation :
// - `recordOverride` : une édition locale déjà confirmée par le serveur (déplacement manuel, voir
//   `onMoveCourse`/`onUnassignCourse`/`onTogglePinCourse` dans App.vue) est appliquée
//   TRANSITOIREMENT par le WASM à chaque appel (`course_placement_heatmap`, jamais persistée dans
//   le cache lui-même) — zéro ré-sérialisation du `Schedule` complet à chaque édition.
// - `invalidate` : toute mutation SANS delta exploitable (CRUD sur une autre ressource, wizard de
//   génération/grille horaire...) vide le cache ; le prochain `getHeatmap` le reconstruit alors
//   une seule fois, paresseusement. Volontairement inconditionnel (n'importe quel `resource:
//   mutated`, quel que soit le nom de la ressource) — maintenir une liste des ressources qui
//   "comptent vraiment" pour COURSE_PLACEMENT recréerait le risque de divergence silencieuse que
//   ce design cherche justement à éviter (cette liste pourrait un jour désynchroniser de ce que
//   lit réellement `gather_course_placement_data`, côté serveur). Le coût (un rebuild complet) est
//   déjà celui payé par CHAQUE clic côté serveur aujourd'hui — jamais une régression.
import init, {
  course_placement_heatmap,
  course_placement_schedule_from_raw,
} from '../wasm-solver/pkg/klepsydrix_solver_wasm.js';
import * as api from '../services/api';

interface CourseOverride {
  course_id: number;
  timeslot_idx: number | null;
  week_type: string | null;
}

let readyPromise: Promise<unknown> | null = null;
function ensureWasmReady(): Promise<unknown> {
  if (!readyPromise) readyPromise = init();
  return readyPromise;
}

export function useLocalHeatmap() {
  let cachedScheduleJson: string | null = null;
  let idByIndex: number[] | null = null;
  let indexById: Map<number, number> | null = null;
  const overrides = new Map<number, CourseOverride>();

  function invalidate() {
    cachedScheduleJson = null;
    idByIndex = null;
    indexById = null;
    overrides.clear();
  }

  // `timeslotId` : `null` pour un cours désassigné (voir onUnassignCourse) — reste `null` côté
  // override, jamais traduit. Un id sans correspondance dans `idByIndex` (cache pas encore chargé,
  // ou créneau créé APRÈS ce fetch — régénération de grille, toujours accompagnée d'un
  // `resource:mutated` qui invalide déjà tout le cache, voir plus haut) est silencieusement ignoré
  // : la prochaine reconstruction du cache le verra de toute façon.
  function recordOverride(courseId: number, timeslotId: number | null, weekType: string | null) {
    if (!indexById) return;
    const timeslotIdx = timeslotId != null ? indexById.get(timeslotId) ?? null : null;
    overrides.set(courseId, { course_id: courseId, timeslot_idx: timeslotIdx, week_type: weekType });
  }

  async function ensureSchedule(): Promise<void> {
    if (cachedScheduleJson && idByIndex) return;
    // `schoolId` jamais transmis ici — même gap préexistant que `useClientSolve.ts::fetchAndSolve`
    // (plan_migration_multi_solver.md, annexe points 24/25), pas quelque chose à résoudre pour
    // cette seule fonctionnalité.
    const problem = await api.fetchSolverProblem('COURSE_PLACEMENT', null);
    await ensureWasmReady();
    cachedScheduleJson = course_placement_schedule_from_raw(JSON.stringify(problem.schedule));
    idByIndex = problem.id_by_index;
    indexById = new Map(problem.id_by_index.map((id, idx) => [id, idx]));
  }

  async function getHeatmap(courseId: number): Promise<Record<string, { hard: number; soft: number; reasons: { name: string; impact_hard: number; impact_soft: number }[] }>> {
    await ensureSchedule();
    const overridesJson = JSON.stringify(Array.from(overrides.values()));
    const raw = course_placement_heatmap(cachedScheduleJson!, courseId, overridesJson);
    const entries: { timeslot_idx: number; hard: number; soft: number; reasons: { name: string; impact_hard: number; impact_soft: number }[] }[] = JSON.parse(raw);

    const heatmap: Record<string, { hard: number; soft: number; reasons: { name: string; impact_hard: number; impact_soft: number }[] }> = {};
    for (const entry of entries) {
      const realTimeslotId = idByIndex![entry.timeslot_idx];
      heatmap[String(realTimeslotId)] = { hard: entry.hard, soft: entry.soft, reasons: entry.reasons };
    }
    return heatmap;
  }

  return { getHeatmap, invalidate, recordOverride };
}
