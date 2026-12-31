<template>
  <span v-if="disabled" class="clock-time-display">{{ formatTime(modelValue) }}</span>
  <span v-else class="clock-time-field">
    <input :id="inputId" :aria-describedby="ariaDescribedBy" :aria-invalid="invalid || boundError ? 'true' : undefined"
      :aria-label="labelId ? undefined : ariaLabel"
      type="time"
      class="clock-time-input"
      :class="{ 'is-invalid': !!boundError }"
      :value="minutesToTimeInputValue(modelValue)"
      :min="minBoundTime"
      :max="maxBoundTime"
      @change="onChange"
    />
    <!-- Erreur de bornes (audit § 3.7) : la saisie est gardée telle quelle et signalée ici, en
         petit sous le champ pour tenir dans une cellule de liste. -->
    <span v-if="boundError" :id="errorId" class="clock-time-error">{{ boundError }}</span>
  </span>
</template>

<script setup lang="ts">
// Widget "heure" HTML5 natif générique (minutes depuis minuit en interne) — AUCUNE connaissance
// de créneau, de grille ou de pas horaire ici : les bornes min/max sont calculées par l'APPELANT
// (ex: wizard_grid_settings.py::_render_display_rows) et simplement LUES sur deux champs frères
// de la même ligne (parentRecord — voir list/useListColumns.ts::isColumnReadOnly pour la même convention
// "model = ligne courante"), désignés par leur nom via widgetParams.{minField, maxField}. Ce
// widget est donc réutilisable pour n'importe quel champ heure borné par deux valeurs d'une même
// ligne, sans rapport avec une grille horaire.
// Une heure hors bornes n'est JAMAIS corrigée (audit § 3.7) : elle est émise telle quelle et le
// champ passe en erreur (aria-invalid, message relié par aria-describedby). C'est le serveur qui
// refuse l'enregistrement (ex: wizard_grid_settings.py::_validate_display_rows).
import { computed, useId } from 'vue';
import { minutesToTimeInputValue, timeInputValueToMinutes } from '../../utils/date';
import { formatTime } from '../../utils/format';
import { $gettext } from '../../i18n';
import type { RelationWidgetParams } from '../../utils/relationColumns';
import type { WidgetField } from './fields/fieldWidget';

const props = defineProps<{
  modelValue?: number | null;
  field?: WidgetField;
  widgetParams?: RelationWidgetParams;
  disabled?: boolean;
  parentRecord?: Record<string, unknown>;
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31).
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
  // Nom accessible hors formulaire (cellule de liste : libellé de la colonne).
  ariaLabel?: string;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: number | null): void;
}>();

function fieldValue(fieldName?: string): number | undefined {
  if (!fieldName || !props.parentRecord) return undefined;
  const v = props.parentRecord[fieldName];
  return typeof v === 'number' ? v : undefined;
}

const minBound = computed(() => fieldValue(props.widgetParams?.minField));
const maxBound = computed(() => fieldValue(props.widgetParams?.maxField));
const minBoundTime = computed(() => (minBound.value !== undefined ? minutesToTimeInputValue(minBound.value) : undefined));
const maxBoundTime = computed(() => (maxBound.value !== undefined ? minutesToTimeInputValue(maxBound.value) : undefined));

const boundError = computed<string | null>(() => {
  const value = props.modelValue;
  if (value === null || value === undefined) return null;
  if (minBound.value !== undefined && value < minBound.value) {
    return $gettext("%{value} précède l'heure minimale (%{bound})", { value: formatTime(value), bound: formatTime(minBound.value) });
  }
  if (maxBound.value !== undefined && value > maxBound.value) {
    return $gettext("%{value} dépasse l'heure maximale (%{bound})", { value: formatTime(value), bound: formatTime(maxBound.value) });
  }
  return null;
});

const errorId = `${useId()}-error`;
const ariaDescribedBy = computed(() => {
  const ids = [props.describedBy, boundError.value ? errorId : undefined].filter(Boolean);
  return ids.length ? ids.join(' ') : undefined;
});

function onChange(event: Event) {
  const raw = (event.target as HTMLInputElement).value;
  // Valeur émise telle quelle, même hors bornes (voir boundError). Le format 00:00-23:59 est
  // garanti par le natif <input type="time">.
  emit('update:modelValue', timeInputValueToMinutes(raw));
}
</script>

<style scoped>
.clock-time-field {
  display: block;
  width: 100%;
}

.clock-time-error {
  display: block;
  margin-top: 2px;
  padding: 0 8px;
  color: var(--color-danger);
  font-family: var(--font-sans);
  font-size: var(--text-xs);
  line-height: 1.3;
}

.clock-time-display {
  display: block;
  width: 100%;
  padding: 6px 10px;
  font-family: var(--font-sans);
  font-size: var(--text-sm);
  color: var(--color-text);
}

.clock-time-input {
  width: 100%;
  background-color: transparent;
  border: 1px solid transparent;
  color: var(--color-text);
  padding: 5px 8px;
  border-radius: var(--radius-control);
  font-family: var(--font-sans);
  font-size: var(--text-sm);
  transition: all var(--transition-fast);
}

/* Dans une fiche, le même cadre que les autres champs (en cellule de liste, il n'apparaît qu'au
   survol) et une largeur d'heure, pas de toute la colonne. */
.form-body .clock-time-input {
  max-width: 160px;
  background-color: var(--color-surface);
  border-color: var(--color-border-control);
  font-size: var(--text-md);
}

.clock-time-input:hover {
  background-color: var(--color-bg-subtle);
  border-color: var(--color-border);
}

.clock-time-input.is-invalid,
.clock-time-input.is-invalid:hover {
  border-color: var(--color-danger);
}

.clock-time-input:focus {
  background-color: var(--color-surface);
  border-color: var(--color-accent);
}
</style>
