<template>
  <div 
    class="consolidated-chip" 
    :class="{ 
      'is-divergent': isDivergent, 
      'is-common': !isDivergent 
    }"
    :title="tooltipText"
  >
    <!-- Label -->
    <span class="chip-label">{{ label }}</span>

    <!-- Proportion Badge -->
    <span v-if="isDivergent" class="proportion-badge">
      [{{ count }}/{{ total }}]
    </span>
    
    <!-- Star/Indicator for common -->
    <span v-else class="common-check">✓</span>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { $gettext, $ngettext } from '../../../i18n';

const props = defineProps<{
  label: string;
  count: number;
  total: number;
  isDivergent: boolean;
}>();

const tooltipText = computed(() => {
  if (props.isDivergent) {
    return $ngettext('%{count} cours sur %{total} possèdent cet attribut (%{label})', '%{count} cours sur %{total} possèdent cet attribut (%{label})', props.count, { count: props.count, total: props.total, label: props.label });
  }
  return $gettext('Attribut commun aux %{total} cours sélectionnés', { total: props.total });
});
</script>

<style scoped>
.consolidated-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 5px 12px;
  border-radius: var(--radius-pill);
  font-size: 12.5px;
  font-weight: 600;
  user-select: none;
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
  cursor: help;
}

/* Attribut divergent */
.consolidated-chip.is-divergent {
  background: rgba(245, 158, 11, 0.08);
  border: 1px solid rgba(245, 158, 11, 0.35);
  color: #d97706;
}

.consolidated-chip.is-divergent:hover {
  background: rgba(245, 158, 11, 0.15);
  border-color: rgba(245, 158, 11, 0.6);
  box-shadow: 0 2px 6px rgba(245, 158, 11, 0.15);
  transform: translateY(-1px);
}

/* Attribut commun */
.consolidated-chip.is-common {
  background: var(--color-accent-subtle);
  border: 1px solid var(--color-accent-border);
  color: var(--color-accent);
}

.consolidated-chip.is-common:hover {
  background: var(--color-accent-subtle-hover);
  border-color: var(--color-accent);
  box-shadow: 0 2px 6px var(--color-accent-border);
  transform: translateY(-1px);
}

.chip-label {
  white-space: nowrap;
}

.proportion-badge {
  font-family: monospace;
  font-size: 11px;
  background-color: rgba(245, 158, 11, 0.15);
  padding: 1px 5px;
  border-radius: var(--radius-control);
  color: #d97706;
  font-weight: 700;
}

.common-check {
  font-size: 11px;
  color: var(--color-accent);
  font-weight: 700;
}
</style>
