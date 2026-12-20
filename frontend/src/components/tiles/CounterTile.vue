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
  border-top: 1px solid var(--border-color);
  font-size: 1rem;
}
.severity {
  flex-shrink: 0;
  min-width: 88px;
  padding: 3px 9px;
  border-radius: var(--radius-md);
  font-size: 0.85rem;
  text-align: center;
  white-space: nowrap;
}
.severity-blocking { background: color-mix(in srgb, var(--accent-danger) 14%, transparent); color: var(--accent-danger); }
.severity-error { background: color-mix(in srgb, var(--accent-warning) 18%, transparent); color: color-mix(in srgb, var(--accent-warning) 70%, var(--text-primary)); }
.severity-warning { background: var(--bg-surface); color: var(--text-secondary); }
.counter-title { flex: 1; min-width: 0; color: var(--text-primary); }
.counter-count { font-size: 1.1rem; font-weight: 600; color: var(--text-primary); }
.counter-open {
  border: none;
  background: transparent;
  color: var(--accent-primary);
  font: inherit;
  font-size: 0.9rem;
  cursor: pointer;
  white-space: nowrap;
}
.counter-open:hover { text-decoration: underline; }
</style>
