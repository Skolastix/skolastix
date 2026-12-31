<template>
  <span v-if="disabled" class="timeslot-picker-display">{{ formatTime(modelValue) }}</span>
  <select v-else :id="inputId" :aria-describedby="describedBy" :aria-invalid="invalid ? 'true' : undefined" :aria-label="labelId ? undefined : ariaLabel" class="timeslot-picker-select" :value="modelValue ?? ''" @change="onChange">
    <option v-if="includeEmpty" value="">{{ $gettext('Aucune') }}</option>
    <option v-for="opt in options" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
  </select>
</template>

<script setup lang="ts">
// Widget générique pour choisir un horaire (minutes depuis minuit) parmi les créneaux du pas
// horaire STANDARD courant — voir wizard_grid_settings.py (heures d'ouverture, récréations).
// Volontairement calé sur le pas horaire PERSISTÉ (useTimeslotGrid().currentStandardDuration,
// même source que DurationInput.vue), pas sur une valeur en cours de saisie dans un wizard : dans
// le seul cas où le pas horaire ET une heure sont modifiés dans le MÊME passage du wizard, la
// liste peut donc rester momentanément calée sur l'ancien pas jusqu'à la confirmation — sans
// conséquence, la validation réelle a de toute façon lieu côté serveur à l'application (voir
// SystemSetting._validate_break_start / GridDaySettings._validate_hours).
// Plage proposée : la journée entière par défaut, ou [min, max] (bornes incluses) quand
// widgetParams.{minField, maxField} désignent deux champs frères du même enregistrement
// (parentRecord), en minutes depuis minuit — même convention que ClockTimeField.vue (audit § 3.7 :
// les récréations ne proposent que la plage horaire de l'établissement). Une valeur déjà
// enregistrée hors de cette plage (ou hors du pas) reste affichée, ajoutée à sa place dans la
// liste : jamais effacée en silence.
import { computed } from 'vue';
import { useTimeslotGrid } from '../composables/useTimeslotGrid';
import { formatTime } from '../../../utils/format';
import { $gettext } from '../../../i18n';
import type { FieldDef, WidgetParams } from '../../../types/ui';

const props = defineProps<{
  modelValue?: number | null;
  field?: FieldDef;
  widgetParams?: WidgetParams;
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

const { currentStandardDuration } = useTimeslotGrid();
const includeEmpty = computed(() => props.widgetParams?.includeEmpty === true);

function fieldValue(fieldName?: string): number | undefined {
  if (!fieldName || !props.parentRecord) return undefined;
  const v = props.parentRecord[fieldName];
  return typeof v === 'number' ? v : undefined;
}

const DAY_MINUTES = 24 * 60;

const options = computed(() => {
  const step = currentStandardDuration.value;
  const min = fieldValue(props.widgetParams?.minField) ?? 0;
  const max = fieldValue(props.widgetParams?.maxField) ?? DAY_MINUTES - 1;
  const values: number[] = [];
  for (let value = Math.ceil(min / step) * step; value <= max && value < DAY_MINUTES; value += step) {
    values.push(value);
  }
  const current = props.modelValue;
  if (typeof current === 'number' && !values.includes(current)) {
    values.push(current);
    values.sort((a, b) => a - b);
  }
  return values.map((value) => ({ value, label: formatTime(value) }));
});

function onChange(event: Event) {
  const raw = (event.target as HTMLSelectElement).value;
  const value = raw === '' ? null : Number(raw);
  emit('update:modelValue', value);
}
</script>

<style scoped>
.timeslot-picker-display {
  display: block;
  width: 100%;
  padding: 6px 10px;
  font-family: var(--font-sans);
  font-size: var(--text-sm);
  color: var(--color-text);
}

.timeslot-picker-select {
  width: 100%;
  background-color: transparent;
  border: 1px solid transparent;
  color: var(--color-text);
  padding: 6px 10px;
  border-radius: var(--radius-control);
  font-family: var(--font-sans);
  font-size: var(--text-sm);
  transition: all var(--transition-fast);
}

.timeslot-picker-select:hover {
  background-color: var(--color-bg-subtle);
  border-color: var(--color-border);
}

.timeslot-picker-select:focus {
  background-color: var(--color-surface);
  border-color: var(--color-accent);
}
</style>
