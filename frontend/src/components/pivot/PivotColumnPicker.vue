<template>
  <div class="pivot-column-picker" ref="wrapperRef">
    <button
      type="button"
      class="pivot-tool-btn"
      :class="{ 'is-active': hiddenCount > 0 || hideEmptyColumns || hideEmptyRows }"
      :aria-expanded="open ? 'true' : 'false'"
      :title="$gettext('Colonnes')"
      @click.stop="open = !open"
    >
      <BaseIcon name="eye" />
      <span class="toolbar-label">{{ $gettext('Colonnes') }}</span>
      <span v-if="hiddenCount > 0" class="pivot-tool-badge">{{ $gettext('%{count} masquée(s)', { count: hiddenCount }) }}</span>
    </button>

    <!-- Téléporté et positionné par Floating UI, comme le menu « Filtrer » (architecture.md § 15.K). -->
    <Teleport to="body">
      <div v-if="open" ref="popoverRef" class="pivot-column-popover glass-morphism" :style="dropdownStyle">
        <div class="pivot-popover-header">{{ $gettext('Colonnes affichées') }}</div>
        <div class="pivot-popover-list">
          <div v-for="group in groups" :key="group.key" class="pivot-picker-group">
            <span v-if="grouped" class="pivot-picker-group-label">{{ group.label }}</span>
            <label v-for="option in group.options" :key="option.value" class="pivot-picker-item">
              <input type="checkbox" :checked="!hidden.has(option.value)" @change="emit('toggle', option.value)" />
              <span>{{ option.label }}</span>
            </label>
          </div>
        </div>
        <button v-if="hiddenCount > 0" type="button" class="pivot-picker-link" @click="emit('show-all')">{{ $gettext('Tout afficher') }}</button>
        <div class="pivot-popover-switches">
          <label class="pivot-picker-switch">
            <BaseToggle :modelValue="hideEmptyColumns" :ariaLabel="$gettext('Masquer les colonnes vides')" @update:modelValue="emit('update:hideEmptyColumns', $event)" />
            <span>{{ $gettext('Masquer les colonnes vides') }}</span>
          </label>
          <label class="pivot-picker-switch">
            <BaseToggle :modelValue="hideEmptyRows" :ariaLabel="$gettext('Masquer les lignes vides')" @update:modelValue="emit('update:hideEmptyRows', $event)" />
            <span>{{ $gettext('Masquer les lignes vides') }}</span>
          </label>
        </div>
        <p class="pivot-popover-note">{{ $gettext('Une colonne masquée compte encore dans les totaux ; pour retirer des heures, filtrez.') }}</p>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
// Bouton « Colonnes » d'un tableau croisé (GenericPivot.vue, architecture.md § 15.L) : cocher ou
// décocher chaque valeur de colonne (rangées par groupe quand le tableau est regroupé), tout
// réafficher, et masquer les colonnes ou les lignes vides. Affichage seul : l'état vit dans
// GenericPivot.vue, comme celui du sélecteur de colonnes des listes (list/ListHeader.vue).
import { computed, onMounted, onUnmounted, ref } from 'vue';
import BaseIcon from '../BaseIcon.vue';
import BaseToggle from '../BaseToggle.vue';
import { useFloatingDropdown } from '../../composables/useFloatingDropdown';
import { $gettext } from '../../i18n';

export interface PivotColumnOption {
  value: string;
  label: string;
  group: string;
  groupLabel: string;
}

const props = defineProps<{
  options: PivotColumnOption[];
  grouped: boolean;
  hidden: ReadonlySet<string>;
  hideEmptyColumns: boolean;
  hideEmptyRows: boolean;
}>();

const emit = defineEmits<{
  (e: 'toggle', value: string): void;
  (e: 'show-all'): void;
  (e: 'update:hideEmptyColumns', value: boolean): void;
  (e: 'update:hideEmptyRows', value: boolean): void;
}>();

const open = ref(false);
const wrapperRef = ref<HTMLElement | null>(null);
const popoverRef = ref<HTMLElement | null>(null);
const { dropdownStyle } = useFloatingDropdown(wrapperRef, popoverRef, open, { matchAnchorWidth: false, fitViewportHeight: true });

// Une valeur masquée qui a quitté le tableau (filtrée) reste masquée quand elle revient ; le badge ne
// compte que celles qui sont là.
const hiddenCount = computed(() => props.options.filter((option) => props.hidden.has(option.value)).length);

const groups = computed(() => {
  const byKey = new Map<string, { key: string; label: string; options: PivotColumnOption[] }>();
  for (const option of props.options) {
    if (!byKey.has(option.group)) byKey.set(option.group, { key: option.group, label: option.groupLabel, options: [] });
    byKey.get(option.group)!.options.push(option);
  }
  return [...byKey.values()];
});

function handleClickOutside(event: MouseEvent) {
  const target = event.target as Node;
  if (!wrapperRef.value?.contains(target) && !popoverRef.value?.contains(target)) open.value = false;
}
onMounted(() => document.addEventListener('mousedown', handleClickOutside));
onUnmounted(() => document.removeEventListener('mousedown', handleClickOutside));
</script>

<style scoped>
/* Même bouton que « Filtrer » (GenericListFilterPicker.vue::filter-trigger-btn). */
.pivot-tool-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 32px;
  padding: 4px 10px;
  background: transparent;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-pill);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  font-weight: 600;
  cursor: pointer;
  transition: all var(--transition-fast);
  --icon-size: 14px;
}
.pivot-tool-btn:hover {
  background-color: var(--color-bg-subtle);
}
.pivot-tool-btn.is-active {
  color: var(--color-accent);
  border-color: var(--color-accent);
}
.pivot-tool-badge {
  background-color: var(--color-accent-subtle-hover);
  color: var(--color-accent);
  border-radius: var(--radius-pill);
  padding: 0 6px;
  font-size: var(--text-xs);
}
.pivot-column-popover {
  min-width: 280px;
  max-width: 460px;
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  box-shadow: var(--shadow-lg);
  z-index: 1000;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  overflow-y: auto;
}
.pivot-popover-header {
  font-size: var(--text-xs);
  font-weight: 700;
  text-transform: uppercase;
  color: var(--color-text-muted);
  letter-spacing: 0.5px;
  border-bottom: 1px solid var(--color-border);
  padding-bottom: 6px;
}
.pivot-popover-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
/* Un groupe par ligne : son libellé, puis ses colonnes à cocher côte à côte. */
.pivot-picker-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 10px;
}
.pivot-picker-group-label {
  min-width: 72px;
  font-size: var(--text-xs);
  font-weight: 700;
  color: var(--color-text-secondary);
}
.pivot-picker-item,
.pivot-picker-switch {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-sm);
  color: var(--color-text);
  cursor: pointer;
  padding: 2px 0;
}
.pivot-picker-link {
  align-self: flex-start;
  background: none;
  border: none;
  padding: 0;
  color: var(--color-accent);
  font-size: var(--text-sm);
  font-weight: 600;
  cursor: pointer;
}
.pivot-popover-switches {
  display: flex;
  flex-direction: column;
  gap: 4px;
  border-top: 1px solid var(--color-border);
  padding-top: 8px;
}
.pivot-popover-note {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}
</style>
