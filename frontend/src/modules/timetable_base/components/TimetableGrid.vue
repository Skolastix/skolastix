<template>
  <div class="timetable-grid-wrapper" style="height: 100%; display: flex; flex-direction: column;" @click="onBackgroundClick">
    <GridContainer
      preferenceMode="readonly"
      :timeslots="timeslots"
      :showSidebar="sidebarVisible"
      :sidebarTabLabel="sidebarTabLabel"
      :sidebarOpen="sidebarTemporarilyOpen"
      :dragging="draggedCourse !== null"
      @toggle-sidebar="sidebarTemporarilyOpen = !sidebarTemporarilyOpen"
      :pendingCounts="pendingCounts"
      :schools="schools"
      :teachers="teachers"
      :divisions="divisions"
      :classrooms="classrooms"
      :schoolId="schoolId"
      @update:schoolId="$emit('update:schoolId', $event)"
      :periodTypes="periodTypes"
      :periods="periods"
      :periodTypeId="periodTypeId"
      @update:periodTypeId="$emit('update:periodTypeId', $event)"
      :periodIds="periodIds"
      @update:periodIds="$emit('update:periodIds', $event)"
      :selectedTeacherIds="selectedTeacherIds"
      @update:selectedTeacherIds="$emit('update:selectedTeacherIds', $event)"
      :selectedNonTeachingStaffIds="selectedNonTeachingStaffIds"
      @update:selectedNonTeachingStaffIds="$emit('update:selectedNonTeachingStaffIds', $event)"
      :selectedDivisionIds="selectedDivisionIds"
      @update:selectedDivisionIds="$emit('update:selectedDivisionIds', $event)"
      :selectedClassroomIds="selectedClassroomIds"
      @update:selectedClassroomIds="$emit('update:selectedClassroomIds', $event)"
      :students="students"
      :selectedStudentIds="selectedStudentIds"
      @update:selectedStudentIds="$emit('update:selectedStudentIds', $event)"
      :weekType="weekType"
      @update:weekType="$emit('update:weekType', $event)"
      :autoTarget="autoTarget"
      @update:autoTarget="$emit('update:autoTarget', $event)"
      :layoutMode="layoutMode"
      @update:layoutMode="$emit('update:layoutMode', $event)"
      :placementAssistantActive="placementAssistantActive"
      @update:placementAssistantActive="$emit('update:placementAssistantActive', $event)"
      :showPlacementAssistantToggle="!!fetchHeatmap"
      :hideResourceSelectors="false"
      :hideSchoolSelector="false"
      :hideFilterBar="hideFilterBar"
      :hiddenDays="hiddenDays"
      :days="gridDays"
      :activeResources="activeResources"
      :resourceOptions="resourceOptions"
      :resourceNeighbors="resourceNeighbors"
      @replace-resource="(oldKey: string, newKey: string) => $emit('replaceResource', oldKey, newKey)"
      @add-resource="(key: string) => $emit('addResource', key)"
      @remove-resource="(key: string) => $emit('removeResource', key)"
      @bring-resource="(hiddenKey: string, visibleKey: string) => $emit('bringResource', hiddenKey, visibleKey)"
      :dragOverCells="gridShadowCells"
      @cell-mousedown="onCellMouseDown"
      @cell-mouseenter="onCellMouseEnter"
      :draggedCourseWeekType="draggedCourseWeekType"
      @cell-dragover="onDragOver"
      @cell-dragleave="onDragLeave"
      @cell-drop="onDrop"
    >
      <!-- Score et réinitialisation : rubrique « Provisoire » du panneau de réglages. -->
      <template #settings-extra>
        <div class="controls-group" style="display: flex; gap: 12px; align-items: center; justify-content: space-between; width: 100%;">
          <div v-if="showScore" class="score-pill" :class="{ 'score-perfect': scoreData && scoreData.hard_score === 0 && scoreData.medium_score === 0 && scoreData.soft_score === 0, 'score-warning': scoreData && (scoreData.hard_score < 0 || scoreData.medium_score < 0 || scoreData.soft_score < 0) }" :title="scoreData ? scoreData.summary : $gettext('En attente...')">
            {{ $gettext('Score: %{hard}H / %{medium}M / %{soft}S', { hard: scoreData ? scoreData.hard_score : '?', medium: scoreData ? scoreData.medium_score : '?', soft: scoreData ? scoreData.soft_score : '?' }) }}
          </div>

          <BaseButton variant="secondary" @click="$emit('reset')" :disabled="loading">
            {{ $gettext('Réinitialiser') }}
          </BaseButton>
        </div>
      </template>
      
      <template #sidebar>
        <Sidebar
          :courses="panelCourses"
          :teachers="teachers"
          :divisions="divisions"
          :classrooms="classrooms"
          :subjects="subjects"
          :selectedCourseIds="selectedCourseIds"
          :currentStandardDuration="currentStandardDuration"
          :canPlace="canPlace"
          :draggedCourse="draggedCourse"
          @place="(ids: number[]) => $emit('placeCourses', ids)"
          @unassign="(id: number) => $emit('unassignToPanel', id)"
          @selectCourse="(id, ev) => $emit('selectCourse', id, ev)"
          @dragstart="onDragStart"
          @dragend="onDragEnd"
          @close="closeSidebar"
        />
      </template>

      <!-- Vue d'un élève (archive/proposition_visualiseur_evolutions.md § 4) : date, élève et groupes, et le
           rappel qu'un déplacement vaut pour tous les élèves du cours. -->
      <template v-if="studentBanner.length" #banner>
        <div class="student-banner" role="status">
          <BaseIcon name="graduation-cap" />
          <div>
            <div v-for="line in studentBanner" :key="line">{{ line }}</div>
            <div class="student-banner-hint">{{ $gettext('Emploi du temps effectif, comme à l\'impression. Déplacer un cours le déplace pour tous les élèves qui le suivent.') }}</div>
          </div>
        </div>
      </template>

      <!-- Slot de contenu (Foreground) -->
      <template #cell-content="{ day, time, resource }">
        <CourseCard
          v-for="course in getCoursesAt(day, time, resource)"
          :key="course.student_piece?.key ?? course.id"
          :course="course"
          :isPlaced="true"
          :partial="!!course.student_piece?.partial"
          :overlapIndex="getOverlapInfo(course, resource).index"
          :overlapCount="getOverlapInfo(course, resource).count"
          :isSelected="(selectedCourseIds || []).includes(course.id)"
          :subjects="subjects"
          :height="getCourseHeight(course)"
          :teachersText="(course.teacher_ids ? course.teacher_ids.map(id => getTeacherName(id)).join(', ') : '')"
          :divisionsText="(course.division_ids ? course.division_ids.map(id => getDivisionName(id)).join(', ') : '')"
          :classroomsText="(dataStore.courseClassroomIdsMap[course.id] || []).map(id => getClassroomName(id)).join(', ')"
          @dragstart="onDragStart"
          @dragend="onDragEnd"
          @click="(id, ev) => $emit('selectCourse', id, ev)"
          @togglePin="$emit('togglePin', $event)"
          @unassign="$emit('unassign', $event)"
          :resizable="isResizable(course)"
          :stepMinutes="currentStandardDuration"
          :startMinutes="courseStartMinutes(course)"
          @resize="(id: number, edge: 'top' | 'bottom', delta: number) => $emit('resizeCourse', id, edge, delta)"
        />
      </template>

      <!-- Overlay de chargement de la Heatmap (voir plan mode assisté) — la progression du
           solveur, elle, vit désormais dans SolverProgressOverlay.vue (monté au niveau d'App.vue,
           plein écran, pas scopé à ce panneau, voir architecture.md). -->
      <template #overlay>
        <!-- Indicateur seulement : il laisse passer le survol et le dépôt (sinon, tant que l'aide au
             placement se calcule, plusieurs secondes sur téléphone, le dépôt était refusé). -->
        <div class="loader-overlay heatmap-loading" v-if="isLoadingHeatmap">
          <div class="spinner"></div>
          <div style="color: #1e293b; font-weight: 500; font-size: 16px;">
            {{ $gettext('Évaluation de la Heatmap...') }}
          </div>
        </div>
      </template>

      <!-- Slot de fond (Background) -->
      <template #cell-background="{ day, time }">
        <div v-if="heatmapData[getCellKey(day, time)]"
             class="heatmap-overlay"
             :style="getHeatmapStyle(heatmapData[getCellKey(day, time)])"
             @mouseenter="onHeatmapEnter(day, time, $event)"
             @mouseleave="onHeatmapLeave">
          <span v-if="heatmapData[getCellKey(day, time)].hard < 0" class="heatmap-icons" aria-hidden="true">
            <BaseIcon v-for="icon in conflictIcons(heatmapData[getCellKey(day, time)])" :key="icon" :name="icon" />
          </span>
        </div>
      </template>
    </GridContainer>
    <HeatmapTooltip :anchor="tooltipAnchor" :info="tooltipInfo" />
    <div v-if="drawing && drawLabel" class="draw-label" :style="{ left: `${drawing.x + 14}px`, top: `${drawing.y + 14}px` }">{{ drawLabel }}</div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue';
