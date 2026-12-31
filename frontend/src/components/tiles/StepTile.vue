<template>
  <button
    type="button"
    class="step-tile"
    :class="[`state-${context?.state || 'todo'}`, { active: context?.active }]"
    :aria-pressed="!!context?.active"
    :title="$gettext('Filtrer les points à traiter sur cette étape')"
    @click="$emit('select', tile.id)"
  >
    <span class="step-node" aria-hidden="true">
      <BaseIcon v-if="context?.state === 'done'" name="check" class="step-icon" />
      <span v-else-if="context?.state === 'running'" class="step-dot"></span>
    </span>
    <span class="step-title">{{ tile.title }}</span>
    <span v-if="context?.detail" class="step-detail">{{ context.detail }}</span>
    <!-- Une étape terminée se lit à sa coche ; son état reste dit aux lecteurs d'écran. -->
    <span class="step-state" :class="{ 'sr-only': context?.state === 'done' }">{{ stateLabel }}</span>
  </button>
</template>

<script setup lang="ts">
// Étape du serpentin d'avancement (architecture.md § 28.Q) : une pastille sur le trait (coche si
// terminée, point si en cours, vide si à faire), le titre et la ligne de détail dessous. L'état et le
// détail sont calculés par le panneau (utils/tiles.ts::stepState/stepDetail) ; un clic filtre les
// points à traiter.
import { computed } from 'vue';
import BaseIcon from '../BaseIcon.vue';
import { $gettext } from '../../i18n';
import type { DomainNode } from '../../utils/domain';
import type { TileConfig } from '../../utils/tiles';

const props = defineProps<{ tile: TileConfig; records?: readonly unknown[]; context?: { state?: string; detail?: string; active?: boolean } }>();
defineEmits<{ (e: 'select', id: string): void; (e: 'open', domain: DomainNode): void }>();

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
  align-items: center;
  gap: 3px;
  width: 100%;
  min-width: 0;
  padding: 0 0 var(--spacing-xs);
  border: none;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--color-text-secondary);
  font: inherit;
  text-align: center;
  cursor: pointer;
}
.step-node {
  display: flex;
  align-items: center;
  justify-content: center;
  width: var(--node-size, 36px);
  height: var(--node-size, 36px);
  margin-bottom: var(--spacing-xs);
  box-sizing: border-box;
  border: 2px solid var(--color-border-strong);
  border-radius: var(--radius-pill);
  background: var(--color-surface);
  transition: box-shadow var(--transition-fast);
}
.state-done .step-node { border-color: var(--color-success); background: color-mix(in srgb, var(--color-success) 14%, var(--color-surface)); }
.state-running .step-node { border-color: var(--color-warning); background: color-mix(in srgb, var(--color-warning) 16%, var(--color-surface)); }
.step-icon { width: 18px; height: 18px; stroke: var(--color-success); }
.step-dot { width: 10px; height: 10px; border-radius: var(--radius-pill); background: var(--color-warning); }
.step-tile:hover .step-node { box-shadow: 0 0 0 4px var(--color-bg-subtle); }
.step-tile.active .step-node { box-shadow: 0 0 0 4px color-mix(in srgb, var(--color-accent) 25%, transparent); }
.step-tile.active .step-title { color: var(--color-accent); }
.step-title { max-width: 100%; font-size: var(--text-lg); font-weight: 600; color: var(--color-text); hyphens: auto; overflow-wrap: break-word; }
.step-detail, .step-state { max-width: 100%; font-size: var(--text-sm); }
.step-detail { color: var(--color-text-secondary); }
.step-state { color: var(--color-text-muted); }
.state-running .step-state { color: color-mix(in srgb, var(--color-warning) 75%, var(--color-text)); }
.state-todo .step-title { color: var(--color-text-secondary); }
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
</style>
