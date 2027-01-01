// Emploi du temps (module frontend timetable_base, voir modules/registry.ts) : données de la grille
// (cours, créneaux, ressources), filtres et sélection, placement à la main (déplacer, retirer,
// verrouiller, réinitialiser) et score. Repris d'App.vue (specs/archive/plan_modularite.md, lot 8) sans changement
// de comportement : l'application ne connaît plus l'emploi du temps, elle appelle les branchements
// renvoyés par `setupTimetable` (rechargement, ressource modifiée, impact d'une suppression…).
import { computed, ref, toRaw, watch } from 'vue';
import type { AppHooks, AppHost, ModuleReloadOptions, TimetableScore } from '../registry';
import { getAppHost, getModuleHooks } from '../registry';
import type { Course, CourseClassroomRequirement, Timeslot, Teacher, NonTeachingStaff, Division, Classroom, ClassPart, Group, Material, NamedRecord, Period, Subject } from './types';
import * as api from '../../services/api';
import * as timetableApi from './api';
import { standardTimeslotStep } from './durationStep';
import { errorMessage, type ApiError } from '../../services/apiError';
import type { RefusedWrite } from '../../services/errorBehaviors';
import { useDataStore } from './stores/data';
import { useGridStore, readGridPreferences, writeGridPreferences, isOneOf } from './stores/grid';
import { genericCacheKey } from '../../composables/useGenericCache';
import { getTimeslotHour } from './composables/useTimeslotGrid';
import { $gettext, $ngettext } from '../../i18n';
import { dayNameInSentence, timeInputValueToMinutes } from '../../utils/date';
import { formatTime } from '../../utils/format';
import { fetchResourceAccess } from '../../services/access';
import { useStudentTimetables } from './studentTimetables';

const host = (): AppHost => getAppHost();

// Données de la grille, partagées par ses panneaux (TimetableView, PreferenceView) et la Fiche T.
export const courses = ref<Course[]>([]);
// Cours de la grille par identifiant : suit les remplacements faits par les gestes (`courses` est
// la seule vérité ; la copie du store `data`, en `shallowRef`, n'est relue qu'au chargement).
const courseById = computed(() => new Map(courses.value.map(c => [c.id, c])));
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
// Filtre « Élèves » (archive/proposition_visualiseur_evolutions.md § 4) : un élève n'est pas une ressource du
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

/** Préférence d'une ressource sur un créneau (liste générique `resource_preferences`), lue par
 *  l'alerte de placement sur un créneau indisponible. */
type ResourcePreference = { id: number; resource_type: string; resource_id: number; timeslot_id: number; preference_level: string };

// Établissements et types de période (filtres de la grille, saisie des vœux, établissement d'un cours
// créé sur la grille) : chargés par le module (useTimetableLists.ts), et non plus par l'application
// (audit d'architecture MOD-2).
export const schoolsList = ref<NamedRecord[]>([]);
export const periodTypesList = ref<NamedRecord[]>([]);
export const periodsList = ref<Period[]>([]);
export const groupsList = ref<Group[]>([]);
export const classPartsList = ref<ClassPart[]>([]);

// Classes atteintes par un cours (spec.md, « Ce que montre une classe ») : ses classes directes, et
// celles des parties de classe de ses groupes et de ses parties. Un cours de groupe n'a pas de classe
// directe : sans ce calcul, il n'apparaissait dans la vue d'aucune classe (constat C14).
const divisionOfClassPart = computed(() => new Map<number, number>(
  classPartsList.value.flatMap(cp => (cp.division_id != null ? [[cp.id, cp.division_id] as const] : [])),
));
const classPartsOfGroup = computed(() => new Map<number, number[]>(
  groupsList.value.map(g => [g.id, g.class_part_ids || []]),
));
export function courseDivisionIds(course: Pick<Course, 'division_ids' | 'group_ids' | 'class_part_ids'>): number[] {
  const ids = new Set<number>(course.division_ids || []);
  const parts = [...(course.class_part_ids || []), ...(course.group_ids || []).flatMap(id => classPartsOfGroup.value.get(id) || [])];
  for (const part of parts) {
    const division = divisionOfClassPart.value.get(part);
    if (division != null) ids.add(division);
  }
  return [...ids];
}
export const materialsList = ref<Material[]>([]);
export const subjectsList = ref<Subject[]>([]);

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

// Caches des modules tirés des données de la grille (heatmap et score locaux du mode client,
// modules/timetable_solver/useLocalHeatmap.ts) : chaque modification de la grille les tient à jour
// par son delta (`courseMoved` : créneau et semaine), ou les vide (`dataChanged`) quand elle change
// autre chose — sinon l'aide au placement et le score affichés seraient faux.
function notifyCourseMoved(courseId: number, timeslotId: number | null, weekType: string | null) {
  for (const hook of getModuleHooks('courseMoved')) hook(courseId, timeslotId, weekType);
}

function notifyDataChanged() {
  for (const hook of getModuleHooks('dataChanged')) hook();
}

