<template>
  <div class="grid-container">
    <div class="grid-wrapper" :class="{ 'mini-grid': isMini }">
      <div v-if="days.length > 0" class="timetable-grid" :style="{ gridTemplateColumns: computedGridTemplateColumns, gridTemplateRows: computedGridTemplateRows, minWidth: isMini ? '0' : undefined }">
        <!-- Coin supérieur gauche -->
        <div class="grid-header-cell" style="position: sticky; left: 0; z-index: 12;" :style="{ gridRow: layoutMode === 'resource_columns' && activeResources && activeResources.length > 0 ? '1 / span 2' : '1' }">{{ $gettext('Horaire') }}</div>

        <!-- En-têtes des jours -->
        <div v-for="day in days" :key="'day-'+day.value" class="grid-header-cell" :style="{ gridColumn: `span ${(layoutMode === 'resource_columns' && activeResources && activeResources.length > 0) ? activeResources.length : 1}` }">
          {{ day.label }}
          <ResizeHandle edge="right" :dragging="resizingDay === day.value" @start="startResize($event, day.value)" />
        </div>

        <!-- En-têtes des ressources (si activé) -->
        <template v-if="layoutMode === 'resource_columns' && activeResources && activeResources.length > 0">
          <!-- Collée juste sous la ligne des jours : top = hauteur de cette ligne (40 px, voir
               computedGridTemplateRows) ; une valeur plus grande laisserait un jour entre les deux. -->
          <template v-for="day in days" :key="'res-row-'+day.value">
            <div v-for="res in activeResources" :key="res.id" class="grid-header-cell resource-header-cell" style="top: var(--grid-header-height); z-index: 11; font-size: 0.85em; font-weight: normal; border-top: none; background-color: var(--color-bg-muted);">
              {{ res.display_name }}
            </div>
          </template>
        </template>

        <!-- Lignes d'heures (8h à 17h) -->
        <template v-for="(hour, index) in hours" :key="hour">
          <!-- Cellule d'heure à gauche -->
          <div class="grid-time-cell" :ref="(el) => { if (index === 0) gridCellRef = el as HTMLElement | null }">
            {{ formatTime(hour * 60, { padHour: false }) }} - {{ formatTime((hour + 1) * 60, { padHour: false }) }}
          </div>

          <!-- Cellules de la grille pour chaque colonne -->
          <div
            v-for="col in gridColumns"
            :key="col.id"
            class="grid-cell"
            :style="{ display: 'flex', flexDirection: 'column', alignItems: 'stretch', position: 'relative' }"
          >
            <div
              v-for="idx in subCellCount"
              :key="idx"
              class="sub-cell"
              :class="{ 
                'drag-over': dragOverCells[getCellKey(col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60))],
                'pref-level-off-hashed': !isTimeslotActive(col.dayValue, hour, idx - 1),
                'half-board-cell': props.displayBreaks && !!halfBoardServiceAt(col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60))
              }"
              @dragover.prevent="!shouldSplitCells && $emit('cell-dragover', col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60), $event)"
              @dragleave="!shouldSplitCells && $emit('cell-dragleave', col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60), $event)"
              @drop="!shouldSplitCells && $emit('cell-drop', col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60), $event)"
              @mousedown="$emit('cell-mousedown', col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60), $event)"
              @mouseenter="$emit('cell-mouseenter', col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60), $event)"
              @mouseleave="$emit('cell-mouseleave', col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60), $event)"
              @mousemove="$emit('cell-mousemove', col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60), $event)"
            >
              <!-- Layer 1: Background (Preferences/Constraints) -->
              <div class="layer-bg">
                <slot name="cell-background" :day="col.dayValue" :time="hour + (idx - 1) * (currentStandardDuration / 60)" :resource="col.resource"></slot>
              </div>

              <!-- Layer 2: Foreground (Courses) -->
              <div class="layer-fg">
                <slot name="cell-content" :day="col.dayValue" :time="hour + (idx - 1) * (currentStandardDuration / 60)" :resource="col.resource"></slot>
              </div>

              <!-- Layer 3 : zones de dépose scindées Semaine A / Semaine B — uniquement pendant
                   le glisser d'un cours dont la semaine reste à choisir (A/B/Q), en vue "Toutes
                   les semaines" (voir shouldSplitCells, attribution_week_type_auto.md Phase B).
                   Juste un contour (pas de fond ni de lettrage) pour ne pas masquer la coloration
                   de poids/score de la cellule (layer-bg) ; l'ombre portée au survol (.drag-over,
                   voir plus bas) indique où le cours va tomber. N'existent que pendant un drag
                   actif : jamais de conflit avec le clic/la sélection d'un cours déjà placé dans
                   cette cellule. dragover/dragleave/drop de .sub-cell lui-même sont désactivés
                   pendant le split (voir plus haut, !shouldSplitCells) : ces événements REMONTENT
                   (bubbling) depuis .split-half jusqu'à .sub-cell, qui sans cette garde émettrait
                   AUSSI cell-dragover/cell-dragleave sans weekHalf — posant la clé de survol SANS
                   suffixe -A/-B, faisant passer .sub-cell lui-même en .drag-over et teintant donc
                   TOUTE la cellule (les deux moitiés, .sub-cell étant sous .split-half) en plus de
                   la moitié réellement ciblée — d'où l'ombre parasite côté non-ciblé observée. -->
              <template v-if="shouldSplitCells">
                <div
                  class="split-half split-half-a"
                  :class="{ 'drag-over': dragOverCells[getCellKey(col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60)) + '-A'] }"
                  :title="$gettext('Semaine A')"
                  @dragover.prevent="$emit('cell-dragover', col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60), $event, 'A')"
                  @dragleave="$emit('cell-dragleave', col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60), $event, 'A')"
                  @drop="$emit('cell-drop', col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60), $event, 'A')"
                ></div>
                <div
                  class="split-half split-half-b"
                  :class="{ 'drag-over': dragOverCells[getCellKey(col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60)) + '-B'] }"
                  :title="$gettext('Semaine B')"
                  @dragover.prevent="$emit('cell-dragover', col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60), $event, 'B')"
                  @dragleave="$emit('cell-dragleave', col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60), $event, 'B')"
                  @drop="$emit('cell-drop', col.dayValue, hour + (idx - 1) * (currentStandardDuration / 60), $event, 'B')"
                ></div>
              </template>
            </div>
          </div>
        </template>

        <!-- Récréations : ligne grise fine en SURIMPRESSION (position absolute, hors flux CSS
             grid) — ne perturbe donc jamais la correspondance minutes -> pixels dont dépend la
             hauteur des cours (voir Sidebar.vue, --grid-cell-height). Activée par défaut, voir
             prop displayBreaks (paramètre du composant, pas un SystemSetting). -->
        <div
          v-if="props.displayBreaks && morningBreakTopPx !== null"
          class="break-line"
          :style="breakTopStyle(morningBreakTopPx)"
          :title="$gettext('Récréation du matin')"
        ></div>
        <div
          v-if="props.displayBreaks && afternoonBreakTopPx !== null"
          class="break-line"
          :style="breakTopStyle(afternoonBreakTopPx)"
          :title="$gettext('Récréation de l\'après-midi')"
        ></div>
      </div>

      <div v-else class="no-timeslots-error">
        <BaseIcon name="alert-triangle" class="error-icon" />
        <div class="error-title">{{ $gettext('Aucun créneau horaire configuré') }}</div>
        <div class="error-desc">{{ $gettext('Veuillez configurer les créneaux horaires afin d\'afficher la grille.') }}</div>
      </div>

      <!-- Overlay de chargement -->
      <slot name="overlay"></slot>
    </div>
  </div>
