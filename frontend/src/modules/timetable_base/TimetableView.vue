<template>
  <!-- Grille interactive de l'emploi du temps (panneau « TimetableGrid ») : page entière du
       visualiseur, ou onglet « Emploi du temps » d'une fiche (nœud « panel » de GenericForm, qui
       fournit `panel.context` ; spec.md « Grille temporelle » § 12). -->
  <main class="main-layout" :style="{ height: embedded ? '100%' : 'var(--app-height)', overflow: 'hidden', display: 'flex', flexDirection: 'column' }">
    <TimetableGrid
      v-bind="viewBindings"
      :courses="courses"
      :timeslots="timeslots"
      :teachers="teachers"
      :nonTeachingStaffs="nonTeachingStaffs"
      :divisions="divisions"
      :classrooms="classrooms"
      :subjects="subjectsList"
      :schools="host.schools.value"
      v-model:placementAssistantActive="placementAssistantActive"
      :periodTypes="host.periodTypes.value"
      :periods="periodsList"
      :loading="host.loading.value"
      :scoreData="scoreData"
      :showScore="showScore"
      :selectedCourseIds="selectedCourseIds"
      :fetchHeatmap="fetchHeatmap"
      :canPlace="placementAvailable()"
      @placeCourses="(ids: number[]) => placeCourses(ids, 'unplaced_panel')"
      @unassignToPanel="unassignToPanel"
      @resizeCourse="onResizeCourse"
      @createCourseAt="onCreateCourseAt"
      @move="onMoveCourse"
      @unassign="onUnassignCourse"
      @togglePin="onTogglePinCourse"
      @selectCourse="(id: number, ev: MouseEvent) => toggleCourseSelection(id, ev, embedded)"
      @clearSelection="clearCourseSelection"
      @reset="onReset"
    />
    <PlacementConflictDialog
      :conflict="pendingConflict"
      :courses="courses"
      :timeslots="timeslots"
      :canReplace="placementAvailable()"
      @cancel="cancelConflict"
      @swap="resolveConflictBySwap"
      @displace="resolveConflictByDisplacing"
    />
    <QuickCourseDialog
      :creation="pendingCreation"
      :timeslots="timeslots"
      :subjects="subjectsList"
      :divisions="divisions"
      :teachers="teachers"
      @cancel="cancelCourseCreation"
      @create="createAndPlaceCourse"
      @more="openFullCourseCreation"
    />
  </main>
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, onUnmounted, watch } from 'vue';
import type { Ref } from 'vue';
import { storeToRefs } from 'pinia';
import { getAppHost } from '../registry';
import { useGridStore } from '../../stores/grid';
import type { GridLayoutMode } from '../../stores/grid';
import {
  courses, timeslots, teachers, nonTeachingStaffs, divisions, classrooms, subjectsList, periodsList,
  schoolId, selectedTeacherIds, selectedNonTeachingStaffIds, selectedDivisionIds, selectedClassroomIds,
  weekType, periodTypeId, periodIds, scoreData, scoreAvailable, heatmapProvider,
  onMoveCourse, onUnassignCourse, onTogglePinCourse, toggleCourseSelection, clearCourseSelection, onReset,
  placeCourses, placementAvailable, unassignToPanel,
  pendingConflict, cancelConflict, resolveConflictBySwap, resolveConflictByDisplacing, onResizeCourse,
  resourceOrder, setResourceFilter, replaceResource, addResource, removeResource, bringResourceTo,
  students, selectedStudentIds, studentCourses, studentTimetables,
  pendingCreation, startCourseCreation, cancelCourseCreation, createAndPlaceCourse, openFullCourseCreation,
  undoLast,
} from './timetable';
import { useTimetableLists } from './useTimetableLists';
import { useFormResourceSelection } from './formResourceSelection';
import { useStudentTimetables } from './studentTimetables';

const props = defineProps<{ panel: any }>();

const TimetableGrid = defineAsyncComponent(() => import('./components/TimetableGrid.vue'));
const PlacementConflictDialog = defineAsyncComponent(() => import('./components/PlacementConflictDialog.vue'));
const QuickCourseDialog = defineAsyncComponent(() => import('./components/QuickCourseDialog.vue'));

const host = getAppHost();
const { autoTarget, layoutMode, placementAssistantActive, selectedCourseIds } = storeToRefs(useGridStore());
const showScore = computed(() => scoreAvailable());
const fetchHeatmap = computed(() => heatmapProvider());

useTimetableLists();

