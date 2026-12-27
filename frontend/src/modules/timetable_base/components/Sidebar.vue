<template>
  <aside class="app-sidebar">
    <div class="sidebar-header">
      <h2 class="sidebar-title">
        {{ $gettext('Cours à placer') }}
        <span class="badge" v-if="unassignedCourses.length > 0">{{ unassignedCourses.length }}</span>
      </h2>
      <!-- Placement automatique des cours du volet : tous, ou ceux sélectionnés dans le volet
           (proposition_visualiseur_evolutions.md § 2). Proposé seulement si un module le fournit. -->
      <button
        v-if="canPlace && placeTargetIds.length > 0"
        type="button"
        class="sidebar-place-btn"
        :title="placeTitle"
        :aria-label="$gettext('Placer les %{count}', { count: placeTargetIds.length })"
        @click="$emit('place', placeTargetIds)"
      ><BaseIcon name="sparkles" /><span class="place-label">{{ $gettext('Placer les %{count}', { count: placeTargetIds.length }) }}</span></button>
      <!-- Replie le volet en languette (TimetableGrid.vue), sur ordinateur comme sur téléphone. -->
      <button type="button" class="sidebar-close-x" :aria-label="$gettext('Masquer le volet')" :title="$gettext('Masquer le volet')" @click="$emit('close')">
        <BaseIcon name="x" />
      </button>
    </div>

    <div class="courses-list" ref="listRef">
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
import { computed, nextTick, ref, watch } from 'vue';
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
  // Un module fournit le placement automatique (bouton « Placer les N »).
  canPlace?: boolean;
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
  (e: 'place', courseIds: number[]): void;
}>();

const unassignedCourses = computed(() => {
  return props.courses.filter(c => c.timeslot_id === null && !c.parent_id);
});

// Cours visés par « Placer les N » : ceux du volet qui sont sélectionnés, sinon tous les cours du
// volet. Un cours sélectionné sur la grille (déjà placé) ne compte pas : c'est la fiche T qui
// propose de placer une sélection mêlée.
const selectedUnassignedIds = computed(() => {
  const selected = new Set(props.selectedCourseIds || []);
  return unassignedCourses.value.filter(c => selected.has(c.id)).map(c => c.id);
});
const placeTargetIds = computed(() => selectedUnassignedIds.value.length
  ? selectedUnassignedIds.value
  : unassignedCourses.value.map(c => c.id));
const placeTitle = computed(() => selectedUnassignedIds.value.length
  ? $gettext('Placer automatiquement les cours sélectionnés dans le volet')
  : $gettext('Placer automatiquement tous les cours à placer'));

// Un cours qui vient d'arriver dans le volet sélectionné (copie, cours retiré de la grille) peut être
// hors de vue : la liste défile jusqu'à lui.
const listRef = ref<HTMLElement | null>(null);
watch(selectedUnassignedIds, async (ids, previous) => {
  const added = ids.filter(id => !(previous || []).includes(id));
  if (!added.length) return;
  await nextTick();
  listRef.value?.querySelector('.is-selected-card')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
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
.sidebar-place-btn {
  display: inline-flex; align-items: center; gap: 5px; flex: none;
  height: 28px; padding: 0 9px; margin-left: 8px;
  border: 1px solid var(--color-accent); border-radius: var(--radius-control);
  background: var(--color-accent); color: #fff;
  font: inherit; font-size: var(--text-xs); font-weight: 600; white-space: nowrap; cursor: pointer;
  --icon-size: 14px;
}
.sidebar-place-btn:hover { background: var(--color-accent-hover); border-color: var(--color-accent-hover); }
.app-sidebar { container-type: inline-size; }
/* Volet étroit : l'icône seule (le libellé reste dans l'infobulle et le nom accessible). */
@container (max-width: 250px) { .place-label { display: none; } }
.sidebar-close-x {
  margin-left: auto; margin-right: -8px;
  display: inline-grid; place-items: center;
  width: var(--target-min); height: var(--target-min); min-width: 32px; min-height: 32px;
  border: 0; border-radius: var(--radius-control); background: none;
  color: var(--color-text-muted); cursor: pointer; --icon-size: 16px;
}
.sidebar-close-x:hover { background: var(--color-hover); color: var(--color-text); }
</style>
