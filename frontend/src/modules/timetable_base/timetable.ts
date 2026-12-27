// Emploi du temps (module frontend timetable_base, voir modules/registry.ts) : données de la grille
// (cours, créneaux, ressources), filtres et sélection, placement à la main (déplacer, retirer,
// verrouiller, réinitialiser) et score. Repris d'App.vue (specs/archive/plan_modularite.md, lot 8) sans changement
// de comportement : l'application ne connaît plus l'emploi du temps, elle appelle les branchements
// renvoyés par `setupTimetable` (rechargement, ressource modifiée, impact d'une suppression…).
import { computed, ref, watch } from 'vue';
import type { AppHooks, AppHost, DeleteImpact, TimetableScore } from '../registry';
import { getAppHost, getModuleHooks } from '../registry';
import type { Course, Timeslot, Teacher, NonTeachingStaff, Division, Classroom } from '../../types';
import * as api from '../../services/api';
import { useDataStore } from '../../stores/data';
import { useGridStore, readGridPreferences, writeGridPreferences } from '../../stores/grid';
import { genericCacheKey } from '../../composables/useGenericCache';
import { getTimeslotHour } from '../../composables/useTimeslotGrid';
import { $gettext, $ngettext } from '../../i18n';
import { dayNameInSentence, timeInputValueToMinutes } from '../../utils/date';
import { formatTime } from '../../utils/format';
import { fetchResourceAccess } from '../../services/access';

const host = (): AppHost => getAppHost();

// Données de la grille, partagées par ses panneaux (TimetableView, PreferenceView) et la Fiche T.
export const courses = ref<Course[]>([]);
export const timeslots = ref<Timeslot[]>([]);
export const teachers = ref<Teacher[]>([]);
export const nonTeachingStaffs = ref<NonTeachingStaff[]>([]);
export const divisions = ref<Division[]>([]);
export const classrooms = ref<Classroom[]>([]);

// Filtres de la grille.
export const selectedTeacherIds = ref<number[]>([]);
export const selectedNonTeachingStaffIds = ref<number[]>([]);
export const selectedDivisionIds = ref<number[]>([]);
export const selectedClassroomIds = ref<number[]>([]);
// Filtre « Élèves » (proposition_visualiseur_evolutions.md § 4) : un élève n'est pas une ressource du
// placement ; la grille montre les morceaux de son emploi du temps effectif (studentCourses).
export const selectedStudentIds = ref<number[]>([]);
export const students = ref<{ id: number; label: string; division: string; school_id: number | null }[]>([]);
// Semaines et période sont mémorisées dans le navigateur avec les autres réglages de la grille
// (stores/grid.ts, une clé par base) : relues dans setupTimetable, une fois la base connue.
export const weekType = ref<'W' | 'A' | 'B'>('W');
export const periodTypeId = ref<number | null>(null);
export const periodIds = ref<number[]>([]);

/** Semaines et période par défaut (« Rétablir les réglages par défaut », croix des puces). */
export function resetWeekAndPeriod() {
  weekType.value = 'W';
  periodTypeId.value = null;
  periodIds.value = [];
}
export const schoolId = ref<number | null>(null);

// Listes chargées pendant l'affichage de la grille (voir TimetableView.vue).
export const periodsList = ref<any[]>([]);
export const groupsList = ref<any[]>([]);
export const classPartsList = ref<any[]>([]);
export const materialsList = ref<any[]>([]);
export const subjectsList = ref<any[]>([]);

export const scoreData = ref<TimetableScore | null>(null);

let dataStore: ReturnType<typeof useDataStore>;
let gridStore: ReturnType<typeof useGridStore>;

// Score de l'emploi du temps, fourni par un module (timetable_solver) ; sans lui, la grille ne
// l'affiche pas.
export function scoreAvailable(): boolean {
  return getModuleHooks('fetchScore').length > 0;
}

async function fetchModuleScore(): Promise<TimetableScore | null> {
  const [fetchScore] = getModuleHooks('fetchScore');
  return fetchScore ? fetchScore() : null;
}

// Aide au placement (heatmap), fournie par un module ; sans lui, l'interrupteur « Placement
// assisté » n'est pas proposé.
export function heatmapProvider() {
  const [provider] = getModuleHooks('fetchHeatmap');
  return provider;
}

function notifyCourseMoved(courseId: number, timeslotId: number | null, weekType: string | null) {
  for (const hook of getModuleHooks('courseMoved')) hook(courseId, timeslotId, weekType);
}

// --- Ressources affichées, dans l'ordre (proposition_visualiseur_evolutions.md § 5). Les quatre listes
// de filtres restent la seule vérité ; `resourceOrder` ne fait que mémoriser l'ordre dans lequel
// les ressources ont été choisies (clés « type:id »), pour les grilles et colonnes par ressource.
export type ResourceType = 'teacher' | 'division' | 'classroom' | 'non_teaching_staff' | 'student';
export const resourceOrder = ref<string[]>([]);
const RESOURCE_LISTS: Record<ResourceType, typeof selectedTeacherIds> = {
  teacher: selectedTeacherIds,
  division: selectedDivisionIds,
  classroom: selectedClassroomIds,
  non_teaching_staff: selectedNonTeachingStaffIds,
  student: selectedStudentIds,
};
export const resourceKey = (type: string, id: number) => `${type}:${id}`;
function parseResourceKey(key: string): { type: ResourceType; id: number } {
  const [type, id] = key.split(':');
  return { type: type as ResourceType, id: Number(id) };
}
function currentResourceKeys(): string[] {
  return (Object.keys(RESOURCE_LISTS) as ResourceType[]).flatMap(type => RESOURCE_LISTS[type].value.map(id => resourceKey(type, id)));
}
// Une ressource cochée s'ajoute à la fin, une ressource décochée sort de l'ordre.
watch([selectedTeacherIds, selectedDivisionIds, selectedClassroomIds, selectedNonTeachingStaffIds, selectedStudentIds], () => {
  const keys = currentResourceKeys();
  const present = new Set(keys);
  const kept = resourceOrder.value.filter(k => present.has(k));
  const known = new Set(kept);
  resourceOrder.value = [...kept, ...keys.filter(k => !known.has(k))];
});

// Ciblage automatique : les ressources du cours, dans un ordre fixe — classes, enseignants, salles,
// personnels (la classe est la vue qu'on vérifie d'abord). Jamais d'élève : le ciblage les retire.
function applyAutoTarget(course: Course | undefined) {
  selectedStudentIds.value = [];
  const teachersIds = course ? [...(course.teacher_ids || [])] : [];
  const divisionIds = course ? [...(course.division_ids || [])] : [];
  const classroomIds = course ? [...(dataStore.courseClassroomIdsMap[course.id] || [])] : [];
  const staffIds = course ? [...(course.non_teaching_staff_ids || [])] : [];
  selectedTeacherIds.value = teachersIds;
  selectedNonTeachingStaffIds.value = staffIds;
  selectedDivisionIds.value = divisionIds;
  selectedClassroomIds.value = classroomIds;
  resourceOrder.value = [
    ...divisionIds.map(id => resourceKey('division', id)),
    ...teachersIds.map(id => resourceKey('teacher', id)),
    ...classroomIds.map(id => resourceKey('classroom', id)),
    ...staffIds.map(id => resourceKey('non_teaching_staff', id)),
  ];
}

