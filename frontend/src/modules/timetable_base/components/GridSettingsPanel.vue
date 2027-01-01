<template>
  <!-- Réglages de la grille du visualiseur (spec.md, « Filtres Cumulatifs » § 5 ; architecture.md
       § 15.AL) : bouton engrenage en bout de barre de filtres, popover téléporté. Les réglages sont
       mémorisés dans le navigateur (stores/grid.ts, timetable.ts). -->
  <div class="grid-settings" ref="anchorRef">
    <button
      type="button"
      class="grid-settings-trigger"
      :class="{ 'is-open': isOpen }"
      :aria-expanded="isOpen ? 'true' : 'false'"
      :aria-controls="panelId"
      :aria-label="$gettext('Réglages de la grille')"
      :title="$gettext('Réglages de la grille')"
      @click="isOpen = !isOpen"
    >
      <BaseIcon name="cog" />
      <span v-if="hasNonDefault" class="grid-settings-dot" aria-hidden="true"></span>
    </button>

    <Teleport to="body">
      <div
        v-if="isOpen"
        :id="panelId"
        ref="panelRef"
        class="grid-settings-panel phone-sheet"
        role="dialog"
        :aria-label="$gettext('Réglages de la grille')"
        :style="dropdownStyle"
        @keydown.esc.stop="close"
      >
        <div class="gs-header">
          <span class="gs-title">{{ $gettext('Réglages de la grille') }}</span>
          <span class="gs-hint">{{ $gettext('mémorisés dans ce navigateur') }}</span>
        </div>

        <div class="gs-body">
          <section class="gs-section">
            <h3 class="gs-section-title">{{ $gettext('Ce qui est affiché') }}</h3>
            <div class="gs-line">
              <span class="gs-label" :id="`${panelId}-weeks`">{{ $gettext('Semaines') }}</span>
              <div class="gs-weeks" role="group" :aria-labelledby="`${panelId}-weeks`">
                <button
                  v-for="w in (['A', 'B'] as const)"
                  :key="w"
                  type="button"
                  class="gs-week"
                  :class="[`gs-week-${w}`, { 'is-off': !isWeekShown(w) }]"
                  :aria-pressed="isWeekShown(w) ? 'true' : 'false'"
                  @click="toggleWeek(w)"
                >
                  <span class="gs-week-letter" aria-hidden="true">{{ w }}</span>
                  {{ w === 'A' ? $gettext('Semaine A') : $gettext('Semaine B') }}
                </button>
              </div>
            </div>
            <div v-if="periodTypes.length > 0" class="gs-line">
              <label class="gs-label" :for="`${panelId}-period`">{{ $gettext('Période') }}</label>
              <select :id="`${panelId}-period`" class="select-custom select-small" :value="periodTypeId === null ? '' : periodTypeId" @change="onPeriodTypeSelect">
                <option value="">{{ $gettext('Annuelle') }}</option>
                <option v-for="pt in periodTypes" :key="pt.id" :value="pt.id">{{ pt.label || pt.name }}</option>
              </select>
            </div>
            <div v-if="periodTypeId && periodsOfType.length > 0" class="gs-periods">
              <label v-for="p in periodsOfType" :key="p.id" class="gs-check">
                <input type="checkbox" :checked="periodIds.includes(p.id)" @change="onPeriodToggle(p.id, $event)" />
                <span>{{ p.name }}</span>
              </label>
            </div>
            <!-- Jours affichés (spec.md, « Filtres Cumulatifs » § 5) : une case par jour qui a des
                 créneaux, au moins une cochée. -->
            <div v-if="days.length > 1" class="gs-line gs-line-top">
              <span class="gs-label" :id="`${panelId}-days`">{{ $gettext('Jours') }}</span>
              <div class="gs-periods gs-days" role="group" :aria-labelledby="`${panelId}-days`">
                <label v-for="d in days" :key="d.value" class="gs-check">
                  <input type="checkbox" :checked="!hiddenDays.includes(d.value)" @change="onDayToggle(d.value, $event)" />
                  <span>{{ d.label }}</span>
                </label>
              </div>
            </div>
          </section>

          <section class="gs-section">
            <h3 class="gs-section-title">{{ $gettext('Présentation') }}</h3>
            <div class="gs-stack">
              <span class="gs-label" :id="`${panelId}-layout`">{{ $gettext('Mise en page') }}</span>
              <div class="gs-thumbs" role="radiogroup" :aria-labelledby="`${panelId}-layout`" @keydown="onThumbsKeydown($event, layoutChoices, layoutMode, v => layoutMode = v)">
                <button
                  v-for="choice in layoutChoices"
                  :key="choice.value"
                  type="button"
                  role="radio"
                  class="gs-thumb"
                  :class="{ 'is-on': layoutMode === choice.value }"
                  :aria-checked="layoutMode === choice.value ? 'true' : 'false'"
                  :aria-describedby="`${panelId}-tip-${choice.value}`"
                  :tabindex="layoutMode === choice.value ? 0 : -1"
                  @click="layoutMode = choice.value"
                >
                  <span class="gs-thumb-img" v-html="choice.svg" aria-hidden="true"></span>
                  <span class="gs-thumb-name">{{ choice.label }}</span>
                  <span :id="`${panelId}-tip-${choice.value}`" role="tooltip" class="gs-thumb-tip">{{ choice.help }}</span>
                </button>
              </div>
            </div>
            <div class="gs-stack">
              <span class="gs-label" :id="`${panelId}-composed`">{{ $gettext('Cours composés') }}</span>
              <div class="gs-thumbs" role="radiogroup" :aria-labelledby="`${panelId}-composed`" @keydown="onThumbsKeydown($event, composedChoices, isDetailedView, v => isDetailedView = v)">
                <button
                  v-for="choice in composedChoices"
                  :key="String(choice.value)"
                  type="button"
                  role="radio"
                  class="gs-thumb"
                  :class="{ 'is-on': isDetailedView === choice.value }"
                  :aria-checked="isDetailedView === choice.value ? 'true' : 'false'"
                  :aria-describedby="`${panelId}-tip-composed-${choice.value}`"
                  :tabindex="isDetailedView === choice.value ? 0 : -1"
                  @click="isDetailedView = choice.value"
                >
                  <span class="gs-thumb-img" v-html="choice.svg" aria-hidden="true"></span>
                  <span class="gs-thumb-name">{{ choice.label }}</span>
                  <span :id="`${panelId}-tip-composed-${choice.value}`" role="tooltip" class="gs-thumb-tip">{{ choice.help }}</span>
                </button>
              </div>
            </div>
            <!-- Sites distants (spec.md BR-007, lot 5) : seulement s'il existe au moins deux sites. -->
            <template v-if="hasSeveralSites">
              <div class="gs-line gs-line-top">
                <span class="gs-label" :id="`${panelId}-color`">{{ $gettext('Couleur des cours') }}</span>
                <div class="gs-radios" role="radiogroup" :aria-labelledby="`${panelId}-color`">
                  <label v-for="choice in colorChoices" :key="choice.value" class="gs-check">
                    <input type="radio" :name="`${panelId}-color`" :value="choice.value" :checked="courseColorMode === choice.value" @change="courseColorMode = choice.value" />
                    <span>{{ choice.label }}</span>
                  </label>
                </div>
                <span class="gs-help">{{ $gettext('Par site : un cours sans site connu (sans salle, ou salle sans site) reste gris.') }}</span>
              </div>
              <div class="gs-line">
                <span class="gs-label" :id="`${panelId}-site`">{{ $gettext('Afficher le site sur les cours') }}</span>
                <BaseToggle v-model="showSiteOnCards" :labelId="`${panelId}-site`" :ariaLabel="$gettext('Afficher le site sur les cours')" />
              </div>
            </template>
            <div class="gs-line gs-line-top">
              <span class="gs-label" :id="`${panelId}-unplaced`">{{ $gettext('Afficher le volet « Cours à placer »') }}</span>
              <div class="gs-radios" role="radiogroup" :aria-labelledby="`${panelId}-unplaced`">
                <label v-for="choice in unplacedChoices" :key="choice.value" class="gs-check">
                  <input type="radio" :name="`${panelId}-unplaced`" :value="choice.value" :checked="unplacedPanel === choice.value" @change="unplacedPanel = choice.value" />
                  <span>{{ choice.label }}</span>
                </label>
              </div>
            </div>
          </section>

          <section v-if="showAutoTargetToggle || showPlacementAssistantToggle" class="gs-section">
            <h3 class="gs-section-title">{{ $gettext('Aide au placement') }}</h3>
            <div v-if="showPlacementAssistantToggle" class="gs-line gs-line-help">
              <span class="gs-label" :id="`${panelId}-assist`">{{ $gettext('Placement assisté') }}</span>
              <BaseToggle v-model="placementAssistantActive" :labelId="`${panelId}-assist`" :ariaLabel="$gettext('Placement assisté')" />
              <span class="gs-help">{{ $gettext('Colore les créneaux selon le cours sélectionné ou glissé.') }}</span>
            </div>
            <div v-if="showAutoTargetToggle" class="gs-line gs-line-help">
              <span class="gs-label" :id="`${panelId}-target`">{{ $gettext('Ciblage auto') }}</span>
              <BaseToggle v-model="autoTarget" :labelId="`${panelId}-target`" :ariaLabel="$gettext('Ciblage auto')" />
              <span class="gs-help">{{ $gettext('Filtre la vue sur les ressources du cours cliqué.') }}</span>
            </div>
          </section>

          <!-- Gestes à la souris sur la grille (archive/proposition_visualiseur_evolutions.md § 6 et § 8),
               désactivables pour qui ne veut que le glisser-déposer. -->
          <section v-if="showAutoTargetToggle" class="gs-section">
            <h3 class="gs-section-title">{{ $gettext('Gestes sur la grille') }}</h3>
            <div class="gs-line gs-line-help">
              <span class="gs-label" :id="`${panelId}-draw`">{{ $gettext('Créer un cours en dessinant') }}</span>
              <BaseToggle v-model="drawToCreate" :labelId="`${panelId}-draw`" :ariaLabel="$gettext('Créer un cours en dessinant')" />
              <span class="gs-help">{{ $gettext('Appuyer dans une case vide et étirer ouvre la création d\'un cours sur cette plage.') }}</span>
            </div>
            <div class="gs-line gs-line-help">
              <span class="gs-label" :id="`${panelId}-resize`">{{ $gettext('Changer la durée à la souris') }}</span>
              <BaseToggle v-model="resizeGestures" :labelId="`${panelId}-resize`" :ariaLabel="$gettext('Changer la durée à la souris')" />
              <span class="gs-help">{{ $gettext('Tirer le bord haut ou bas d\'un cours change sa durée.') }}</span>
            </div>
          </section>

          <section v-if="$slots.extra" class="gs-section gs-section-temp">
            <h3 class="gs-section-title">{{ $gettext('Provisoire') }}</h3>
            <div class="gs-extra"><slot name="extra"></slot></div>
          </section>
        </div>

        <div class="gs-footer">
          <button type="button" class="gs-link" @click="resetDefaults">{{ $gettext('Rétablir les réglages par défaut') }}</button>
          <span class="gs-hint">{{ $gettext('Échap pour fermer') }}</span>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, useId } from 'vue';
