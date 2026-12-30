<template>
  <div class="groupby-picker-wrapper" ref="wrapperRef">
    <button type="button" class="groupby-trigger-btn" :class="{ 'is-active': modelValue.length > 0 }" @click.stop="showPopover = !showPopover" :title="$gettext('Regrouper par')">
      <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 4h18M3 12h18M3 20h18" />
      </svg>
      <span class="toolbar-label">{{ $gettext('Regrouper par') }}</span>
      <span v-if="modelValue.length > 0" class="groupby-count-badge">{{ modelValue.length }}</span>
    </button>

    <Teleport to="body">
      <div v-if="showPopover" class="groupby-popover glass-morphism" :style="dropdownStyle" ref="popoverRef">
        <div class="groupby-popover-header">{{ $gettext('Regrouper par') }}</div>

        <div v-if="modelValue.length === 0" class="groupby-empty">{{ $gettext('Aucun regroupement actif.') }}</div>

        <div v-for="(level, index) in modelValue" :key="level.key + ':' + (level.granularity || '')" class="groupby-level-row">
          <span class="groupby-level-order">{{ index + 1 }}</span>
          <span class="groupby-level-label">{{ fieldLabel(level.key) }}</span>
          <select
            v-if="isDateField(level.key)"
            class="groupby-granularity-select"
            :value="level.granularity || 'month'"
            @change="setGranularity(index, ($event.target as HTMLSelectElement).value)"
          >
            <option
              v-for="option in granularityOptions()"
              :key="option.value"
              :value="option.value"
              :disabled="usedGranularities(level.key, index).has(option.value)"
            >{{ option.label }}</option>
          </select>
          <button type="button" class="groupby-move-btn" :disabled="index === 0" @click="moveLevel(index, -1)" :title="$gettext('Monter')" :aria-label="$gettext('Monter')"><BaseIcon name="chevron-up" /></button>
          <button type="button" class="groupby-move-btn" :disabled="index === modelValue.length - 1" @click="moveLevel(index, 1)" :title="$gettext('Descendre')" :aria-label="$gettext('Descendre')"><BaseIcon name="chevron-down" /></button>
          <button type="button" class="groupby-remove-btn" @click="removeLevel(index)" :title="$gettext('Retirer')" :aria-label="$gettext('Retirer')"><BaseIcon name="x" /></button>
        </div>

        <div class="groupby-add-row" v-if="availableFields.length">
          <select v-model="selectedToAdd" class="groupby-add-select">
            <option :value="null" disabled>{{ $gettext('-- Ajouter un champ --') }}</option>
            <option v-for="f in availableFields" :key="f.key" :value="f.key">{{ f.label }}</option>
          </select>
          <button type="button" class="groupby-add-btn" :disabled="!selectedToAdd" @click="addLevel">{{ $gettext('Ajouter') }}</button>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import BaseIcon from './BaseIcon.vue';
// Widget de sélection des champs de regroupement (voir listConfig.groupBy / showGroupByWidget,
// architecture.md) — l'utilisateur choisit, dans l'ordre, les champs sur lesquels regrouper les
// lignes. N'écrit jamais directement listConfig (une prop) : émet vers internalGroupBy côté
// GenericList.vue (voir son patron internalColumns, une copie locale mutable). Modélisé sur le
// comportement de widgets/Many2ManyOrderedList.vue (liste ordonnée, ajout/retrait/réordonnancement)
// mais pas son gabarit visuel (table pleine largeur, inadapté à une insertion dans la barre de
// pagination) — un bouton compact ouvrant un popover.
//
// Popover téléporté <body> + positionné via Floating UI (voir useFloatingDropdown.ts, même patron
// que widgets/ReportPrintMenu.vue) : GenericList.vue vit dans un panneau (SplitPanel) dont l'overflow
// coupait le popover en `position: absolute` classique dès que le panneau n'était pas assez large —
// un `position: fixed` calé sur l'ancre, hors du DOM du panneau, flotte au-dessus de tout le reste.
import { ref, computed, onMounted, onUnmounted } from 'vue';
import { useFloatingDropdown } from '../composables/useFloatingDropdown';
import { $gettext } from '../i18n';

