<template>
  <!-- Booléen (types simples du registre, fieldWidget.ts) : case à cocher par défaut (audit § 3.6,
       comme Odoo) ; l'interrupteur est réservé aux réglages à effet immédiat, par le widget
       `boolean_toggle` (même composant, `toggle`). Dans la fiche, à droite de la case : « Oui » /
       « Non » pour un interrupteur, et l'invite de l'édition groupée quand les valeurs diffèrent. -->
  <div v-if="inline" class="inline-checkbox-wrapper">
    <component
      :is="toggle ? BaseToggle : BaseCheckbox"
      :model-value="!!modelValue"
      :disabled="disabled"
      :aria-label="ariaLabel"
      @update:model-value="emit('update:modelValue', $event)"
    />
  </div>
  <div v-else class="toggle-wrapper">
    <component
      :is="toggle ? BaseToggle : BaseCheckbox"
      :inputId="inputId"
      :labelId="labelId"
      :describedBy="describedBy"
      :invalid="invalid"
      :ariaLabel="ariaLabel"
      :modelValue="!!modelValue"
      :disabled="disabled"
      :isDivergent="divergent"
      :isModified="modified"
      @update:model-value="emit('update:modelValue', $event)"
    />
    <span aria-hidden="true" class="toggle-status" :class="{ 'status-divergent': divergent }">{{ status }}</span>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import BaseCheckbox from '../../BaseCheckbox.vue';
import BaseToggle from '../../BaseToggle.vue';
import { $gettext } from '../../../i18n';
import type { FieldWidgetProps } from './fieldWidget';

const props = defineProps<FieldWidgetProps & { toggle?: boolean }>();
const emit = defineEmits<{ (e: 'update:modelValue', value: boolean): void }>();

const status = computed(() => {
  if (props.modelValue === undefined) return $gettext('Divergent (cliquez pour cocher)');
  if (!props.toggle) return '';
  return props.modelValue ? $gettext('Oui') : $gettext('Non');
});
</script>

<style scoped>
.toggle-wrapper {
  display: flex;
  align-items: center;
  gap: 12px;
  height: 42px;
}

.toggle-status {
  font-size: var(--text-sm);
  color: var(--color-text);
}

.status-divergent {
  color: var(--color-text-muted) !important;
  font-style: italic;
}

.inline-checkbox-wrapper {
  display: flex;
  align-items: center;
  height: 28px;
  padding: 0 10px;
}
</style>
