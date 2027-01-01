<template>
  <div
    :data-course-id="course.id"
    :data-placed="isPlaced ? 'true' : 'false'"
    class="placed-course"
    ref="cardRef"
    :class="{ 'is-pinned-card': course.is_pinned, 'is-selected-card': isSelected, 'is-sidebar': !isPlaced, 'is-resizing': resize !== null }"
    :style="{
      backgroundColor: resolvedColor || 'var(--color-surface)',
      height: previewHeight || height || 'auto',
      top: previewTop,
      bottom: isPlaced ? 'auto' : undefined,
      zIndex: isPlaced ? 10 : undefined,
      position: isPlaced ? 'absolute' : 'relative',
      color: resolvedColor ? '#0F172A' : 'var(--color-text)',
      borderLeftColor: resolvedColor ? 'rgba(0, 0, 0, 0.1)' : 'var(--color-accent)',
      width: isPlaced && overlapCount && overlapCount > 1 ? `calc(${100 / overlapCount}% - ${(overlapIndex === overlapCount - 1) ? 8 : 4}px)` : undefined,
      left: isPlaced && overlapCount && overlapCount > 1 ? `calc(${(100 / overlapCount) * (overlapIndex || 0)}% + 4px)` : undefined,
      right: isPlaced && overlapCount && overlapCount > 1 ? 'auto' : undefined
    }"
    :draggable="!course.is_pinned"
    @dragstart="$emit('dragstart', $event, course.id)"
    @dragend="$emit('dragend')"
    @click.stop="$emit('click', course.id, $event)"
  >
    <div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 4px;">
      <span class="placed-subject">{{ resolvedSubjectLabel }}</span>
      <div v-if="isPlaced" style="display: flex; align-items: center; gap: 2px;">
        <button @click.stop="$emit('togglePin', course.id)" class="pin-btn" :class="{ 'is-pinned': course.is_pinned }" :title="course.is_pinned ? $gettext('Déverrouiller le cours') : $gettext('Verrouiller le cours')" :style="{ color: resolvedColor ? '#334155' : undefined }">
          <svg v-if="course.is_pinned" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" class="lock-icon">
            <path fill-rule="evenodd" d="M12 1.5a5.25 5.25 0 0 0-5.25 5.25v3a3 3 0 0 0-3 3v6.75a3 3 0 0 0 3 3h10.5a3 3 0 0 0 3-3v-6.75a3 3 0 0 0-3-3v-3c0-2.9-2.35-5.25-5.25-5.25Zm3.75 8.25v-3a3.75 3.75 0 1 0-7.5 0v3h7.5Z" clip-rule="evenodd" />
          </svg>
          <svg v-else xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="2.5" stroke="currentColor" class="lock-icon">
            <path stroke-linecap="round" stroke-linejoin="round" d="M13.5 10.5V6.75a4.5 4.5 0 1 1 9 0v3.75M3.75 21.75h16.5a1.5 1.5 0 0 0 1.5-1.5V12a1.5 1.5 0 0 0-1.5-1.5H3.75A1.5 1.5 0 0 0 2.25 12v8.25a1.5 1.5 0 0 0 1.5 1.5Z" />
          </svg>
        </button>
        <button @click.stop="$emit('unassign', course.id)" class="unassign-btn" :title="$gettext('Retirer de la grille')" :style="{ color: resolvedColor ? '#334155' : undefined }">
          <!-- Même flèche que dans l'en-tête de la fiche T (CoursePopin.vue). -->
          <BaseIcon name="corner-up-left" />
        </button>
      </div>
      <div v-else>
        <span class="duration-badge">
          ⏱️ {{ formattedDuration }}
        </span>
      </div>
    </div>

    <div style="display: flex; justify-content: space-between; align-items: flex-end; flex: 1; min-height: 0; gap: 4px; overflow: hidden;">
      <div class="placed-meta" :style="{ color: resolvedColor ? '#334155' : 'var(--color-text-secondary)' }">
        <div v-if="teachersText" class="text-truncate">👨‍🏫 {{ teachersText }}</div>
        <div style="display: flex; gap: 6px; flex-wrap: wrap;">
          <span v-if="divisionsText" class="text-truncate">👥 {{ divisionsText }}</span>
          <span v-if="classroomsText" class="text-truncate">📍 {{ classroomsText }}</span>
        </div>
        <div v-if="siteLabel" class="text-truncate placed-site">🏢 {{ siteLabel }}</div>
      </div>

      <!-- Cours composé à finir de décomposer (proposition_decomposition_cours.md, P5-3) : une
           pastille, pas un bouton ; l'infobulle nomme ce qu'aucune séance ne porte. Pour agir, un
           clic sur la carte ouvre la Fiche T (« Décomposer… »). -->
      <span v-if="toDecompose" class="decompose-badge" :class="{ 'is-simple': !course.is_composed }" :title="decomposeTitle">{{ $gettext('à décomposer') }}</span>
      <span v-if="partial" class="partial-badge" :title="$gettext('Cours suivi en partie : l\'élève est détaché sur le reste')">{{ $gettext('partiel') }}</span>
      <div v-if="course.week_type === 'A' || course.week_type === 'B'" class="week-indicator" :class="'week-' + course.week_type">
        {{ course.week_type }}
      </div>
    </div>

    <!-- Durée à la souris (archive/proposition_visualiseur_evolutions.md § 8) : tirer le bord haut
         (début) ou bas (fin), au pas de la grille. Les poignées n'apparaissent qu'au survol, sur
         un cours redimensionnable (placé, non verrouillé, simple, souris). -->
    <template v-if="resizable">
      <span class="resize-handle is-top" :title="$gettext('Tirer pour changer le début')" @mousedown.stop.prevent="startResize('top', $event)" @click.stop></span>
      <span class="resize-handle is-bottom" :title="$gettext('Tirer pour changer la fin')" @mousedown.stop.prevent="startResize('bottom', $event)" @click.stop></span>
    </template>
    <span v-if="resize && resizeLabel" class="resize-label">{{ resizeLabel }}</span>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue';