</template>

<script setup lang="ts">
import BaseIcon from '../../../components/BaseIcon.vue';
import { gridCellHeightPx as sharedGridCellHeightPx } from '../../../composables/gridCellHeight';
import { ref, onUnmounted, computed, watch } from 'vue';
import { useTimeslotGrid, type GridTimeslot } from '../composables/useTimeslotGrid';
import type { GridResource } from '../types';
import { $gettext } from '../../../i18n';
import { formatTime } from '../../../utils/format';
import ResizeHandle from '../../../components/ResizeHandle.vue';
import { useDragResize } from '../../../composables/useDragResize';

const props = withDefaults(defineProps<{
  timeslots: GridTimeslot[];
  dragOverCells?: Record<string, boolean>;
  layoutMode?: string;
  activeResources?: GridResource[];
  isMini?: boolean;
  // Filtre de semaine actif ("Toutes" = 'W') et week_type du cours en cours de glisser-déposer
  // (voir TimetableGrid.vue) : pilotent le split de colonnes A/B (voir attribution_week_type_auto.md,
  // Phase B). Un cours W n'est jamais scindable (il occupe intrinsèquement les deux semaines) ;
  // le split n'a de sens que si on visualise déjà "Toutes les semaines" (sinon une seule semaine
  // est affichée, aucune ambiguïté à résoudre).
  weekType?: 'W' | 'A' | 'B';
  draggedCourseWeekType?: string | null;
  // Affichage des lignes de récréation (voir break-line ci-dessous) : un paramètre du composant
  // graphique, PAS un réglage système — HOUR_MORNING/AFTERNOON_BREAK_START restent des
  // SystemSetting (donnée métier), mais le fait de les DESSINER sur cette grille précise est une
  // simple préférence d'affichage locale, activée par défaut.
  displayBreaks?: boolean;
}>(), {
  dragOverCells: () => ({}),
  layoutMode: 'merged',
  activeResources: () => [],
  isMini: false,
  weekType: 'W',
  draggedCourseWeekType: null,
  displayBreaks: true,
});

