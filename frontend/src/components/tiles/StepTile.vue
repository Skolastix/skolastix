<template>
  <button
    type="button"
    class="step-tile"
    :class="[`state-${context?.state || 'todo'}`, { active: context?.active }]"
    :aria-pressed="!!context?.active"
    :title="$gettext('Filtrer les points à traiter sur cette étape')"
    @click="$emit('select', tile.id)"
  >
    <span class="step-title">{{ tile.title }}</span>
    <span class="step-state">
      <MenuIcon v-if="context?.state === 'done'" name="check" class="step-icon" />
      <span v-else-if="context?.state === 'running'" class="step-dot" aria-hidden="true"></span>
      {{ stateLabel }}
    </span>
    <span v-if="context?.detail" class="step-detail">{{ context.detail }}</span>
  </button>
</template>

<script setup lang="ts">
// Étape de la frise d'avancement (architecture.md § 28.Q). Son état et sa ligne de détail sont
// calculés par le panneau (utils/tiles.ts::stepState/stepDetail) ; un clic filtre les points à traiter.
import { computed } from 'vue';
import MenuIcon from '../MenuIcon.vue';
import { $gettext } from '../../i18n';
import type { TileConfig } from '../../utils/tiles';

const props = defineProps<{ tile: TileConfig; records?: any[]; context?: { state?: string; detail?: string; active?: boolean } }>();
defineEmits<{ (e: 'select', id: string): void; (e: 'open', domain: any[]): void }>();

const stateLabel = computed(() => {
  switch (props.context?.state) {
    case 'done': return $gettext('Terminée');
    case 'running': return $gettext('En cours');
    default: return $gettext('À faire');
  }
});
</script>

<style scoped>
.step-tile {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  min-width: 0;
  padding: var(--spacing-sm) var(--spacing-sm) var(--spacing-sm) 0;
  border: none;
  border-top: 3px solid var(--border-color-strong);
  background: transparent;
  color: var(--text-secondary);
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: background-color var(--transition-fast);
}
.step-tile:hover { background-color: var(--bg-secondary); }
.step-tile.active { background-color: var(--bg-surface); }
.step-tile.state-done { border-top-color: var(--accent-success); }
.step-tile.state-running { border-top-color: var(--accent-warning); }
.step-title { max-width: 100%; padding-left: var(--spacing-sm); font-size: 0.9rem; font-weight: 600; color: var(--text-primary); hyphens: auto; }
.step-icon { width: 14px; height: 14px; stroke: var(--accent-success); }
.step-dot { width: 8px; height: 8px; border-radius: var(--radius-full); background: var(--accent-warning); }
.step-state, .step-detail { padding-left: var(--spacing-sm); font-size: 0.8rem; }
.step-state { display: flex; align-items: center; gap: 5px; }
.step-state { color: var(--text-muted); }
.state-todo .step-title { color: var(--text-secondary); }
</style>