// Cours renvoyé par le serveur après un geste sur la grille. Le delta ne porte que le créneau et la
// semaine : un changement de durée (bords du cours, fenêtre de conflit, annulation d'un changement
// de durée) touche aussi des données dérivées du problème (poids pédagogique, présences sur les
// sites) — le cache est alors vidé, comme pour un cours inconnu.
function notifyCourseUpdated(previous: Course | undefined, updated: Course) {
  if (!previous || previous.duration_minutes !== updated.duration_minutes) notifyDataChanged();
  else notifyCourseMoved(updated.id, updated.timeslot_id, updated.week_type);
}

// --- Ressources affichées, dans l'ordre (archive/proposition_visualiseur_evolutions.md § 5). Les quatre listes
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

// Sélection faite dans la grille d'une fiche (TimetableView.vue) : le ciblage automatique, qui réécrit
// les filtres du visualiseur, ne s'y applique pas, ni à sa désélection (même par la fiche T).
let selectionFromForm = false;

export function toggleCourseSelection(id: number, event?: MouseEvent, fromForm = false) {
  const isMulti = !!(event && (event.ctrlKey || event.metaKey));
  selectionFromForm = fromForm;
  gridStore.toggleCourseSelection(id, isMulti);

  // Ciblage automatique : le clic met à jour les filtres sur les ressources du dernier cours cliqué.
  if (gridStore.autoTarget && !fromForm) {
    const targetId = gridStore.selectedCourseIds[gridStore.selectedCourseIds.length - 1];
    applyAutoTarget(targetId !== undefined ? courseById.value.get(targetId) : undefined);
  }
}

