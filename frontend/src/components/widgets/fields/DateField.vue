<template>
  <!-- Date (types simples du registre, fieldWidget.ts) : le sélecteur de date natif, en fiche comme
       en cellule (jamais une date en texte libre). Fiche : valeur remontée à chaque saisie ;
       cellule : à la validation. -->
  <input
    v-if="inline"
    type="date"
    class="inline-input"
    :value="modelValue || ''"
    :disabled="disabled"
    :required="required"
    v-bind="nativeControlAttrs(props)"
    @change="emit('update:modelValue', ($event.target as HTMLInputElement).value)"
  />
  <input
    v-else
    type="date"
    class="form-input"
    :class="multiEditClasses(props)"
    :value="modelValue || ''"
    :required="required"
    :disabled="disabled"
    v-bind="nativeControlAttrs(props)"
    @input="emit('update:modelValue', ($event.target as HTMLInputElement).value)"
  />
</template>

<script setup lang="ts">
import { multiEditClasses, nativeControlAttrs, type FieldWidgetProps } from './fieldWidget';

const props = defineProps<FieldWidgetProps>();
const emit = defineEmits<{ (e: 'update:modelValue', value: string): void }>();
</script>

<style scoped src="./inlineField.css"></style>