import { storeToRefs } from 'pinia';
import BaseIcon from '../../../components/BaseIcon.vue';
import BaseToggle from '../../../components/BaseToggle.vue';
import { useFloatingDropdown } from '../../../composables/useFloatingDropdown';
import { useGridStore, GRID_PREFERENCE_DEFAULTS, type CourseColorMode, type GridLayoutMode, type UnplacedPanelMode } from '../stores/grid';
import { useDataStore } from '../stores/data';
import { $gettext } from '../../../i18n';
import type { GridPeriod, NamedRecord } from '../types';

const props = withDefaults(defineProps<{
  weekType?: 'W' | 'A' | 'B';
  periodTypeId?: number | null;
  periodIds?: number[];
  // Types de période et périodes déjà restreints à l'établissement choisi (GridFilterBar.vue).
  periodTypes?: NamedRecord[];
  periods?: GridPeriod[];
  showAutoTargetToggle?: boolean;
  showPlacementAssistantToggle?: boolean;
  // Jours de la grille (tous, masqués compris), dans l'ordre de la semaine de l'établissement.
  days?: { value: number; label: string }[];
}>(), {
  weekType: 'W',
  periodTypeId: null,
  periodIds: () => [],
  periodTypes: () => [],
  periods: () => [],
  showAutoTargetToggle: true,
  showPlacementAssistantToggle: true,
  days: () => [],
});

