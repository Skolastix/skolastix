<template>
  <div class="grid-container-layout" :class="{ 'cursor-brush': preferenceMode === 'edit' }">
    <!-- Top Filter Bar (absente dans la grille d'une fiche, TimetableView.vue) -->
    <GridFilterBar
      v-if="!hideFilterBar"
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
      :students="students"
      :selectedStudentIds="selectedStudentIds"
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
      @update:selectedStudentIds="$emit('update:selectedStudentIds', $event)"
      @update:schoolId="$emit('update:schoolId', $event)"
      @update:weekType="$emit('update:weekType', $event)"
      @update:periodTypeId="$emit('update:periodTypeId', $event)"
      @update:periodIds="$emit('update:periodIds', $event)"
      :showAutoTargetToggle="showAutoTargetToggle"
      :showPlacementAssistantToggle="showPlacementAssistantToggle"
      :pendingCounts="pendingCounts"
      :days="days"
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

    <!-- Bandeau d'information sous la barre (vue d'un élève, voir TimetableGrid.vue). -->
    <slot name="banner"></slot>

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
          <!-- Contenu de chaque grille choisi par l'utilisateur (archive/proposition_visualiseur_evolutions.md
               § 5) : l'en-tête remplace la ressource à la même place, passe à la précédente ou à la
               suivante du même type, ferme la grille ; une ressource glissée depuis la fiche T et
               lâchée n'importe où sur une grille la remplace ; la tuile « Ajouter une grille »
               complète jusqu'à 4 ; au-delà, la dernière grille annonce les ressources non affichées. -->
          <div v-if="layoutMode === 'resource_grids'" class="resource-grids-container" :class="`grid-count-${gridSlots}`">
            <div
              v-for="(res, index) in visibleResources"
              :key="keyOf(res)"
              class="resource-grid-wrapper"
              :class="{ 'is-drop-target': dropKey === keyOf(res) }"
              @dragover="onResourceDragOver(keyOf(res), $event)"
              @dragleave="onResourceDragLeave(keyOf(res), $event)"
              @drop="onResourceDrop(keyOf(res), $event)"
            >
              <div v-if="resourceOptions" class="resource-grid-head">
                <button type="button" class="rg-btn" :disabled="!resourceNeighbors?.[keyOf(res)]?.prev" :aria-label="$gettext('Ressource précédente')" :title="$gettext('Ressource précédente')" @click="$emit('replace-resource', keyOf(res), resourceNeighbors![keyOf(res)].prev!)"><BaseIcon name="chevron-left" /></button>
                <SearchableSelect
                  class="rg-select"
                  :nullable="false"
                  :modelValue="keyOf(res)"
                  :options="resourceOptions"
                  :ariaLabel="$gettext('Ressource affichée dans cette grille')"
                  @update:modelValue="(value: unknown) => typeof value === 'string' && value && value !== keyOf(res) && $emit('replace-resource', keyOf(res), value)"
                />
                <button type="button" class="rg-btn" :disabled="!resourceNeighbors?.[keyOf(res)]?.next" :aria-label="$gettext('Ressource suivante')" :title="$gettext('Ressource suivante')" @click="$emit('replace-resource', keyOf(res), resourceNeighbors![keyOf(res)].next!)"><BaseIcon name="chevron-right" /></button>
                <SearchableSelect
                  v-if="index === visibleResources.length - 1 && hiddenResources.length"
                  class="rg-more"
                  :modelValue="null"
                  :options="hiddenResources.map(r => ({ value: keyOf(r), label: r.display_name }))"
                  :placeholder="$ngettext('+%{count} non affichée', '+%{count} non affichées', hiddenResources.length, { count: hiddenResources.length })"
                  :ariaLabel="$gettext('Afficher à la place de cette grille')"
                  @update:modelValue="(value: unknown) => typeof value === 'string' && value && $emit('bring-resource', value, keyOf(res))"
                />
                <button type="button" class="rg-btn" :aria-label="$gettext('Fermer la grille')" :title="$gettext('Fermer la grille')" @click="$emit('remove-resource', keyOf(res))"><BaseIcon name="x" /></button>
              </div>
              <h3 v-else class="resource-grid-title">{{ res.display_name }}</h3>
              <div v-if="dropKey === keyOf(res)" class="resource-drop-overlay"><span>{{ $gettext('Déposer : afficher cette ressource dans cette grille') }}</span></div>
              <BaseGrid
                :timeslots="displayedTimeslots"
                :dragOverCells="dragOverCells"
                :weekType="weekType"
                :draggedCourseWeekType="draggedCourseWeekType"
                layoutMode="merged"
                :isMini="true"
                @cell-dragover="(day, time, ev, weekHalf) => $emit('cell-dragover', day, time, ev, weekHalf)"
                @cell-dragleave="(day, time, ev, weekHalf) => $emit('cell-dragleave', day, time, ev, weekHalf)"
                @cell-drop="(day, time, ev, weekHalf) => $emit('cell-drop', day, time, ev, weekHalf)"
                @cell-mousedown="(day, time, ev) => $emit('cell-mousedown', day, time, ev, res)"
                @cell-mouseenter="(day, time, ev) => $emit('cell-mouseenter', day, time, ev)"
                @cell-mouseleave="(day, time, ev) => $emit('cell-mouseleave', day, time, ev)"
                @cell-mousemove="(day, time, ev) => $emit('cell-mousemove', day, time, ev)"
                :style="{ height: resourceOptions ? 'calc(100% - 37px)' : 'calc(100% - 32px)', borderTop: '1px solid var(--color-border)', borderRadius: 0, overflow: 'hidden' }"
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
            <div
              v-if="resourceOptions && visibleResources.length < 4"
              class="resource-grid-add"
              :class="{ 'is-drop-target': dropKey === ADD_TILE }"
              @dragover="onResourceDragOver(ADD_TILE, $event)"
              @dragleave="onResourceDragLeave(ADD_TILE, $event)"
              @drop="onResourceDrop(ADD_TILE, $event)"
            >
              <span class="rg-add-label"><BaseIcon name="plus" />{{ $gettext('Ajouter une grille') }}</span>
              <SearchableSelect
                class="rg-add-select"
                :modelValue="null"
                :options="addableOptions"
                :placeholder="$gettext('Choisir une ressource…')"
                :ariaLabel="$gettext('Ajouter une grille')"
                @update:modelValue="(value: unknown) => typeof value === 'string' && value && $emit('add-resource', value)"
              />
            </div>
            <div v-if="!resourceOptions && (!activeResources || activeResources.length === 0)" style="display: flex; align-items: center; justify-content: center; height: 100%; color: var(--color-text-muted); padding: 2rem;">
              {{ $gettext('Veuillez sélectionner au moins une ressource pour afficher les grilles.') }}
            </div>
          </div>

          <!-- Mode: Défaut ou Une colonne par ressource -->
          <BaseGrid v-else
            :timeslots="displayedTimeslots"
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
import { computed, ref } from 'vue';
import { $gettext, $ngettext } from '../../../i18n';
import BaseIcon from '../../../components/BaseIcon.vue';
import SearchableSelect from '../../../components/SearchableSelect.vue';
import { RESOURCE_DRAG_MIME } from '../../../utils/resourceDrag';
import GridFilterBar from './GridFilterBar.vue';
import BrushPalette from './BrushPalette.vue';
import BaseGrid from './BaseGrid.vue';
import ResizeHandle from '../../../components/ResizeHandle.vue';
import { useResizableWidth } from '../../../composables/useDragResize';
import { useGridStore } from '../stores/grid';
import { storeToRefs } from 'pinia';
import type { GridChoice, GridPeriod, GridResource, NamedRecord } from '../types';
import type { GridTimeslot } from '../composables/useTimeslotGrid';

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