import { storeToRefs } from 'pinia';
import BaseIcon from '../../../components/BaseIcon.vue';
import HeatmapTooltip, { type HeatmapTooltipInfo, type HeatmapTooltipReason } from './HeatmapTooltip.vue';
import { useGridStore } from '../stores/grid';
import { groupsList, courseDivisionIds } from '../timetable';
import { dayOfWeekLabel } from '../../../utils/date';
import { formatDuration, formatTime } from '../../../utils/format';
import { fetchResourceAccess } from '../../../services/access';
import { Course, Timeslot, Teacher, NonTeachingStaff, Division, Classroom, type GridPeriod, type NamedRecord, type Subject } from '../types';
import type { CourseHeatmap, HeatmapCell, HeatmapReason, TimetableScore } from '../../registry';
import type { StudentTimetable } from '../api';
import BaseButton from '../../../components/BaseButton.vue';
import GridContainer from './GridContainer.vue';
import Sidebar from './Sidebar.vue';
import CourseCard from './CourseCard.vue';
import { useTimeslotGrid, getTimeslotHour } from '../composables/useTimeslotGrid';
import { $gettext } from '../../../i18n';

const props = defineProps<{
  courses: Course[];
  timeslots: Timeslot[];
  teachers: Teacher[];
  nonTeachingStaffs: NonTeachingStaff[];
  divisions: Division[];
  classrooms: Classroom[];
  subjects?: Subject[];
  selectedTeacherIds: number[];
  selectedNonTeachingStaffIds: number[];
  selectedDivisionIds: number[];
  selectedClassroomIds: number[];
  // Filtre « Élèves » : liste, élèves choisis, morceaux de leur emploi du temps effectif
  // (timetable.ts::studentCourses) et réponses du serveur (pour le bandeau).
  students?: { id: number; label: string; division: string; school_id: number | null }[];
  selectedStudentIds?: number[];
  studentCourses?: Course[];
  studentTimetables?: Record<number, StudentTimetable>;
  weekType?: 'W' | 'A' | 'B';
  loading: boolean;
  selectedCourseIds?: number[];
  schools?: NamedRecord[];
  schoolId?: number | null;
  scoreData?: TimetableScore | null;
  // Score de l'emploi du temps : affiché seulement si un module le fournit (timetable_solver).
  showScore?: boolean;
  periodTypes?: NamedRecord[];
  periods?: GridPeriod[];
  periodTypeId?: number | null;
  periodIds?: number[];
  autoTarget?: boolean;
  layoutMode?: string;
  placementAssistantActive?: boolean;
  // Aide au placement (heatmap par créneau), fournie par un module (timetable_solver, voir
  // modules/timetable_solver/solver.ts) — absente sans lui : l'interrupteur « Placement assisté »
  // n'est alors pas proposé. Retourne `null` quand il n'y a rien à afficher.
  fetchHeatmap?: (courseId: number) => Promise<CourseHeatmap | null>;
  // Placement automatique fourni par un module (bouton « Placer les N » du volet).
  canPlace?: boolean;
  // Ordre des ressources affichées (clés « type:id », timetable.ts::resourceOrder).
  resourceOrder?: string[];
  // Grille d'une fiche (TimetableView.vue, spec.md « Grille temporelle » § 12) : un groupe (pas de
  // filtre « Groupes » dans le visualiseur), pas de barre de filtres, et un volet réduit aux cours
  // non placés de la ressource affichée.
  selectedGroupIds?: number[];
  hideFilterBar?: boolean;
  limitPanelToSelection?: boolean;
  // Jours masqués (réglage du visualiseur, spec.md « Filtres Cumulatifs » § 5) ; une fiche n'en
  // passe pas et montre tous les jours.
  hiddenDays?: number[];
}>();

// Cours composés compact/détaillé et volet des cours à placer : réglages mémorisés du store (le
// panneau de réglages les modifie directement).
const gridStore = useGridStore();
const { isDetailedView, unplacedPanel } = storeToRefs(gridStore);

