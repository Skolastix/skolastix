<template>
  <aside class="app-sidebar">
    <div class="sidebar-header">
      <h2 class="sidebar-title">
        {{ $gettext('Cours à planifier') }}
        <span class="badge" v-if="unassignedCourses.length > 0">{{ unassignedCourses.length }}</span>
      </h2>
      <!-- Replie le volet en languette (TimetableGrid.vue), sur ordinateur comme sur téléphone. -->
      <button type="button" class="sidebar-close-x" :aria-label="$gettext('Masquer le volet')" :title="$gettext('Masquer le volet')" @click="$emit('close')">
        <BaseIcon name="x" />
      </button>
    </div>

    <div class="courses-list">
      <CourseCard
        v-for="course in unassignedCourses"
        :key="course.id"
        :course="course"
        :isSelected="(selectedCourseIds || []).includes(course.id)"
        :isPlaced="false"
        :subjects="subjects"
        :height="getSidebarCourseHeight(course)"
        :teachersText="course.teacher_ids ? course.teacher_ids.map(id => getTeacherName(id)).join(', ') : ''"
        :divisionsText="course.division_ids ? course.division_ids.map(id => getDivisionName(id)).join(', ') : ''"
        :classroomsText="(dataStore.courseClassroomIdsMap[course.id] || []).map(id => getClassroomName(id)).join(', ')"
        @dragstart="onDragStart"
        @dragend="$emit('dragend')"
        @click="(id, ev) => $emit('selectCourse', id, ev)"
      />

      <div v-if="unassignedCourses.length === 0" style="text-align: center; color: var(--color-text-muted); margin-top: 40px; font-size: 14px;">
        {{ $gettext('Tous les cours ont été planifiés !') }} 🎉
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { Course, Teacher, Division, Classroom } from '../../../types';
import CourseCard from './CourseCard.vue';
import BaseIcon from '../../../components/BaseIcon.vue';
import { useTimeslotGrid } from '../../../composables/useTimeslotGrid';
import { useDataStore } from '../../../stores/data';
import { $gettext } from '../../../i18n';

const dataStore = useDataStore();

const props = defineProps<{
  courses: Course[];
  teachers: Teacher[];
  divisions: Division[];
  classrooms?: Classroom[];
  subjects?: any[];
  selectedCourseIds?: number[];
  currentStandardDuration?: number;
}>();

function getSidebarCourseHeight(course: Course) {
  const duration = course.duration_minutes || 30;
  // La hauteur s'ajuste de façon 100% dynamique grâce à la variable CSS mise à jour par la grille
  return `calc(${duration} * (var(--grid-cell-height, 75px) / 60) - 8px)`; 
}

const emit = defineEmits<{
  (e: 'selectCourse', courseId: number, event: MouseEvent): void;
  (e: 'dragstart', event: DragEvent, courseId: number): void;
  (e: 'dragend'): void;
  (e: 'close'): void;
}>();

const unassignedCourses = computed(() => {
  return props.courses.filter(c => c.timeslot_id === null && !c.parent_id);
});


import { getTeacherName as _getTeacherName, getDivisionName as _getDivisionName, getClassroomName as _getClassroomName, onCourseDragStart } from '../../../utils/resourceFormatters';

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
  emit('dragstart', event, courseId);
}
</script>

<style scoped>
.sidebar-close-x {
  margin-left: auto; margin-right: -8px;
  display: inline-grid; place-items: center;
  width: var(--target-min); height: var(--target-min); min-width: 32px; min-height: 32px;
  border: 0; border-radius: var(--radius-control); background: none;
  color: var(--color-text-muted); cursor: pointer; --icon-size: 16px;
}
.sidebar-close-x:hover { background: var(--color-hover); color: var(--color-text); }
</style>