// Choisir une ressource à la main coupe le ciblage automatique (décision du 27 décembre) : sinon, le
// prochain clic sur un cours effacerait ce choix sans prévenir.
function stopAutoTargetForManualChoice() {
  if (!gridStore.autoTarget) return;
  gridStore.autoTarget = false;
  host().notify('info', $gettext('Ciblage auto désactivé : vous avez choisi les ressources à la main.'), {
    action: { label: $gettext('Réactiver'), handler: () => { gridStore.autoTarget = true; } },
  });
}

/** Filtre de ressources changé par l'utilisateur (barre de filtres). */
export function setResourceFilter(type: ResourceType, ids: number[]) {
  stopAutoTargetForManualChoice();
  RESOURCE_LISTS[type].value = ids;
}

/** Remplace une ressource affichée par une autre, à la même place (en-tête de grille, dépôt d'une
 *  ressource de la fiche T sur une grille). */
export function replaceResource(oldKey: string, newKey: string) {
  if (oldKey === newKey) return;
  stopAutoTargetForManualChoice();
  const order = resourceOrder.value.filter(k => k !== newKey);
  const index = order.indexOf(oldKey);
  const old = parseResourceKey(oldKey);
  const next = parseResourceKey(newKey);
  RESOURCE_LISTS[old.type].value = RESOURCE_LISTS[old.type].value.filter(id => id !== old.id);
  if (!RESOURCE_LISTS[next.type].value.includes(next.id)) RESOURCE_LISTS[next.type].value = [...RESOURCE_LISTS[next.type].value, next.id];
  if (index !== -1) order.splice(index, 1, newKey);
  else order.push(newKey);
  resourceOrder.value = order;
}

/** Ajoute une ressource à la fin (tuile « Ajouter une grille »). */
export function addResource(key: string) {
  stopAutoTargetForManualChoice();
  const { type, id } = parseResourceKey(key);
  if (!RESOURCE_LISTS[type].value.includes(id)) RESOURCE_LISTS[type].value = [...RESOURCE_LISTS[type].value, id];
}

/** Retire une ressource affichée (croix d'une grille). */
export function removeResource(key: string) {
  stopAutoTargetForManualChoice();
  const { type, id } = parseResourceKey(key);
  RESOURCE_LISTS[type].value = RESOURCE_LISTS[type].value.filter(x => x !== id);
}

/** Amène une ressource non affichée (au-delà de 4) à la place d'une ressource affichée. */
export function bringResourceTo(hiddenKey: string, visibleKey: string) {
  stopAutoTargetForManualChoice();
  const order = [...resourceOrder.value];
  const from = order.indexOf(hiddenKey);
  const to = order.indexOf(visibleKey);
  if (from === -1 || to === -1) return;
  order[from] = visibleKey;
  order[to] = hiddenKey;
  resourceOrder.value = order;
}

export function toggleCourseSelection(id: number, event?: MouseEvent) {
  const isMulti = !!(event && (event.ctrlKey || event.metaKey));
  gridStore.toggleCourseSelection(id, isMulti);

  // Ciblage automatique : le clic met à jour les filtres sur les ressources du dernier cours cliqué.
  if (gridStore.autoTarget) {
    const targetId = gridStore.selectedCourseIds[gridStore.selectedCourseIds.length - 1];
    applyAutoTarget(targetId !== undefined ? dataStore.courseMap[targetId] : undefined);
  }
}

// Désélection (clic en dehors d'un cours, Échap, voir spec.md « Sélection des Cours » § 6) : même
// effet que désélectionner le dernier cours, ciblage auto compris (il vide alors les filtres).
export function clearCourseSelection() {
  if (gridStore.selectedCourseIds.length === 0) return;
  gridStore.clearCourseSelection();
  if (gridStore.autoTarget) applyAutoTarget(undefined);
}