const emit = defineEmits<{
  (e: 'move', courseId: number, timeslotId: number, weekType?: 'A' | 'B'): void;
  (e: 'unassign', courseId: number): void;
  (e: 'togglePin', courseId: number): void;
  (e: 'selectCourse', courseId: number, event: MouseEvent): void;
  (e: 'clearSelection'): void;
  (e: 'placeCourses', courseIds: number[]): void;
  (e: 'unassignToPanel', courseId: number): void;
  (e: 'resizeCourse', courseId: number, edge: 'top' | 'bottom', deltaMinutes: number): void;
  (e: 'replaceResource', oldKey: string, newKey: string): void;
  (e: 'createCourseAt', payload: { timeslotId: number; durationMinutes: number; resource?: { type: string; id: number } }): void;
  (e: 'addResource', key: string): void;
  (e: 'removeResource', key: string): void;
  (e: 'bringResource', hiddenKey: string, visibleKey: string): void;
  (e: 'update:selectedTeacherIds', value: number[]): void;
  (e: 'update:selectedNonTeachingStaffIds', value: number[]): void;
  (e: 'update:selectedDivisionIds', value: number[]): void;
  (e: 'update:selectedClassroomIds', value: number[]): void;
  (e: 'update:selectedStudentIds', value: number[]): void;
  (e: 'update:weekType', value: 'W' | 'A' | 'B'): void;
  (e: 'reset'): void;
  (e: 'update:periodTypeId', value: number | null): void;
  (e: 'update:periodIds', value: number[]): void;
  (e: 'update:schoolId', value: number | null): void;
  (e: 'update:autoTarget', value: boolean): void;
  (e: 'update:layoutMode', value: string): void;
  (e: 'update:placementAssistantActive', value: boolean): void;
}>();

// `days` : tous les jours de la grille, pour le réglage « Jours » du visualiseur (GridContainer).
const { currentStandardDuration, getCellKey, days: gridDays } = useTimeslotGrid(computed(() => props.timeslots));

const activeResources = computed(() => {
  if (props.layoutMode !== 'resource_columns' && props.layoutMode !== 'resource_grids') return [];
  
  const res: { type: string, id: number, display_name: string }[] = [];
  props.selectedTeacherIds.forEach(id => {
    res.push({ type: 'teacher', id, display_name: _getTeacherName(props.teachers, id) });
  });
  props.selectedDivisionIds.forEach(id => {
    res.push({ type: 'division', id, display_name: _getDivisionName(props.divisions, id) });
  });
  props.selectedClassroomIds.forEach(id => {
    res.push({ type: 'classroom', id, display_name: _getClassroomName(props.classrooms, id) });
  });
  props.selectedNonTeachingStaffIds.forEach(id => {
    res.push({ type: 'non_teaching_staff', id, display_name: _getNonTeachingStaffName(props.nonTeachingStaffs, id) });
  });
  (props.selectedStudentIds || []).forEach(id => {
    res.push({ type: 'student', id, display_name: studentName(id) });
  });
  // Ordre choisi par l'utilisateur (ou fixe en ciblage automatique, timetable.ts::resourceOrder) ;
  // une ressource absente de l'ordre garde l'ordre des types, à la fin.
  const order = props.resourceOrder || [];
  const rank = (r: { type: string; id: number }) => {
    const index = order.indexOf(`${r.type}:${r.id}`);
    return index === -1 ? order.length : index;
  };
  return res.map((r, i) => ({ r, i })).sort((a, b) => rank(a.r) - rank(b.r) || a.i - b.i).map(({ r }) => r);
});

// --- En-têtes des grilles par ressource (archive/proposition_visualiseur_evolutions.md § 5) : toutes les
// ressources, pour le sélecteur qui remplace celle d'une grille, et la précédente / suivante du
// même type, dans l'ordre alphabétique des sélecteurs de la barre.
const RESOURCE_TYPE_LABELS: Record<string, string> = {
  teacher: $gettext('enseignant'), division: $gettext('classe'), classroom: $gettext('salle'), non_teaching_staff: $gettext('personnel'),
  student: $gettext('élève'),
};
function studentName(id: number): string {
  const student = (props.students || []).find(s => s.id === id);
  return student ? `${student.label} (${student.division})` : String(id);
}
const resourcesByType = computed<Record<string, { key: string; label: string }[]>>(() => {
  const byName = (a: { label: string }, b: { label: string }) => a.label.localeCompare(b.label, undefined, { numeric: true });
  return {
    division: props.divisions.map(d => ({ key: `division:${d.id}`, label: _getDivisionName(props.divisions, d.id) })).sort(byName),
    teacher: props.teachers.map(t => ({ key: `teacher:${t.id}`, label: _getTeacherName(props.teachers, t.id) })).sort(byName),
    classroom: props.classrooms.map(c => ({ key: `classroom:${c.id}`, label: _getClassroomName(props.classrooms, c.id) })).sort(byName),
    non_teaching_staff: props.nonTeachingStaffs.map(n => ({ key: `non_teaching_staff:${n.id}`, label: _getNonTeachingStaffName(props.nonTeachingStaffs, n.id) })).sort(byName),
    // Déjà rangés par classe puis par nom : la voisine d'un élève est d'abord dans sa classe.
    student: (props.students || []).map(st => ({ key: `student:${st.id}`, label: `${st.label} (${st.division})` })),
  };
});
const resourceOptions = computed(() => Object.entries(resourcesByType.value).flatMap(([type, list]) =>
  list.map(item => ({ value: item.key, label: `${item.label} · ${RESOURCE_TYPE_LABELS[type]}` }))));
const resourceNeighbors = computed(() => {
  const result: Record<string, { prev?: string; next?: string }> = {};
  for (const list of Object.values(resourcesByType.value)) {
    list.forEach((item, i) => { result[item.key] = { prev: list[i - 1]?.key, next: list[i + 1]?.key }; });
  }
  return result;
});

function getCourseHeight(course: Course) {
  const duration = course.duration_minutes || 30;
  const span = duration / currentStandardDuration.value;
  return `calc(${span} * 100% - 8px + ${span - 1}px)`;
}
const activeDragCells = ref<Record<string, boolean>>({});

// Cours en cours de glisser-déposer (défini au dragstart, effacé au dragend) — sa semaine pilote
// le split de colonnes A/B de BaseGrid.vue (voir attribution_week_type_auto.md, Phase B), sa
// durée pilote l'étendue de l'ombre portée (voir onDragOver/onDragLeave ci-dessous). Ne peut pas
// être lu depuis dataTransfer pendant le survol (dragover) pour des raisons de sécurité
// navigateur (getData n'est disponible qu'au drop) — d'où cet état local dédié.
const draggedCourse = ref<Course | null>(null);
const draggedCourseWeekType = computed(() => draggedCourse.value?.week_type || null);

const heatmapData = ref<Record<string, HeatmapCell>>({});
const isLoadingHeatmap = ref<boolean>(false);
// Depuis la mise en cache du SolverFactory (voir backend/experimental_java_heatmap/README.md
// § 5.1), la Heatmap répond typiquement en 100-500ms — trop court pour afficher un sablier sans
// qu'il ne "clignote" (apparaît et disparaît quasi instantanément, plus perturbant qu'utile).
// On ne montre donc le spinner que si la requête dépasse ce délai ; en dessous, la mise à jour
// de la grille paraît instantanée. Pattern standard (GitHub, Gmail...) pour ce cas précis.
const HEATMAP_SPINNER_DELAY_MS = 300;
let heatmapSpinnerTimer: ReturnType<typeof setTimeout> | null = null;

