<template>
  <!-- Grille interactive de l'emploi du temps (panneau « TimetableGrid », page entière). -->
  <main class="main-layout" style="height: var(--app-height); overflow: hidden; display: flex; flex-direction: column;">
    <TimetableGrid
      :courses="courses"
      :timeslots="timeslots"
      :teachers="teachers"
      :nonTeachingStaffs="nonTeachingStaffs"
      :divisions="divisions"
      :classrooms="classrooms"
      :subjects="subjectsList"
      :schools="host.schools.value"
      v-model:schoolId="schoolId"
      :selectedTeacherIds="selectedTeacherIds"
      :selectedNonTeachingStaffIds="selectedNonTeachingStaffIds"
      :selectedDivisionIds="selectedDivisionIds"
      :selectedClassroomIds="selectedClassroomIds"
      @update:selectedTeacherIds="(ids: number[]) => setResourceFilter('teacher', ids)"
      @update:selectedNonTeachingStaffIds="(ids: number[]) => setResourceFilter('non_teaching_staff', ids)"
      @update:selectedDivisionIds="(ids: number[]) => setResourceFilter('division', ids)"
      @update:selectedClassroomIds="(ids: number[]) => setResourceFilter('classroom', ids)"
      :students="students"
      :selectedStudentIds="selectedStudentIds"
      @update:selectedStudentIds="(ids: number[]) => setResourceFilter('student', ids)"
      :studentCourses="studentCourses"
      :studentTimetables="studentTimetables"
      :resourceOrder="resourceOrder"
      @replaceResource="replaceResource"
      @addResource="addResource"
      @removeResource="removeResource"
      @bringResource="bringResourceTo"
      v-model:weekType="weekType"
      v-model:periodTypeId="periodTypeId"
      v-model:periodIds="periodIds"
      v-model:autoTarget="autoTarget"
      v-model:layoutMode="layoutMode"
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
      @createCourseAt="startCourseCreation"
      @move="onMoveCourse"
      @unassign="onUnassignCourse"
      @togglePin="onTogglePinCourse"
      @selectCourse="toggleCourseSelection"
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
import { computed, defineAsyncComponent, onMounted, onUnmounted } from 'vue';
import { storeToRefs } from 'pinia';
import { getAppHost } from '../registry';
import { useGridStore } from '../../stores/grid';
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

defineProps<{ panel: any }>();

const TimetableGrid = defineAsyncComponent(() => import('./components/TimetableGrid.vue'));
const PlacementConflictDialog = defineAsyncComponent(() => import('./components/PlacementConflictDialog.vue'));
const QuickCourseDialog = defineAsyncComponent(() => import('./components/QuickCourseDialog.vue'));

const host = getAppHost();
const { autoTarget, layoutMode, placementAssistantActive, selectedCourseIds } = storeToRefs(useGridStore());
const showScore = computed(() => scoreAvailable());
const fetchHeatmap = computed(() => heatmapProvider());

useTimetableLists();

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