const emit = defineEmits<{
  (e: 'update:weekType', value: 'W' | 'A' | 'B'): void;
  (e: 'update:periodTypeId', value: number | null): void;
  (e: 'update:periodIds', value: number[]): void;
}>();

const gridStore = useGridStore();
const { autoTarget, layoutMode, placementAssistantActive, isDetailedView, unplacedPanel, courseColorMode, showSiteOnCards, drawToCreate, resizeGestures, hiddenDays } = storeToRefs(gridStore);
const dataStore = useDataStore();
const hasSeveralSites = computed(() => dataStore.sites.length >= 2);
const colorChoices = computed<{ value: CourseColorMode; label: string }[]>(() => [
  { value: 'subject', label: $gettext('Matière') },
  { value: 'site', label: $gettext('Site') },
]);

const panelId = `grid-settings-${useId()}`;
const isOpen = ref(false);
const anchorRef = ref<HTMLElement | null>(null);
const panelRef = ref<HTMLElement | null>(null);
const { dropdownStyle } = useFloatingDropdown(anchorRef, panelRef, isOpen, { placement: 'bottom-end', matchAnchorWidth: false, fitViewportHeight: true });

function close() {
  isOpen.value = false;
}

// Popover téléporté hors de anchorRef : un clic à l'intérieur reste « dedans » (même patron que
// GenericListFilterPicker.vue). Les menus natifs (select) ne déclenchent pas de mousedown hors du
// panneau.
function onDocumentMousedown(event: MouseEvent) {
  const target = event.target as Node;
  if (anchorRef.value?.contains(target) || panelRef.value?.contains(target)) return;
  isOpen.value = false;
}
onMounted(() => document.addEventListener('mousedown', onDocumentMousedown));
onUnmounted(() => document.removeEventListener('mousedown', onDocumentMousedown));