import { watch } from 'vue';
import { useDataStore } from '../stores/data';
const dataStore = useDataStore();
// Cours dont la carte de chaleur est affichée : celui qu'on glisse (même non sélectionné), sinon
// l'unique cours sélectionné ; aucun sinon, et la grille reste blanche (spec.md, § 5).
const heatmapCourseId = computed<number | null>(() => {
  if (draggedCourse.value) return draggedCourse.value.id;
  return props.selectedCourseIds && props.selectedCourseIds.length === 1 ? props.selectedCourseIds[0] : null;
});
const heatmapCourse = computed(() => heatmapCourseId.value !== null ? props.courses.find(c => c.id === heatmapCourseId.value) || null : null);

// Watcher pour le heatmap
watch(() => [props.placementAssistantActive, heatmapCourseId.value] as const, async ([isActive, courseId]) => {
  if (heatmapSpinnerTimer) {
    clearTimeout(heatmapSpinnerTimer);
    heatmapSpinnerTimer = null;
  }
  hideTooltip();
  if (isActive && props.fetchHeatmap && courseId !== null) {
    heatmapSpinnerTimer = setTimeout(() => {
      isLoadingHeatmap.value = true;
    }, HEATMAP_SPINNER_DELAY_MS);
    try {
      const data = await props.fetchHeatmap(courseId);
      if (data) {
        const mappedData: Record<string, HeatmapCell> = {};
        for (const [tsIdStr, scoreInfo] of Object.entries(data)) {
          const tsId = parseInt(tsIdStr);
          const ts = dataStore.timeslotMap[tsId];
          if (ts) {
            mappedData[getCellKey(ts.day_of_week, getTimeslotHour(ts))] = scoreInfo;
          }
        }
        // Réponse d'un autre cours (sélection ou glisser changés pendant le calcul) : ignorée.
        if (heatmapCourseId.value === courseId) heatmapData.value = mappedData;
      }
    } catch (e) {
      console.error("Erreur Heatmap", e);
    } finally {
      if (heatmapSpinnerTimer) {
        clearTimeout(heatmapSpinnerTimer);
        heatmapSpinnerTimer = null;
      }
      isLoadingHeatmap.value = false;
    }
  } else {
    heatmapData.value = {};
  }
});

function getHeatmapStyle(scoreInfo: HeatmapCell) {
  // `soft` ne porte plus que `stability_penalty` (pur départage, voir plan_migration_multi_solver.md) :
  // un score soft négatif n'est pas un problème à signaler à l'utilisateur, donc seuls hard/medium
  // pilotent la couleur.
  if (scoreInfo.hard < 0) {
    return { backgroundColor: 'rgba(239, 68, 68, 0.15)' }; // Red
  } else if (scoreInfo.medium < 0) {
    return { backgroundColor: 'rgba(245, 158, 11, 0.15)' }; // Orange
  } else {
    return { backgroundColor: 'rgba(16, 185, 129, 0.15)' }; // Green
  }
}

// --- Infobulle du placement assisté (HeatmapTooltip.vue, architecture.md § 15.AL).
const RESOURCE_ICONS: Record<string, string> = {
  teacher_ids: 'teacher',
  division_ids: 'users',
  group_ids: 'users',
  non_teaching_staff_ids: 'briefcase',
  classroom_ids: 'building',
};

// Raisons à présenter : les seules dont l'impact soft est non nul sont des occurrences de
// `stability_penalty` (pur départage interne), pas des règles enfreintes.
function visibleReasons(scoreInfo: HeatmapCell): HeatmapReason[] {
  return (scoreInfo.reasons || []).filter((r) => r.impact_hard !== 0 || r.impact_medium !== 0);
}

// Icônes des types de ressource en conflit, posées dans les cases rouges (lisibles sans survol).
function conflictIcons(scoreInfo: HeatmapCell): string[] {
  const icons = new Set<string>();
  for (const r of visibleReasons(scoreInfo)) {
    if (r.impact_hard < 0 && r.resource && RESOURCE_ICONS[r.resource]) icons.add(RESOURCE_ICONS[r.resource]);
  }
  return [...icons].slice(0, 3);
}

function courseResourceIds(course: Course, resource: string): number[] {
  if (resource === 'classroom_ids') return dataStore.courseClassroomIdsMap[course.id] || [];
  // Relation du cours nommée par la règle en cause (teacher_ids, division_ids…) : une liste d'identifiants.
  const ids = (course as Record<string, unknown>)[resource];
  return Array.isArray(ids) ? ids : [];
}

function resourceName(resource: string, id: number): string {
  if (resource === 'teacher_ids') return getTeacherName(id);
  if (resource === 'division_ids') return getDivisionName(id);
  if (resource === 'classroom_ids') return getClassroomName(id);
  if (resource === 'non_teaching_staff_ids') return _getNonTeachingStaffName(props.nonTeachingStaffs, id);
  if (resource === 'group_ids') return groupsList.value.find((g) => g.id === id)?.display_name || String(id);
  return String(id);
}

function subjectName(course: Course): string {
  const subject = (props.subjects || []).find((s) => s.id === course.subject_id);
  return subject?.short_name || subject?.name || $gettext('Aucune matière');
}

// Public du cours (classes, sinon enseignants) : « avec 6B », « avec Prof X ».
function courseAudience(course: Course, resource: string): string {
  if (resource !== 'division_ids' && course.division_ids?.length) return course.division_ids.map(getDivisionName).join(', ');
  if (resource !== 'teacher_ids' && course.teacher_ids?.length) return course.teacher_ids.map(getTeacherName).join(', ');
  return '';
}

// Cours déjà placés qui occupent, au moment où l'on placerait `course` en (day, hour), une ressource
// de type `resource` qu'il partage avec lui : « Prof X a déjà Maths avec 6B ».
function conflictDetails(course: Course, day: number, hour: number, resource: string): string[] {
  const mine = new Set(courseResourceIds(course, resource));
  if (mine.size === 0) return [];
  const start = hour;
  const end = hour + (course.duration_minutes || currentStandardDuration.value) / 60;
  const related = new Set<number>([course.id, ...(course.parent_id ? [course.parent_id] : []), ...props.courses.filter(c => c.parent_id === course.id).map(c => c.id)]);
  const courseWeek = course.week_type || 'W';
  const details: string[] = [];
  for (const other of props.courses) {
    if (!other.timeslot_id || related.has(other.id)) continue;
    const ts = timeslotMap.value.get(other.timeslot_id);
    if (!ts || ts.day_of_week !== day) continue;
    const otherStart = getTimeslotHour(ts);
    const otherEnd = otherStart + (other.duration_minutes || 0) / 60;
    if (otherEnd <= start + 0.001 || otherStart >= end - 0.001) continue;
    const otherWeek = other.week_type || 'W';
    if (courseWeek !== 'W' && otherWeek !== 'W' && courseWeek !== otherWeek) continue;
    for (const id of courseResourceIds(other, resource)) {
      if (!mine.has(id)) continue;
      const audience = courseAudience(other, resource);
      details.push(audience
        ? $gettext('%{resource} a déjà %{subject} avec %{audience}', { resource: resourceName(resource, id), subject: subjectName(other), audience })
        : $gettext('%{resource} a déjà %{subject}', { resource: resourceName(resource, id), subject: subjectName(other) }));
    }
    if (details.length >= 3) break;
  }
  return details;
}