// Chargement initial des données de la grille EDT — auparavant un seul round-trip bespoke
// (GET /api/timetable, voir architecture.md §15.U), désormais des appels génériques en
// parallèle, partageant le cache queryClient avec le reste de l'app (queryClient.fetchQuery,
// même clé canonique que useGenericCache — voir GenericPivot.vue pour le même motif). courses/
// timeslots/teachers/etc. restent des refs "à plat" mutables (patchs optimistes après solve,
// drag & drop...), remplies une fois ici plutôt que dérivées d'une useQuery() réactive.
//
// timeslots : filtré ?active=true côté serveur (Timeslot.active, hybrid_property SQL, voir
// timeslot.py) — remplace Timeslot.get_active_timeslots() qui faisait la même chose à la main
// dans l'ancien endpoint dédié.
export async function loadData() {
  try {
    // Invalider explicitement avant de (re)fetch : loadData() est appelée dans des contextes où
    // le serveur vient de changer sous nos pieds (fin de résolution détectée via le jeton
    // d'écriture périmé, voir write-token:stale ci-dessous ; resource:mutated d'un wizard).
    // Sans ça, staleTime (60s, voir main.ts) fait servir le cache tel quel par fetchQuery dès
    // qu'une entrée a été peuplée il y a moins d'une minute — ce qui arrive précisément ici si un
    // wizard a déjà dispatché resource:mutated('courses') au LANCEMENT du solve (donc avant la
    // fin réelle) : loadData() rendrait alors silencieusement les données pré-solve, malgré la
    // notification annonçant un rechargement (bug constaté sur "Optimiser l'emploi du temps").
    // Même geste que refreshFkOptionsForResource ci-dessous, généralisé à toutes les clés lues ici.
    await Promise.all([
      host().queryClient.invalidateQueries({ queryKey: genericCacheKey('teachers') }),
      host().queryClient.invalidateQueries({ queryKey: genericCacheKey('classrooms') }),
      host().queryClient.invalidateQueries({ queryKey: genericCacheKey('divisions') }),
      host().queryClient.invalidateQueries({ queryKey: genericCacheKey('non_teaching_staffs') }),
      host().queryClient.invalidateQueries({ queryKey: genericCacheKey('courses') }),
      host().queryClient.invalidateQueries({ queryKey: genericCacheKey('timeslots', { active: true }) }),
      host().queryClient.invalidateQueries({ queryKey: genericCacheKey('course_classroom_requirements') }),
      host().queryClient.invalidateQueries({ queryKey: genericCacheKey('sites') }),
    ]);

    const [teachersRes, classroomsRes, divisionsRes, nonTeachingRes, coursesRes, timeslotsRes, classroomRequirementsRes] = await Promise.all([
      host().queryClient.fetchQuery({ queryKey: genericCacheKey('teachers'), queryFn: () => api.fetchAllGenericItems('teachers') }),
      host().queryClient.fetchQuery({ queryKey: genericCacheKey('classrooms'), queryFn: () => api.fetchAllGenericItems('classrooms') }),
      host().queryClient.fetchQuery({ queryKey: genericCacheKey('divisions'), queryFn: () => api.fetchAllGenericItems('divisions') }),
      host().queryClient.fetchQuery({ queryKey: genericCacheKey('non_teaching_staffs'), queryFn: () => api.fetchAllGenericItems('non_teaching_staffs') }),
      host().queryClient.fetchQuery({ queryKey: genericCacheKey('courses'), queryFn: () => api.fetchAllGenericItems('courses') }),
      host().queryClient.fetchQuery({ queryKey: genericCacheKey('timeslots', { active: true }), queryFn: () => api.fetchAllGenericItems('timeslots', undefined, { active: true }) }),
      // course_classroom_requirements : chargé aux côtés de courses (même cycle de vie — toute
      // résolution qui réécrit l'un réécrit potentiellement l'autre, voir plan salles §1.4/§4) pour
      // résoudre course.classroom_requirement_ids (ids de ligne) en classroom_id réels côté
      // affichage/filtrage grille (dataStore.courseClassroomIdsMap).
      host().queryClient.fetchQuery({ queryKey: genericCacheKey('course_classroom_requirements'), queryFn: () => api.fetchAllGenericItems('course_classroom_requirements') }),
    ]);

    // Remplir le store pour accès O(1)
    dataStore.setCourses(coursesRes.items);
    dataStore.setTimeslots(timeslotsRes.items);
    dataStore.setTeachers(teachersRes.items);
    dataStore.setNonTeachingStaffs(nonTeachingRes.items);
    dataStore.setDivisions(divisionsRes.items);
    dataStore.setClassrooms(classroomsRes.items);
    dataStore.setCourseClassroomRequirements(classroomRequirementsRes.items);
    // Sites distants (spec.md BR-007, lot 5) : nom et couleur du site sur les cartes et dans la
    // Fiche T. Facultatif : sans droit de lecture ou en cas d'erreur, la grille s'affiche sans.
    try {
      const sitesRes = await host().queryClient.fetchQuery({ queryKey: genericCacheKey('sites'), queryFn: () => api.fetchAllGenericItems('sites') });
      dataStore.setSites(sitesRes.items);
    } catch {
      dataStore.setSites([]);
    }

    courses.value = coursesRes.items;
    timeslots.value = timeslotsRes.items;
    teachers.value = teachersRes.items;
    nonTeachingStaffs.value = nonTeachingRes.items;
    divisions.value = divisionsRes.items;
    classrooms.value = classroomsRes.items;

    ownTeacherId = await resolveOwnTeacherId();
    await loadStudents();
    updateDefaultSelection();

    try {
      scoreData.value = await fetchModuleScore();
    } catch (e) {
      console.error("Score could not be fetched", e);
    }
  } catch (err: any) {
    host().notify('error', err.message || $gettext('Impossible de charger les données'));
  }
}


// --- Filtre « Élèves » (proposition_visualiseur_evolutions.md § 4 ; spec.md, « Filtre par élève »).

// Liste des élèves, groupée par classe dans le sélecteur ; sans droit de lecture, pas de sélecteur.
async function loadStudents() {
  try {
    const access = await fetchResourceAccess('students');
    if (!access.read) { students.value = []; return; }
    await host().queryClient.invalidateQueries({ queryKey: genericCacheKey('students') });
    const res = await host().queryClient.fetchQuery({ queryKey: genericCacheKey('students'), queryFn: () => api.fetchAllGenericItems('students') });
    const divisionById = new Map(divisions.value.map(d => [d.id, d]));
    students.value = res.items.map((st: any) => {
      const division = divisionById.get(st.division_id) as any;
      return {
        id: st.id,
        label: st.display_name || `${st.last_name || ''} ${st.first_name || ''}`.trim(),
        division: division?.display_name || $gettext('Sans classe'),
        school_id: division?.school_id ?? null,
      };
    }).sort((a: any, b: any) => a.division.localeCompare(b.division, undefined, { numeric: true }) || a.label.localeCompare(b.label));
  } catch {
    students.value = [];
  }
}

// Emploi du temps effectif de chaque élève choisi, recalculé par le serveur à chaque changement
// d'un cours (déplacement, durée, semaine…) : même calcul et même mise en forme que l'impression.
export const studentTimetables = ref<Record<number, api.StudentTimetable>>({});
let studentFetchToken = 0;
async function refreshStudentTimetables() {
  const ids = [...selectedStudentIds.value];
  const token = ++studentFetchToken;
  if (ids.length === 0) { studentTimetables.value = {}; return; }
  try {
    const results = await Promise.all(ids.map(id => api.fetchStudentTimetable(id)));
    if (token !== studentFetchToken) return;
    studentTimetables.value = Object.fromEntries(results.map(r => [r.student.id, r]));
  } catch (err: any) {
    if (token === studentFetchToken) host().notify('error', err.message || $gettext('Impossible de charger l\'emploi du temps de l\'élève.'));
  }
}
// Signature des cours : ce qui change l'emploi du temps d'un élève.
const coursesSignature = computed(() => courses.value
  .map(c => `${c.id}:${c.timeslot_id}:${c.duration_minutes}:${c.week_type}`).join('|'));
watch([selectedStudentIds, coursesSignature], () => { refreshStudentTimetables(); });

/** Morceaux des élèves choisis, prêts pour la grille : copie du cours, heure et durée du morceau. */
export const studentCourses = computed<Course[]>(() => {
  const byId = new Map(courses.value.map(c => [c.id, c]));
  return selectedStudentIds.value.flatMap(studentId => (studentTimetables.value[studentId]?.fragments || []).flatMap(f => {
    const course = byId.get(f.course_id);
    if (!course) return [];
    return [{
      ...course,
      timeslot_id: f.timeslot_id,
      duration_minutes: f.duration_minutes,
      week_type: f.week_type,
      student_piece: { student_id: studentId, key: `${studentId}-${f.course_id}-${f.timeslot_id}-${f.week_type}`, partial: f.partial },
    }];
  }));
});