import BaseIcon from '../../../components/BaseIcon.vue';
import type { Course, Subject } from '../types';
import { $gettext, $ngettext } from '../../../i18n';
import { formatDuration, formatTime } from '../../../utils/format';
import { useDataStore } from '../stores/data';
import { getClassroomName, getDivisionName, getNonTeachingStaffName, getTeacherName } from '../resourceNames';
import { useGridStore } from '../stores/grid';

const props = defineProps<{
  course: Course;
  isPlaced?: boolean;
  isSelected?: boolean;
  subjects?: Subject[];
  height?: string;
  teachersText?: string;
  divisionsText?: string;
  classroomsText?: string;
  overlapIndex?: number;
  overlapCount?: number;
  // Durée à la souris : poignées actives, pas de la grille et heure de début (pour l'étiquette).
  resizable?: boolean;
  stepMinutes?: number;
  startMinutes?: number;
  // Morceau d'un cours partiellement remplacé, dans la vue d'un élève (mention « partiel »).
  partial?: boolean;
}>();

const emit = defineEmits<{
  (e: 'dragstart', event: DragEvent, id: number): void;
  (e: 'dragend'): void;
  (e: 'click', id: number, event: MouseEvent): void;
  (e: 'togglePin', id: number): void;
  (e: 'unassign', id: number): void;
  (e: 'resize', id: number, edge: 'top' | 'bottom', deltaMinutes: number): void;
}>();

// --- Durée à la souris. Le déplacement est arrondi au pas de la grille ; un pas mesure la hauteur
// de la carte divisée par son nombre de pas. La carte se redessine pendant le geste ; au
// relâchement, la grille décide (conflit : fenêtre « Ce créneau est occupé »).
const cardRef = ref<HTMLElement | null>(null);
const resize = ref<{ edge: 'top' | 'bottom'; originY: number; pxPerStep: number; steps: number; delta: number } | null>(null);
const courseSteps = computed(() => Math.max(1, Math.round((props.course.duration_minutes || 0) / (props.stepMinutes || 60))));

function startResize(edge: 'top' | 'bottom', event: MouseEvent) {
  const el = cardRef.value;
  if (!el || !props.stepMinutes) return;
  resize.value = { edge, originY: event.clientY, pxPerStep: el.offsetHeight / courseSteps.value, steps: courseSteps.value, delta: 0 };
  document.addEventListener('mousemove', onResizeMove);
  document.addEventListener('mouseup', onResizeEnd, { once: true });
}

function onResizeMove(event: MouseEvent) {
  const r = resize.value;
  if (!r || r.pxPerStep <= 0) return;
  let delta = Math.round((event.clientY - r.originY) / r.pxPerStep);
  // Au moins un pas de durée.
  if (r.edge === 'bottom') delta = Math.max(delta, 1 - r.steps);
  else delta = Math.min(delta, r.steps - 1);
  r.delta = delta;
}

function onResizeEnd() {
  document.removeEventListener('mousemove', onResizeMove);
  const r = resize.value;
  resize.value = null;
  if (r && r.delta !== 0) emit('resize', props.course.id, r.edge, r.delta * (props.stepMinutes || 0));
}

onBeforeUnmount(() => document.removeEventListener('mousemove', onResizeMove));