function buildTooltipInfo(day: number, hour: number): HeatmapTooltipInfo | null {
  const scoreInfo = heatmapData.value[getCellKey(day, hour)];
  const course = heatmapCourse.value;
  if (!scoreInfo || !course) return null;
  const startMinutes = Math.round(hour * 60);
  const endMinutes = startMinutes + (course.duration_minutes || currentStandardDuration.value);
  const reasons: HeatmapTooltipReason[] = visibleReasons(scoreInfo).map((r) => ({
    label: r.label || r.name,
    details: r.impact_hard < 0 && r.resource ? conflictDetails(course, day, hour, r.resource) : [],
    level: r.impact_hard < 0 ? 'hard' : 'medium',
    icon: (r.resource && RESOURCE_ICONS[r.resource]) || (r.impact_hard < 0 ? 'ban' : 'alert-triangle'),
  }));
  return {
    slot: `${dayOfWeekLabel(day)} ${formatTime(startMinutes, { padHour: false })} – ${formatTime(endMinutes, { padHour: false })}`,
    verdict: scoreInfo.hard < 0 ? 'r' : scoreInfo.medium < 0 ? 'o' : 'g',
    reasons,
    hard: scoreInfo.hard,
    medium: scoreInfo.medium,
  };
}

const tooltipAnchor = ref<HTMLElement | null>(null);
const tooltipCell = ref<{ day: number; hour: number } | null>(null);
const tooltipInfo = computed(() => tooltipCell.value ? buildTooltipInfo(tooltipCell.value.day, tooltipCell.value.hour) : null);

function showTooltip(day: number, hour: number, anchor: HTMLElement | null) {
  if (!anchor || !heatmapData.value[getCellKey(day, hour)]) return;
  tooltipAnchor.value = anchor;
  tooltipCell.value = { day, hour };
}

function hideTooltip() {
  tooltipAnchor.value = null;
  tooltipCell.value = null;
}

function onHeatmapEnter(day: number, hour: number, event: MouseEvent) {
  showTooltip(day, hour, event.currentTarget as HTMLElement);
}

function onHeatmapLeave() {
  hideTooltip();
}

// --- Désélection au clic extérieur et à Échap (spec.md, « Sélection des Cours » § 6). Les cartes de
// cours arrêtent leur clic ; la fiche T et ses menus sont téléportés hors de la grille.
const INTERACTIVE = 'button, input, select, textarea, a, label, summary, [role="button"], [role="option"], [role="radio"], [role="switch"], [role="combobox"], [contenteditable="true"]';

function onBackgroundClick(event: MouseEvent) {
  if (!props.selectedCourseIds || props.selectedCourseIds.length === 0) return;
  if (event.ctrlKey || event.metaKey || event.shiftKey) return;
  const target = event.target as HTMLElement | null;
  if (target?.closest(INTERACTIVE)) return;
  emit('clearSelection');
}

function onDocumentKeydown(event: KeyboardEvent) {
  if (event.key !== 'Escape' || event.defaultPrevented) return;
  if (!props.selectedCourseIds || props.selectedCourseIds.length === 0) return;
  const active = document.activeElement as HTMLElement | null;
  if (active?.closest('input, select, textarea, [contenteditable="true"], [role="listbox"], [role="dialog"], .course-popin-container')) return;
  if (document.querySelector('[aria-modal="true"]')) return;
  emit('clearSelection');
}

onMounted(() => document.addEventListener('keydown', onDocumentKeydown));
onUnmounted(() => document.removeEventListener('keydown', onDocumentKeydown));

// --- Volet des cours à placer (réglage « Afficher le volet « Cours à placer » », spec.md § 2).
// Cours du volet : tous, ou (grille d'une fiche) ceux de la ressource affichée.
const panelCourses = computed(() => props.limitPanelToSelection
  ? props.courses.filter(c => c.timeslot_id === null && !c.parent_id && matchesSelection(c))
  : props.courses);
const unassignedCount = computed(() => panelCourses.value.filter(c => c.timeslot_id === null && !c.parent_id).length);
const sidebarTemporarilyOpen = ref(false);
// Replié par sa croix : reste en languette jusqu'à ce qu'on la touche (ou qu'il n'y ait plus rien à placer).
const sidebarClosed = ref(false);
const sidebarSettingVisible = computed(() => unplacedPanel.value === 'always' || (unplacedPanel.value === 'auto' && unassignedCount.value > 0));
const sidebarVisible = computed(() => (sidebarSettingVisible.value && !sidebarClosed.value) || (sidebarTemporarilyOpen.value && unassignedCount.value > 0));
function closeSidebar() {
  sidebarClosed.value = true;
  sidebarTemporarilyOpen.value = false;
}
// Languette : quand le volet est masqué (« Jamais »), et toujours sur téléphone, où le volet ne
// s'ouvre qu'à la demande, en tiroir (GridContainer.vue).
const sidebarTabLabel = computed(() => unassignedCount.value > 0
  ? $ngettext('%{count} à placer', '%{count} à placer', unassignedCount.value, { count: unassignedCount.value })
  : null);
watch(unassignedCount, (n) => { if (n === 0) { sidebarTemporarilyOpen.value = false; sidebarClosed.value = false; } });

// Cours à placer par ressource, pour les sélecteurs de la barre de filtres.
const pendingCounts = computed(() => {
  const counts: Record<string, Record<number, number>> = { teacher: {}, non_teaching_staff: {}, division: {}, classroom: {} };
  const add = (type: string, ids: number[] | undefined) => {
    for (const id of ids || []) counts[type][id] = (counts[type][id] || 0) + 1;
  };
  for (const c of props.courses) {
    if (c.timeslot_id !== null || c.parent_id) continue;
    add('teacher', c.teacher_ids);
    add('non_teaching_staff', c.non_teaching_staff_ids);
    add('division', courseDivisionIds(c));
    add('classroom', dataStore.courseClassroomIdsMap[c.id]);
  }
  return counts;
});