// --- Visualiseur (page entière) : filtres, semaines et mise en page partagés (timetable.ts, store de
// la grille), modifiés par la barre de filtres et les en-têtes de grille.
function sharedBindings() {
  return {
    schoolId: schoolId.value,
    'onUpdate:schoolId': (id: number | null) => { schoolId.value = id; },
    selectedTeacherIds: selectedTeacherIds.value,
    selectedNonTeachingStaffIds: selectedNonTeachingStaffIds.value,
    selectedDivisionIds: selectedDivisionIds.value,
    selectedClassroomIds: selectedClassroomIds.value,
    selectedStudentIds: selectedStudentIds.value,
    'onUpdate:selectedTeacherIds': (ids: number[]) => setResourceFilter('teacher', ids),
    'onUpdate:selectedNonTeachingStaffIds': (ids: number[]) => setResourceFilter('non_teaching_staff', ids),
    'onUpdate:selectedDivisionIds': (ids: number[]) => setResourceFilter('division', ids),
    'onUpdate:selectedClassroomIds': (ids: number[]) => setResourceFilter('classroom', ids),
    'onUpdate:selectedStudentIds': (ids: number[]) => setResourceFilter('student', ids),
    students: students.value,
    studentCourses: studentCourses.value,
    studentTimetables: studentTimetables.value,
    resourceOrder: resourceOrder.value,
    onReplaceResource: replaceResource,
    onAddResource: addResource,
    onRemoveResource: removeResource,
    onBringResource: bringResourceTo,
    weekType: weekType.value,
    'onUpdate:weekType': (value: 'W' | 'A' | 'B') => { weekType.value = value; },
    periodTypeId: periodTypeId.value,
    'onUpdate:periodTypeId': (value: number | null) => { periodTypeId.value = value; },
    periodIds: periodIds.value,
    'onUpdate:periodIds': (value: number[]) => { periodIds.value = value; },
    autoTarget: autoTarget.value,
    'onUpdate:autoTarget': (value: boolean) => { autoTarget.value = value; },
    layoutMode: layoutMode.value,
    'onUpdate:layoutMode': (value: string) => { layoutMode.value = value as GridLayoutMode; },
  };
}

// --- Onglet « Emploi du temps » d'une fiche : la seule ressource de la fiche, les deux semaines,
// toute l'année, une grille, sans barre de filtres ; rien n'est écrit dans l'état partagé (ouvrir
// une fiche ne change pas le visualiseur). Les données et les gestes restent ceux du module.
const embedded = !!props.panel?.context;
const formSelection = useFormResourceSelection(computed(() => props.panel?.context));
const formStudents: { studentTimetables: Ref<Record<number, any>>; studentCourses: Ref<any[]> } | null = embedded
  ? useStudentTimetables(formSelection.student, courses, (message) => host.notify('error', message))
  : null;

function formBindings() {
  return {
    schoolId: null,
    selectedTeacherIds: formSelection.teacher.value,
    selectedNonTeachingStaffIds: formSelection.non_teaching_staff.value,
    selectedDivisionIds: formSelection.division.value,
    selectedClassroomIds: formSelection.classroom.value,
    selectedGroupIds: formSelection.group.value,
    selectedStudentIds: formSelection.student.value,
    students: [],
    studentCourses: formStudents?.studentCourses.value ?? [],
    studentTimetables: formStudents?.studentTimetables.value ?? {},
    resourceOrder: [],
    weekType: 'W' as const,
    periodTypeId: null,
    periodIds: [],
    autoTarget: false,
    layoutMode: 'merged' as const,
    hideFilterBar: true,
    limitPanelToSelection: true,
  };
}

const viewBindings = computed(() => (embedded ? formBindings() : sharedBindings()));

// La fiche T d'un cours de la fiche ne survit pas à la fiche : autre enregistrement, ou fiche fermée.
if (embedded) {
  watch(() => (props.panel?.context?.recordIds || []).join(','), () => clearCourseSelection());
  onUnmounted(() => clearCourseSelection());
}

// Création en dessinant : dans une fiche, la ressource de la fiche est proposée (classe ou
// enseignant), jamais les filtres du visualiseur.
function onCreateCourseAt(payload: { timeslotId: number; durationMinutes: number; resource?: { type: string; id: number } }) {
  if (!embedded) { startCourseCreation(payload); return; }
  startCourseCreation({ ...payload, resource: payload.resource ?? formSelection.single.value ?? undefined, useFilters: false, weekType: 'W' });
}

// Ctrl+Z (⌘Z) annule le dernier geste sur la grille (spec.md, « Annuler un geste sur la grille ») :
// pas pendant la saisie dans un champ, ni quand une fenêtre modale est ouverte (elle a ses propres
// raccourcis) ; la fiche T, non modale, ne l'empêche pas.
function onUndoKey(event: KeyboardEvent) {
  if (!(event.ctrlKey || event.metaKey) || event.shiftKey || event.altKey || event.key.toLowerCase() !== 'z') return;
  const target = event.target as HTMLElement | null;
  if (target?.closest('input, textarea, select, [contenteditable="true"]')) return;
  if (document.querySelector('[aria-modal="true"], [role="alertdialog"]')) return;
  event.preventDefault();
  undoLast();
}
onMounted(() => document.addEventListener('keydown', onUndoKey));
onUnmounted(() => document.removeEventListener('keydown', onUndoKey));
</script>
