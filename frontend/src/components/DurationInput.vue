<template>
  <!-- Dans une fiche, un champ comme les autres (cadre, hauteur commune --control-height) ; dans
       une cellule de liste (`inline`), compact et calé à droite (2026-12-31). -->
  <span v-if="disabled" :class="inline ? 'duration-display' : 'form-input duration-readonly'">{{ formatDuration(modelValue) }}</span>
  <select :id="inputId" :aria-describedby="describedBy" :aria-invalid="invalid ? 'true' : undefined"
    v-else
    :class="inline ? 'duration-select' : 'select-custom form-select'"
    :value="modelValue ?? ''"
    @change="onChange"
  >
    <option v-for="opt in options" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
  </select>
</template>

<script setup lang="ts">
// Widget générique pour le type de champ "duration" (voir architecture.md) : la valeur stockée
// est toujours des minutes entières côté backend (voir backend/app/core/time_utils.py). En lecture
// seule, affiche le format Xh/XhYY (formatDuration, utils/format.ts) ; sinon,
// une liste déroulante de multiples du pas de créneau standard (getDurationOptions, mirroir JS de
// get_duration_options) — jamais de saisie libre, une durée ne peut être qu'un multiple exact du
// créneau (contrainte imposée côté backend, voir validate_multiple_of_standard_timeslot).
import { computed } from 'vue';
import { useDurationStep } from '../composables/useDurationStep';
import { getDurationOptions } from '../utils/duration';
import { formatDuration } from '../utils/format';

const props = defineProps<{
  modelValue: number | null;
  disabled?: boolean;
  includeZero?: boolean;
  // Durée maximale proposée, en minutes (défaut : celle d'un cours, MAX_DURATION_MINUTES).
  max?: number;
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31).
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
  // Cellule de liste : rendu compact ; sinon (fiche), champ encadré à la hauteur commune.
  inline?: boolean;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: number | null): void;
  (e: 'change', value: number | null): void;
}>();

// Pas des durées proposées : fourni par un module (le pas de la grille horaire, module timetable_base),
// sinon 30 minutes (composables/useDurationStep.ts).
const durationStep = useDurationStep();

const options = computed(() => getDurationOptions(durationStep.value, props.includeZero, props.max));

function onChange(event: Event) {
  const raw = (event.target as HTMLSelectElement).value;
  const value = raw === '' ? null : Number(raw);
  emit('update:modelValue', value);
  emit('change', value);
}
</script>

<style scoped>
.duration-display {
  display: block;
  width: 100%;
  padding: 6px 10px;
  font-family: var(--font-sans);
  font-size: var(--text-sm);
  color: var(--color-text);
  text-align: right;
}

/* Durée en lecture seule dans une fiche : l'allure d'un champ désactivé (main.css, .form-input:disabled). */
.duration-readonly {
  display: flex;
  align-items: center;
  background-color: var(--color-bg-muted);
  border-color: var(--color-border);
  color: var(--color-text-secondary);
}

.duration-select {
  width: 100%;
  background-color: transparent;
  border: 1px solid transparent;
  color: var(--color-text);
  padding: 6px 10px;
  border-radius: var(--radius-control);
  font-family: var(--font-sans);
  font-size: var(--text-sm);
  /* Convention comptable, cohérente avec .inline-number (GenericList.vue) : les durées, comme les
     nombres, calées à droite de leur colonne. */
  text-align: right;
  transition: all var(--transition-fast);
}

.duration-select:hover {
  background-color: var(--color-bg-subtle);
  border-color: var(--color-border);
}

.duration-select:focus {
  background-color: var(--color-surface);
  border-color: var(--color-accent);
}
</style>