// « Mon emploi du temps » (spec.md, « Tablette et téléphone ») : un compte rattaché à un enseignant
// ouvre le visualiseur sur cet enseignant, sur tout appareil ; sinon, la première classe.
let ownTeacherId: number | null = null;
async function resolveOwnTeacherId(): Promise<number | null> {
  try {
    const me = await api.fetchWhoAmICached();
    return teachers.value.find((t) => t.user_id === me.id)?.id ?? null;
  } catch {
    return null;
  }
}

export function updateDefaultSelection() {
  if (selectedDivisionIds.value.length === 0 && selectedTeacherIds.value.length === 0 && selectedClassroomIds.value.length === 0 && selectedNonTeachingStaffIds.value.length === 0 && selectedStudentIds.value.length === 0) {
    if (ownTeacherId !== null && teachers.value.some((t) => t.id === ownTeacherId)) {
      selectedTeacherIds.value = [ownTeacherId];
    } else if (divisions.value.length > 0) {
      selectedDivisionIds.value = [divisions.value[0].id];
    }
  }
}

// Actualisation centralisée du score, après une modification à la main : le module qui fournit le
// score décrit son évolution (règle enfreinte, amélioration) ; sinon, simple confirmation.
export async function refreshScoreAndNotify(oldScore: TimetableScore | null, actionName: string = $gettext('Modification appliquée'), undo?: UndoEntry) {
  try {
    const newScore = await fetchModuleScore();
    scoreData.value = newScore;

    const [describe] = getModuleHooks('scoreChangeNotification');
    const notification = oldScore && newScore && describe ? describe(oldScore, newScore) : null;
    if (notification) {
      notifyWithUndo(notification.type, notification.message, undo);
    } else {
      notifyWithUndo('success', actionName, undo);
    }
  } catch (e) {
    console.error("Score could not be fetched", e);
    notifyWithUndo('success', actionName, undo);
  }
}

// --- « Annuler » un geste sur la grille (proposition_visualiseur_evolutions.md § 11 ; spec.md,
// « Annuler un geste sur la grille ») : la notification du geste offre « Annuler », et Ctrl+Z annule
// le dernier. Avant le geste, on note la place des cours touchés (créneau, semaine, durée) ;
// annuler les y remet en une transaction (POST /courses/restore-places). Une duplication ou une
// création s'annule en supprimant le cours créé.

export interface UndoEntry {
  run: () => Promise<void>;
  // Message une fois le geste annulé : quel geste, et où sont revenus les cours.
  message: string;
  // Notification qui offre « Annuler » : fermée dès que le geste est annulé, par elle ou par Ctrl+Z.
  notificationId?: number;
}

/** Dernier geste annulable (Ctrl+Z) ; remplacé par le suivant, vidé une fois annulé. */
export const lastUndo = ref<UndoEntry | null>(null);

/** Notification d'un geste, avec « Annuler » quand le geste s'annule. */
function notifyWithUndo(type: Parameters<AppHost['notify']>[0], message: string, undo?: UndoEntry) {
  if (!undo) {
    host().notify(type, message);
    return;
  }
  lastUndo.value = undo;
  const id = host().notify(type, message, { action: { label: $gettext('Annuler'), handler: () => { undoLast(undo); } } });
  if (typeof id === 'number') undo.notificationId = id;
}

// Place d'un cours avant le geste, avec son nom pour le message d'annulation.
type NotedPlace = api.CoursePlace & { label: string };

/** Place actuelle des cours (pour la leur rendre). */
function snapshotPlaces(ids: number[]): NotedPlace[] {
  return ids.flatMap(id => {
    const course = courses.value.find(c => c.id === id);
    return course ? [{ id, timeslot_id: course.timeslot_id, week_type: course.week_type, duration_minutes: course.duration_minutes, label: courseLabel(id) }] : [];
  });
}

// Nom d'un cours dans un message (« Histoire-Géographie - 6A - Teacher_19 »).
function courseLabel(id: number): string {
  const course = courses.value.find(c => c.id === id) as any;
  return course?.display_name || subjectsList.value.find((s: any) => s.id === course?.subject_id)?.name || $gettext('le cours');
}

// Où un cours revient : « « Hist-Géo » revient lundi 10h00 – 11h00, semaine A », ou dans le volet.
function describePlace(place: NotedPlace): string {
  const name = place.label;
  const ts = place.timeslot_id !== null ? timeslots.value.find(t => t.id === place.timeslot_id) : undefined;
  if (!ts) return $gettext('« %{name} » retourne dans les cours à placer', { name });
  const start = ts.minutes_from_midnight;
  const slot = `${dayNameInSentence(ts.day_of_week)} ${formatTime(start, { padHour: false })} – ${formatTime(start + place.duration_minutes, { padHour: false })}`;
  return place.week_type === 'A' || place.week_type === 'B'
    ? $gettext('« %{name} » revient %{slot}, semaine %{week}', { name, slot, week: place.week_type })
    : $gettext('« %{name} » revient %{slot}', { name, slot });
}

function describePlaces(places: NotedPlace[]): string {
  const shown = places.slice(0, 3).map(describePlace);
  const more = places.length - shown.length;
  if (more > 0) shown.push($ngettext('et %{count} autre cours', 'et %{count} autres cours', more, { count: more }));
  return shown.join(' ; ');
}

// Gestes qui rendent une place, et le début de leur message d'annulation.
type PlaceGesture = 'move' | 'unassign' | 'resize' | 'swapWeeks' | 'swap' | 'displace';
function placeGestureMessage(gesture: PlaceGesture, details: string): string {
  switch (gesture) {
    case 'move': return $gettext('Déplacement annulé : %{details}.', { details });
    case 'unassign': return $gettext('Retrait annulé : %{details}.', { details });
    case 'resize': return $gettext('Changement de durée annulé : %{details}.', { details });
    case 'swapWeeks': return $gettext('Inversion des semaines annulée : %{details}.', { details });
    case 'swap': return $gettext('Échange annulé : %{details}.', { details });
    case 'displace': return $gettext('Placement annulé : %{details}.', { details });
  }
}

function restorePlacesUndo(places: NotedPlace[], gesture: PlaceGesture): UndoEntry {
  return {
    message: placeGestureMessage(gesture, describePlaces(places)),
    run: async () => {
      const response = await api.restoreCoursePlaces(places.map(({ label: _label, ...place }) => place));
      applyServerCourses(response.courses);
    },
  };
}

function deleteCreatedUndo(ids: number[], gesture: 'duplicate' | 'create'): UndoEntry {
  const name = courseLabel(ids[0]);
  return {
    message: gesture === 'create'
      ? $gettext('Création annulée : « %{name} » a été supprimé.', { name })
      : $ngettext('Duplication annulée : la copie de « %{name} » a été supprimée.', 'Duplication annulée : les %{count} copies ont été supprimées.', ids.length, { name, count: ids.length }),
    run: async () => {
      await api.deleteGenericItems('courses', ids);
      gridStore.clearCourseSelection();
      await host().invalidateResource('courses');
      await loadData();
    },
  };
}