// Cases occupées par le cours glissé s'il était déposé en partant de (day, hour) — de son début
// à sa fin, pas seulement le créneau survolé — pour que l'ombre portée prévisualise fidèlement
// tout l'emplacement final, pas juste son point de départ.
function occupiedCellSuffixes(day: number, hour: number, weekHalf?: 'A' | 'B'): string[] {
  const stepHours = currentStandardDuration.value / 60;
  const duration = draggedCourse.value?.duration_minutes || currentStandardDuration.value;
  const steps = Math.max(1, Math.round(duration / currentStandardDuration.value));
  const suffix = weekHalf ? `-${weekHalf}` : '';
  const keys: string[] = [];
  for (let i = 0; i < steps; i++) {
    keys.push(getCellKey(day, hour + i * stepHours) + suffix);
  }
  return keys;
}

function onDragOver(day: number, hour: number, event: DragEvent, weekHalf?: 'A' | 'B') {
  // Une ressource glissée depuis la fiche T (vers l'en-tête d'une grille) n'est pas un cours.
  if (!draggedCourse.value) return;
  occupiedCellSuffixes(day, hour, weekHalf).forEach(key => { activeDragCells.value[key] = true; });
  // Infobulle de la case visée pendant le glisser (le title natif ne s'y affiche jamais).
  if (!tooltipCell.value || tooltipCell.value.day !== day || tooltipCell.value.hour !== hour) {
    const cell = (event.target as HTMLElement | null)?.closest('.sub-cell') as HTMLElement | null;
    showTooltip(day, hour, cell);
  }
}

function onDragLeave(day: number, hour: number, event: DragEvent, weekHalf?: 'A' | 'B') {
  occupiedCellSuffixes(day, hour, weekHalf).forEach(key => { activeDragCells.value[key] = false; });
}

function getTimeslot(day: number, hour: number): Timeslot | undefined {
  return dataStore.getTimeslot(day, hour);
}

// Durée à la souris (archive/proposition_visualiseur_evolutions.md § 8) : réglage « Changer la durée à la
// souris », cours placé, non verrouillé, simple (pas un cours composé parent, dont la durée se déduit
// de ses enfants), et pointeur précis (pas sur écran tactile : appuyer-étirer y fait défiler).
const finePointer = typeof window !== 'undefined' && typeof window.matchMedia === 'function'
  ? window.matchMedia('(pointer: fine)').matches : true;
// --- Créer un cours en dessinant une plage (archive/proposition_visualiseur_evolutions.md § 6) : appuyer dans
// une case vide, étirer dans la même colonne de jour, relâcher. Un simple clic (sans changer de
// case) garde son sens : il désélectionne. Réglage « Créer un cours en dessinant », droit de créer
// des cours, pointeur précis.
const canCreateCourses = ref(false);
fetchResourceAccess('courses').then((access) => { canCreateCourses.value = access.create; });
const drawing = ref<{ day: number; start: number; end: number; resource?: { type: string; id: number }; x: number; y: number } | null>(null);

function onCellMouseDown(day: number, hour: number, event: MouseEvent, resource?: { type: string; id: number }) {
  if (event.button !== 0 || !gridStore.drawToCreate || !finePointer || !canCreateCourses.value) return;
  if ((event.target as HTMLElement | null)?.closest('.placed-course, button, input, select, a')) return;
  if (!getTimeslot(day, hour)) return;
  event.preventDefault(); // pas de sélection de texte pendant le geste
  drawing.value = { day, start: hour, end: hour, resource, x: event.clientX, y: event.clientY };
  document.addEventListener('mousemove', onDrawMove);
  document.addEventListener('mouseup', onDrawEnd, { once: true });
}

function onCellMouseEnter(day: number, hour: number) {
  const d = drawing.value;
  if (d && day === d.day && getTimeslot(day, hour)) d.end = hour;
}

function onDrawMove(event: MouseEvent) {
  if (drawing.value) { drawing.value.x = event.clientX; drawing.value.y = event.clientY; }
}

function drawRange(d: { start: number; end: number }) {
  const step = currentStandardDuration.value / 60;
  const from = Math.min(d.start, d.end);
  return { from, to: Math.max(d.start, d.end) + step };
}

function onDrawEnd() {
  document.removeEventListener('mousemove', onDrawMove);
  const d = drawing.value;
  drawing.value = null;
  if (!d || d.start === d.end) return;
  const { from, to } = drawRange(d);
  const ts = getTimeslot(d.day, from);
  if (!ts) return;
  emit('createCourseAt', { timeslotId: ts.id, durationMinutes: Math.round((to - from) * 60), resource: d.resource });
}

onUnmounted(() => document.removeEventListener('mousemove', onDrawMove));

// Cases de l'aperçu (même ombre que le glisser-déposer) et étiquette qui suit le pointeur.
const drawCells = computed<Record<string, boolean>>(() => {
  const d = drawing.value;
  if (!d || d.start === d.end) return {};
  const { from, to } = drawRange(d);
  const step = currentStandardDuration.value / 60;
  const cells: Record<string, boolean> = {};
  for (let h = from; h < to - 0.001; h += step) cells[getCellKey(d.day, h)] = true;
  return cells;
});
const gridShadowCells = computed(() => ({ ...activeDragCells.value, ...drawCells.value }));
const drawLabel = computed(() => {
  const d = drawing.value;
  if (!d || d.start === d.end) return '';
  const { from, to } = drawRange(d);
  const start = Math.round(from * 60);
  const end = Math.round(to * 60);
  return `${dayOfWeekLabel(d.day)} ${formatTime(start, { padHour: false })} – ${formatTime(end, { padHour: false })} · ${formatDuration(end - start)}`;
});

function isResizable(course: Course): boolean {
  // Pas sur un morceau d'élève : sa durée n'est pas celle du cours.
  return gridStore.resizeGestures && finePointer && !!course.timeslot_id && !course.is_pinned && !parentIdsSet.value.has(course.id) && !course.student_piece;
}
function courseStartMinutes(course: Course): number | undefined {
  const ts = course.timeslot_id ? timeslotMap.value.get(course.timeslot_id) : undefined;
  return ts ? ts.minutes_from_midnight : undefined;
}

// Aucune ressource choisie : la grille montre tous les cours.
const noSelection = computed(() => props.selectedTeacherIds.length === 0 && props.selectedDivisionIds.length === 0
  && props.selectedClassroomIds.length === 0 && props.selectedNonTeachingStaffIds.length === 0
  && !(props.selectedStudentIds || []).length && !(props.selectedGroupIds || []).length);
// Cours entier d'une des ressources choisies (un élève n'a que des morceaux, voir displayedItems).
function matchesSelection(course: Course): boolean {
  const some = (ids: number[] | undefined, selected: number[] | undefined) => !!ids && !!selected && selected.length > 0 && ids.some(id => selected.includes(id));
  return some(course.teacher_ids, props.selectedTeacherIds)
    || some(courseDivisionIds(course), props.selectedDivisionIds)
    || some(dataStore.courseClassroomIdsMap[course.id], props.selectedClassroomIds)
    || some(course.non_teaching_staff_ids, props.selectedNonTeachingStaffIds)
    || some(course.group_ids, props.selectedGroupIds);
}

