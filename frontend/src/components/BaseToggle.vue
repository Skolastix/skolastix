<template>
  <div class="base-toggle-container" :style="wrapperStyle" :class="{ 'disabled-container': disabled }">
    <!-- Libellés « gauche / droite » : raccourcis à la souris ; au clavier, c'est l'interrupteur
         lui-même (role="switch") qui porte l'état. -->
    <span v-if="$slots.left" class="toggle-label toggle-label-left" aria-hidden="true" :class="{ 'active': !modelValue }" @click="!disabled && $emit('update:modelValue', false)">
      <slot name="left"></slot>
    </span>
    
    <label class="switch" :class="{
      'disabled-switch': disabled,
      'switch-divergent': isDivergent,
      'switch-modified': isModified
    }">
      <input
        type="checkbox"
        role="switch"
        :id="inputId"
        :checked="modelValue"
        :disabled="disabled"
        :aria-label="labelId ? undefined : ariaLabel"
        :aria-describedby="describedBy"
        :aria-invalid="invalid ? 'true' : undefined"
        @change="$emit('update:modelValue', ($event.target as HTMLInputElement).checked)"
      />
      <span class="slider round"></span>
    </label>

    <span v-if="$slots.right" class="toggle-label toggle-label-right" aria-hidden="true" :class="{ 'active': modelValue }" @click="!disabled && $emit('update:modelValue', true)">
      <slot name="right"></slot>
    </span>
  </div>
</template>

<script setup lang="ts">
import type { StyleValue } from 'vue';

defineProps<{
  modelValue: boolean;
  disabled?: boolean;
  isDivergent?: boolean;
  isModified?: boolean;
  wrapperStyle?: StyleValue;
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31). Hors
  // formulaire (pas de <label for>), ariaLabel nomme l'interrupteur.
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
  ariaLabel?: string;
}>();
defineEmits<{
  (e: 'update:modelValue', val: boolean): void;
}>();
</script>

<style scoped>
.base-toggle-container {
  display: inline-flex;
  align-items: center;
  gap: 12px;
}

.toggle-label {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-text-secondary);
  cursor: pointer;
  transition: color 0.2s ease;
  user-select: none;
}

.toggle-label.active {
  color: var(--color-text);
  font-weight: 600;
}

.disabled-container .toggle-label {
  cursor: not-allowed;
  opacity: 0.6;
}

.switch {
  position: relative;
  display: inline-block;
  width: 40px;
  height: 22px;
  flex-shrink: 0;
}

.switch input {
  opacity: 0;
  width: 0;
  height: 0;
}

/* Interrupteur sur les jetons (R2/R3) : piste à bordure de champ (≥ 3:1), pastille blanche ;
   activé, la piste prend l'accent. */
.slider {
  position: absolute;
  cursor: pointer;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: var(--color-bg-muted);
  border: 1px solid var(--color-border-control);
  transition: background-color var(--transition-fast), border-color var(--transition-fast);
}

.slider:before {
  position: absolute;
  content: "";
  height: 16px;
  width: 16px;
  left: 2px;
  top: 2px;
  background-color: var(--color-surface);
  box-shadow: var(--shadow-sm), 0 0 0 1px var(--color-border-strong);
  transition: transform var(--transition-fast);
}

input:checked + .slider {
  background-color: var(--color-accent);
  border-color: var(--color-accent);
}

input:checked + .slider:before {
  transform: translateX(18px);
  box-shadow: var(--shadow-sm);
}

/* La case réelle est masquée : c'est la piste qui montre le focus clavier (RGAA 10.7). */
input:focus-visible + .slider {
  outline: 2px solid var(--color-focus-ring);
  outline-offset: 2px;
}

.slider.round {
  border-radius: var(--radius-pill);
}

.slider.round:before {
  border-radius: 50%;
}

/* Édition groupée (BooleanField.vue) : valeurs différentes, ou valeur changée — anneau autour de
   l'interrupteur, en plus de la piste. */
.switch-divergent {
  opacity: 0.6;
}

.switch-modified {
  box-shadow: 0 0 0 3px var(--color-warning-border);
  border-radius: var(--radius-pill);
}

.switch-divergent .slider {
  border-style: dashed;
  border-color: var(--color-border);
  background-color: var(--color-bg-muted);
}

.switch-modified .slider {
  border-color: var(--color-warning);
  background-color: var(--color-warning-bg);
}

.disabled-switch {
  cursor: not-allowed !important;
  opacity: 0.6;
  pointer-events: none;
}
</style>