type Granularity = 'day' | 'week' | 'month' | 'quarter' | 'year';

interface GroupByLevel {
  key: string;
  granularity?: Granularity;
}

// Ordre d'Odoo (INTERVAL_OPTIONS du client web) : de la plus large à la plus fine. Fonction plutôt
// que constante : les libellés doivent être traduits après le chargement des catalogues.
// `granularities` (prop) : celles que la source sait faire — `read_group` ne regroupe pas par
// trimestre (liste servie par le serveur).
function granularityOptions(): Array<{ value: Granularity; label: string }> {
  const all: Array<{ value: Granularity; label: string }> = [
    { value: 'year', label: $gettext('Année') },
    { value: 'quarter', label: $gettext('Trimestre') },
    { value: 'month', label: $gettext('Mois') },
    { value: 'week', label: $gettext('Semaine') },
    { value: 'day', label: $gettext('Jour') },
  ];
  return props.granularities ? all.filter(option => props.granularities!.includes(option.value)) : all;
}

const props = defineProps<{
  modelValue: GroupByLevel[];
  // Champs compatibles avec le regroupement (voir isFieldGroupable dans GenericList.vue) — déjà
  // filtrés par l'appelant, y compris les champs dont la colonne n'est pas affichée.
  candidateFields: Array<{ key: string; label: string; type: string; dateTime?: boolean }>;
  // Granularités proposées pour un champ date (toutes par défaut).
  granularities?: Granularity[];
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: GroupByLevel[]): void;
}>();

const showPopover = ref(false);
const wrapperRef = ref<HTMLElement | null>(null);
const popoverRef = ref<HTMLElement | null>(null);
const selectedToAdd = ref<string | null>(null);
const { dropdownStyle } = useFloatingDropdown(wrapperRef, popoverRef, showPopover);

// Le popover est téléporté hors de wrapperRef (voir SearchableMultiSelect.vue::handleClickOutside,
// même raison) : un clic à l'intérieur doit être reconnu comme "dedans" même s'il n'est plus, dans
// le DOM réel, un descendant de wrapperRef.
function handleClickOutside(event: MouseEvent) {
  const target = event.target as Node;
  const insideWrapper = wrapperRef.value?.contains(target);
  const insidePopover = popoverRef.value?.contains(target);
  if (!insideWrapper && !insidePopover) {
    showPopover.value = false;
  }
}

onMounted(() => document.addEventListener('mousedown', handleClickOutside));
onUnmounted(() => document.removeEventListener('mousedown', handleClickOutside));

function fieldLabel(key: string): string {
  return props.candidateFields.find(f => f.key === key)?.label || key;
}

function isDateField(key: string): boolean {
  const field = props.candidateFields.find(f => f.key === key);
  // Une date-heure (`dateTime`, champs techniques) se découpe comme une date.
  return field?.type === 'date' || field?.dateTime === true;
}

// Mailles déjà prises par les AUTRES niveaux du même champ : un champ date peut revenir à plusieurs
// niveaux (année > mois > jour, année > semaine…), dans l'ordre et au nombre choisis, comme chez
// Odoo — mais deux niveaux de même maille ne regrouperaient rien de plus.
function usedGranularities(key: string, exceptIndex = -1): Set<Granularity> {
  return new Set(props.modelValue
    .filter((level, index) => level.key === key && index !== exceptIndex && level.granularity)
    .map(level => level.granularity as Granularity));
}

// Un champ déjà choisi n'est plus proposé, sauf un champ date dont il reste une maille libre.
const availableFields = computed(() => props.candidateFields.filter((f) => {
  if (!props.modelValue.some(l => l.key === f.key)) return true;
  return isDateField(f.key) && usedGranularities(f.key).size < granularityOptions().length;
}));

function addLevel() {
  if (!selectedToAdd.value) return;
  const field = props.candidateFields.find(f => f.key === selectedToAdd.value);
  const entry: GroupByLevel = { key: selectedToAdd.value };
  if (field && isDateField(field.key)) {
    // Le mois par défaut (Odoo), sinon la première maille libre de ce champ.
    const used = usedGranularities(field.key);
    entry.granularity = used.has('month')
      ? granularityOptions().find(option => !used.has(option.value))?.value
      : 'month';
  }
  emit('update:modelValue', [...props.modelValue, entry]);
  selectedToAdd.value = null;
}