// --- Semaines : deux interrupteurs, au moins une semaine affichée (W = les deux).
function isWeekShown(week: 'A' | 'B'): boolean {
  return props.weekType === 'W' || props.weekType === week;
}

function toggleWeek(week: 'A' | 'B') {
  const other = week === 'A' ? 'B' : 'A';
  if (isWeekShown(week)) {
    // Éteindre la dernière semaine allumée est sans effet.
    if (!isWeekShown(other)) return;
    emit('update:weekType', other);
  } else {
    emit('update:weekType', 'W');
  }
}

// --- Période : type puis cases à cocher, au moins une période cochée.
const periodsOfType = computed(() => props.periodTypeId ? props.periods.filter((p) => p.period_type_id === props.periodTypeId) : []);

function onPeriodTypeSelect(event: Event) {
  const value = (event.target as HTMLSelectElement).value;
  const typeId = value ? Number(value) : null;
  emit('update:periodTypeId', typeId);
  emit('update:periodIds', typeId ? props.periods.filter((p) => p.period_type_id === typeId).map((p) => p.id) : []);
}

function onPeriodToggle(id: number, event: Event) {
  const input = event.target as HTMLInputElement;
  if (input.checked) {
    if (!props.periodIds.includes(id)) emit('update:periodIds', [...props.periodIds, id]);
    return;
  }
  if (props.periodIds.length <= 1) {
    input.checked = true;
    return;
  }
  emit('update:periodIds', props.periodIds.filter(x => x !== id));
}

