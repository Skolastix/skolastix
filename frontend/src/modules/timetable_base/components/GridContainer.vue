<template>
  <div class="grid-container-layout" :class="{ 'cursor-brush': preferenceMode === 'edit' }">
    <!-- Top Filter Bar -->
    <GridFilterBar
      :mode="preferenceMode === 'edit' ? 'preference' : 'timetable'"
      :schools="schools"
      :teachers="teachers"
      :divisions="divisions"
      :classrooms="classrooms"
      :periodTypes="periodTypes"
      :periods="periods"
      :selectedTeacherIds="selectedTeacherIds"
      :selectedNonTeachingStaffIds="selectedNonTeachingStaffIds"
      :selectedDivisionIds="selectedDivisionIds"
      :selectedClassroomIds="selectedClassroomIds"
      :schoolId="schoolId"
      :weekType="weekType"
      :periodTypeId="periodTypeId"
      :periodIds="periodIds"
      :hideResourceSelectors="hideResourceSelectors"
      :hideSchoolSelector="hideSchoolSelector"
      :hideWeekSelector="hideWeekSelector"
      :hidePeriodSelector="hidePeriodSelector"
      @update:selectedTeacherIds="$emit('update:selectedTeacherIds', $event)"
      @update:selectedNonTeachingStaffIds="$emit('update:selectedNonTeachingStaffIds', $event)"
      @update:selectedDivisionIds="$emit('update:selectedDivisionIds', $event)"
      @update:selectedClassroomIds="$emit('update:selectedClassroomIds', $event)"
      @update:schoolId="$emit('update:schoolId', $event)"
      @update:weekType="$emit('update:weekType', $event)"
      @update:periodTypeId="$emit('update:periodTypeId', $event)"
      @update:periodIds="$emit('update:periodIds', $event)"
      :showAutoTargetToggle="showAutoTargetToggle"
      :showPlacementAssistantToggle="showPlacementAssistantToggle"
      :pendingCounts="pendingCounts"
    >
      <template v-if="$slots['settings-extra']" #settings-extra><slot name="settings-extra"></slot></template>
      <template #actions>
        <slot name="actions">
          <BrushPalette 
            v-if="preferenceMode === 'edit'"
            :modelValue="brush" 
            @update:modelValue="$emit('update:brush', $event)" 
          />
        </slot>
      </template>
    </GridFilterBar>

    <!-- Main Workspace (Sidebar + Grid) -->
    <div class="workspace-layout" ref="workspaceRef">
      <!-- Sidebar Slot -->
      <div class="sidebar-wrapper phone-sheet" v-if="showSidebar" :class="{ 'is-open': sidebarOpen, 'is-dragging': dragging }" :style="{ width: `${sidebarWidth}px` }">
        <slot name="sidebar"></slot>
        <ResizeHandle edge="right" :dragging="sidebarDragging" @start="startResizeSidebar" />
      </div>
      <!-- Volet masqué par réglage (« Jamais ») alors qu'il reste des cours : une languette le
           rouvre le temps du placement (spec.md, « Paramétrage des Modes d'Interaction » § 2). Sur
           téléphone, la languette est toujours là et ouvre le volet en tiroir bas (.phone-sheet). -->
      <button v-if="sidebarTabLabel" type="button" class="sidebar-tab" :class="{ 'beside-sidebar': showSidebar }" :aria-expanded="sidebarOpen ? 'true' : 'false'" @click="$emit('toggle-sidebar')">
        {{ sidebarTabLabel }}
      </button>

      <!-- Base Grid -->
      <div class="grid-wrapper">
        <slot name="grid-content">
          <!-- Mode: Une grille par ressource (jusqu'à 4) -->
          <div v-if="layoutMode === 'resource_grids'" class="resource-grids-container" :class="`grid-count-${Math.min(4, activeResources.length)}`">
            <div v-for="res in activeResources.slice(0, 4)" :key="res.id" class="resource-grid-wrapper">
              <h3 class="resource-grid-title">{{ res.display_name }}</h3>
              <BaseGrid
                :timeslots="timeslots"
                :dragOverCells="dragOverCells"
                :weekType="weekType"
                :draggedCourseWeekType="draggedCourseWeekType"
                layoutMode="merged"
                :isMini="true"
                @cell-dragover="(day, time, ev, weekHalf) => $emit('cell-dragover', day, time, ev, weekHalf)"
                @cell-dragleave="(day, time, ev, weekHalf) => $emit('cell-dragleave', day, time, ev, weekHalf)"
                @cell-drop="(day, time, ev, weekHalf) => $emit('cell-drop', day, time, ev, weekHalf)"
                @cell-mousedown="(day, time, ev) => $emit('cell-mousedown', day, time, ev)"
                @cell-mouseenter="(day, time, ev) => $emit('cell-mouseenter', day, time, ev)"
                @cell-mouseleave="(day, time, ev) => $emit('cell-mouseleave', day, time, ev)"
                @cell-mousemove="(day, time, ev) => $emit('cell-mousemove', day, time, ev)"
                style="height: calc(100% - 32px); border-top: 1px solid var(--color-border); border-radius: 0; overflow: hidden;"
              >
                <!-- Forward Slots to Parent -->
                <template #cell-background="{ day, time }">
                  <slot name="cell-background" :day="day" :time="time" :resource="res"></slot>
                </template>
                <template #cell-content="{ day, time }">
                  <slot name="cell-content" :day="day" :time="time" :resource="res"></slot>
                </template>
                <template #overlay>
                  <slot name="overlay"></slot>
                </template>
              </BaseGrid>
            </div>
            <div v-if="!activeResources || activeResources.length === 0" style="display: flex; align-items: center; justify-content: center; height: 100%; color: var(--color-text-muted); padding: 2rem;">
              {{ $gettext('Veuillez sélectionner au moins une ressource pour afficher les grilles.') }}
            </div>
          </div>

          <!-- Mode: Défaut ou Une colonne par ressource -->
          <BaseGrid v-else
            :timeslots="timeslots"
            :dragOverCells="dragOverCells"
            :weekType="weekType"
            :draggedCourseWeekType="draggedCourseWeekType"
            :layoutMode="layoutMode"
            :activeResources="activeResources"
            @cell-dragover="(day, time, ev, weekHalf) => $emit('cell-dragover', day, time, ev, weekHalf)"
            @cell-dragleave="(day, time, ev, weekHalf) => $emit('cell-dragleave', day, time, ev, weekHalf)"
            @cell-drop="(day, time, ev, weekHalf) => $emit('cell-drop', day, time, ev, weekHalf)"
            @cell-mousedown="(day, time, ev) => $emit('cell-mousedown', day, time, ev)"
            @cell-mouseenter="(day, time, ev) => $emit('cell-mouseenter', day, time, ev)"
            @cell-mouseleave="(day, time, ev) => $emit('cell-mouseleave', day, time, ev)"
            @cell-mousemove="(day, time, ev) => $emit('cell-mousemove', day, time, ev)"
            style="height: 100%; border: none; border-radius: 0;"
          >
            <!-- Forward Slots to Parent -->
            <template #cell-background="{ day, time, resource }">
              <slot name="cell-background" :day="day" :time="time" :resource="resource"></slot>
            </template>
            <template #cell-content="{ day, time, resource }">
              <slot name="cell-content" :day="day" :time="time" :resource="resource"></slot>
            </template>
            <template #overlay>
              <slot name="overlay"></slot>
            </template>
          </BaseGrid>
        </slot>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue';
import { $gettext } from '../../../i18n';
import GridFilterBar from './GridFilterBar.vue';
import BrushPalette from './BrushPalette.vue';
import BaseGrid from '../../../components/BaseGrid.vue';
import ResizeHandle from '../../../components/ResizeHandle.vue';
import { useResizableWidth } from '../../../composables/useDragResize';
import { useGridStore } from '../../../stores/grid';
import { storeToRefs } from 'pinia';

const gridStore = useGridStore();
const { layoutMode } = storeToRefs(gridStore);

const sidebarWidth = ref(320);
const workspaceRef = ref<HTMLElement | null>(null);

// Liste des cours à placer redimensionnable (geste commun, composables/useDragResize.ts) : elle
// reste lisible (200 px), et la grille garde au moins 300 px.
const { dragging: sidebarDragging, start: startResizeSidebar } = useResizableWidth({
  width: sidebarWidth,
  edge: 'right',
  min: 200,
  max: () => Math.min(800, (workspaceRef.value?.getBoundingClientRect().width ?? 1100) - 300),
});

withDefaults(defineProps<{
  preferenceMode?: 'none' | 'readonly' | 'edit';
  coursesMode?: 'none' | 'readonly' | 'edit';
  showSidebar?: boolean;
  
  // Brush state (v-model)
  brush?: 'Preferred' | 'Undesirable' | 'Unsuited' | 'Neutral';
  
  // Drag over state
  dragOverCells?: Record<string, boolean>;
  // week_type du cours en cours de glisser-déposer, transmis à BaseGrid pour le split de
  // colonnes A/B (voir attribution_week_type_auto.md, Phase B).
  draggedCourseWeekType?: string | null;

  // Forwarded Filter Bar Props
  schools?: any[];
  teachers?: any[];
  divisions?: any[];
  classrooms?: any[];
  periodTypes?: any[];
  periods?: any[];
  timeslots?: any[];
  
  selectedTeacherIds?: number[];
  selectedNonTeachingStaffIds?: number[];
  selectedDivisionIds?: number[];
  selectedClassroomIds?: number[];
  schoolId?: number | null;
  weekType?: 'W' | 'A' | 'B';
  periodTypeId?: number | null;
  periodIds?: number[];
  
  hideResourceSelectors?: boolean;
  hideSchoolSelector?: boolean;
  hideWeekSelector?: boolean;
  hidePeriodSelector?: boolean;
  showAutoTargetToggle?: boolean;
  showPlacementAssistantToggle?: boolean;
  activeResources?: any[];
  pendingCounts?: Record<string, Record<number, number>>;
  // Libellé de la languette qui rouvre le volet masqué (absente si null).
  sidebarTabLabel?: string | null;
  // Volet ouvert par la languette (sur téléphone : tiroir affiché).
  sidebarOpen?: boolean;
  // Un cours est en train d'être glissé : sur téléphone, le tiroir s'efface pour libérer la grille.
  dragging?: boolean;
}>(), {
  preferenceMode: 'none',
  coursesMode: 'readonly',
  showSidebar: false,
  brush: 'Unsuited',
  dragOverCells: () => ({}),
  draggedCourseWeekType: null,
  schools: () => [],
  teachers: () => [],
  divisions: () => [],
  classrooms: () => [],
  periodTypes: () => [],
  periods: () => [],
  timeslots: () => [],
  activeResources: () => [],
  selectedTeacherIds: () => [],
  selectedNonTeachingStaffIds: () => [],
  selectedDivisionIds: () => [],
  selectedClassroomIds: () => [],
  schoolId: null,
  weekType: 'W',
  periodTypeId: null,
  periodIds: () => [],
  hideResourceSelectors: false,
  hideSchoolSelector: false,
  hideWeekSelector: false,
  hidePeriodSelector: false,
  showAutoTargetToggle: true,
  showPlacementAssistantToggle: true,
  pendingCounts: () => ({}),
  sidebarTabLabel: null,
});

defineEmits<{
  (e: 'update:brush', value: 'Preferred' | 'Undesirable' | 'Unsuited' | 'Neutral'): void;
  (e: 'update:selectedTeacherIds', value: number[]): void;
  (e: 'update:selectedNonTeachingStaffIds', value: number[]): void;
  (e: 'update:selectedDivisionIds', value: number[]): void;
  (e: 'update:selectedClassroomIds', value: number[]): void;
  (e: 'update:schoolId', value: number | null): void;
  (e: 'update:weekType', value: 'W' | 'A' | 'B'): void;
  (e: 'update:periodTypeId', value: number | null): void;
  (e: 'update:periodIds', value: number[]): void;

  // Grid events
  (e: 'cell-dragover', day: number, time: number, event: DragEvent, weekHalf?: 'A' | 'B'): void;
  (e: 'cell-dragleave', day: number, time: number, event: DragEvent, weekHalf?: 'A' | 'B'): void;
  (e: 'cell-drop', day: number, time: number, event: DragEvent, weekHalf?: 'A' | 'B'): void;
  (e: 'cell-mousedown', day: number, time: number, event: MouseEvent): void;
  (e: 'cell-mouseenter', day: number, time: number, event: MouseEvent): void;
  (e: 'cell-mouseleave', day: number, time: number, event: MouseEvent): void;
  (e: 'cell-mousemove', day: number, time: number, event: MouseEvent): void;
  (e: 'toggle-sidebar'): void;
}>();
</script>

<style scoped>
.grid-container-layout {
  display: flex;
  flex-direction: column;
  height: 100%;
  width: 100%;
}

.workspace-layout {
  display: flex;
  flex: 1;
  gap: 1px;
  min-height: 0;
}

.sidebar-wrapper {
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  position: relative;
}

.sidebar-tab {
  flex: none;
  writing-mode: vertical-rl;
  transform: rotate(180deg);
  padding: 12px 5px;
  border: 0;
  border-left: 1px solid var(--color-border);
  background: var(--color-accent-subtle);
  color: var(--color-accent-hover, var(--color-accent));
  font: inherit;
  font-size: var(--text-xs);
  font-weight: 600;
  cursor: pointer;
}

.sidebar-tab:hover {
  background: var(--color-hover);
}

/* Languette inutile à côté du volet ouvert ; sur téléphone, le volet n'apparaît qu'ouvert par elle. */
.sidebar-tab.beside-sidebar { display: none; }
@media (max-width: 639px) {
  .sidebar-wrapper:not(.is-open) { display: none; }
  .sidebar-wrapper.is-open { z-index: 5000; background: var(--color-surface); }
  /* Pendant le glisser d'un cours, le tiroir s'efface (visibility : il ne reçoit plus le survol), la
     grille est libre ; il revient au lâcher, pour placer le suivant ou le fermer. */
  .sidebar-wrapper.is-open.is-dragging { visibility: hidden; }
  .sidebar-wrapper :deep(.resize-handle) { display: none; }
  .sidebar-tab.beside-sidebar { display: block; }
}

.grid-wrapper {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}


/* Custom brush cursor style */
.cursor-brush :deep(.sub-cell) {
  cursor: cell;
}

.resource-grids-container {
  display: grid;
  gap: 1px;
  height: 100%;
  background-color: var(--color-bg-canvas);
  overflow: auto;
}

.resource-grids-container.grid-count-1 {
  grid-template-columns: 1fr;
  grid-template-rows: 1fr;
}

.resource-grids-container.grid-count-2 {
  grid-template-columns: 1fr 1fr;
  grid-template-rows: 1fr;
}

.resource-grids-container.grid-count-3,
.resource-grids-container.grid-count-4 {
  grid-template-columns: 1fr 1fr;
  grid-template-rows: 1fr 1fr;
}

.resource-grid-wrapper {
  display: flex;
  flex-direction: column;
  min-height: 0;
  background-color: var(--color-grid-bg);
  box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
  overflow: hidden;
}

.resource-grid-title {
  margin: 0;
  padding: 8px 16px;
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text);
  background-color: var(--color-hover);
  border-bottom: 1px solid var(--color-border);
  text-align: center;
}
</style>