const previewHeight = computed(() => {
  const r = resize.value;
  if (!r || r.delta === 0) return undefined;
  const px = (r.edge === 'bottom' ? r.delta : -r.delta) * r.pxPerStep;
  return `calc(${props.height || 'auto'} + ${px}px)`;
});
const previewTop = computed(() => {
  const r = resize.value;
  return r && r.edge === 'top' && r.delta !== 0 ? `calc(4px + ${r.delta * r.pxPerStep}px)` : undefined;
});
const resizeLabel = computed(() => {
  const r = resize.value;
  if (!r || props.startMinutes === undefined || !props.stepMinutes) return '';
  const step = props.stepMinutes;
  const start = props.startMinutes + (r.edge === 'top' ? r.delta * step : 0);
  const duration = (props.course.duration_minutes || 0) + (r.edge === 'top' ? -r.delta : r.delta) * step;
  const change = duration - (props.course.duration_minutes || 0);
  const sign = change > 0 ? '+' : change < 0 ? '−' : '';
  const changeLabel = change ? ` (${sign}${formatDuration(Math.abs(change))})` : '';
  return `${formatTime(start, { padHour: false })} – ${formatTime(start + duration, { padHour: false })} · ${formatDuration(duration)}${changeLabel}`;
});

const formattedDuration = computed(() => {
  return formatDuration(props.course.duration_minutes || 0, { showZeroMinutes: true });
});

// subject_id est la seule source de vérité (voir architecture.md §15.U) : subject/color n'est
// plus fourni par le backend (GET /api/timetable a disparu), on retrouve la matière dans le
// cache déjà partagé côté grille (subjectsList, transmis en cascade depuis App.vue). Fallbacks
// repris tels quels des usages existants avant cette conversion (Sidebar.vue/TimetableGrid.vue
// pour la couleur, CoursePopin.vue pour le libellé).
const resolvedSubject = computed(() => props.subjects?.find((s) => s.id === props.course.subject_id));

// Sites distants (spec.md BR-007, lot 5) : réglages de la grille « Couleur des cours » et « Afficher
// le site sur les cours », actifs seulement s'il existe au moins deux sites. Le site d'un cours est
// celui de ses salles (dataStore.courseSiteId) ; sans site connu ou sans couleur de site, gris neutre.
const dataStore = useDataStore();
const gridStore = useGridStore();
const severalSites = computed(() => dataStore.sites.length >= 2);
const courseSite = computed(() => {
  const siteId = dataStore.courseSiteId(props.course.id);
  return siteId !== null ? dataStore.siteMap[siteId] : undefined;
});
const NEUTRAL_COLOR = '#cbd5e1';
const resolvedColor = computed(() => {
  if (severalSites.value && gridStore.courseColorMode === 'site') return courseSite.value?.color || NEUTRAL_COLOR;
  return resolvedSubject.value?.color || NEUTRAL_COLOR;
});
const siteLabel = computed(() => (severalSites.value && gridStore.showSiteOnCards ? courseSite.value?.name || '' : ''));
const resolvedSubjectLabel = computed(() => resolvedSubject.value?.short_name || $gettext('Aucune Matière'));

// Pastille « à décomposer » : cours composé dont une ressource n'est portée par aucune séance
// (decomposition_status « Partiel ») ; l'infobulle nomme ces ressources (underventilated_resource_ids).
// Aussi, en rouge, un cours simple à plusieurs professeurs non déclaré en co-enseignement : le
// serveur le marque « Non décomposé » (D7).
const toDecompose = computed(() => (!!props.course.is_composed
  && (props.course.children_ids?.length || 0) > 0
  && props.course.decomposition_status !== 'FULLY_VENTILATED')
  || (!props.course.is_composed && props.course.decomposition_status === 'UNVENTILATED'));
const decomposeTitle = computed(() => {
  if (!props.course.is_composed) return $gettext('Plusieurs professeurs, pas de co-enseignement : à décomposer en séances');
  const missing = props.course.underventilated_resource_ids || {};
  const names: string[] = [];
  for (const id of missing.teacher_ids || []) names.push(getTeacherName(null, id));
  for (const id of missing.division_ids || []) names.push(getDivisionName(null, id));
  for (const id of missing.non_teaching_staff_ids || []) names.push(getNonTeachingStaffName(null, id));
  for (const id of Object.keys(missing.classroom_requirement_ids || {})) names.push(getClassroomName(null, Number(id)));
  const groups = (missing.group_ids?.length || 0) + (missing.class_part_ids?.length || 0);
  if (groups) names.push($ngettext('%{count} groupe ou partie de classe', '%{count} groupes ou parties de classe', groups, { count: groups }));
  return names.length
    ? $gettext('Portés par aucune séance : %{names}', { names: names.join(', ') })
    : $gettext('Cours composé pas entièrement décomposé');
});
</script>