// --- Jours : une case par jour de la grille, au moins un jour affiché (décocher le dernier est sans
// effet, comme pour les semaines et les périodes).
function onDayToggle(day: number, event: Event) {
  const input = event.target as HTMLInputElement;
  if (input.checked) {
    hiddenDays.value = hiddenDays.value.filter(d => d !== day);
    return;
  }
  const shown = props.days.filter(d => !hiddenDays.value.includes(d.value));
  if (shown.length <= 1) {
    input.checked = true;
    return;
  }
  hiddenDays.value = [...hiddenDays.value, day];
}

// --- Vignettes (dessins de 100 × 70) : l'effet de chaque choix, nom dessous, explication en
// infobulle. Couleurs d'illustration fixes : elles figurent des cartes de cours.
const C = { a: '#A5B4FC', b: '#F9A8D4', c: '#FCD34D', d: '#67E8F9', line: '#A1A1AA', soft: '#D4D4D8' };
const frame = `<rect x=".5" y=".5" width="39" height="27" rx="2" fill="#fff" stroke="${C.line}"/><path d="M.5 6h39" stroke="${C.soft}"/>`;
const svg = (inner: string) => `<svg viewBox="0 0 40 28" width="100" height="70">${inner}</svg>`;

const layoutChoices = computed<{ value: GridLayoutMode; label: string; help: string; svg: string }[]>(() => [
  {
    value: 'merged',
    label: $gettext('Assemblé sur la grille'),
    help: $gettext('Tous les cours des ressources choisies sur une même grille ; les jours sont les seules colonnes.'),
    svg: svg(`${frame}<path d="M13.5 6v22M26.5 6v22" stroke="${C.soft}"/><rect x="2" y="8" width="10" height="7" rx="1" fill="${C.a}"/><rect x="15" y="12" width="10" height="9" rx="1" fill="${C.b}"/><rect x="28" y="8" width="10" height="5" rx="1" fill="${C.c}"/><rect x="2" y="18" width="10" height="6" rx="1" fill="${C.d}"/>`),
  },
  {
    value: 'resource_columns',
    label: $gettext('Une colonne par ressource'),
    help: $gettext('Chaque jour est partagé en colonnes, une par ressource affichée (une par classe, par enseignant…).'),
    svg: svg(`${frame}<path d="M13.5 6v22M26.5 6v22" stroke="${C.line}"/><path d="M7 6v22M20 6v22M33 6v22" stroke="${C.soft}" stroke-dasharray="1.5 1.5"/><rect x="1.5" y="8" width="5" height="8" rx="1" fill="${C.a}"/><rect x="7.5" y="12" width="5" height="8" rx="1" fill="${C.b}"/><rect x="14.5" y="8" width="5" height="10" rx="1" fill="${C.a}"/><rect x="20.5" y="16" width="5" height="8" rx="1" fill="${C.b}"/><rect x="27.5" y="10" width="5" height="7" rx="1" fill="${C.a}"/><rect x="33.5" y="8" width="5" height="9" rx="1" fill="${C.b}"/>`),
  },
  {
    value: 'resource_grids',
    label: $gettext('Une grille par ressource'),
    help: $gettext('Une grille complète par ressource choisie, jusqu\'à quatre côte à côte.'),
    svg: svg(`<rect x=".5" y=".5" width="18.5" height="27" rx="2" fill="#fff" stroke="${C.line}"/><rect x="21" y=".5" width="18.5" height="27" rx="2" fill="#fff" stroke="${C.line}"/><path d="M.5 6h18.5M21 6h18.5" stroke="${C.soft}"/><rect x="3" y="2" width="8" height="2.2" rx="1" fill="${C.a}"/><rect x="23.5" y="2" width="8" height="2.2" rx="1" fill="${C.b}"/><path d="M7 6v22M13 6v22M27.5 6v22M33.5 6v22" stroke="#E4E4E7"/><rect x="2" y="8" width="4" height="7" rx="1" fill="${C.a}"/><rect x="8" y="14" width="4" height="7" rx="1" fill="${C.a}"/><rect x="14" y="9" width="4" height="6" rx="1" fill="${C.a}"/><rect x="22.5" y="12" width="4" height="8" rx="1" fill="${C.b}"/><rect x="28.5" y="8" width="4" height="6" rx="1" fill="${C.b}"/><rect x="34.5" y="16" width="4" height="7" rx="1" fill="${C.b}"/>`),
  },
]);

