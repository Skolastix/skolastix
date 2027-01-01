<template>
  <!-- Fiche T (T020) : couche du module, affichée tant qu'un cours est sélectionné sur la grille,
       accrochée au dernier cours sélectionné (CoursePopin.vue). -->
  <CoursePopin
    :show="selectedCourseIds.length > 0"
    :courses="courses.filter(c => selectedCourseIds.includes(c.id))"
    :teachers="teachers"
    :nonTeachingStaffs="nonTeachingStaffs"
    :divisions="divisions"
    :classrooms="classrooms"
    :timeslots="timeslots"
    :groups="groupsList"
    :classParts="classPartsList"
    :materials="materialsList"
    :periods="periodsList"
    :subjects="subjectsList"
    :anchorCourseId="selectedCourseIds.length ? selectedCourseIds[selectedCourseIds.length - 1] : null"
    @close="clearCourseSelection"
    :canPlace="placementAvailable()"
    @toggle-pin="onTogglePinCourse"
    @unassign="onUnassignCourse"
    @open-form="openCourseForm"
    @decompose="decomposeCourse"
    @duplicate="duplicateCourses"
    @delete="deleteCourses"
    @place="(ids: number[]) => placeCourses(ids, 'selection')"
    @swap-weeks="swapCourseWeeks"
    @course-updated="onCoursePopinCourseUpdated"
    @error="(error: unknown) => host.notifyError(error, $gettext('Erreur lors de la mise à jour du cours.'))"
  />
</template>

<script setup lang="ts">
import { defineAsyncComponent } from 'vue';
import { storeToRefs } from 'pinia';
import { getAppHost } from '../registry';
import { useGridStore } from './stores/grid';
import {
  courses, teachers, nonTeachingStaffs, divisions, classrooms, timeslots, groupsList, classPartsList,
  materialsList, periodsList, subjectsList, onCoursePopinCourseUpdated, clearCourseSelection,
  onTogglePinCourse, onUnassignCourse, openCourseForm, duplicateCourses, deleteCourses, placeCourses,
  placementAvailable, swapCourseWeeks, decomposeCourse,
} from './timetable';

const CoursePopin = defineAsyncComponent(() => import('./components/CoursePopin.vue'));

const host = getAppHost();
const { selectedCourseIds } = storeToRefs(useGridStore());
</script>