function removeLevel(index: number) {
  const next = [...props.modelValue];
  next.splice(index, 1);
  emit('update:modelValue', next);
}

function moveLevel(index: number, delta: number) {
  const target = index + delta;
  if (target < 0 || target >= props.modelValue.length) return;
  const next = [...props.modelValue];
  const [item] = next.splice(index, 1);
  next.splice(target, 0, item);
  emit('update:modelValue', next);
}

function setGranularity(index: number, granularity: string) {
  const next = [...props.modelValue];
  next[index] = { ...next[index], granularity: granularity as Granularity };
  emit('update:modelValue', next);
}
</script>

<style scoped>
.groupby-picker-wrapper {
  position: relative;
}

.groupby-trigger-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  /* Même hauteur que les boutons .btn de la barre d'outils de la liste (min-height 32px). */
  min-height: 32px;
  padding: 4px 10px;
  background: transparent;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-pill);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  font-weight: 600;
  cursor: pointer;
  transition: all var(--transition-fast);
}
.groupby-trigger-btn:hover {
  background-color: var(--color-bg-subtle);
}
.groupby-trigger-btn.is-active {
  color: var(--color-accent);
  border-color: var(--color-accent);
}

.groupby-count-badge {
  background-color: var(--color-accent-subtle-hover);
  color: var(--color-accent);
  border-radius: var(--radius-pill);
  padding: 0 6px;
  font-size: var(--text-xs);
}

/* position: fixed + top/left/width fournis par dropdownStyle (voir useFloatingDropdown) — la
   largeur inline calée sur l'ancre (bouton compact, ~140px) est volontairement écrasée par
   min-width ci-dessous, même patron que ReportPrintMenu.vue::report-print-dropdown. */
.groupby-popover {
  min-width: 300px;
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  box-shadow: var(--shadow-lg);
  z-index: 1000;
  padding: 12px;
}

.groupby-popover-header {
  font-size: var(--text-xs);
  font-weight: 700;
  color: var(--color-text-secondary);
  text-transform: uppercase;
  margin-bottom: 8px;
}

.groupby-empty {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
  font-style: italic;
  padding: 4px 0 10px;
}

.groupby-level-row {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 0;
}

.groupby-level-order {
  flex-shrink: 0;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background-color: var(--color-accent);
  color: var(--color-text-on-accent);
  font-size: var(--text-xs);
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}

.groupby-level-label {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--text-sm);
  color: var(--color-text);
}

.groupby-granularity-select {
  font-size: var(--text-xs);
  padding: 2px 4px;
  border-radius: var(--radius-control);
  border: 1px solid var(--color-border);
  background-color: var(--color-surface);
  color: var(--color-text);
}

.groupby-move-btn, .groupby-remove-btn {
  flex-shrink: 0;
  background: none;
  border: none;
  cursor: pointer;
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
  padding: 2px 4px;
  border-radius: var(--radius-control);
}
.groupby-move-btn:hover:not(:disabled), .groupby-remove-btn:hover {
  background-color: var(--color-bg-subtle);
}
.groupby-move-btn:disabled {
  opacity: 0.3;
  cursor: default;
}
.groupby-remove-btn {
  color: var(--color-danger);
}

.groupby-add-row {
  display: flex;
  gap: 8px;
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--color-border);
}

.groupby-add-select {
  flex: 1;
  min-width: 0;
  font-size: var(--text-sm);
  padding: 4px 6px;
  border-radius: var(--radius-control);
  border: 1px solid var(--color-border);
  background-color: var(--color-surface);
  color: var(--color-text);
}

.groupby-add-btn {
  padding: 4px 12px;
  background-color: var(--color-accent);
  color: var(--color-text-on-accent);
  border: none;
  border-radius: var(--radius-control);
  cursor: pointer;
  font-weight: 500;
  font-size: var(--text-xs);
}
.groupby-add-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.groupby-move-btn, .groupby-remove-btn { --icon-size: 14px; display: inline-grid; place-items: center; min-width: var(--target-min); min-height: var(--target-min); padding: 0; }
</style>