const props = withDefaults(defineProps<{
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
  schools?: NamedRecord[];
  teachers?: GridChoice[];
  divisions?: GridChoice[];
  classrooms?: GridChoice[];
  periodTypes?: NamedRecord[];
  periods?: GridPeriod[];
  timeslots?: GridTimeslot[];
  
  selectedTeacherIds?: number[];
  selectedNonTeachingStaffIds?: number[];
  selectedDivisionIds?: number[];
  selectedClassroomIds?: number[];
  students?: { id: number; label: string; division: string; school_id: number | null }[];
  selectedStudentIds?: number[];
  schoolId?: number | null;
  weekType?: 'W' | 'A' | 'B';
  periodTypeId?: number | null;
  periodIds?: number[];
  
  hideResourceSelectors?: boolean;
  hideSchoolSelector?: boolean;
  hideWeekSelector?: boolean;
  hidePeriodSelector?: boolean;
  // Pas de barre du tout (filtres, semaines, réglages) : grille d'une fiche, dont la ressource est fixe.
  hideFilterBar?: boolean;
  showAutoTargetToggle?: boolean;
  showPlacementAssistantToggle?: boolean;
  activeResources?: GridResource[];
  pendingCounts?: Record<string, Record<number, number>>;
  // Libellé de la languette qui rouvre le volet masqué (absente si null).
  sidebarTabLabel?: string | null;
  // Volet ouvert par la languette (sur téléphone : tiroir affiché).
  sidebarOpen?: boolean;
  // Un cours est en train d'être glissé : sur téléphone, le tiroir s'efface pour libérer la grille.
  dragging?: boolean;
  // Grilles par ressource modifiables (visualiseur) : toutes les ressources pour le sélecteur
  // d'en-tête (« type:id »), et la précédente / suivante du même type. Absent : simple titre.
  resourceOptions?: { value: string; label: string }[];
  resourceNeighbors?: Record<string, { prev?: string; next?: string }>;
  // Jours masqués (visualiseur, spec.md « Filtres Cumulatifs » § 5) : leurs créneaux ne sont pas
  // donnés à BaseGrid, dont les jours viennent des créneaux. `days` : tous les jours de la grille,
  // pour le réglage « Jours » de la barre (calculés par TimetableGrid).
  hiddenDays?: number[];
  days?: { value: number; label: string }[];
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
  hiddenDays: () => [],
  days: () => [],
  activeResources: () => [],
  selectedTeacherIds: () => [],
  selectedNonTeachingStaffIds: () => [],
  selectedDivisionIds: () => [],
  selectedClassroomIds: () => [],
  students: () => [],
  selectedStudentIds: () => [],
  schoolId: null,
  weekType: 'W',
  periodTypeId: null,
  periodIds: () => [],
  hideResourceSelectors: false,
  hideSchoolSelector: false,
  hideWeekSelector: false,
  hidePeriodSelector: false,
  hideFilterBar: false,
  showAutoTargetToggle: true,
  showPlacementAssistantToggle: true,
  pendingCounts: () => ({}),
  sidebarTabLabel: null,
});

