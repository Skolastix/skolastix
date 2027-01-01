<template>
  <!-- Choix multiple parmi des valeurs fixes (types simples du registre, fieldWidget.ts ; un
       many2many passe par le widget many2many_tags) : les étiquettes avec recherche, compactes en
       cellule (`inline`). `field.itemModeOptions` : un sous-mode par valeur choisie
       (SearchableMultiSelect.vue). -->
  <SearchableMultiSelect
    :modelValue="values"
    :options="field?.options || []"
    :itemModeOptions="field?.itemModeOptions"
    :dynamicSource="dynamicSource"
    :disabled="disabled"
    :placeholder="divergent ? $gettext('Valeurs différentes') : placeholder"
    :required="required"
    :inline="inline"
    :inputId="inputId"
    :labelId="labelId"
    :describedBy="describedBy"
    :invalid="invalid"
    :ariaLabel="ariaLabel"
    @update:model-value="emit('update:modelValue', $event)"
    @commit="emit('commit')"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue';
import SearchableMultiSelect from '../../SearchableMultiSelect.vue';
import { $gettext } from '../../../i18n';
import type { FieldWidgetProps } from './fieldWidget';

const props = defineProps<FieldWidgetProps>();
const emit = defineEmits<{
  (e: 'update:modelValue', value: unknown[]): void;
  (e: 'commit'): void;
}>();

// Toujours une liste (une valeur seule devient une liste d'un élément).
const values = computed(() => {
  const value = props.modelValue;
  if (Array.isArray(value)) return value;
  return value !== undefined && value !== null && value !== '' ? [value] : [];
});
</script>
