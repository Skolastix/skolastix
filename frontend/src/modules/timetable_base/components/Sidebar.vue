<template>
  <!-- Zone de dépose pendant le glisser d'un cours posé : le lâcher ici le retire de la grille
       (archive/proposition_visualiseur_evolutions.md § 9). Seulement volet affiché : replié, réglé sur
       « jamais », vide et masqué, ou tiroir masqué sur téléphone, il n'y a pas de dépôt. -->
  <aside
    class="app-sidebar"
    :class="{ 'is-drop-target': dropState === 'accept', 'is-drop-refused': dropState === 'refuse' }"
    @dragenter="onPanelDragEnter"
    @dragover="onPanelDragOver"
    @dragleave="onPanelDragLeave"
    @drop="onPanelDrop"
  >
    <div class="sidebar-header">
      <h2 class="sidebar-title">
        <span class="sidebar-title-text">{{ $gettext('Cours à placer') }}</span>
        <span class="badge" v-if="unassignedCourses.length > 0">{{ unassignedCourses.length }}</span>
      </h2>
      <!-- Placement automatique des cours du volet : tous, ou ceux sélectionnés dans le volet
           (archive/proposition_visualiseur_evolutions.md § 2). Proposé seulement si un module le fournit. -->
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

    <div v-if="dropState" class="panel-drop-message" :class="{ 'is-refused': dropState === 'refuse' }" role="status">
      {{ dropState === 'refuse' ? $gettext('Cours verrouillé : déverrouillez-le pour le retirer de la grille') : $gettext('Déposer ici pour retirer de la grille') }}
    </div>
    <!-- Liste virtualisée au-delà de quelques dizaines de cours (audit FRONT-5) : seules les cartes
         visibles sont rendues, `padding` de .courses-window tient la place des autres. -->
    <div class="courses-list" ref="listRef">
      <div class="courses-window" :style="{ paddingTop: `${virtual.range.value.paddingTop}px`, paddingBottom: `${virtual.range.value.paddingBottom}px` }">
      <CourseCard
        v-for="{ item: course } in virtual.visibleItems.value"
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
      </div>

      <div v-if="unassignedCourses.length === 0" style="text-align: center; color: var(--color-text-muted); margin-top: 40px; font-size: 14px;">
        {{ $gettext('Tous les cours ont été planifiés !') }} 🎉
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue';
import { Course, Teacher, Division, Classroom, type Subject } from '../types';
import CourseCard from './CourseCard.vue';
import BaseIcon from '../../../components/BaseIcon.vue';
import { useDataStore } from '../stores/data';
import { useVirtualList } from '../../../composables/useVirtualList';
import { gridCellHeightPx } from '../../../composables/gridCellHeight';
import { $gettext } from '../../../i18n';

const dataStore = useDataStore();

const props = defineProps<{
  courses: Course[];
  teachers: Teacher[];
  divisions: Division[];
  classrooms?: Classroom[];
  subjects?: Subject[];
  selectedCourseIds?: number[];
  currentStandardDuration?: number;
  // Un module fournit le placement automatique (bouton « Placer les N »).
  canPlace?: boolean;
  // Cours en cours de glisser (TimetableGrid.vue::draggedCourse) : un cours posé fait du volet une
  // zone de dépose ; un cours verrouillé y est refusé.
  draggedCourse?: Course | null;
}>();

// Hauteur d'une carte : la durée du cours à l'échelle de la grille, moins ce que retranche la grille.
// Un cours posé (TimetableGrid.vue::getCourseHeight) mesure `span × 100 % − 8 px + (span − 1) px`
// d'une sous-case, soit `durée/60 × --grid-cell-height − 9 px` : 8 px de marge, plus le trait du bas
// de la case (compté dans --grid-cell-height, mais pas dans les sous-cases). Même hauteur ici.
const CARD_MARGIN_PX = 9;
const sidebarDuration = (course: Course) => course.duration_minutes || 30;

function getSidebarCourseHeight(course: Course) {
  // La hauteur s'ajuste de façon 100% dynamique grâce à la variable CSS mise à jour par la grille
  return `calc(${sidebarDuration(course)} * (var(--grid-cell-height, 75px) / 60) - ${CARD_MARGIN_PX}px)`;
}

// Même hauteur, en pixels, pour la liste virtualisée (gridCellHeight.ts suit la variable CSS).
function sidebarCourseHeightPx(course: Course): number {
  return Math.max(0, sidebarDuration(course) * (gridCellHeightPx.value / 60) - CARD_MARGIN_PX);
}