/** Annule un geste (bouton de la notification) ou le dernier (Ctrl+Z, sans argument). */
export async function undoLast(entry: UndoEntry | null = lastUndo.value) {
  if (!entry) return;
  if (lastUndo.value === entry) lastUndo.value = null;
  // Par Ctrl+Z, la notification du geste resterait affichée avec un « Annuler » sans objet.
  if (entry.notificationId !== undefined) host().dismissNotification(entry.notificationId);
  const oldScore = scoreData.value ? { ...scoreData.value } : null;
  try {
    await entry.run();
    // Le message dit ce qui a été défait ; une règle de nouveau enfreinte (score) s'y ajoute.
    let type: Parameters<AppHost['notify']>[0] = 'success';
    let message = entry.message;
    try {
      const newScore = await fetchModuleScore();
      scoreData.value = newScore;
      const [describe] = getModuleHooks('scoreChangeNotification');
      const scoreNote = oldScore && newScore && describe ? describe(oldScore, newScore) : null;
      if (scoreNote && scoreNote.type === 'error') {
        type = scoreNote.type;
        message = `${message} ${scoreNote.message}`;
      }
    } catch (e) {
      console.error("Score could not be fetched", e);
    }
    host().notify(type, message);
  } catch (err: any) {
    host().notify('error', $gettext('Impossible d\'annuler : %{reason}', { reason: err.message || $gettext('la grille a changé depuis.') }));
  }
}

// Actions de planification
export async function onMoveCourse(courseId: number, timeslotId: number, weekType?: 'A' | 'B', undo?: UndoEntry) {
  const previousCoursesState = JSON.parse(JSON.stringify(courses.value));
  const before = snapshotPlaces([courseId]);
  const oldScore = scoreData.value ? { ...scoreData.value } : null;

  const courseIndex = courses.value.findIndex(c => c.id === courseId);
  const courseObj = courseIndex !== -1 ? courses.value[courseIndex] : null;

  if (courseIndex !== -1) {
    courses.value[courseIndex].timeslot_id = timeslotId;
    if (weekType) {
      courses.value[courseIndex].week_type = weekType;
    }
  }

  try {
    const response = await api.updateCourse(courseId, timeslotId, undefined, weekType);
    
    // Mettre à jour tous les cours impactés (le parent + les enfants)
    if (response.courses) {
      response.courses.forEach(updatedCourse => {
        const idx = courses.value.findIndex(c => c.id === updatedCourse.id);
        if (idx !== -1) {
          courses.value[idx] = updatedCourse;
        }
        notifyCourseMoved(updatedCourse.id, updatedCourse.timeslot_id, updatedCourse.week_type);
      });
    }
    await refreshScoreAndNotify(oldScore, $gettext('Le cours a été planifié avec succès.'), undo ?? restorePlacesUndo(before, 'move'));
    
    // Alerte en cas de placement sur un créneau indisponible (Rouge / Unsuited) - T025b
    if (courseObj) {
      try {
        // fetchAllGenericItems plutôt qu'un limit=1000 codé en dur : au-delà du seuil, les
        // préférences excédentaires étaient perdues sans erreur — donc une préférence « Rouge »
        // pouvait ne jamais déclencher l'alerte ci-dessous, silencieusement. La fonction pagine
        // jusqu'à tout avoir (voir services/api.ts).
        const prefResData = await api.fetchAllGenericItems('resource_preferences', undefined, { timeslot_id: timeslotId });
        const prefRes = prefResData.items || [];
        const unsuitedPref = prefRes.find((p: any) => 
          p.preference_level === 'Unsuited' && (
            (p.resource_type === 'Teacher' && courseObj.teacher_ids && courseObj.teacher_ids.includes(p.resource_id)) ||
            (p.resource_type === 'Classroom' && (dataStore.courseClassroomIdsMap[courseObj.id] || []).includes(p.resource_id)) ||
            (p.resource_type === 'Division' && courseObj.division_ids && courseObj.division_ids.includes(p.resource_id))
          )
        );
        if (unsuitedPref) {
          host().notify('error', $gettext('Alerte : Créneau verrouillé ou indisponible (Rouge) pour cette ressource !'));
        }
      } catch (e) {
        console.warn("Could not check preferences", e);
      }
    }
  } catch (err: any) {
    courses.value = previousCoursesState;
    // Chevauchement strict : la fenêtre de conflit liste les cours qui gênent et propose de les
    // retirer (PlacementConflictDialog.vue) ; toute autre erreur reste une notification.
    if (err instanceof api.PlacementConflictError) {
      pendingConflict.value = { courseId, timeslotId, weekType, conflicts: err.conflicts };
      return;
    }
    host().notify('error', err.message || $gettext('Créneau horaire ou salle indisponible.'));
  }
}

// --- Fenêtre de conflit au dépôt (specs/proposition_visualiseur_evolutions.md § 3 ; spec.md,
// « Déposer un cours sur un créneau occupé »).

export interface PendingConflict {
  courseId: number;
  timeslotId: number;
  weekType?: 'A' | 'B';
  // Changement de durée à la souris (bords haut et bas) : la nouvelle durée, placée avec le cours.
  durationMinutes?: number;
  conflicts: api.PlacementConflict[];
}

/** Dépôt refusé pour chevauchement, en attente de la décision de l'utilisateur. */
export const pendingConflict = ref<PendingConflict | null>(null);

function applyServerCourses(updated: Course[]) {
  for (const course of updated) {
    const idx = courses.value.findIndex(c => c.id === course.id);
    if (idx !== -1) courses.value[idx] = course;
    notifyCourseMoved(course.id, course.timeslot_id, course.week_type);
  }
}

export function cancelConflict() {
  pendingConflict.value = null;
}

/** « Retirer N cours et placer » : une seule transaction côté serveur ; puis, si demandé, placement
 *  automatique des seuls cours retirés, en gel strict — le cours qu'on vient de poser ne bouge pas. */
export async function resolveConflictByDisplacing(replaceAutomatically: boolean) {
  const pending = pendingConflict.value;
  if (!pending) return;
  const oldScore = scoreData.value ? { ...scoreData.value } : null;
  const displaceIds = pending.conflicts.map(c => c.course_id);
  const before = snapshotPlaces([pending.courseId, ...displaceIds]);
  try {
    const response = await api.placeCourseDisplacing(pending.courseId, pending.timeslotId, displaceIds, pending.weekType, pending.durationMinutes);
    pendingConflict.value = null;
    applyServerCourses(response.courses);
    await refreshScoreAndNotify(oldScore, $ngettext(
      'Cours placé ; %{count} cours retiré de la grille.',
      'Cours placé ; %{count} cours retirés de la grille.',
      displaceIds.length, { count: displaceIds.length }), restorePlacesUndo(before, 'displace'));
    const [place] = getModuleHooks('placeCourses');
    if (replaceAutomatically && place) await place(displaceIds, { origin: 'conflict', silent: true, softFreeze: false });
  } catch (err: any) {
    if (err instanceof api.PlacementConflictError) {
      pendingConflict.value = { ...pending, conflicts: err.conflicts };
      return;
    }
    pendingConflict.value = null;
    host().notify('error', err.message || $gettext('Impossible de retirer les cours gênants.'));
  }
}

