<template>
  <!-- Texte (types simples du registre, fieldWidget.ts). Texte long (`field.multiline`, colonne
       `Text`) : zone sur plusieurs lignes, qui s'agrandit avec son contenu (.form-textarea, main.css) ;
       dans une cellule, une zone d'une ligne agrandie en saisie (InlineTextArea.vue) — un input texte
       retirerait les retours à la ligne. Fiche : valeur remontée à chaque frappe ; cellule : à la
       validation. -->
  <InlineTextArea
    v-if="inline && field?.multiline"
    :modelValue="(modelValue as string | null | undefined)"
    :disabled="disabled"
    :required="required"
    :ariaLabel="ariaLabel"
    @change="emit('update:modelValue', $event)"
  />
  <input
    v-else-if="inline"
    type="text"
    class="inline-input"
    :value="text"
    :disabled="disabled"
    :required="required"
    v-bind="nativeControlAttrs(props)"
    @change="emit('update:modelValue', ($event.target as HTMLInputElement).value)"
  />
  <textarea
    v-else-if="field?.multiline"
    rows="3"
    class="form-input form-textarea"
    :class="multiEditClasses(props)"
    :value="text"
    :required="required"
    :disabled="disabled"
    :placeholder="shownPlaceholder"
    v-bind="nativeControlAttrs(props)"
    @input="emit('update:modelValue', ($event.target as HTMLTextAreaElement).value)"
  ></textarea>
  <input
    v-else
    type="text"
    class="form-input"
    :class="multiEditClasses(props)"
    :value="text"
    :required="required"
    :disabled="disabled"
    :placeholder="shownPlaceholder"
    v-bind="nativeControlAttrs(props)"
    @input="emit('update:modelValue', ($event.target as HTMLInputElement).value)"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue';
import InlineTextArea from '../../InlineTextArea.vue';
import { $gettext } from '../../../i18n';
import { multiEditClasses, nativeControlAttrs, type FieldWidgetProps } from './fieldWidget';

const props = defineProps<FieldWidgetProps>();
const emit = defineEmits<{ (e: 'update:modelValue', value: string): void }>();

const text = computed(() => (props.modelValue !== undefined && props.modelValue !== null ? props.modelValue as string | number : ''));
const shownPlaceholder = computed(() => (props.divergent
  ? $gettext('(Valeurs multiples - Saisir pour modifier)')
  : (props.field?.placeholder || '')));
</script>

<style scoped src="./inlineField.css"></style>
