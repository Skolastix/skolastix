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
import { computed, defineAsyncComponent } from 'vue';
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
</script>