const emit = defineEmits<{
  (e: 'selectCourse', courseId: number, event: MouseEvent): void;
  (e: 'dragstart', event: DragEvent, courseId: number): void;
  (e: 'dragend'): void;
  (e: 'close'): void;
  (e: 'place', courseIds: number[]): void;
  (e: 'unassign', courseId: number): void;
}>();

// --- Retrait par glisser vers le volet. Le compteur absorbe les dragenter/dragleave des enfants.
const hovering = ref(0);
const dropState = computed<'accept' | 'refuse' | null>(() => {
  const course = props.draggedCourse;
  if (!course || course.timeslot_id === null || hovering.value === 0) return null;
  return course.is_pinned ? 'refuse' : 'accept';
});
function isPlacedCourseDrag(): boolean {
  return !!props.draggedCourse && props.draggedCourse.timeslot_id !== null;
}
function onPanelDragEnter(event: DragEvent) {
  if (!isPlacedCourseDrag()) return;
  event.preventDefault();
  hovering.value++;
}
function onPanelDragOver(event: DragEvent) {
  if (!isPlacedCourseDrag()) return;
  event.preventDefault();
  if (event.dataTransfer) event.dataTransfer.dropEffect = props.draggedCourse!.is_pinned ? 'none' : 'move';
}
function onPanelDragLeave() {
  if (hovering.value > 0) hovering.value--;
}
function onPanelDrop(event: DragEvent) {
  const course = props.draggedCourse;
  hovering.value = 0;
  if (!course || course.timeslot_id === null || course.is_pinned) return;
  event.preventDefault();
  emit('unassign', course.id);
}
// Fin du glisser (dépôt ailleurs, Échap) : la zone s'éteint.
watch(() => props.draggedCourse, (course) => { if (!course) hovering.value = 0; });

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
// `gap` de .courses-window (ci-dessous) : l'espacement entre deux cartes, celui de la grille.
const virtual = useVirtualList({ items: unassignedCourses, container: listRef, itemHeight: sidebarCourseHeightPx, gap: CARD_MARGIN_PX });
watch(selectedUnassignedIds, async (ids, previous) => {
  const added = ids.filter(id => !(previous || []).includes(id));
  if (!added.length) return;
  // Carte peut-être pas encore rendue (liste virtualisée) : la liste défile d'abord jusqu'à elle.
  virtual.scrollToIndex(unassignedCourses.value.findIndex(c => c.id === added[0]));
  await nextTick();
  listRef.value?.querySelector('.is-selected-card')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
});


import { getTeacherName as _getTeacherName, getDivisionName as _getDivisionName, getClassroomName as _getClassroomName, onCourseDragStart } from '../resourceNames';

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
/* Cartes alignées sur la grille : la liste commence au niveau de la première case (en-têtes de même
   hauteur, main.css) ; la première carte est 4 px plus bas, comme un cours posé dans sa case
   (CourseCard.vue, .placed-course), et deux cartes sont séparées de 9 px (CARD_MARGIN_PX), comme
   deux cours qui se suivent. Une carte d'une heure occupe ainsi exactement une case. */
.courses-list { padding-top: 4px; }
.courses-window { display: flex; flex-direction: column; gap: 9px; }
.app-sidebar.is-drop-target { outline: 2px dashed var(--color-accent); outline-offset: -3px; background: var(--color-accent-subtle); }
.app-sidebar.is-drop-refused { outline: 2px dashed var(--color-warning); outline-offset: -3px; background: var(--color-warning-bg); }
.panel-drop-message {
  margin: 8px 10px 0; padding: 12px; border: 1.5px dashed var(--color-accent); border-radius: var(--radius-control);
  background: var(--color-surface); color: var(--color-accent);
  font-size: var(--text-sm); font-weight: 600; text-align: center; pointer-events: none;
}
.panel-drop-message.is-refused { border-color: var(--color-warning); color: var(--color-warning); }
/* L'en-tête a la hauteur de la rangée des jours de la grille (main.css, --grid-header-height) :
   titre sur une seule ligne, à la taille des en-têtes de jour ; trop long, il se termine par « … »,
   le compteur restant visible. */
.app-sidebar > .sidebar-header { padding: 0 12px; }
.sidebar-title { font-size: var(--text-md); white-space: nowrap; min-width: 0; gap: 6px; }
.sidebar-title-text { overflow: hidden; text-overflow: ellipsis; }
.sidebar-title .badge { flex: none; }
.sidebar-place-btn {
  display: inline-flex; align-items: center; gap: 5px; flex: none;
  height: 28px; padding: 0 9px; margin-left: 6px;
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
