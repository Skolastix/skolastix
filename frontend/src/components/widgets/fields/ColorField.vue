<template>
  <!-- Couleur (types simples du registre, fieldWidget.ts) : le sélecteur maison (ColorSwatchPicker,
       palette finie et code hexadécimal), en fiche comme en cellule. Une cellule sans couleur montre
       la couleur par défaut des enregistrements. -->
  <div
    v-if="inline"
    class="inline-color-swatch-wrapper"
    :class="{ 'readonly-swatch': disabled }"
  >
    <ColorSwatchPicker
      :modelValue="(modelValue as string | null) || DEFAULT_RECORD_COLOR"
      :disabled="disabled"
      @change="emit('update:modelValue', $event)"
    />
  </div>
  <div
    v-else
    class="form-color-swatch-wrapper"
    :class="{ 'readonly-swatch': disabled, 'color-swatch-divergent': divergent, 'color-swatch-modified': modified }"
  >
    <ColorSwatchPicker
      :inputId="inputId"
      :labelId="labelId"
      :describedBy="describedBy"
      :invalid="invalid"
      :disabled="disabled"
      :modelValue="modelValue !== undefined ? (modelValue as string) : ''"
      @change="emit('update:modelValue', $event)"
    />
    <span v-if="divergent" class="color-divergent-text">{{ $gettext('Divergent (cliquez pour choisir)') }}</span>
  </div>
</template>

<script setup lang="ts">
import ColorSwatchPicker from '../../ColorSwatchPicker.vue';
import { $gettext } from '../../../i18n';
import { DEFAULT_RECORD_COLOR } from '../../../utils/recordColors';
import type { FieldWidgetProps } from './fieldWidget';

defineProps<FieldWidgetProps>();
const emit = defineEmits<{ (e: 'update:modelValue', value: string): void }>();
</script>

<style scoped>
.form-color-swatch-wrapper {
  width: 100%;
}

.inline-color-swatch-wrapper {
  padding: 4px 10px;
  display: flex;
  align-items: center;
}

/* Couleur en ligne : même hauteur que le many2one en ligne (.is-inline .form-input : 28 px). */
.inline-color-swatch-wrapper :deep(.swatch-trigger) {
  min-height: 28px;
  padding: 0 6px 0 4px;
  font-size: var(--text-sm);
}

.readonly-swatch {
  pointer-events: none;
  opacity: 0.6;
}

.color-swatch-divergent {
  opacity: 0.6;
  border: 1px dashed var(--color-text-muted);
}

.color-swatch-modified {
  border: 2px solid var(--color-success);
}

.color-divergent-text {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  font-style: italic;
  margin-left: 8px;
}
</style>