const composedChoices = computed<{ value: boolean; label: string; help: string; svg: string }[]>(() => [
  {
    value: false,
    label: $gettext('Compact'),
    help: $gettext('Un cours composé (ex. dédoublement) est une seule carte.'),
    svg: svg(`${frame}<path d="M20 6v22" stroke="${C.soft}"/><rect x="2.5" y="9" width="16" height="15" rx="1.5" fill="${C.a}"/><path d="M5 13h8M5 16.5h6" stroke="#4338CA" stroke-width="1.3" stroke-linecap="round" opacity=".6"/><rect x="22" y="9" width="16" height="7" rx="1.5" fill="${C.c}"/>`),
  },
  {
    value: true,
    label: $gettext('Détaillé'),
    help: $gettext('Un cours composé montre chacun de ses composants côte à côte.'),
    svg: svg(`${frame}<path d="M20 6v22" stroke="${C.soft}"/><rect x="2.5" y="9" width="5" height="15" rx="1" fill="${C.a}"/><rect x="8.2" y="9" width="5" height="15" rx="1" fill="${C.d}"/><rect x="13.9" y="9" width="5" height="15" rx="1" fill="${C.b}"/><rect x="22" y="9" width="16" height="7" rx="1.5" fill="${C.c}"/>`),
  },
]);

const unplacedChoices = computed<{ value: UnplacedPanelMode; label: string }[]>(() => [
  { value: 'auto', label: $gettext('Seulement s\'il reste des cours à placer') },
  { value: 'always', label: $gettext('Toujours') },
  { value: 'never', label: $gettext('Jamais') },
]);

// Groupe de boutons radio : les flèches changent de choix (et déplacent le focus).
function onThumbsKeydown<T>(event: KeyboardEvent, choices: { value: T }[], current: T, set: (v: T) => void) {
  const delta = event.key === 'ArrowRight' || event.key === 'ArrowDown' ? 1 : event.key === 'ArrowLeft' || event.key === 'ArrowUp' ? -1 : 0;
  if (!delta) return;
  event.preventDefault();
  const index = choices.findIndex(c => c.value === current);
  const next = (index + delta + choices.length) % choices.length;
  set(choices[next].value);
  const buttons = (event.currentTarget as HTMLElement).querySelectorAll<HTMLButtonElement>('[role="radio"]');
  buttons[next]?.focus();
}

