<template>
  <!-- Liste de choix à valeurs fixes (types simples du registre, fieldWidget.ts ; un many2one passe
       par le widget many2one). Fiche : liste native ; cellule : la liste avec recherche, compacte
       (SearchableSelect `inline`), validée tout de suite (`commit`). -->
  <SearchableSelect
    v-if="inline"
    :ariaLabel="ariaLabel"
    :modelValue="modelValue"
    :options="field?.options || []"
    :disabled="disabled"
    :required="required"
    :nullable="field?.nullable"
    :inline="true"
    @update:model-value="emit('update:modelValue', $event)"
    @commit="emit('commit')"
  />
  <select
    v-else
    class="select-custom form-select"
    :class="multiEditClasses(props, 'select')"
    :value="modelValue !== undefined && modelValue !== null ? modelValue : ''"
    :required="required"
    :disabled="disabled"
    v-bind="nativeControlAttrs(props)"
    @change="onChange(($event.target as HTMLSelectElement).value)"
  >
    <!-- Pas d'option vide pour un champ non-nullable (voir SearchableSelect.vue) : la choisir
         enverrait null, silencieusement ignoré par clean_payload côté backend — seule une vraie
         option (déjà présente dans field.options, ex. « Aucune ») l'est. -->
    <option v-if="field?.nullable !== false" value="">{{ divergent ? $gettext('-- Divergent (Modifier) --') : $gettext('-- Choisir --') }}</option>
    <option v-for="option in field?.options || []" :key="String(option.value)" :value="option.value">{{ option.label }}</option>
  </select>
</template>

<script setup lang="ts">
import SearchableSelect from '../../SearchableSelect.vue';
import { $gettext } from '../../../i18n';
import { multiEditClasses, nativeControlAttrs, type FieldWidgetProps } from './fieldWidget';

const props = defineProps<FieldWidgetProps>();
const emit = defineEmits<{
  (e: 'update:modelValue', value: unknown): void;
  (e: 'commit'): void;
}>();

// Valeur lue dans le <select> (toujours une chaîne) : nombre quand elle en est un, `null` pour
// l'option vide.
function onChange(raw: string) {
  if (raw === '') {
    emit('update:modelValue', null);
    return;
  }
  const num = Number(raw);
  emit('update:modelValue', isNaN(num) ? raw : num);
}
</script>