// Créneaux affichés : sans ceux des jours masqués, sauf s'ils l'étaient tous (la grille montre alors
// tous les jours).
const displayedTimeslots = computed(() => {
  if (!props.hiddenDays.length) return props.timeslots;
  const kept = props.timeslots.filter((t) => !props.hiddenDays.includes(t.day_of_week));
  return kept.length ? kept : props.timeslots;
});

const emit = defineEmits<{
  (e: 'update:brush', value: 'Preferred' | 'Undesirable' | 'Unsuited' | 'Neutral'): void;
  (e: 'replace-resource', oldKey: string, newKey: string): void;
  (e: 'add-resource', key: string): void;
  (e: 'remove-resource', key: string): void;
  (e: 'bring-resource', hiddenKey: string, visibleKey: string): void;
  (e: 'update:selectedTeacherIds', value: number[]): void;
  (e: 'update:selectedNonTeachingStaffIds', value: number[]): void;
  (e: 'update:selectedDivisionIds', value: number[]): void;
  (e: 'update:selectedClassroomIds', value: number[]): void;
  (e: 'update:selectedStudentIds', value: number[]): void;
  (e: 'update:schoolId', value: number | null): void;
  (e: 'update:weekType', value: 'W' | 'A' | 'B'): void;
  (e: 'update:periodTypeId', value: number | null): void;
  (e: 'update:periodIds', value: number[]): void;

  // Grid events
  (e: 'cell-dragover', day: number, time: number, event: DragEvent, weekHalf?: 'A' | 'B'): void;
  (e: 'cell-dragleave', day: number, time: number, event: DragEvent, weekHalf?: 'A' | 'B'): void;
  (e: 'cell-drop', day: number, time: number, event: DragEvent, weekHalf?: 'A' | 'B'): void;
  (e: 'cell-mousedown', day: number, time: number, event: MouseEvent, resource?: { type: string; id: number }): void;
  (e: 'cell-mouseenter', day: number, time: number, event: MouseEvent): void;
  (e: 'cell-mouseleave', day: number, time: number, event: MouseEvent): void;
  (e: 'cell-mousemove', day: number, time: number, event: MouseEvent): void;
  (e: 'toggle-sidebar'): void;
}>();