// Désélection (clic en dehors d'un cours, Échap, voir spec.md « Sélection des Cours » § 6) : même
// effet que désélectionner le dernier cours, ciblage auto compris (il vide alors les filtres).
export function clearCourseSelection() {
  if (gridStore.selectedCourseIds.length === 0) return;
  gridStore.clearCourseSelection();
  if (gridStore.autoTarget && !selectionFromForm) applyAutoTarget(undefined);
  selectionFromForm = false;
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
// Ressources lues par la grille, chacune sous sa clé de cache, et ce qu'on en fait une fois lues.
type GridResource = 'teachers' | 'classrooms' | 'divisions' | 'non_teaching_staffs' | 'courses' | 'timeslots' | 'course_classroom_requirements' | 'sites';
const GRID_RESOURCES: GridResource[] = ['teachers', 'classrooms', 'divisions', 'non_teaching_staffs', 'courses', 'timeslots', 'course_classroom_requirements', 'sites'];
// timeslots : seulement les créneaux actifs ; la clé de cache porte le filtre.
// courses : la projection légère de la grille (`?projection=grid`, `Course._projections`, audit SEP-5
// temps 1) — placement, durée, semaines, périodes, ressources, statut et nom, sans les élèves ni les
// champs calculés que la grille n'affiche pas (827 cours : 3,6 Mo → 0,7 Mo). Un champ dont la grille
// a besoin s'ajoute à la projection du modèle. Clé de cache distincte des cours complets.
const GRID_FILTERS: Partial<Record<GridResource, Record<string, boolean | string>>> = {
  timeslots: { active: true },
  courses: { projection: 'grid' },
};
const gridCacheKey = (resource: GridResource) => genericCacheKey(resource, GRID_FILTERS[resource]);

function storeGridResource(resource: GridResource, items: unknown[]) {
  switch (resource) {
    case 'teachers': dataStore.setTeachers(items as Teacher[]); teachers.value = items as Teacher[]; break;
    case 'classrooms': dataStore.setClassrooms(items as Classroom[]); classrooms.value = items as Classroom[]; break;
    case 'divisions': dataStore.setDivisions(items as Division[]); divisions.value = items as Division[]; break;
    case 'non_teaching_staffs': dataStore.setNonTeachingStaffs(items as NonTeachingStaff[]); nonTeachingStaffs.value = items as NonTeachingStaff[]; break;
    case 'courses': dataStore.setCourses(items as Course[]); courses.value = items as Course[]; break;
    case 'timeslots': dataStore.setTimeslots(items as Timeslot[]); timeslots.value = items as Timeslot[]; break;
    // course_classroom_requirements : chargé aux côtés de courses (même cycle de vie — toute
    // résolution qui réécrit l'un réécrit potentiellement l'autre, voir plan salles §1.4/§4) pour
    // résoudre course.classroom_requirement_ids (ids de ligne) en classroom_id réels côté
    // affichage/filtrage grille (dataStore.courseClassroomIdsMap).
    case 'course_classroom_requirements': dataStore.setCourseClassroomRequirements(items as CourseClassroomRequirement[]); break;
    case 'sites': dataStore.setSites(items as Parameters<typeof dataStore.setSites>[0]); break;
  }
}

// Ce qu'une ressource modifiée ailleurs (fiche complète, liste, assistant) oblige la grille à relire
// (audit FRONT-5, « mise à jour ciblée ») : elle-même, et les cours quand sa modification peut toucher
// leurs liens (suppression avec impact, cascade) ; pas les huit ressources de la grille.
export const GRID_RELOAD_ON_MUTATION: Record<string, GridResource[]> = {
  teachers: ['teachers', 'courses'],
  divisions: ['divisions', 'courses', 'course_classroom_requirements'],
  classrooms: ['classrooms', 'courses', 'course_classroom_requirements'],
  courses: ['courses', 'course_classroom_requirements'],
  groups: ['courses'],
};

/** Ressources de la grille marquées périmées, sans les relire tout de suite : la grille vient de
 *  recevoir le changement (cours renvoyés par le serveur) ; les autres écrans relisent à leur tour. */
function markGridResourcesStale(resources: GridResource[]) {
  for (const resource of resources) void host().queryClient.invalidateQueries({ queryKey: genericCacheKey(resource) });
}

export async function loadData(only?: GridResource[], options: ModuleReloadOptions = {}) {
  const resources = only ?? GRID_RESOURCES;
  try {
    // Invalider explicitement avant de (re)fetch : loadData() est appelée dans des contextes où
    // le serveur vient de changer sous nos pieds (fin de résolution détectée via le jeton
    // d'écriture périmé, voir write-token:stale ci-dessous ; resource:mutated d'un wizard).
    // Avec un staleTime non nul, fetchQuery servirait le cache tel quel dès qu'une entrée a été
    // peuplée récemment — ce qui arrive précisément ici si un wizard a déjà dispatché
    // resource:mutated('courses') au LANCEMENT du solve (donc avant la fin réelle) : loadData()
    // rendrait alors silencieusement les données pré-solve, malgré la notification annonçant un
    // rechargement (bug constaté sur "Optimiser l'emploi du temps"). Le staleTime des données est 0
    // depuis la décision n° 19 (services/queryClientConfig.ts) ; l'invalidation reste, pour ne pas
    // dépendre de ce réglage et pour marquer périmées les entrées que d'autres écrans observent.
    // Même raison pour les caches des modules (heatmap et score locaux) : la grille est relue,
    // ce qui en est tiré l'est aussi — dont un cours créé ou dupliqué, absent du problème en cache.
    // Premier chargement (démarrage, `initial`) : rien n'a changé sous nos pieds, rien à invalider.
    // La clé sans filtre d'une ressource (`['genericList', 'teachers']`) est un PRÉFIXE de toutes
    // ses listes : invalidée au démarrage, elle relisait la page que la liste affichée venait de lire
    // (architecture.md § 15.AT, « Fraîcheur des données »).
    notifyDataChanged();
    if (!options.initial) {
      await Promise.all(resources.map(resource => host().queryClient.invalidateQueries({ queryKey: gridCacheKey(resource) })));
    }

    // Sites distants (spec.md BR-007, lot 5) : nom et couleur du site sur les cartes et dans la
    // Fiche T. Facultatif : sans droit de lecture ou en cas d'erreur, la grille s'affiche sans.
    const fetched = await Promise.all(resources.map(resource => host().queryClient.fetchQuery({
      queryKey: gridCacheKey(resource),
      queryFn: ({ signal }) => api.fetchAllGenericItems(resource, undefined, GRID_FILTERS[resource], { signal }),
    }).catch((err) => {
      if (resource === 'sites') return { total: 0, items: [] };
      throw err;
    })));
    resources.forEach((resource, i) => storeGridResource(resource, fetched[i].items));

    if (resources.includes('teachers')) ownTeacherId = await resolveOwnTeacherId();
    // Les élèves sont rangés par classe : relus avec la grille entière ou avec les classes.
    if (!only || resources.includes('divisions')) await loadStudents();
    updateDefaultSelection();

    try {
      scoreData.value = await fetchModuleScore();
    } catch (e) {
      console.error("Score could not be fetched", e);
    }
  } catch (err: unknown) {
    host().notify('error', errorMessage(err, $gettext('Impossible de charger les données')));
  }
}

/** Cours créés par un geste de la grille (création en dessinant, duplication) : ajoutés à la grille
 *  avec leurs exigences de salle, sans relire les huit ressources (audit FRONT-5). */
async function addCoursesToGrid(created: Course[]) {
  const known = new Set(courses.value.map(c => c.id));
  const added = created.filter(c => !known.has(c.id));
  // Nouveau tableau, objets bruts : la copie du store (`shallowRef`) ne reçoit pas de proxys.
  const next = [...toRaw(courses.value), ...added];
  courses.value = next;
  dataStore.setCourses(next);
  const rowIds = added.flatMap(c => c.classroom_requirement_ids || []);
  if (rowIds.length) {
    const rows = await api.fetchAllGenericItems<CourseClassroomRequirement>('course_classroom_requirements', undefined, { ids: rowIds.join(',') });
    dataStore.setCourseClassroomRequirements([...dataStore.courseClassroomRequirements, ...rows.items]);
  }
  markGridResourcesStale(['courses', 'course_classroom_requirements']);
  // Un cours nouveau est absent du problème gardé par les modules (heatmap et score locaux).
  notifyDataChanged();
}

/** Cours supprimés par l'annulation d'une création ou d'une duplication : retirés de la grille. */
function removeCoursesFromGrid(ids: number[]) {
  const removed = new Set(ids);
  const next = toRaw(courses.value).filter(c => !removed.has(c.id));
  courses.value = next;
  dataStore.setCourses(next);
  dataStore.setCourseClassroomRequirements(dataStore.courseClassroomRequirements.filter(r => !removed.has(r.course_id)));
  markGridResourcesStale(['courses', 'course_classroom_requirements']);
  notifyDataChanged();
}


// --- Filtre « Élèves » (archive/proposition_visualiseur_evolutions.md § 4 ; spec.md, « Filtre par élève »).

const STUDENT_PICKER_FIELDS = { fields: 'display_name,first_name,last_name,division_id' };
/** Élève tel que le lit le sélecteur (champs de STUDENT_PICKER_FIELDS). */
type StudentPickerRow = { id: number; display_name?: string | null; first_name?: string | null; last_name?: string | null; division_id?: number | null };

// Liste des élèves, groupée par classe dans le sélecteur ; sans droit de lecture, pas de sélecteur.
async function loadStudents() {
  try {
    const access = await fetchResourceAccess('students');
    if (!access.read) { students.value = []; return; }
    // Seuls les champs du sélecteur (`?fields=`, audit FRONT-1) : ni photo, ni options, ni champs
    // calculés de l'élève.
    const key = genericCacheKey('students', STUDENT_PICKER_FIELDS);
    await host().queryClient.invalidateQueries({ queryKey: key });
    const res = await host().queryClient.fetchQuery({ queryKey: key, queryFn: ({ signal }) => api.fetchAllGenericItems<StudentPickerRow>('students', undefined, STUDENT_PICKER_FIELDS, { signal }) });
    const divisionById = new Map(divisions.value.map(d => [d.id, d]));
    students.value = res.items.map((st) => {
      const division = st.division_id != null ? divisionById.get(st.division_id) : undefined;
      return {
        id: st.id,
        label: st.display_name || `${st.last_name || ''} ${st.first_name || ''}`.trim(),
        division: division?.display_name || $gettext('Sans classe'),
        school_id: division?.school_id ?? null,
      };
    }).sort((a, b) => a.division.localeCompare(b.division, undefined, { numeric: true }) || a.label.localeCompare(b.label));
  } catch {
    students.value = [];
  }
}

// Emploi du temps effectif de chaque élève choisi (studentTimetables.ts, partagé avec la fiche Élève).
const studentView = useStudentTimetables(selectedStudentIds, courses, (message) => host().notify('error', message));
export const studentTimetables = studentView.studentTimetables;
/** Morceaux des élèves choisis, prêts pour la grille : copie du cours, heure et durée du morceau. */
export const studentCourses = studentView.studentCourses;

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

// --- « Annuler » un geste sur la grille (archive/proposition_visualiseur_evolutions.md § 11 ; spec.md,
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
type NotedPlace = timetableApi.CoursePlace & { label: string };

/** Place actuelle des cours (pour la leur rendre). */
function snapshotPlaces(ids: number[]): NotedPlace[] {
  return ids.flatMap(id => {
    const course = courses.value.find(c => c.id === id);
    return course ? [{ id, timeslot_id: course.timeslot_id, week_type: course.week_type, duration_minutes: course.duration_minutes, label: courseLabel(id) }] : [];
  });
}

// Nom d'un cours dans un message (« Histoire-Géographie - 6A - Teacher_19 »).
function courseLabel(id: number): string {
  const course = courses.value.find(c => c.id === id);
  return course?.display_name || subjectsList.value.find((s) => s.id === course?.subject_id)?.name || $gettext('le cours');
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
      const response = await timetableApi.restoreCoursePlaces(places.map(({ id, timeslot_id, week_type, duration_minutes }) => ({ id, timeslot_id, week_type, duration_minutes })));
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
      removeCoursesFromGrid(ids);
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
  } catch (err: unknown) {
    host().notify('error', $gettext('Impossible d\'annuler : %{reason}', { reason: errorMessage(err, $gettext('la grille a changé depuis.')) }));
  }
}