/** « Échanger les deux cours » : un seul cours gêne ; il prend l'ancienne place du cours déposé. */
export async function resolveConflictBySwap() {
  const pending = pendingConflict.value;
  if (!pending || pending.conflicts.length !== 1) return;
  const oldScore = scoreData.value ? { ...scoreData.value } : null;
  const before = snapshotPlaces([pending.courseId, pending.conflicts[0].course_id]);
  try {
    const response = await api.swapCourses(pending.courseId, pending.conflicts[0].course_id, pending.timeslotId, pending.weekType);
    pendingConflict.value = null;
    applyServerCourses(response.courses);
    await refreshScoreAndNotify(oldScore, $gettext('Les deux cours ont été échangés.'), restorePlacesUndo(before, 'swap'));
  } catch (err: any) {
    pendingConflict.value = null;
    host().notify('error', err.message || $gettext('Impossible d\'échanger les deux cours.'));
  }
}

/** Durée changée à la souris (proposition § 8) : bord bas, la fin bouge ; bord haut, le début bouge
 *  et le créneau avec. Un chevauchement ouvre la fenêtre de conflit, avec la nouvelle durée. */
export async function onResizeCourse(courseId: number, edge: 'top' | 'bottom', deltaMinutes: number) {
  const course = courses.value.find(c => c.id === courseId);
  const ts = course?.timeslot_id ? timeslots.value.find(t => t.id === course.timeslot_id) : undefined;
  if (!course || !ts || !deltaMinutes) return;
  const duration = (course.duration_minutes || 0) + (edge === 'bottom' ? deltaMinutes : -deltaMinutes);
  if (duration <= 0) return;
  let timeslotId: number | undefined;
  if (edge === 'top') {
    const start = ts.minutes_from_midnight + deltaMinutes;
    const target = timeslots.value.find(t => t.day_of_week === ts.day_of_week && t.minutes_from_midnight === start);
    if (!target) {
      host().notify('error', $gettext('Le cours ne peut pas commencer à cette heure : aucun créneau de la grille.'));
      return;
    }
    timeslotId = target.id;
  }
  const oldScore = scoreData.value ? { ...scoreData.value } : null;
  const before = snapshotPlaces([courseId]);
  try {
    const response = await api.resizeCourse(courseId, duration, timeslotId);
    applyServerCourses(response.courses);
    await refreshScoreAndNotify(oldScore, $gettext('La durée du cours a été modifiée.'), restorePlacesUndo(before, 'resize'));
  } catch (err: any) {
    if (err instanceof api.PlacementConflictError) {
      pendingConflict.value = { courseId, timeslotId: timeslotId ?? ts.id, durationMinutes: duration, conflicts: err.conflicts };
      return;
    }
    host().notify('error', err.message || $gettext('Impossible de changer la durée du cours.'));
  }
}

// --- Créer un cours en dessinant une plage (proposition § 6 ; spec.md, « Créer un cours en dessinant »).

export interface PendingCreation {
  timeslotId: number;
  durationMinutes: number;
  // Valeurs proposées, sans deviner : ressource de la grille où l'on dessine, ou la seule classe
  // (le seul enseignant) filtrée ; semaine affichée si une seule l'est.
  defaults: { subject_id: number | null; division_ids: number[]; teacher_ids: number[]; week_type: 'W' | 'A' | 'B' };
}

export const pendingCreation = ref<PendingCreation | null>(null);

export function startCourseCreation(payload: { timeslotId: number; durationMinutes: number; resource?: { type: string; id: number } }) {
  const res = payload.resource;
  const division_ids = res?.type === 'division' ? [res.id] : (selectedDivisionIds.value.length === 1 ? [...selectedDivisionIds.value] : []);
  const teacher_ids = res?.type === 'teacher' ? [res.id] : (selectedTeacherIds.value.length === 1 ? [...selectedTeacherIds.value] : []);
  pendingCreation.value = {
    timeslotId: payload.timeslotId,
    durationMinutes: payload.durationMinutes,
    defaults: { subject_id: null, division_ids, teacher_ids, week_type: weekType.value },
  };
}

export function cancelCourseCreation() {
  pendingCreation.value = null;
}

// Établissement du nouveau cours : celui de sa classe ou de son enseignant, sinon celui du filtre,
// sinon le seul de la base. Ambigu (cité scolaire, filtre « Tous », sans classe ni enseignant) : null.
function creationSchoolId(values: PendingCreation['defaults']): number | null {
  const division = divisions.value.find(d => values.division_ids.includes(d.id)) as any;
  if (division?.school_id) return division.school_id;
  const teacher = teachers.value.find(t => values.teacher_ids.includes(t.id)) as any;
  if (teacher?.school_id) return teacher.school_id;
  if (schoolId.value !== null) return schoolId.value;
  const schools = host().schools.value || [];
  return schools.length === 1 ? schools[0].id : null;
}

/** « Créer et placer » : le cours est créé non placé, puis placé comme par un glisser-déposer —
 *  un chevauchement ouvre la fenêtre de conflit, et le cours attend dans le volet si on renonce. */
export async function createAndPlaceCourse(values: PendingCreation['defaults']) {
  const pending = pendingCreation.value;
  if (!pending) return;
  const school = creationSchoolId(values);
  if (school === null) {
    host().notify('error', $gettext('Choisissez une classe ou un enseignant : ils disent à quel établissement appartient le cours.'));
    return;
  }
  try {
    const created = await api.createGenericItem('courses', {
      subject_id: values.subject_id, division_ids: values.division_ids, teacher_ids: values.teacher_ids,
      week_type: values.week_type, duration_minutes: pending.durationMinutes, school_id: school,
    });
    pendingCreation.value = null;
    await host().invalidateResource('courses');
    await loadData();
    // Annuler la création supprime le cours (son placement avec lui).
    await onMoveCourse(created.id, pending.timeslotId, undefined, deleteCreatedUndo([created.id], 'create'));
  } catch (err: any) {
    host().notify('error', err.message || $gettext('Impossible de créer le cours.'));
  }
}

/** « Plus d'options… » : la fiche complète du cours, en fenêtre, avec ces valeurs et la plage. */
export async function openFullCourseCreation(values: PendingCreation['defaults']) {
  const pending = pendingCreation.value;
  if (!pending) return;
  pendingCreation.value = null;
  await host().openRecordForm('courses', {
    defaults: { ...values, duration_minutes: pending.durationMinutes, timeslot_id: pending.timeslotId, school_id: creationSchoolId(values) },
  });
}

