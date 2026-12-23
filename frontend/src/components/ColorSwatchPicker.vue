<template>
  <!-- Déclencheur : pastille colorée cliquable (ou disque barré si vide) -->
  <div
    ref="triggerRef"
    class="swatch-trigger"
    :class="{ 'swatch-trigger--empty': !localValue }"
    :style="localValue ? { backgroundColor: localValue } : {}"
    :title="localValue || $gettext('Aucune couleur')"
    @click="togglePicker"
  >
    <BaseIcon v-if="!localValue" name="ban" class="swatch-empty-icon" />
  </div>

  <!-- Palette téléportée au niveau <body> pour éviter tout problème d'overflow -->
  <Teleport to="body">
    <div
      v-if="isOpen"
      class="swatch-overlay"
      @mousedown.self="closePicker"
    >
      <div
        class="swatch-panel"
        :style="panelStyle"
      >
        <!-- Grille de 30 couleurs -->
        <div class="swatch-grid">
          <button
            v-for="color in colorPalette"
            :key="color"
            type="button"
            class="swatch-btn"
            :class="{ active: localValue === color }"
            :style="{ backgroundColor: color }"
            :title="color"
            @click="selectColor(color)"
          ></button>
        </div>
        <!-- Saisie libre du code hex -->
        <div class="swatch-hex-row">
          <span class="hex-hash">#</span>
          <input
            type="text"
            class="hex-input"
            :value="localValue?.replace('#', '') || ''"
            @change="selectColor('#' + ($event.target as HTMLInputElement).value.trim())"
            @keyup.enter="selectColor('#' + ($event.target as HTMLInputElement).value.trim()); closePicker()"
            placeholder="RRGGBB"
          />
          <div class="hex-preview" :style="{ backgroundColor: localValue || 'transparent' }"></div>
        </div>
        <!-- Bouton Effacer -->
        <button type="button" class="swatch-clear-btn" @click="clearColor">
          <BaseIcon name="ban" /> {{ $gettext('Effacer la couleur') }}
        </button>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue';
import { $gettext } from '../i18n';
import { RECORD_COLOR_PALETTE } from '../utils/recordColors';
import BaseIcon from './BaseIcon.vue';

const props = defineProps<{
  modelValue: string;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void;
  (e: 'change', value: string): void;
}>();

const localValue = ref(props.modelValue || '');
const isOpen = ref(false);
const triggerRef = ref<HTMLElement | null>(null);

// Position calculée du panneau (juste sous le déclencheur)
const panelTop = ref(0);
const panelLeft = ref(0);

const panelStyle = computed(() => ({
  position: 'fixed' as const,
  top: panelTop.value + 'px',
  left: panelLeft.value + 'px',
}));

// Sync prop → local
import { watch } from 'vue';
watch(() => props.modelValue, (v) => {
  localValue.value = v || '';
});

function togglePicker() {
  if (isOpen.value) {
    closePicker();
    return;
  }
  // Calculer la position du déclencheur dans le viewport
  if (triggerRef.value) {
    const rect = triggerRef.value.getBoundingClientRect();
    panelTop.value = rect.bottom + 6;
    panelLeft.value = rect.left;
  }
  isOpen.value = true;
}

function closePicker() {
  isOpen.value = false;
}

function clearColor() {
  localValue.value = '';
  emit('update:modelValue', '');
  emit('change', '');
  closePicker();
}

function selectColor(color: string) {
  localValue.value = color;
  emit('update:modelValue', color);
  emit('change', color);
  closePicker();
}

// Fermer sur Escape
function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') closePicker();
}

onMounted(() => document.addEventListener('keydown', onKeydown));
onUnmounted(() => document.removeEventListener('keydown', onKeydown));

const colorPalette = RECORD_COLOR_PALETTE;
</script>

<style scoped>
.swatch-trigger {
  width: var(--target-min);
  height: var(--target-min);
  border-radius: 50%;
  border: 1px solid color-mix(in srgb, var(--color-text) 20%, transparent);
  cursor: pointer;
  transition: transform var(--transition-fast);
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.swatch-trigger:hover {
  transform: scale(1.1);
}

.swatch-trigger--empty {
  background-color: var(--color-surface) !important;
  border: 1px dashed var(--color-border-control);
  color: var(--color-text-muted);
}

.swatch-empty-icon {
  --icon-size: 14px;
  user-select: none;
}

/* Overlay transparent qui capte le clic extérieur */
.swatch-overlay {
  position: fixed;
  inset: 0;
  z-index: 9998;
}

/* Panneau de la palette */
.swatch-panel {
  z-index: 9999;
  background: var(--color-surface-raised);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  padding: 12px;
  box-shadow: var(--shadow-lg);
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: 220px;
  animation: fadeIn 0.1s ease;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(-4px); }
  to   { opacity: 1; transform: translateY(0); }
}

.swatch-grid {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 6px;
}

.swatch-btn {
  width: var(--target-min);
  height: var(--target-min);
  border-radius: 50%;
  border: 1px solid color-mix(in srgb, var(--color-text) 15%, transparent);
  cursor: pointer;
  padding: 0;
  transition: transform var(--transition-fast);
}

.swatch-btn:hover {
  transform: scale(1.12);
}

.swatch-btn.active {
  box-shadow: 0 0 0 2px var(--color-surface-raised), 0 0 0 4px var(--color-text);
}

.swatch-hex-row {
  display: flex;
  align-items: center;
  gap: 6px;
  border-top: 1px solid var(--color-border);
  padding-top: 10px;
}

.hex-hash {
  color: var(--color-text-muted);
  font-family: var(--font-mono);
  font-weight: 600;
  font-size: var(--text-sm);
}

.hex-input {
  flex: 1;
  min-width: 0;
  background: var(--color-surface);
  border: 1px solid var(--color-border-control);
  border-radius: var(--radius-control);
  padding: 4px 8px;
  color: var(--color-text);
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  text-transform: uppercase;
}

.hex-input:focus {
  border-color: var(--color-focus-ring);
  outline: 2px solid var(--color-focus-ring);
  outline-offset: 1px;
}

.hex-preview {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  border: 1px solid color-mix(in srgb, var(--color-text) 15%, transparent);
  flex-shrink: 0;
}

.swatch-clear-btn {
  width: 100%;
  min-height: 32px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  background: var(--color-surface);
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  font-weight: 500;
  font-family: var(--font-sans);
  padding: 4px 8px;
  cursor: pointer;
  transition: background-color var(--transition-fast), color var(--transition-fast);
  --icon-size: 14px;
}

.swatch-clear-btn:hover {
  background: var(--color-danger-bg);
  border-color: var(--color-danger-border);
  color: var(--color-danger);
}
</style>
