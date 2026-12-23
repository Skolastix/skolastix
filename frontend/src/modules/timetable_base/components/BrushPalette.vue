<template>
  <div class="brush-palette" :class="{ 'is-disabled': disabled }">
    <span class="palette-label">{{ $gettext('Outil Vœu :') }}</span>
    <div class="brush-buttons">
      <button 
        class="btn-brush brush-preferred" 
        :class="{ active: modelValue === 'Preferred' }"
        :disabled="disabled"
        @click="updateBrush('Preferred')"
        :title="$gettext('Préféré (Vert - Bonus)')"
      >
        <span class="brush-dot bg-green"></span>
        {{ $gettext('Préféré') }}
      </button>
      
      <button 
        class="btn-brush brush-undesirable" 
        :class="{ active: modelValue === 'Undesirable' }"
        :disabled="disabled"
        @click="updateBrush('Undesirable')"
        :title="$gettext('Indésirable (Orange - Pénalité)')"
      >
        <span class="brush-dot bg-orange"></span>
        {{ $gettext('Indésirable') }}
      </button>
      
      <button 
        class="btn-brush brush-unsuited" 
        :class="{ active: modelValue === 'Unsuited' }"
        :disabled="disabled"
        @click="updateBrush('Unsuited')"
        :title="$gettext('Indisponible / Strict (Rouge - Interdit)')"
      >
        <span class="brush-dot bg-red"></span>
        {{ $gettext('Indisponible') }}
      </button>

      <button 
        class="btn-brush brush-neutral" 
        :class="{ active: modelValue === 'Neutral' }"
        :disabled="disabled"
        @click="updateBrush('Neutral')"
        :title="$gettext('Gomme (Neutre - Pas de contrainte)')"
      >
        <span class="brush-dot bg-neutral"></span>
        {{ $gettext('Neutre') }}
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { $gettext } from '../../../i18n';
type BrushType = 'Preferred' | 'Undesirable' | 'Unsuited' | 'Neutral';

const props = defineProps<{
  modelValue: BrushType;
  disabled?: boolean;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: BrushType): void;
}>();

function updateBrush(value: BrushType) {
  if (!props.disabled) {
    emit('update:modelValue', value);
  }
}
</script>

<style scoped>
.brush-palette {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brush-palette.is-disabled {
  opacity: 0.6;
  pointer-events: none;
}

.palette-label {
  font-size: 13px;
  color: var(--color-text-secondary);
  font-weight: 600;
}

.brush-buttons {
  display: flex;
  gap: 8px;
}

.btn-brush {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  background-color: var(--color-bg-subtle);
  border: 1px solid var(--color-border);
  color: var(--color-text-secondary);
  padding: 6px 12px;
  border-radius: var(--radius-container);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-brush:hover:not(:disabled) {
  background-color: var(--color-bg-muted);
  color: var(--color-text);
  border-color: var(--color-text-secondary);
}

.btn-brush.active {
  color: var(--color-text);
}

.btn-brush.brush-preferred.active {
  background-color: rgba(16, 185, 129, 0.15);
  border-color: var(--color-success);
  box-shadow: 0 0 10px rgba(16, 185, 129, 0.25);
  color: var(--color-success);
}

.btn-brush.brush-undesirable.active {
  background-color: rgba(245, 158, 11, 0.15);
  border-color: var(--color-warning);
  box-shadow: 0 0 10px rgba(245, 158, 11, 0.25);
  color: var(--color-warning);
}

.btn-brush.brush-unsuited.active {
  background-color: rgba(239, 68, 68, 0.15);
  border-color: var(--color-danger);
  box-shadow: 0 0 10px rgba(239, 68, 68, 0.25);
  color: var(--color-danger);
}

.btn-brush.brush-neutral.active {
  background-color: var(--color-bg-muted);
  border-color: var(--color-text-muted);
  color: var(--color-text);
}

.brush-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.bg-green { background-color: var(--color-success); }
.bg-orange { background-color: var(--color-warning); }
.bg-red { background-color: var(--color-danger); }
.bg-neutral { background-color: var(--color-text-secondary); }
</style>