/** « Inverser A et B » (proposition § 7 bis) : une seule transaction côté serveur. */
export async function swapCourseWeeks(courseIds: number[]) {
  const oldScore = scoreData.value ? { ...scoreData.value } : null;
  const before = snapshotPlaces(courseIds);
  try {
    const response = await api.swapCourseWeeks(courseIds);
    applyServerCourses(response.courses);
    await refreshScoreAndNotify(oldScore, $gettext('Les semaines A et B ont été inversées.'), restorePlacesUndo(before, 'swapWeeks'));
  } catch (err: any) {
    host().notify('error', err.message || $gettext('Impossible d\'inverser les semaines.'));
  }
}

export async function onUnassignCourse(courseId: number) {
  const previousCoursesState = JSON.parse(JSON.stringify(courses.value));
  const before = snapshotPlaces([courseId]);
  const courseIndex = courses.value.findIndex(c => c.id === courseId);
  if (courseIndex !== -1) {
    courses.value[courseIndex].timeslot_id = null;
  }

  try {
    const response = await api.updateCourse(courseId, null);
    
    if (response.courses) {
      response.courses.forEach(updatedCourse => {
        const idx = courses.value.findIndex(c => c.id === updatedCourse.id);
        if (idx !== -1) {
          courses.value[idx] = updatedCourse;
        }
        notifyCourseMoved(updatedCourse.id, updatedCourse.timeslot_id, updatedCourse.week_type);
      });
    }
    notifyWithUndo('success', $gettext('Le cours a été retiré de la grille.'), restorePlacesUndo(before, 'unassign'));
  } catch (err: any) {
    courses.value = previousCoursesState;
    host().notify('error', err.message || $gettext('Impossible de retirer le cours.'));
  }
}

// La Fiche T (CoursePopin) appelle elle-même l'API générique pour éditer une ressource d'un cours
// et attend en retour l'objet cours complet renvoyé par le serveur (pas seulement le champ
// modifié) : une modification peut en cascader d'autres (ex: cascade Group<->ClassPart,
// recalcul de decomposition_status/underventilated_resource_ids). Remplacer l'entrée dans
// `courses` ici propage la mise à jour par réactivité à la grille, la Sidebar et la Fiche T
// elle-même, sans rechargement complet (même principe que onUnassignCourse/onTogglePinCourse).
export function onCoursePopinCourseUpdated(updatedCourse: Course) {
  const idx = courses.value.findIndex(c => c.id === updatedCourse.id);
  if (idx !== -1) {
    courses.value[idx] = updatedCourse;
  }
  host().invalidateResource('courses');
}

export async function onTogglePinCourse(courseId: number) {
  const previousCoursesState = JSON.parse(JSON.stringify(courses.value));
  const oldScore = scoreData.value ? { ...scoreData.value } : null;
  const courseIndex = courses.value.findIndex(c => c.id === courseId);
  if (courseIndex === -1) return;

  const currentPinState = courses.value[courseIndex].is_pinned;
  const newPinState = !currentPinState;

  courses.value[courseIndex].is_pinned = newPinState;

  try {
    const course = courses.value[courseIndex];
    const response = await api.updateCourse(courseId, course.timeslot_id, newPinState);
    
    if (response.courses) {
      response.courses.forEach(updatedCourse => {
        const idx = courses.value.findIndex(c => c.id === updatedCourse.id);
        if (idx !== -1) {
          courses.value[idx] = updatedCourse;
        }
      });
    }
    await refreshScoreAndNotify(oldScore, newPinState ? $gettext('Le cours a été verrouillé.') : $gettext('Le cours a été déverrouillé.'));
  } catch (err: any) {
    courses.value = previousCoursesState;
    host().notify('error', err.message || $gettext('Impossible de modifier le verrouillage du cours.'));
  }
}

// --- Actions de la Fiche T et du volet des cours à placer (specs/proposition_visualiseur_evolutions.md,
// § 1 et § 2 ; spec.md, US 3).

// Écran de la liste des cours (ui.json du module) : « Ouvrir la fiche » dans un nouvel onglet y
// ouvre le cours par l'URL profonde `?id=` (services/urlState.ts).
const COURSE_LIST_PATH = '/timetable_root/courses_setting/courses_list_tab';

/** Fiche complète du cours : en fenêtre par-dessus la grille (filtres conservés), ou dans un nouvel
 *  onglet sur la liste des cours. L'enregistrement en fenêtre recharge la grille de lui-même
 *  (événement `resource:mutated`, branchement `resourceMutated`). */
export async function openCourseForm(courseId: number, inNewTab = false) {
  if (inNewTab) {
    window.open(`${COURSE_LIST_PATH}?id=${courseId}`, '_blank', 'noopener');
    return;
  }
  // La fiche T se ferme : la fiche complète prend le relais (et passerait sinon par-dessus elle).
  clearCourseSelection();
  await host().openRecordForm('courses', { id: courseId });
}

/** Duplique les cours (duplication générique, architecture.md § 15.AM) : les copies n'ont ni
 *  créneau ni verrou ; elles arrivent dans le volet des cours à placer, sélectionnées, pour que
 *  l'aide au placement montre aussitôt où les poser. */
export async function duplicateCourses(ids: number[]) {
  if (!ids.length) return;
  try {
    const copies = await api.copyGenericItems('courses', ids);
    await host().invalidateResource('courses');
    await loadData();
    gridStore.clearCourseSelection();
    copies.forEach((copy: any, index: number) => gridStore.toggleCourseSelection(copy.id, index > 0));
    notifyWithUndo('success', $ngettext(
      'Cours dupliqué : la copie attend dans les cours à placer.',
      '%{count} cours dupliqués : les copies attendent dans les cours à placer.',
      copies.length, { count: copies.length }), deleteCreatedUndo(copies.map((copy: any) => copy.id), 'duplicate'));
  } catch (err: any) {
    host().notify('error', err.message || $gettext('Impossible de dupliquer le cours.'));
  }
}

/** Supprime les cours par le parcours des listes (impact, confirmation, suppression). */
export async function deleteCourses(ids: number[]) {
  const items = courses.value.filter(c => ids.includes(c.id));
  if (!items.length) return;
  const deleted = await host().deleteRecords('courses', items as any[]);
  if (deleted) gridStore.clearCourseSelection();
}

/** Cours posé lâché sur le volet des cours à placer (proposition § 9) : retiré de la grille comme
 *  par le bouton, puis sélectionné seul, pour que l'aide au placement montre où le reposer. */