const shouldSplitCells = computed(() => {
  return props.weekType === 'W' && !!props.draggedCourseWeekType && props.draggedCourseWeekType !== 'W';
});

const { days, hours, currentStandardDuration, subCellCount, getCellKey, isTimeslotActive, morningBreakStart, afternoonBreakStart, halfBoardServiceAt } = useTimeslotGrid(computed(() => props.timeslots));

const gridColumns = computed(() => {
  if (props.layoutMode === 'resource_columns' && props.activeResources && props.activeResources.length > 0) {
    const cols: { id: string; dayValue: number; resource: GridResource | null }[] = [];
    days.value.forEach(day => {
      props.activeResources!.forEach(res => {
        cols.push({ id: `${day.value}-${res.type}-${res.id}`, dayValue: day.value, resource: res });
      });
    });
    return cols;
  }
  return days.value.map(day => ({ id: `${day.value}`, dayValue: day.value, resource: null }));
});

// === Redimensionnement des colonnes (jours) ===
const columnWidths = ref<Record<number, number>>({});

function getColWidth(dayVal: number) {
  return columnWidths.value[dayVal] || 0;
}

const computedGridTemplateColumns = computed(() => {
  const timeCol = '60px'; // Slightly smaller time col to fit more content
  const dayCols = gridColumns.value.map(col => {
    if (columnWidths.value[col.dayValue]) {
      if (props.layoutMode === 'resource_columns' && props.activeResources && props.activeResources.length > 0) {
        return `${columnWidths.value[col.dayValue] / props.activeResources.length}px`;
      }
      return `${columnWidths.value[col.dayValue]}px`;
    }
    // --grid-day-min : largeur minimale d'un jour, nulle par défaut ; sur téléphone, main.css la
    // porte à la largeur de l'écran (un jour par écran, défilement aimanté).
    return `minmax(var(--grid-day-min, 0px), 1fr)`;
  }).join(' ');
  return `${timeCol} ${dayCols}`;
});

const computedGridTemplateRows = computed(() => {
  const hasResourceHeader = props.layoutMode === 'resource_columns' && props.activeResources && props.activeResources.length > 0;
  const numHours = hours.value.length;
  return hasResourceHeader
    ? `var(--grid-header-height) 30px repeat(${numHours}, minmax(0, 1fr))`
    : `var(--grid-header-height) repeat(${numHours}, minmax(0, 1fr))`;
});

