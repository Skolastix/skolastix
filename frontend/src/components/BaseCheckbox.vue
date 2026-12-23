<template>
  <!-- Case à cocher des booléens (audit § 3.6) : le rendu par défaut d'un champ booléen, en fiche
       comme en liste. L'interrupteur (BaseToggle) est réservé aux réglages à effet immédiat, par
       `widget: "boolean_toggle"`. Case native : clavier (Espace) et lecteurs d'écran sans effort. -->
  <span class="base-checkbox" :class="{ 'is-divergent': isDivergent, 'is-modified': isModified }">
    <input
      ref="inputRef"
      type="checkbox"
      class="base-checkbox-input"
      :id="inputId"
      :checked="!!modelValue"
      :disabled="disabled"
      :aria-label="labelId ? undefined : ariaLabel"
      :aria-describedby="describedBy"
      :aria-invalid="invalid ? 'true' : undefined"
      @change="$emit('update:modelValue', ($event.target as HTMLInputElement).checked)"
    />
  </span>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue';

const props = defineProps<{
  modelValue?: boolean | null;
  disabled?: boolean;
  // Édition groupée : valeurs différentes selon les enregistrements (case « indéterminée »), ou
  // valeur modifiée par l'utilisateur.
  isDivergent?: boolean;
  isModified?: boolean;
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31). Hors
  // formulaire (pas de <label for>), ariaLabel nomme la case.
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
  ariaLabel?: string;
}>();

defineEmits<{
  (e: 'update:modelValue', val: boolean): void;
}>();

const inputRef = ref<HTMLInputElement | null>(null);

// L'état « indéterminé » n'existe qu'en propriété DOM, pas en attribut.
function syncIndeterminate() {
  if (inputRef.value) inputRef.value.indeterminate = !!props.isDivergent;
}
onMounted(syncIndeterminate);
watch(() => props.isDivergent, syncIndeterminate);
</script>

<style scoped>
.base-checkbox {
  display: inline-flex;
  align-items: center;
  min-height: var(--target-min);
}

.base-checkbox-input {
  width: 18px;
  height: 18px;
  margin: 0;
  cursor: pointer;
  accent-color: var(--color-accent);
}

.base-checkbox-input:disabled {
  cursor: not-allowed;
}

.is-divergent .base-checkbox-input {
  outline: 2px solid var(--color-warning);
  outline-offset: 1px;
}

.is-modified .base-checkbox-input {
  outline: 2px solid var(--color-success);
  outline-offset: 1px;
}
</style>