const parentIdsSet = computed(() => {
  return new Set(props.courses.map(c => c.parent_id).filter(id => id != null));
});

// Cours composés partiels (une ressource portée par aucune séance) : en vue détaillée, affichés d'un
// bloc à la place de leurs séances, pour que rien de ce qu'ils réservent ne disparaisse de la grille
// (proposition_decomposition_cours.md, D9).
const partialParentIdsSet = computed(() => new Set(props.courses
  .filter(c => parentIdsSet.value.has(c.id) && c.decomposition_status !== 'FULLY_VENTILATED')
  .map(c => c.id)));

const displayedCourses = computed(() => {
  const selectedWeek = props.weekType || 'W';
  return props.courses.filter(course => {
    if (!course.timeslot_id) return false;

    // Filtre de granularité
    if (isDetailedView.value) {
      // detailed : les séances à la place de leur cours, sauf pour un cours composé partiel (D9)
      if (parentIdsSet.value.has(course.id) && !partialParentIdsSet.value.has(course.id)) return false;
      if (course.parent_id != null && partialParentIdsSet.value.has(course.parent_id)) return false;
    } else {
      if (course.parent_id !== null) return false; // compact: exclut les enfants
    }

    // Filtre par semaine
    if (selectedWeek !== 'W') {
      const courseWeek = course.week_type || 'W';
      if (courseWeek !== 'W' && courseWeek !== selectedWeek) return false;
    }

    return noSelection.value || matchesSelection(course);
  });
});

// Cours affichés, morceaux des élèves compris (archive/proposition_visualiseur_evolutions.md § 4) : un
// morceau ne passe pas par le filtre de granularité (le serveur part des cours simples) ; en vue
// assemblée, il s'efface devant le cours entier déjà affiché par une autre ressource.
const displayedItems = computed<Course[]>(() => {
  const selectedWeek = props.weekType || 'W';
  const pieces = (props.studentCourses || []).filter(c => selectedWeek === 'W' || c.week_type === 'W' || c.week_type === selectedWeek);
  if (pieces.length === 0) return displayedCourses.value;
  if (props.layoutMode !== 'merged') return [...displayedCourses.value, ...pieces];
  const shown = new Set(displayedCourses.value.map(c => c.id));
  const seen = new Set<string>();
  return [...displayedCourses.value, ...pieces.filter(p => {
    const slotKey = `${p.id}-${p.timeslot_id}-${p.week_type}`;
    if (shown.has(p.id) || seen.has(slotKey)) return false;
    seen.add(slotKey);
    return true;
  })];
});

// Un cours entier appartient aux grilles de ses ressources ; un morceau, à la grille de son élève.
function belongsTo(c: Course, res: { type: string; id: number }): boolean {
  if (c.student_piece) return res.type === 'student' && c.student_piece.student_id === res.id;
  if (res.type === 'teacher') return !!c.teacher_ids && c.teacher_ids.includes(res.id);
  // Une classe montre aussi les cours de ses groupes et de ses parties (spec.md, « Ce que montre une classe »).
  if (res.type === 'division') return courseDivisionIds(c).includes(res.id);
  if (res.type === 'classroom') return (dataStore.courseClassroomIdsMap[c.id] || []).includes(res.id);
  if (res.type === 'non_teaching_staff') return !!c.non_teaching_staff_ids && c.non_teaching_staff_ids.includes(res.id);
  if (res.type === 'group') return !!c.group_ids && c.group_ids.includes(res.id);
  return false;
}
const itemKey = (c: Course) => c.student_piece?.key ?? String(c.id);

// Bandeau de la vue élève : « Paul Martin — 4e B · groupes : 4B G1 — au 27/12/2026 ».
const studentBanner = computed(() => (props.selectedStudentIds || []).flatMap(id => {
  const data = props.studentTimetables?.[id];
  if (!data) return [];
  const date = new Date(data.date + 'T00:00:00').toLocaleDateString();
  const where = [data.student.division, ...data.student.groups].filter(Boolean).join(', ');
  return [$gettext('%{name} (%{where}) — au %{date}', { name: data.student.name, where: where || $gettext('sans classe'), date })];
}));

const timeslotMap = computed(() => {
  const map = new Map<number, Timeslot>();
  props.timeslots.forEach(ts => map.set(ts.id, ts));
  return map;
});

const overlapInfoMap = computed(() => {
  const info = new Map<string, { index: number, count: number }>();
  
  // Cours d'un jour avec ses heures de début et de fin (en heures décimales).
  type ClusterItem = { course: Course; start: number; end: number };
  const computeClusterInfo = (coursesSubset: Course[], prefixKey: string) => {
    const coursesByDay = new Map<number, ClusterItem[]>();
    coursesSubset.forEach(c => {
      const ts = timeslotMap.value.get(c.timeslot_id!);
      if (!ts) return;
      const start = getTimeslotHour(ts);
      if (!coursesByDay.has(ts.day_of_week)) coursesByDay.set(ts.day_of_week, []);
      coursesByDay.get(ts.day_of_week)!.push({
        course: c,
        start,
        end: start + (c.duration_minutes || 0) / 60
      });
    });

    for (const dayCourses of coursesByDay.values()) {
      dayCourses.sort((a, b) => a.start - b.start || b.end - a.end);
      let currentCluster: ClusterItem[] = [];
      let clusterEnd = 0;
      
      const processCluster = (cluster: ClusterItem[]) => {
        if (cluster.length === 0) return;
        const columns: ClusterItem[][] = [];
        for (const item of cluster) {
          let placed = false;
          for (let i = 0; i < columns.length; i++) {
            const col = columns[i];
            const lastItemInCol = col[col.length - 1];
            if (lastItemInCol.end <= item.start + 0.001) {
              col.push(item);
              placed = true;
              break;
            }
          }
          if (!placed) columns.push([item]);
        }
        const count = columns.length;
        for (let i = 0; i < columns.length; i++) {
          for (const item of columns[i]) {
            info.set(`${prefixKey}_${itemKey(item.course)}`, { index: i, count: count });
          }
        }
      };
      
      for (const item of dayCourses) {
        if (currentCluster.length === 0) {
          currentCluster.push(item);
          clusterEnd = item.end;
        } else {
          if (item.start < clusterEnd - 0.001) {
            currentCluster.push(item);
            clusterEnd = Math.max(clusterEnd, item.end);
          } else {
            processCluster(currentCluster);
            currentCluster = [item];
            clusterEnd = item.end;
          }
        }
      }
      processCluster(currentCluster);
    }
  };

  if (props.layoutMode === 'merged' || activeResources.value.length === 0) {
    computeClusterInfo(displayedItems.value, 'merged');
  } else {
    // Mode dégroupé (ressource_grids ou ressource_columns) : on calcule les chevauchements colonne par colonne
    for (const res of activeResources.value) {
      computeClusterInfo(displayedItems.value.filter(c => belongsTo(c, res)), `${res.type}_${res.id}`);
    }
  }
  
  return info;
});

