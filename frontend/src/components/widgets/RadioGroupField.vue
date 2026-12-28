<template>
  <!-- Boutons radio natifs (clavier : flèches ; lecteurs d'écran : « groupe de boutons radio »). Le
       groupe porte l'id du champ et son nom vient du libellé du formulaire (aria-labelledby). -->
  <div
    :id="inputId"
    class="radio-group-field"
    role="radiogroup"
    :aria-labelledby="labelId"
    :aria-label="labelId ? undefined : ariaLabel"
    :aria-describedby="describedBy"
    :aria-invalid="invalid ? 'true' : undefined"
  >
    <label v-for="option in options" :key="String(option.value)" class="radio-group-option">
      <input
        type="radio"
        class="radio-group-input"
        :name="name"
        :value="String(option.value)"
        :checked="option.value === modelValue"
        :disabled="disabled"
        @change="emit('update:modelValue', option.value)"
      />
      <span class="radio-group-text">
        <span class="radio-group-label">{{ option.label }}</span>
        <span v-if="option.help" class="radio-group-help">{{ option.help }}</span>
      </span>
    </label>
  </div>
</template>

<script setup lang="ts">
// Widget générique « boutons radio » (`widget: "radio"`) pour un champ à options (`select`), quand
// les options sont peu nombreuses (2 à 4) : toutes visibles, au lieu d'une liste déroulante qui en
// cache la plupart. Mêmes options que la liste (`field.options`, {value, label}), plus une aide
// facultative par option (`help`), affichée en clair sous son libellé.
import { computed, useId } from 'vue';

interface RadioOption { value: any; label: string; help?: string }

const props = defineProps<{
  modelValue?: any;
  field?: { options?: RadioOption[] };
  widgetParams?: any;
  disabled?: boolean;
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31).
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
  ariaLabel?: string;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: any): void;
}>();

// Un nom propre au groupe : deux formulaires ouverts ne partagent pas leurs boutons.
const name = `radio-${useId()}`;
const options = computed<RadioOption[]>(() => props.field?.options || []);
</script>

<style scoped>
.radio-group-field {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 4px 0;
}
.radio-group-option {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  cursor: pointer;
  color: var(--color-text);
}
.radio-group-input {
  margin: 3px 0 0;
  accent-color: var(--color-accent);
  flex: none;
}
.radio-group-text {
  display: flex;
  flex-direction: column;
  gap: 1px;
}
.radio-group-help {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}
</style>
