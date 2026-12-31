<template>
  <div class="pivot-groupby-picker" ref="wrapperRef">
    <button
      type="button"
      class="pivot-tool-btn"
      :class="{ 'is-active': !!modelValue }"
      :aria-expanded="open ? 'true' : 'false'"
      :title="$gettext('Regrouper les colonnes')"
      @click.stop="open = !open"
    >
      <BaseIcon name="list" />
      <span class="toolbar-label">{{ $gettext('Regrouper les colonnes') }}</span>
      <span v-if="currentLabel" class="pivot-tool-badge">{{ currentLabel }}</span>
    </button>

    <!-- Téléporté et positionné par Floating UI, comme le menu « Filtrer » (architecture.md § 15.K). -->
    <Teleport to="body">
      <div v-if="open" ref="popoverRef" class="pivot-groupby-popover glass-morphism" :style="dropdownStyle" role="radiogroup">
        <div class="pivot-popover-header">{{ $gettext('Regrouper les colonnes par') }}</div>
        <label class="pivot-groupby-item">
          <input type="radio" :checked="!modelValue" @change="choose(null)" />
          <span>{{ $gettext('Aucun regroupement') }}</span>
        </label>
        <label v-for="choice in choices" :key="choice.key" class="pivot-groupby-item">
          <input type="radio" :checked="modelValue === choice.key" @change="choose(choice.key)" />
          <span>{{ choice.label }}</span>
        </label>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
// Bouton « Regrouper les colonnes » d'un tableau croisé (GenericPivot.vue, architecture.md § 15.L) :
// un seul regroupement à la fois, parmi ceux que le ui.json propose (`matrix.groupByChoices`), ou
// aucun. Plus simple que « Regrouper par » des listes (GenericListGroupByPicker.vue), qui empile des
// niveaux : les colonnes d'un tableau croisé n'ont qu'un niveau de sur-en-tête.
import { computed, onMounted, onUnmounted, ref } from 'vue';
import BaseIcon from '../BaseIcon.vue';
import { useFloatingDropdown } from '../../composables/useFloatingDropdown';
import { $gettext } from '../../i18n';

const props = defineProps<{
  choices: Array<{ key: string; label: string }>;
  modelValue: string | null;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: string | null): void;
}>();

const open = ref(false);
const wrapperRef = ref<HTMLElement | null>(null);
const popoverRef = ref<HTMLElement | null>(null);
const { dropdownStyle } = useFloatingDropdown(wrapperRef, popoverRef, open, { matchAnchorWidth: false });

const currentLabel = computed(() => props.choices.find((choice) => choice.key === props.modelValue)?.label ?? null);

function choose(key: string | null) {
  emit('update:modelValue', key);
  open.value = false;
}

function handleClickOutside(event: MouseEvent) {
  const target = event.target as Node;
  if (!wrapperRef.value?.contains(target) && !popoverRef.value?.contains(target)) open.value = false;
}
onMounted(() => document.addEventListener('mousedown', handleClickOutside));
onUnmounted(() => document.removeEventListener('mousedown', handleClickOutside));
</script>

<style scoped src="./pivotToolbar.css"></style>
<style scoped>
.pivot-groupby-popover {
  min-width: 240px;
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  box-shadow: var(--shadow-lg);
  z-index: 1000;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.pivot-groupby-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 0;
  font-size: var(--text-sm);
  color: var(--color-text);
  cursor: pointer;
}
</style>
