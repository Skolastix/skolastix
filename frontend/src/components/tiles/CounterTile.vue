<template>
  <div class="counter-tile">
    <span class="severity" :class="`severity-${tile.severity || 'warning'}`">{{ severityLabel }}</span>
    <span class="counter-title">{{ tile.title }}</span>
    <span class="counter-count">{{ count }}</span>
    <button v-if="context?.clickable" type="button" class="counter-open" @click="$emit('open', tile.domain || [])">
      {{ $gettext('Ouvrir') }}
    </button>
  </div>
</template>

<script setup lang="ts">
// Point à traiter (architecture.md § 28.Q) : le nombre d'enregistrements de la ressource qui vérifient
// le domaine de la tuile — exactement les lignes de la liste qu'ouvre le bouton.
import { computed } from 'vue';
import { $gettext } from '../../i18n';
import { countMatching, type TileConfig } from '../../utils/tiles';

const props = defineProps<{ tile: TileConfig; records?: any[]; context?: { count?: number; clickable?: boolean } }>();
defineEmits<{ (e: 'open', domain: any[]): void }>();

const count = computed(() => props.context?.count ?? countMatching(props.records || [], props.tile.domain));
const severityLabel = computed(() => {
  switch (props.tile.severity) {
    case 'blocking': return $gettext('bloquant');
    case 'error': return $gettext('à corriger');
    default: return $gettext('à vérifier');
  }
});
</script>

<style scoped>
.counter-tile {
  display: flex;
  align-items: center;
  gap: var(--spacing-sm);
  padding: var(--spacing-md) 0;
  border-top: 1px solid var(--color-border);
  font-size: var(--text-lg);
}
.severity {
  flex-shrink: 0;
  min-width: 88px;
  padding: 3px 9px;
  border-radius: var(--radius-control);
  font-size: var(--text-sm);
  text-align: center;
  white-space: nowrap;
}
.severity-blocking { background: color-mix(in srgb, var(--color-danger) 14%, transparent); color: var(--color-danger); }
.severity-error { background: color-mix(in srgb, var(--color-warning) 18%, transparent); color: color-mix(in srgb, var(--color-warning) 70%, var(--color-text)); }
.severity-warning { background: var(--color-bg-muted); color: var(--color-text-secondary); }
.counter-title { flex: 1; min-width: 0; color: var(--color-text); }
.counter-count { font-size: var(--text-lg); font-weight: 600; color: var(--color-text); }
.counter-open {
  border: none;
  background: transparent;
  color: var(--color-accent);
  font: inherit;
  font-size: var(--text-md);
  cursor: pointer;
  white-space: nowrap;
}
.counter-open:hover { text-decoration: underline; }
</style>