export async function unassignToPanel(courseId: number) {
  await onUnassignCourse(courseId);
  const course = courses.value.find(c => c.id === courseId);
  if (!course || course.timeslot_id !== null) return; // retrait refusé (erreur déjà notifiée)
  gridStore.clearCourseSelection();
  gridStore.toggleCourseSelection(courseId, false);
}

/** Placement automatique fourni par un module (timetable_solver) ; sans lui, rien n'est proposé. */
export function placementAvailable(): boolean {
  return getModuleHooks('placeCourses').length > 0;
}

export async function placeCourses(ids: number[], origin: 'unplaced_panel' | 'selection') {
  const [place] = getModuleHooks('placeCourses');
  if (!place || !ids.length) return;
  await place(ids, { origin });
}

export async function onReset() {
  host().loading.value = true;
  const oldScore = scoreData.value ? { ...scoreData.value } : null;
  try {
    await api.resetTimetable();
    courses.value.forEach(c => {
      c.timeslot_id = null;
      // Pas de c.classroom_requirement_ids = [] ici : POST /reset (endpoints.py) ne touche que
      // timeslot_id/is_pinned, jamais les exigences de salle (voir plan salles §4) — les 2
      // domaines sont indépendants depuis la séparation COURSE_PLACEMENT/CLASSROOM_ASSIGNMENT.
    });
    await refreshScoreAndNotify(oldScore, $gettext('Tous les cours ont été retirés de la grille.'));
  } catch (err: any) {
    host().notify('error', err.message || $gettext('Erreur lors de la réinitialisation'));
  } finally {
    host().loading.value = false;
  }
}

// Impact de la suppression d'une ressource sur les cours placés (simulation côté serveur, route
// /api/timetable/structures/*) : demandé par l'application avant de confirmer une suppression.
const modelToResourceType: Record<string, string> = {
  teachers: 'Teacher',
  non_teaching_staffs: 'NonTeachingStaff',
  classrooms: 'Classroom',
  divisions: 'Division',
  schools: 'School',
  resource_constraints: 'ResourceConstraint',
  subject_to_subject_constraints: 'SubjectToSubjectConstraint',
  courses: 'Course',
};

async function deleteImpact(resourceKey: string, id: number): Promise<DeleteImpact | null> {
  const resourceType = modelToResourceType[resourceKey];
  if (!resourceType) return null;
  try {
    const sim = await api.simulateChange("DELETE_RESOURCE", resourceType, id);
    if (sim.impacted_sessions_count > 0) {
      return {
        count: sim.impacted_sessions_count,
        sessions: sim.impacted_sessions,
        apply: async () => {
          await api.applyChange("DELETE_RESOURCE", resourceType, id);
        },
      };
    }
  } catch (err: any) {
    console.error("Simulation error", err);
  }
  return null;
}

// Options des champs horaires des formulaires génériques : heures de début de la vraie grille de
// l'école.
function formTimeOptions() {
  const timeSet = new Set<string>();
  timeslots.value.forEach((ts: any) => {
    const hour = getTimeslotHour(ts);
    if (hour !== undefined && hour !== null) {
      // Format start time (e.g. 8.5 -> "08:30")
      const h = Math.floor(hour);
      const m = Math.round((hour - h) * 60);
      const timeStr = `${h.toString().padStart(2, '0')}:${m.toString().padStart(2, '0')}`;
      timeSet.add(timeStr);

      // Format approximate end time (+1h par défaut) pour avoir des options de fin de journée cohérentes
      const h2 = Math.floor(hour + 1);
      const m2 = Math.round(((hour + 1) - h2) * 60);
      const endStr = `${h2.toString().padStart(2, '0')}:${m2.toString().padStart(2, '0')}`;
      timeSet.add(endStr);
    }
  });
  const timeOptions = Array.from(timeSet).sort().map(val => ({
    value: val,
    label: formatTime(timeInputValueToMinutes(val)),
  }));

  // Si aucune grille n'est encore générée, on met une option d'avertissement
  if (timeOptions.length === 0) {
    timeOptions.push({
      value: '',
      label: $gettext('Veuillez d\'abord générer la grille des créneaux (Paramètres > Périodes)')
    });
  }
  return timeOptions;
}

export function setupTimetable(_appHost: AppHost): AppHooks {
  dataStore = useDataStore();
  gridStore = useGridStore();

  // Semaines et période mémorisées (voir stores/grid.ts) ; une période disparue de la base est
  // oubliée dès que la liste des périodes est chargée (watch de periodsList ci-dessous).
  const saved = readGridPreferences();
  if (['W', 'A', 'B'].includes(saved.weekType)) weekType.value = saved.weekType;
  if (typeof saved.periodTypeId === 'number') periodTypeId.value = saved.periodTypeId;
  if (Array.isArray(saved.periodIds)) periodIds.value = saved.periodIds.filter((id: unknown) => typeof id === 'number');
  watch([weekType, periodTypeId, periodIds], () => {
    writeGridPreferences({ weekType: weekType.value, periodTypeId: periodTypeId.value, periodIds: periodIds.value });
  }, { deep: true });
  watch(periodsList, (periods) => {
    if (!periods.length || periodTypeId.value === null) return;
    const ofType = periods.filter((p: any) => p.period_type_id === periodTypeId.value).map((p: any) => p.id);
    if (ofType.length === 0) {
      periodTypeId.value = null;
      periodIds.value = [];
      return;
    }
    const kept = periodIds.value.filter(id => ofType.includes(id));
    periodIds.value = kept.length ? kept : ofType;
  });

  watch(schoolId, () => {
    selectedTeacherIds.value = [];
    selectedNonTeachingStaffIds.value = [];
    selectedDivisionIds.value = [];
    selectedClassroomIds.value = [];
    selectedStudentIds.value = [];
  });

  watch(() => gridStore.autoTarget, (newVal) => {
    if (newVal && gridStore.selectedCourseIds.length > 0) {
      // Si activé, on applique immédiatement les filtres du cours actuellement sélectionné
      const id = gridStore.selectedCourseIds[gridStore.selectedCourseIds.length - 1];
      const course = dataStore.courseMap[id];
      if (course) applyAutoTarget(course);
    }
  });

  return {
    reloadData: loadData,
    // Ressources qui alimentent la grille : rechargée quand l'une d'elles est modifiée.
    resourceMutated: (resource: string) => {
      if (['teachers', 'classrooms', 'divisions', 'courses', 'groups'].includes(resource)) loadData();
    },
    // La Fiche T (CoursePopin) reste affichée tant que selectedCourseIds n'est pas vide, sans
    // rapport avec le panel actif : la vider garantit qu'elle disparaît dès qu'on quitte le
    // Visualiseur, plutôt que de rester affichée avec une sélection obsolète derrière un autre menu.
    leafChanged: () => gridStore.clearCourseSelection(),
    deleteImpact,
    formTimeOptions,
  };
}