// Largeur d'une colonne de jour, réglée par glisser-déposer (geste commun,
// composables/useDragResize.ts) ; au moins 100 px.
const MIN_COLUMN_WIDTH_PX = 100;
const resizingDay = ref<number | null>(null);
let pendingDay: number | null = null;
let startWidth = 0;

const { start: startColumnResize } = useDragResize({
  onStart: (event) => {
    if (pendingDay === null) return false;
    // Largeur réelle de l'en-tête quand la colonne n'a pas encore de largeur réglée (sinon la
    // colonne sauterait à la largeur minimale au premier glissement).
    const headerCell = (event.target as HTMLElement).closest('.grid-header-cell') as HTMLElement | null;
    startWidth = getColWidth(pendingDay) || headerCell?.getBoundingClientRect().width || MIN_COLUMN_WIDTH_PX;
    resizingDay.value = pendingDay;
  },
  onMove: (deltaX) => {
    if (resizingDay.value === null) return;
    columnWidths.value[resizingDay.value] = Math.max(MIN_COLUMN_WIDTH_PX, Math.round(startWidth + deltaX));
  },
  onEnd: () => {
    resizingDay.value = null;
  },
});

function startResize(event: MouseEvent, dayVal: number) {
  pendingDay = dayVal;
  startColumnResize(event);
}
// ===============================================



defineEmits<{
  (e: 'cell-dragover', day: number, time: number, event: DragEvent, weekHalf?: 'A' | 'B'): void;
  (e: 'cell-dragleave', day: number, time: number, event: DragEvent, weekHalf?: 'A' | 'B'): void;
  (e: 'cell-drop', day: number, time: number, event: DragEvent, weekHalf?: 'A' | 'B'): void;
  (e: 'cell-mousedown', day: number, time: number, event: MouseEvent): void;
  (e: 'cell-mouseenter', day: number, time: number, event: MouseEvent): void;
  (e: 'cell-mouseleave', day: number, time: number, event: MouseEvent): void;
  (e: 'cell-mousemove', day: number, time: number, event: MouseEvent): void;
}>();

const gridCellRef = ref<HTMLElement | null>(null);

// Miroir réactif de --grid-cell-height (CSS var, voir Sidebar.vue) : nécessaire ici en JS pur
// pour calculer la position en pixels des lignes de récréation (voir break-line ci-dessous), la
// CSS var elle-même n'étant pas lisible de façon réactive depuis un computed().
const gridCellHeightPx = ref(75);

// La case observée suit celle qui est affichée : la grille n'existe pas encore au montage quand ses
// créneaux arrivent après (v-if sur `days`), et elle est redessinée en changeant de ressource ou de
// réglages. Observer une fois au montage laissait --grid-cell-height à sa valeur par défaut, ou figée
// sur une case retirée de la page : les cartes du volet n'avaient plus la hauteur des cours posés.
const resizeObserver = new ResizeObserver(entries => {
  for (const entry of entries) {
    // Hauteur réelle, bordures comprises (voir Sidebar.vue::CARD_MARGIN_PX).
    const height = entry.borderBoxSize?.[0]?.blockSize || entry.contentRect.height;
    if (!height) continue; // case masquée (display: none) : garder la dernière hauteur connue
    document.documentElement.style.setProperty('--grid-cell-height', `${height}px`);
    gridCellHeightPx.value = height;
    sharedGridCellHeightPx.value = height;
  }
});

watch(gridCellRef, (cell, previous) => {
  if (previous) resizeObserver.unobserve(previous);
  if (cell) resizeObserver.observe(cell);
}, { immediate: true, flush: 'post' });

onUnmounted(() => {
  resizeObserver.disconnect();
});

// Hauteur de l'en-tête (voir computedGridTemplateRows : --grid-header-height, +30px pour la
// sous-ligne de ressources en layoutMode="resource_columns") — offset de départ de tout calcul
// minutes -> px, en CSS : la hauteur des jours n'est écrite qu'une fois, dans main.css.
const headerHeightCss = computed(() => {
  const hasResourceHeader = props.layoutMode === 'resource_columns' && props.activeResources && props.activeResources.length > 0;
  return hasResourceHeader ? 'var(--grid-header-height) + 30px' : 'var(--grid-header-height)';
});
const breakTopStyle = (offsetPx: number) => ({ top: `calc(${headerHeightCss.value} + ${offsetPx}px)` });