// --- Pastille de l'engrenage : un réglage diffère du défaut.
const hasNonDefault = computed(() =>
  props.weekType !== 'W'
  || props.periodTypeId !== null
  || props.days.some(d => hiddenDays.value.includes(d.value))
  || autoTarget.value !== GRID_PREFERENCE_DEFAULTS.autoTarget
  || layoutMode.value !== GRID_PREFERENCE_DEFAULTS.layoutMode
  || placementAssistantActive.value !== GRID_PREFERENCE_DEFAULTS.placementAssistantActive
  || isDetailedView.value !== GRID_PREFERENCE_DEFAULTS.isDetailedView
  || unplacedPanel.value !== GRID_PREFERENCE_DEFAULTS.unplacedPanel
  || (hasSeveralSites.value && courseColorMode.value !== GRID_PREFERENCE_DEFAULTS.courseColorMode)
  || (hasSeveralSites.value && showSiteOnCards.value !== GRID_PREFERENCE_DEFAULTS.showSiteOnCards)
  || drawToCreate.value !== GRID_PREFERENCE_DEFAULTS.drawToCreate
  || resizeGestures.value !== GRID_PREFERENCE_DEFAULTS.resizeGestures,
);

function resetDefaults() {
  gridStore.resetDisplayPreferences();
  emit('update:weekType', 'W');
  emit('update:periodTypeId', null);
  emit('update:periodIds', []);
}
</script>

<style scoped>
.grid-settings {
  position: relative;
  display: inline-flex;
}

.grid-settings-trigger {
  position: relative;
  width: 32px;
  height: 32px;
  display: inline-grid;
  place-items: center;
  border-radius: var(--radius-control);
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface);
  color: var(--color-text-secondary);
  cursor: pointer;
  --icon-size: 16px;
}

.grid-settings-trigger:hover {
  background: var(--color-hover);
}

.grid-settings-trigger.is-open {
  background: var(--color-accent-subtle);
  border-color: var(--color-accent-border);
  color: var(--color-accent-hover, var(--color-accent));
}

.grid-settings-dot {
  position: absolute;
  top: -4px;
  right: -4px;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--color-accent);
  border: 2px solid var(--color-surface);
}

.grid-settings-panel {
  z-index: 5100;
  /* Largeur du contenu (jamais d'ascenseur horizontal), au moins 440 px, bornée par la fenêtre. */
  width: max-content;
  min-width: 440px;
  max-width: calc(100vw - 16px);
  display: flex;
  flex-direction: column;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  box-shadow: var(--shadow-lg);
  font-size: var(--text-sm);
  color: var(--color-text);
}

.gs-header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  padding: 12px 16px 10px;
  border-bottom: 1px solid var(--color-border);
}

.gs-title {
  font-weight: 600;
  font-size: var(--text-md);
}

.gs-hint {
  color: var(--color-text-muted);
  font-size: var(--text-xs);
}

.gs-body {
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
}

.gs-section {
  padding: 10px 16px 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.gs-section + .gs-section {
  border-top: 1px solid var(--color-border);
}

.gs-section-temp {
  background: repeating-linear-gradient(135deg, var(--color-bg-subtle) 0 8px, var(--color-surface) 8px 16px);
}

.gs-section-title {
  margin: 0;
  font-size: var(--text-xs);
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--color-text-muted);
}

.gs-line {
  display: grid;
  grid-template-columns: 1fr auto;
  align-items: center;
  gap: 4px 8px;
}

.gs-line-help .gs-help {
  grid-column: 1 / -1;
  color: var(--color-text-muted);
  font-size: var(--text-xs);
}

.gs-label {
  font-weight: 500;
  color: var(--color-text-secondary);
}

.gs-line-top {
  align-items: start;
}