<style scoped>
.resize-handle {
  position: absolute; left: 25%; right: 25%; height: 7px; z-index: 3;
  cursor: ns-resize; opacity: 0; transition: opacity var(--transition-fast);
}
.resize-handle::after {
  content: ''; position: absolute; left: 30%; right: 30%; top: 2px; height: 3px; border-radius: 2px;
  background: rgba(15, 23, 42, 0.45);
}
.resize-handle.is-top { top: 0; }
.resize-handle.is-bottom { bottom: 0; }
.placed-course:hover .resize-handle, .placed-course.is-resizing .resize-handle { opacity: 1; }
.placed-course.is-resizing { z-index: 30 !important; box-shadow: var(--shadow-lg); outline: 2px dashed var(--color-accent); }
.resize-label {
  position: absolute; left: 50%; top: 100%; transform: translate(-50%, 6px); z-index: 40;
  background: var(--color-text); color: var(--color-surface); border-radius: var(--radius-control);
  padding: 3px 7px; font-size: 11px; font-weight: 600; white-space: nowrap; pointer-events: none;
}

.placed-course {
  position: absolute;
  top: 4px;
  left: 4px;
  right: 4px;
  bottom: 4px;
  border-radius: var(--radius-control);
  padding: 8px;
  font-size: 12px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  cursor: grab;
  box-shadow: var(--shadow-sm);
  transition: transform var(--transition-fast), box-shadow var(--transition-fast), filter var(--transition-fast);
  border: 1px solid var(--color-border);
  border-left-width: 4px;
  border-left-style: solid;
  overflow: hidden;
}

/* Un cours épinglé n'est plus draggable (voir :draggable plus haut) : le curseur "grab" serait
   trompeur, il resterait figé sur un premier mousedown sans jamais déclencher de dragstart. */
.placed-course.is-pinned-card {
  cursor: not-allowed;
}

.placed-course:hover {
  transform: scale(1.02);
  box-shadow: var(--shadow-md);
  filter: brightness(1.1);
}

.is-sidebar {
  top: auto;
  left: auto;
  right: auto;
  bottom: auto;
  border-left-width: 4px;
  flex-shrink: 0;
}

.is-sidebar:hover {
  border-color: var(--color-accent);
}

.placed-course.is-selected-card {
  outline: 2px solid var(--color-accent) !important;
  outline-offset: 1px;
  box-shadow: none;
  z-index: 10;
}

.placed-subject {
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.placed-meta {
  font-size: 10px;
  display: flex;
  flex-direction: column;
  gap: 1px;
  overflow: hidden;
}

.text-truncate {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 100%;
  display: inline-block;
}

.pin-btn, .unassign-btn {
  background: rgba(255, 255, 255, 0.2);
  border: none;
  border-radius: var(--radius-control);
  width: 20px;
  height: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: var(--color-text-secondary);
  transition: all 0.2s;
}
.is-sidebar .pin-btn, .is-sidebar .unassign-btn {
  background: rgba(0, 0, 0, 0.05);
  color: var(--color-text);
}

.pin-btn:hover {
  background: rgba(0, 0, 0, 0.1);
  color: var(--color-text);
}
.pin-btn.is-pinned {
  background: rgba(0, 0, 0, 0.1);
  color: var(--color-accent);
}

.unassign-btn:hover {
  background: rgba(239, 68, 68, 0.1);
  color: rgba(239, 68, 68, 1);
}
.unassign-btn svg, .pin-btn svg {
  width: 14px;
  height: 14px;
}

.duration-badge {
  font-size: 11.5px;
  background: rgba(0, 0, 0, 0.05);
  padding: 2.5px 7px;
  border-radius: var(--radius-container);
  font-weight: bold;
  font-family: monospace;
}

.decompose-badge {
  flex: none;
  font-size: 10px;
  font-weight: 700;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--color-warning-bg);
  color: var(--color-warning);
  border: 1px solid var(--color-warning-border);
  white-space: nowrap;
}
.decompose-badge.is-simple {
  background: var(--color-danger-bg);
  color: var(--color-danger);
  border-color: var(--color-danger-border);
}
.partial-badge {
  flex: none;
  font-size: 10px;
  font-weight: 600;
  font-style: italic;
  padding: 0 4px;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.7);
  color: #334155;
}
.week-indicator {
  font-size: 11px;
  font-weight: 800;
  padding: 2px 5px;
  border-radius: var(--radius-control);
  line-height: 1.1;
  background: rgba(0, 0, 0, 0.1);
}

.week-indicator.week-A {
  background: rgba(14, 165, 233, 0.2);
  color: rgb(2, 132, 199);
}

.week-indicator.week-B {
  background: rgba(245, 158, 11, 0.2);
  color: rgb(180, 83, 9);
}
</style>