// Actions de planification
export async function onMoveCourse(courseId: number, timeslotId: number, weekType?: 'A' | 'B', undo?: UndoEntry) {
  const before = snapshotPlaces([courseId]);
  const oldScore = scoreData.value ? { ...scoreData.value } : null;

  const courseObj = courses.value.find(c => c.id === courseId) ?? null;
  const rollback = patchCourseOptimistically(courseId, weekType ? { timeslot_id: timeslotId, week_type: weekType } : { timeslot_id: timeslotId });

  try {
    const response = await timetableApi.updateCourse(courseId, timeslotId, undefined, weekType);

    // Mettre à jour tous les cours impactés (le parent + les enfants)
    if (response.courses) applyServerCourses(response.courses);
    await refreshScoreAndNotify(oldScore, $gettext('Le cours a été planifié avec succès.'), undo ?? restorePlacesUndo(before, 'move'));
    
    // Alerte en cas de placement sur un créneau indisponible (Rouge / Unsuited) - T025b
    if (courseObj) {
      try {
        // fetchAllGenericItems plutôt qu'un limit=1000 codé en dur : au-delà du seuil, les
        // préférences excédentaires étaient perdues sans erreur — donc une préférence « Rouge »
        // pouvait ne jamais déclencher l'alerte ci-dessous, silencieusement. La fonction pagine
        // jusqu'à tout avoir (voir services/api.ts).
        const prefResData = await api.fetchAllGenericItems<ResourcePreference>('resource_preferences', undefined, { timeslot_id: timeslotId });
        const prefRes = prefResData.items || [];
        const unsuitedPref = prefRes.find((p) => 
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
  } catch (err: unknown) {
    rollback();
    // Chevauchement strict (`PLACEMENT_CONFLICT`) : la fenêtre de conflit liste les cours qui
    // gênent et propose de les retirer (comportement du code, `openPlacementConflict`) ; toute autre
    // erreur reste une notification.
    host().notifyError(err, $gettext('Créneau horaire ou salle indisponible.'));
  }
}

// --- Fenêtre de conflit au dépôt (specs/archive/proposition_visualiseur_evolutions.md § 3 ; spec.md,
// « Déposer un cours sur un créneau occupé »).

export interface PendingConflict {
  courseId: number;
  /** Nom du cours refusé, s'il n'est pas dans les données de la grille. */
  courseName?: string;
  timeslotId: number;
  weekType?: 'A' | 'B';
  // Changement de durée (bords haut et bas du cours, ou fiche du cours) : la nouvelle durée, placée
  // avec le cours.
  durationMinutes?: number;
  conflicts: timetableApi.PlacementConflict[];
  /** Refus venu de l'enregistrement d'une fiche (formulaire générique, liste, Fiche T) : ce qu'elle
   *  envoyait. « Retirer et placer » l'enregistre avec la place, dans la même transaction. */
  values?: Record<string, unknown>;
}

/** Dépôt refusé pour chevauchement, en attente de la décision de l'utilisateur. */
export const pendingConflict = ref<PendingConflict | null>(null);

// Enregistrement de fiche en attente de la décision prise dans la fenêtre (`recoverCourseWrite`) :
// reçoit l'enregistrement relu, ou `null` si rien n'a été enregistré.
let waitingWrite: ((record: Record<string, unknown> | null) => void) | null = null;

function currentConflict(): PendingConflict | null {
  return pendingConflict.value;
}

function settleWrite(record: Record<string, unknown> | null) {
  const settle = waitingWrite;
  waitingWrite = null;
  settle?.(record);
}

/**
 * Comportement du code `PLACEMENT_CONFLICT` (audit d'architecture SEP-6 point 4, enregistré par
 * `setupTimetable`) : ouvre la fenêtre de conflit avec les cours qui gênent et la place demandée
 * (`details.conflicts`, `details.course`), que le refus vienne d'un geste de la grille, de la Fiche T
 * ou du formulaire générique d'un cours. Rend faux si l'erreur ne dit pas quelle place était
 * demandée (un simple message est alors affiché).
 */
export function openPlacementConflict(error: ApiError): boolean {
  // Une fiche attend déjà la décision de la fenêtre : pas de seconde fenêtre par-dessus (simple message).
  if (waitingWrite && pendingConflict.value) return false;
  const course = error.details.course as timetableApi.PlacementConflictCourse & { name?: string } | undefined;
  const conflicts = error.details.conflicts as timetableApi.PlacementConflict[] | undefined;
  if (!course || course.timeslot_id == null || !Array.isArray(conflicts) || !conflicts.length) return false;
  const known = courseById.value.get(course.id);
  pendingConflict.value = {
    courseId: course.id,
    courseName: course.name,
    timeslotId: course.timeslot_id,
    weekType: course.week_type === 'A' || course.week_type === 'B' ? course.week_type : undefined,
    // Une durée différente de celle de la grille est placée avec le cours (sinon l'échange reste possible).
    durationMinutes: known && known.duration_minutes !== course.duration_minutes ? course.duration_minutes : undefined,
    conflicts,
  };
  return true;
}

/**
 * Rattrapage de `PLACEMENT_CONFLICT` à l'enregistrement d'une fiche de cours (suivi de l'audit,
 * décision n° 11 ; services/errorBehaviors.ts) : la même fenêtre s'ouvre, et l'enregistrement de la
 * fiche attend la décision. « Retirer N cours et placer » envoie la saisie de la fiche avec la place
 * (`place_displacing`, `values`) : tout passe ou rien. Les autres issues (« Annuler », « Échanger »,
 * autre erreur) n'enregistrent pas la fiche, qui garde sa saisie.
 */
export function recoverCourseWrite(error: ApiError, write: RefusedWrite): Promise<Record<string, unknown> | null> | null {
  const course = error.details.course as { id?: number } | undefined;
  if (write.resource !== 'courses' || course?.id !== write.id || waitingWrite) return null;
  if (!openPlacementConflict(error) || !pendingConflict.value) return null;
  // L'identifiant n'est pas un champ à écrire.
  const values = { ...write.values };
  delete values.id;
  pendingConflict.value = { ...pendingConflict.value, values };
  return new Promise(resolve => { waitingWrite = resolve; });
}

/** Cours renvoyés par le serveur après un geste : chacun remplace le sien dans la grille, et les
 *  caches des modules suivent (delta ou vidage, voir `notifyCourseUpdated`). Une seule recherche
 *  d'index pour tout le lot (audit FRONT-5 : mise à jour ciblée, sans recharger la grille). */
function applyServerCourses(updated: Course[]) {
  const previous = replaceCourses(updated);
  updated.forEach((course, i) => notifyCourseUpdated(previous[i], course));
}

/** Remplace dans `courses` les cours reçus (par leur id) ; renvoie les anciens, dans le même ordre
 *  (`undefined` pour un cours que la grille n'avait pas). */
function replaceCourses(updated: Course[]): (Course | undefined)[] {
  const indexById = new Map<number, number>();
  if (updated.length > 0) courses.value.forEach((c, i) => indexById.set(c.id, i));
  return updated.map(course => {
    const idx = indexById.get(course.id);
    if (idx === undefined) return undefined;
    const previous = courses.value[idx];
    courses.value[idx] = course;
    return previous;
  });
}

/** Mise à jour optimiste d'un cours avant la réponse du serveur (glisser-déposer, retrait,
 *  verrou) : le cours est remplacé par une copie modifiée, et l'ancien objet, intact, est gardé
 *  pour l'annulation. Audit FRONT-3 : on ne copie plus toute la liste des cours à chaque dépôt
 *  (`JSON.parse(JSON.stringify(courses))`, 80 à 800 ms selon la taille de l'établissement) ; seule
 *  la référence du cours touché est retenue. Renvoie la fonction qui le remet en place. */
function patchCourseOptimistically(courseId: number, patch: Partial<Course>): () => void {
  const idx = courses.value.findIndex(c => c.id === courseId);
  if (idx === -1) return () => {};
  const previous = courses.value[idx];
  courses.value[idx] = { ...previous, ...patch };
  return () => {
    // L'index a pu changer entre-temps (rechargement de la grille) : le cours est recherché.
    const current = courses.value.findIndex(c => c.id === courseId);
    if (current !== -1) courses.value[current] = previous;
  };
}

export function cancelConflict() {
  pendingConflict.value = null;
  settleWrite(null);
}

/** « Retirer N cours et placer » : une seule transaction côté serveur ; puis, si demandé, placement
 *  automatique des seuls cours retirés, en gel strict — le cours qu'on vient de poser ne bouge pas. */
export async function resolveConflictByDisplacing(replaceAutomatically: boolean) {
  const pending = pendingConflict.value;
  if (!pending) return;
  const oldScore = scoreData.value ? { ...scoreData.value } : null;
  const displaceIds = pending.conflicts.map(c => c.course_id);
  const before = snapshotPlaces([pending.courseId, ...displaceIds]);
  const values = pending.values;
  try {
    const response = await timetableApi.placeCourseDisplacing(pending.courseId, pending.timeslotId, displaceIds, pending.weekType, pending.durationMinutes, values);
    pendingConflict.value = null;
    applyServerCourses(response.courses);
    // Listes et fiches de cours (le conflit a pu venir du formulaire générique) : à relire.
    void host().invalidateResource('courses');
    // Fiche : sa saisie est enregistrée avec la place ; elle reçoit l'enregistrement relu.
    if (waitingWrite) {
      const placed = response.courses.find(c => c.id === pending.courseId) as Record<string, unknown> | undefined;
      settleWrite(await api.fetchGenericItem('courses', pending.courseId).catch(() => placed ?? null));
    }
    // « Annuler » ne remet que des places : pas proposé quand la saisie d'une fiche est partie avec.
    await refreshScoreAndNotify(oldScore, $ngettext(
      'Cours placé ; %{count} cours retiré de la grille.',
      'Cours placé ; %{count} cours retirés de la grille.',
      displaceIds.length, { count: displaceIds.length }), values ? undefined : restorePlacesUndo(before, 'displace'));
    const [place] = getModuleHooks('placeCourses');
    if (replaceAutomatically && place) await place(displaceIds, { origin: 'conflict', silent: true, softFreeze: false });
  } catch (err: unknown) {
    // Encore un conflit : la fenêtre se rouvre avec les cours qui gênent encore — et, venue d'une
    // fiche, garde sa saisie (la fiche attend toujours). Autre erreur : message, rien d'enregistré.
    pendingConflict.value = null;
    host().notifyError(err, $gettext('Impossible de retirer les cours gênants.'));
    // (Relu par une fonction : TypeScript croit encore la valeur à `null` après l'affectation.)
    const reopened = currentConflict();
    if (reopened && values) pendingConflict.value = { ...reopened, values };
    else settleWrite(null);
  }
}

/** « Échanger les deux cours » : un seul cours gêne ; il prend l'ancienne place du cours déposé. */
export async function resolveConflictBySwap() {
  const pending = pendingConflict.value;
  if (!pending || pending.conflicts.length !== 1) return;
  const oldScore = scoreData.value ? { ...scoreData.value } : null;
  const before = snapshotPlaces([pending.courseId, pending.conflicts[0].course_id]);
  try {
    // L'échange ne pose que les places : une fiche en attente garde sa saisie, à enregistrer.
    settleWrite(null);
    const response = await timetableApi.swapCourses(pending.courseId, pending.conflicts[0].course_id, pending.timeslotId, pending.weekType);
    pendingConflict.value = null;
    applyServerCourses(response.courses);
    void host().invalidateResource('courses');
    await refreshScoreAndNotify(oldScore, $gettext('Les deux cours ont été échangés.'), restorePlacesUndo(before, 'swap'));
  } catch (err: unknown) {
    pendingConflict.value = null;
    host().notifyError(err, $gettext('Impossible d\'échanger les deux cours.'));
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
    const response = await timetableApi.resizeCourse(courseId, duration, timeslotId);
    applyServerCourses(response.courses);
    await refreshScoreAndNotify(oldScore, $gettext('La durée du cours a été modifiée.'), restorePlacesUndo(before, 'resize'));
  } catch (err: unknown) {
    // Chevauchement : la fenêtre de conflit s'ouvre avec la nouvelle durée (`details.course`).
    host().notifyError(err, $gettext('Impossible de changer la durée du cours.'));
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

// `useFilters: false` et `weekType` : grille d'une fiche (TimetableView.vue), qui ne lit pas les
// filtres ni la semaine du visualiseur ; seule la ressource de la fiche est proposée.
export function startCourseCreation(payload: { timeslotId: number; durationMinutes: number; resource?: { type: string; id: number }; useFilters?: boolean; weekType?: 'W' | 'A' | 'B' }) {
  const res = payload.resource;
  const useFilters = payload.useFilters !== false;
  const division_ids = res?.type === 'division' ? [res.id] : (useFilters && selectedDivisionIds.value.length === 1 ? [...selectedDivisionIds.value] : []);
  const teacher_ids = res?.type === 'teacher' ? [res.id] : (useFilters && selectedTeacherIds.value.length === 1 ? [...selectedTeacherIds.value] : []);
  pendingCreation.value = {
    timeslotId: payload.timeslotId,
    durationMinutes: payload.durationMinutes,
    defaults: { subject_id: null, division_ids, teacher_ids, week_type: payload.weekType ?? weekType.value },
  };
}

export function cancelCourseCreation() {
  pendingCreation.value = null;
}

// Établissement du nouveau cours : celui de sa classe ou de son enseignant, sinon celui du filtre,
// sinon le seul de la base. Ambigu (cité scolaire, filtre « Tous », sans classe ni enseignant) : null.
function creationSchoolId(values: PendingCreation['defaults']): number | null {
  const division = divisions.value.find(d => values.division_ids.includes(d.id));
  if (division?.school_id) return division.school_id;
  const teacher = teachers.value.find(t => values.teacher_ids.includes(t.id));
  if (teacher?.school_id) return teacher.school_id;
  if (schoolId.value !== null) return schoolId.value;
  const schools = schoolsList.value || [];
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
    const created = await api.createGenericItem<Course>('courses', {
      subject_id: values.subject_id, division_ids: values.division_ids, teacher_ids: values.teacher_ids,
      week_type: values.week_type, duration_minutes: pending.durationMinutes, school_id: school,
    });
    pendingCreation.value = null;
    await addCoursesToGrid([created]);
    // Annuler la création supprime le cours (son placement avec lui).
    await onMoveCourse(created.id, pending.timeslotId, undefined, deleteCreatedUndo([created.id], 'create'));
  } catch (err: unknown) {
    host().notify('error', errorMessage(err, $gettext('Impossible de créer le cours.')));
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
    const response = await timetableApi.swapCourseWeeks(courseIds);
    applyServerCourses(response.courses);
    await refreshScoreAndNotify(oldScore, $gettext('Les semaines A et B ont été inversées.'), restorePlacesUndo(before, 'swapWeeks'));
  } catch (err: unknown) {
    host().notify('error', errorMessage(err, $gettext('Impossible d\'inverser les semaines.')));
  }
}

export async function onUnassignCourse(courseId: number) {
  const before = snapshotPlaces([courseId]);
  const rollback = patchCourseOptimistically(courseId, { timeslot_id: null });

  try {
    const response = await timetableApi.updateCourse(courseId, null);

    if (response.courses) applyServerCourses(response.courses);
    notifyWithUndo('success', $gettext('Le cours a été retiré de la grille.'), restorePlacesUndo(before, 'unassign'));
  } catch (err: unknown) {
    rollback();
    host().notify('error', errorMessage(err, $gettext('Impossible de retirer le cours.')));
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
  // Enseignants, classes, salles… du cours : hors du delta des caches des modules.
  notifyDataChanged();
  host().invalidateResource('courses');
}

export async function onTogglePinCourse(courseId: number) {
  const oldScore = scoreData.value ? { ...scoreData.value } : null;
  const course = courses.value.find(c => c.id === courseId);
  if (!course) return;

  const newPinState = !course.is_pinned;
  const rollback = patchCourseOptimistically(courseId, { is_pinned: newPinState });

  try {
    const response = await timetableApi.updateCourse(courseId, course.timeslot_id, newPinState);

    if (response.courses) replaceCourses(response.courses);
    // Ni delta ni vidage des caches des modules : le verrou ne change pas le score (il ne fige le
    // cours que pour le calcul automatique), seuls le créneau et la semaine comptent.
    await refreshScoreAndNotify(oldScore, newPinState ? $gettext('Le cours a été verrouillé.') : $gettext('Le cours a été déverrouillé.'));
  } catch (err: unknown) {
    rollback();
    host().notify('error', errorMessage(err, $gettext('Impossible de modifier le verrouillage du cours.')));
  }
}

// --- Actions de la Fiche T et du volet des cours à placer (specs/archive/proposition_visualiseur_evolutions.md,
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
  // Fenêtre large, comme le bouton « Détail » de la liste des cours (demande du 2027-01-01 : la
  // fenêtre de 580 px était trop étroite pour la fiche d'un cours).
  clearCourseSelection();
  await host().openRecordForm('courses', { id: courseId, wide: true });
}

/** Assistant « Décomposer le cours » sur ce cours, depuis la Fiche T (proposition_decomposition_cours.md,
 *  P5-3) : ouvert par l'application sur l'enregistrement (`triggerAction`), sans quitter la grille ;
 *  à la validation, l'assistant annonce `resource:mutated` et la grille se relit. */
export async function decomposeCourse(courseId: number) {
  clearCourseSelection();
  await host().triggerAction({ resourceKey: 'courses', actionId: 'compose_course', recordId: courseId });
}

/** Duplique les cours (duplication générique, architecture.md § 15.AM) : les copies n'ont ni
 *  créneau ni verrou ; elles arrivent dans le volet des cours à placer, sélectionnées, pour que
 *  l'aide au placement montre aussitôt où les poser. */
export async function duplicateCourses(ids: number[]) {
  if (!ids.length) return;
  try {
    const copies = await api.copyGenericItems<Course>('courses', ids);
    await addCoursesToGrid(copies);
    try {
      // Un cours de plus à placer change le score (cours non placés).
      scoreData.value = await fetchModuleScore();
    } catch (e) {
      console.error("Score could not be fetched", e);
    }
    gridStore.clearCourseSelection();
    copies.forEach((copy, index) => gridStore.toggleCourseSelection(copy.id, index > 0));
    notifyWithUndo('success', $ngettext(
      'Cours dupliqué : la copie attend dans les cours à placer.',
      '%{count} cours dupliqués : les copies attendent dans les cours à placer.',
      copies.length, { count: copies.length }), deleteCreatedUndo(copies.map((copy) => copy.id), 'duplicate'));
  } catch (err: unknown) {
    host().notify('error', errorMessage(err, $gettext('Impossible de dupliquer le cours.')));
  }
}

/** Supprime les cours par le parcours des listes (impact, confirmation, suppression). */
export async function deleteCourses(ids: number[]) {
  const items = courses.value.filter(c => ids.includes(c.id));
  if (!items.length) return;
  const deleted = await host().deleteRecords('courses', items);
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
    await timetableApi.resetTimetable();
    // Tous les cours quittent la grille : les caches des modules sont vidés plutôt que de déclarer
    // un delta par cours (le vidage peut porter sur des cours que la grille n'a pas chargés).
    notifyDataChanged();
    courses.value.forEach(c => {
      c.timeslot_id = null;
      // Pas de c.classroom_requirement_ids = [] ici : POST /reset (endpoints.py) ne touche que
      // timeslot_id/is_pinned, jamais les exigences de salle (voir plan salles §4) — les 2
      // domaines sont indépendants depuis la séparation COURSE_PLACEMENT/CLASSROOM_ASSIGNMENT.
    });
    await refreshScoreAndNotify(oldScore, $gettext('Tous les cours ont été retirés de la grille.'));
  } catch (err: unknown) {
    host().notify('error', errorMessage(err, $gettext('Erreur lors de la réinitialisation')));
  } finally {
    host().loading.value = false;
  }
}

// Options des champs horaires des formulaires génériques : heures de début de la vraie grille de
// l'école.
function formTimeOptions() {
  const timeSet = new Set<string>();
  timeslots.value.forEach((ts) => {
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

export function setupTimetable(appHost: AppHost): AppHooks {
  dataStore = useDataStore();
  gridStore = useGridStore();

  // Semaines et période mémorisées (voir stores/grid.ts) ; une période disparue de la base est
  // oubliée dès que la liste des périodes est chargée (watch de periodsList ci-dessous).
  const saved = readGridPreferences();
  if (isOneOf(['W', 'A', 'B'] as const, saved.weekType)) weekType.value = saved.weekType;
  if (typeof saved.periodTypeId === 'number') periodTypeId.value = saved.periodTypeId;
  if (Array.isArray(saved.periodIds)) periodIds.value = saved.periodIds.filter((id: unknown) => typeof id === 'number');
  watch([weekType, periodTypeId, periodIds], () => {
    writeGridPreferences({ weekType: weekType.value, periodTypeId: periodTypeId.value, periodIds: periodIds.value });
  }, { deep: true });
  watch(periodsList, (periods) => {
    if (!periods.length || periodTypeId.value === null) return;
    const ofType = periods.filter((p) => p.period_type_id === periodTypeId.value).map((p) => p.id);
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
      const course = courseById.value.get(id);
      if (course) applyAutoTarget(course);
    }
  });

  return {
    reloadData: (options?: ModuleReloadOptions) => loadData(undefined, options),
    // Ressources qui alimentent la grille : rechargée quand l'une d'elles est modifiée.
    resourceMutated: (resource: string) => {
      const resources = GRID_RELOAD_ON_MUTATION[resource];
      if (resources) loadData(resources);
    },
    // La Fiche T (CoursePopin) reste affichée tant que selectedCourseIds n'est pas vide, sans
    // rapport avec le panel actif : la vider garantit qu'elle disparaît dès qu'on quitte le
    // Visualiseur, plutôt que de rester affichée avec une sélection obsolète derrière un autre menu.
    leafChanged: () => gridStore.clearCourseSelection(),
    formTimeOptions,
    // Pas des durées des formulaires génériques : celui de la grille (durationStep.ts).
    durationStep: () => standardTimeslotStep(appHost.queryClient),
    errorBehaviors: { PLACEMENT_CONFLICT: openPlacementConflict },
    writeRecoveries: { PLACEMENT_CONFLICT: recoverCourseWrite },
  };
}