function getOverlapInfo(course: Course, resource?: { type: string, id: number } | null) {
  const prefix = (props.layoutMode === 'merged' || !resource) ? 'merged' : `${resource.type}_${resource.id}`;
  return overlapInfoMap.value.get(`${prefix}_${itemKey(course)}`) || { index: 0, count: 1 };
}

// Cours affichés rangés par créneau (audit FRONT-5) : chaque cellule lit les cours de son créneau
// au lieu de filtrer tous les cours affichés, soit O(cellules × cours) à chaque rendu — le coût
// explosait en mode « une grille par ressource ». Recalculé seulement quand les cours affichés
// changent.
const coursesByTimeslot = computed(() => {
  const byTimeslot = new Map<number, Course[]>();
  for (const course of displayedItems.value) {
    if (course.timeslot_id === null || course.timeslot_id === undefined) continue;
    const list = byTimeslot.get(course.timeslot_id);
    if (list) list.push(course);
    else byTimeslot.set(course.timeslot_id, [course]);
  }
  return byTimeslot;
});

function getCoursesAt(day: number, hour: number, resource?: { type: string, id: number } | null): Course[] {
  const ts = getTimeslot(day, hour);
  if (!ts) return [];

  const result = coursesByTimeslot.value.get(ts.id) ?? [];
  return resource ? result.filter(c => belongsTo(c, resource)) : result;
}

import { getTeacherName as _getTeacherName, getDivisionName as _getDivisionName, getClassroomName as _getClassroomName, getNonTeachingStaffName as _getNonTeachingStaffName, onCourseDragStart } from '../resourceNames';
import { $ngettext } from '../../../i18n';

function getTeacherName(id: number) {
  return _getTeacherName(props.teachers, id);
}

function getDivisionName(id: number) {
  return _getDivisionName(props.divisions, id);
}

function getClassroomName(id: number | null) {
  return _getClassroomName(props.classrooms, id);
}

function onDragStart(event: DragEvent, courseId: number) {
  onCourseDragStart(event, courseId);
  draggedCourse.value = props.courses.find(c => c.id === courseId) || null;
}

function onDragEnd() {
  draggedCourse.value = null;
  hideTooltip();
  // Filet de sécurité : drop() ne déclenche jamais dragleave sur sa propre cible (l'un ou
  // l'autre se produit, jamais les deux — voir la spec HTML5 Drag and Drop), donc la case sur
  // laquelle le cours atterrit restait grisée indéfiniment sans ce nettoyage global. dragend se
  // déclenche systématiquement en tout dernier, quelle que soit l'issue du glisser (drop réussi,
  // annulé, relâché hors zone valide) — un seul point de nettoyage suffit, pas besoin de traquer
  // précisément quelles cases éteindre au cas par cas.
  activeDragCells.value = {};
}

function onDrop(day: number, hour: number, event: DragEvent, weekHalf?: 'A' | 'B') {
  // Nettoyage synchrone ICI plutôt que de compter uniquement sur onDragEnd (dragend) : déplacer
  // un cours déjà placé fait changer sa cellule de rendu (retiré de l'ancienne case, ajouté à la
  // nouvelle — des blocs v-for différents, pas un simple réordonnancement), donc le nœud DOM
  // source peut être détruit par la réactivité Vue avant que le navigateur n'ait dispatché
  // dragend dessus — auquel cas dragend ne se déclenche jamais et le nettoyage n'arrivait pas.
  // onDragEnd reste nécessaire pour le cas d'un glisser annulé (aucun drop, Échap, hors zone).
  activeDragCells.value = {};
  hideTooltip();

  const ts = getTimeslot(day, hour);
  if (!ts) return;

  const courseIdStr = event.dataTransfer?.getData('text/plain');
  if (!courseIdStr) return;

  const courseId = Number(courseIdStr);

  // weekHalf n'est fourni que si le cours glissé n'est pas W (zones de dépose scindées, voir
  // BaseGrid.vue) — un cours W n'envoie jamais de week_type, il garde sa valeur (voir aussi la
  // garde backend Course.update() qui refuse toute bascule W->A/B "lors du placement").
  emit('move', courseId, ts.id, weekHalf);
}

// Les couleurs des cours proviennent maintenant directement de la base de données (champ subject.color)
</script>

<style scoped>
.student-banner { display: flex; gap: 10px; align-items: flex-start; margin: 0 16px 8px; padding: 8px 12px; border: 1px solid var(--color-border); border-left: 3px solid var(--color-accent); border-radius: var(--radius-control); background: var(--color-accent-subtle); font-size: var(--text-sm); color: var(--color-text); }
.student-banner > :first-child { margin-top: 2px; color: var(--color-accent); flex: none; }
.student-banner-hint { color: var(--color-text-secondary); }
.draw-label {
  position: fixed; z-index: 2000; pointer-events: none; white-space: nowrap;
  background: var(--color-text); color: var(--color-surface); border-radius: var(--radius-control);
  padding: 4px 8px; font-size: var(--text-xs); font-weight: 600; box-shadow: var(--shadow-md);
}
.unassign-btn {
  background: transparent;
  border: none;
  color: var(--color-text-muted);
  cursor: pointer;
  padding: 2px;
  border-radius: var(--radius-control);
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all var(--transition-fast);
  opacity: 0.6;
}
.unassign-btn:hover {
  color: var(--color-danger);
  background-color: rgba(239, 68, 68, 0.15);
  opacity: 1;
}
.unassign-btn svg {
  width: 12px;
  height: 12px;
}
.pin-btn {
  background: transparent;
  border: none;
  color: var(--color-text-muted);
  cursor: pointer;
  padding: 2px;
  border-radius: var(--radius-control);
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all var(--transition-fast);
  opacity: 0.6;
}
.pin-btn:hover, .pin-btn.is-pinned {
  color: var(--color-warning, var(--color-warning));
  opacity: 1;
}
.pin-btn.is-pinned {
  background-color: rgba(245, 158, 11, 0.15);
}
.lock-icon {
  width: 12px;
  height: 12px;
}
.placed-course.is-pinned-card {
  border-left: 3px solid var(--color-warning, var(--color-warning)) !important;
}

.heatmap-icons {
  position: absolute;
  top: 3px;
  right: 3px;
  display: flex;
  gap: 2px;
  pointer-events: none;
  --icon-size: 11px;
}

.heatmap-icons :deep(.base-icon) {
  box-sizing: content-box;
  padding: 2px;
  border-radius: 3px;
  background: var(--color-surface);
  border: 1px solid var(--color-danger-border, rgba(239, 68, 68, 0.35));
  color: var(--color-danger);
}

.heatmap-loading {
  pointer-events: none;
}

.heatmap-overlay {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  pointer-events: auto;
  z-index: 1;
  transition: background-color 0.2s ease;
}
</style>