// Position verticale (px, depuis le bas de l'en-tête de .timetable-grid, voir breakTopStyle) d'un
// horaire donné — null s'il tombe hors de la plage d'heures actuellement affichée (hours, voir
// useTimeslotGrid).
function breakOffsetPx(minutesFromMidnight: number | null): number | null {
  if (minutesFromMidnight === null || hours.value.length === 0) return null;
  const firstHourMinutes = hours.value[0] * 60;
  const lastHourEndMinutes = (hours.value[hours.value.length - 1] + 1) * 60;
  if (minutesFromMidnight < firstHourMinutes || minutesFromMidnight >= lastHourEndMinutes) return null;
  return ((minutesFromMidnight - firstHourMinutes) / 60) * gridCellHeightPx.value;
}

const morningBreakTopPx = computed(() => breakOffsetPx(morningBreakStart.value));
const afternoonBreakTopPx = computed(() => breakOffsetPx(afternoonBreakStart.value));
</script>

<style scoped>
.sub-cell {
  flex: 1;
  width: 100%;
  height: 100%;
  display: grid;
  grid-template-areas: "stack";
  position: relative;
  transition: all 0.2s;
  padding: 0;
}

.sub-cell:not(:last-child) {
  border-bottom: 1px dotted var(--color-border);
}

/* Zones de dépose scindées Semaine A / Semaine B (voir shouldSplitCells) — juste un contour,
   aucun fond : la coloration de poids/score de la cellule (layer-bg) doit rester entièrement
   visible, seule l'ombre .drag-over (au survol pendant le glisser) donne un retour visuel. */
.split-half {
  grid-area: stack;
  position: relative;
  height: 100%;
  width: 50%;
  z-index: 3;
  pointer-events: auto;
  transition: background-color 0.15s;
}

.split-half-a {
  justify-self: start;
  border-right: 1px dashed var(--color-border);
}

.split-half-b {
  justify-self: end;
}

/* Ombre portée au survol pendant un glisser — indique où le cours va tomber au relâchement.
   Grisé neutre et transparent (pas de teinte colorée) pour ne pas masquer la coloration de
   poids/score déjà affichée par layer-bg en dessous. S'applique à .sub-cell (cours W, cellule
   entière, non scindée) et à .split-half (cours A/B/Q, une moitié de cellule) de façon identique. */
.sub-cell.drag-over,
.split-half.drag-over {
  background-color: var(--color-bg-muted);
  outline: 1px dashed var(--color-border);
  outline-offset: -2px;
}

.pref-level-off-hashed {
  background: repeating-linear-gradient(45deg, var(--color-hatch-light) 0px, var(--color-hatch-light) 6px, var(--color-hatch-dark) 6px, var(--color-hatch-dark) 12px) !important;
  border: 1px solid var(--color-hatch-dark) !important;
  color: var(--color-text-muted);
}

.layer-bg, .layer-fg {
  grid-area: stack;
  width: 100%;
  height: 100%;
  position: relative;
}

.layer-fg {
  z-index: 2;
  pointer-events: none;
}

.layer-fg :deep(*) {
  pointer-events: auto;
}

.layer-bg {
  z-index: 1;
}

.no-timeslots-error {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: var(--color-text-muted);
  text-align: center;
  padding: 32px;
}
.no-timeslots-error .error-icon {
  font-size: 48px;
  margin-bottom: 16px;
}
.no-timeslots-error .error-title {
  font-size: var(--text-lg);
  font-weight: 600;
  color: var(--color-text);
  margin-bottom: 8px;
}
.mini-grid .grid-header-cell,
.mini-grid .grid-time-cell {
  font-size: 0.7em;
  padding: 4px;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.error-icon { --icon-size: 40px; color: var(--color-warning); }
</style>
