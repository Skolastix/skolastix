<template>
  <!-- Nombre (types simples du registre, fieldWidget.ts). `field.unitFactor` : valeur stockée dans
       une unité plus fine que celle affichée (secondes saisies en minutes) — saisie, min et max
       convertis, le modèle ne voit que l'unité stockée. `field.unitLabel` : l'unité, dans le cadre du
       champ de la fiche, annoncée avec lui (aria-describedby). Cellule : calé à droite, valeur
       envoyée à la validation. -->
  <input
    v-if="inline"
    type="number"
    class="inline-input inline-number"
    :value="shown"
    :min="bounds.min"
    :max="bounds.max"
    :step="field?.step || '1'"
    :disabled="disabled"
    :required="required"
    v-bind="nativeControlAttrs(props)"
    @change="onValue(($event.target as HTMLInputElement).value)"
  />
  <span v-else-if="field?.unitLabel" class="form-input-unit-wrap">
    <input
      type="number"
      class="form-input"
      :class="multiEditClasses(props)"
      :value="shown"
      :required="required"
      :disabled="disabled"
      :min="bounds.min"
      :max="bounds.max"
      :step="field?.step || '1'"
      :placeholder="shownPlaceholder"
      v-bind="nativeControlAttrs(props, [unitId, describedBy].filter(Boolean).join(' '))"
      @input="onValue(($event.target as HTMLInputElement).value)"
    />
    <span :id="unitId" class="form-input-unit">{{ field.unitLabel }}</span>
  </span>
  <input
    v-else
    type="number"
    class="form-input"
    :class="multiEditClasses(props)"
    :value="shown"
    :required="required"
    :disabled="disabled"
    :min="bounds.min"
    :max="bounds.max"
    :step="field?.step || '1'"
    :placeholder="shownPlaceholder"
    v-bind="nativeControlAttrs(props)"
    @input="onValue(($event.target as HTMLInputElement).value)"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { $gettext } from '../../../i18n';
import { displayedNumber, storedNumber } from '../fieldDisplay';
import { multiEditClasses, nativeControlAttrs, type FieldWidgetProps } from './fieldWidget';

const props = defineProps<FieldWidgetProps>();
const emit = defineEmits<{ (e: 'update:modelValue', value: number | null): void }>();

const shown = computed(() => (props.modelValue !== undefined && props.modelValue !== null ? displayedNumber(props.field, props.modelValue) : ''));
const unitId = computed(() => `${props.inputId}-unit`);
// Bornes converties dans l'unité affichée, arrondies vers l'intérieur : le pas (1 par défaut) part de
// `min`, une borne fractionnaire rendrait 60 invalide.
const bounds = computed(() => {
  const field = props.field || {};
  const factor = field.unitFactor || 1;
  return {
    min: field.min !== undefined && factor !== 1 ? Math.ceil(field.min / factor) : field.min,
    max: field.max !== undefined && factor !== 1 ? Math.floor(field.max / factor) : field.max,
  };
});
const shownPlaceholder = computed(() => (props.divergent ? $gettext('Valeurs différentes') : ''));

function onValue(input: string) {
  emit('update:modelValue', storedNumber(props.field, input));
}
</script>

<style scoped src="./inlineField.css"></style>
<style scoped>
/* Unité dans le cadre du champ de la fiche, à droite de la valeur. */
.form-input-unit-wrap {
  position: relative;
  display: block;
  max-width: 180px;
}
.form-input-unit-wrap > .form-input {
  width: 100%;
  padding-right: 44px;
}
.form-input-unit {
  position: absolute;
  right: 12px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  pointer-events: none;
}
</style>