// --- Grilles par ressource : quatre au plus, la tuile « Ajouter » occupe la place libre suivante.
const ADD_TILE = '__add__';
const keyOf = (res: { type: string; id: number }) => `${res.type}:${res.id}`;
const visibleResources = computed(() => (props.activeResources || []).slice(0, 4));
const hiddenResources = computed(() => (props.activeResources || []).slice(4));
const gridSlots = computed(() => Math.max(1, Math.min(4, visibleResources.value.length + (props.resourceOptions && visibleResources.value.length < 4 ? 1 : 0))));
const addableOptions = computed(() => {
  const shown = new Set((props.activeResources || []).map(keyOf));
  return (props.resourceOptions || []).filter(o => !shown.has(o.value));
});

// Dépôt d'une ressource glissée depuis la fiche T : toute la grille visée s'éclaire.
const dropKey = ref<string | null>(null);
function isResourceDrag(event: DragEvent): boolean {
  return !!props.resourceOptions && !!event.dataTransfer && Array.from(event.dataTransfer.types).includes(RESOURCE_DRAG_MIME);
}
function onResourceDragOver(key: string, event: DragEvent) {
  if (!isResourceDrag(event)) return;
  event.preventDefault();
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy';
  dropKey.value = key;
}
function onResourceDragLeave(key: string, event: DragEvent) {
  const target = event.currentTarget as HTMLElement | null;
  if (target && event.relatedTarget instanceof Node && target.contains(event.relatedTarget)) return;
  if (dropKey.value === key) dropKey.value = null;
}
function onResourceDrop(key: string, event: DragEvent) {
  if (!isResourceDrag(event)) return;
  event.preventDefault();
  dropKey.value = null;
  const value = event.dataTransfer?.getData(RESOURCE_DRAG_MIME);
  if (!value) return;
  if (key === ADD_TILE) emit('add-resource', value);
  else emit('replace-resource', key, value);
}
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
  /* Même classe que le cadre de la grille (BaseGrid.vue, règle globale de main.css) : sans ce reset,
     ce conteneur en reprenait la bordure et la grille avait un double trait tout autour, qui la
     décalait de 2 px sous le volet des cours à placer. */
  border: none;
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

.resource-grid-wrapper { position: relative; }
.resource-grid-wrapper.is-drop-target, .resource-grid-add.is-drop-target { outline: 2px dashed var(--color-accent); outline-offset: -2px; }
.resource-grid-head {
  display: flex; align-items: center; gap: 2px; height: 36px; padding: 0 4px;
  background-color: var(--color-hover); border-bottom: 1px solid var(--color-border);
}
.rg-btn {
  width: 26px; height: 26px; flex: none; display: inline-grid; place-items: center; border: 0;
  border-radius: var(--radius-control); background: transparent; color: var(--color-text-secondary); cursor: pointer; --icon-size: 15px;
}
.rg-btn:hover:not(:disabled) { background: var(--color-surface); color: var(--color-text); }
.rg-btn:disabled { opacity: 0.35; cursor: default; }
.rg-select { flex: 1 1 auto; min-width: 0; max-width: 280px; }
.rg-more { flex: 0 1 150px; min-width: 0; margin-left: auto; }
.resource-drop-overlay {
  position: absolute; left: 0; right: 0; top: 37px; bottom: 0; z-index: 20; display: grid; place-items: center;
  background: color-mix(in srgb, var(--color-accent) 10%, transparent); pointer-events: none;
}
.resource-drop-overlay span {
  background: var(--color-surface); border: 1px solid var(--color-accent-border); color: var(--color-accent);
  font-weight: 600; font-size: var(--text-sm); border-radius: var(--radius-control); padding: 6px 12px; box-shadow: var(--shadow-sm);
}
.resource-grid-add {
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px;
  border: 1.5px dashed var(--color-border-strong); background: var(--color-surface); color: var(--color-text-muted); padding: 16px;
}
.rg-add-label { display: inline-flex; align-items: center; gap: 6px; font-weight: 600; --icon-size: 16px; }
.rg-add-select { width: min(280px, 90%); }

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
