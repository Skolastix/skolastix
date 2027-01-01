<template>
  <!-- Durée (types simples du registre, fieldWidget.ts) : minutes en base, liste Xh / XhYY
       (DurationInput.vue). `field.durationIncludeZero` : 0 minute est une valeur valide ;
       `field.max` (minutes) : durée plus longue qu'un cours (heures hebdomadaires notifiées), à
       défaut la durée maximale d'un cours. En lecture seule, la racine de DurationInput est un
       texte : pas de nom accessible à poser. -->
  <DurationInput
    :modelValue="modelValue !== undefined ? (modelValue as number | null) : null"
    :disabled="disabled"
    :includeZero="field?.durationIncludeZero"
    :max="field?.max"
    :inputId="inputId"
    :labelId="labelId"
    :describedBy="describedBy"
    :invalid="invalid"
    :inline="inline"
    :aria-label="disabled ? undefined : ariaLabel"
    @update:model-value="emit('update:modelValue', $event)"
  />
</template>

<script setup lang="ts">
import DurationInput from '../../DurationInput.vue';
import type { FieldWidgetProps } from './fieldWidget';

defineProps<FieldWidgetProps>();
const emit = defineEmits<{ (e: 'update:modelValue', value: number | null): void }>();
</script>
