<template>
  <!-- Objet calculé par le serveur (ex. Course.underventilated_resource_ids), toujours en lecture
       seule (types simples du registre, fieldWidget.ts) : jamais un champ texte sur un objet, un
       résumé compact, le détail derrière un bouton (JsonSummaryField) — plus court en cellule. -->
  <JsonSummaryField
    :value="modelValue"
    :label="inline ? ariaLabel : field?.label"
    :unitLabel="field?.unitLabel"
    :compact="inline"
  />
</template>

<script setup lang="ts">
import JsonSummaryField from '../../JsonSummaryField.vue';
import type { FieldWidgetProps } from './fieldWidget';

defineProps<FieldWidgetProps>();
</script>