.gs-stack {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.gs-weeks {
  display: inline-flex;
  gap: 6px;
}

/* Couleurs des pastilles A et B des cartes de cours (CourseCard.vue, .week-indicator). */
.gs-week {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 11px 0 7px;
  border-radius: var(--radius-pill);
  border: 1.5px solid;
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}

.gs-week-letter {
  width: 17px;
  height: 17px;
  border-radius: 50%;
  display: inline-grid;
  place-items: center;
  font-size: 10px;
  font-weight: 800;
  color: #fff;
}

.gs-week-A {
  background: rgba(14, 165, 233, 0.2);
  border-color: rgba(2, 132, 199, 0.55);
  color: rgb(2, 132, 199);
}

.gs-week-A .gs-week-letter {
  background: rgb(2, 132, 199);
}

.gs-week-B {
  background: rgba(245, 158, 11, 0.2);
  border-color: rgba(180, 83, 9, 0.5);
  color: rgb(180, 83, 9);
}

.gs-week-B .gs-week-letter {
  background: rgb(180, 83, 9);
}

.gs-week.is-off {
  background: var(--color-bg-muted);
  border-color: var(--color-border-strong);
  border-style: dashed;
  color: var(--color-text-disabled, var(--color-text-muted));
  font-weight: 500;
  text-decoration: line-through;
}

.gs-week.is-off .gs-week-letter {
  background: var(--color-border-strong);
}

.gs-periods,
.gs-radios {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
}

.gs-radios {
  flex-direction: column;
}

.gs-check {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  cursor: pointer;
}

.gs-check input {
  accent-color: var(--color-accent);
  margin: 0;
}

.gs-thumbs {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
}

.gs-thumb {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 5px;
  padding: 0;
  border: 0;
  background: none;
  font: inherit;
  color: var(--color-text-secondary);
  cursor: pointer;
}

.gs-thumb-img {
  position: relative;
  width: 100%;
  height: 80px;
  display: grid;
  place-items: center;
  border: 1.5px solid var(--color-border-strong);
  border-radius: var(--radius-control);
  background: var(--color-surface);
}

.gs-thumb:hover .gs-thumb-img {
  border-color: var(--color-text-secondary);
}

.gs-thumb.is-on .gs-thumb-img {
  border-color: var(--color-accent);
  background: var(--color-accent-subtle);
  box-shadow: 0 0 0 1px var(--color-accent);
}

.gs-thumb.is-on .gs-thumb-img::after {
  content: '';
  position: absolute;
  top: -7px;
  right: -7px;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 2px solid var(--color-surface);
  background: var(--color-accent) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='4' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M20 6 9 17l-5-5'/%3E%3C/svg%3E") center / 10px no-repeat;
}

.gs-thumb-name {
  font-size: var(--text-xs);
  line-height: 1.25;
  text-align: center;
}

.gs-thumb.is-on .gs-thumb-name {
  color: var(--color-accent-hover, var(--color-accent));
  font-weight: 600;
}

/* Explication au survol ou au focus (le nom est déjà visible sous la vignette). */
.gs-thumb-tip {
  position: absolute;
  bottom: calc(100% + 6px);
  left: 50%;
  transform: translateX(-50%);
  width: 220px;
  padding: 7px 9px;
  border-radius: var(--radius-control);
  background: var(--color-text);
  color: var(--color-surface);
  font-size: var(--text-xs);
  font-weight: 400;
  line-height: 1.4;
  text-align: left;
  pointer-events: none;
  /* Retirée de la mise en page tant qu'elle est cachée : une bulle invisible compterait quand même
     dans la largeur à faire défiler. */
  display: none;
  z-index: 2;
}

/* Calée sur le bord du panneau pour la première et la dernière vignette, pour ne pas en sortir. */
.gs-thumb:first-child .gs-thumb-tip {
  left: 0;
  transform: none;
}

.gs-thumb:last-child .gs-thumb-tip {
  left: auto;
  right: 0;
  transform: none;
}

.gs-thumb:hover .gs-thumb-tip,
.gs-thumb:focus-visible .gs-thumb-tip {
  display: block;
}

.gs-extra {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.gs-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 16px;
  border-top: 1px solid var(--color-border);
}

.gs-link {
  border: 0;
  background: none;
  padding: 0;
  font: inherit;
  font-weight: 600;
  color: var(--color-accent);
  cursor: pointer;
}

.gs-link:hover {
  text-decoration: underline;
}
</style>
