<template>
  <div class="counter-tile" :class="{ pending: context?.pending, empty: !context?.pending && count === 0 }" :aria-busy="context?.pending ? 'true' : undefined">
    <span class="severity" :class="`severity-${tile.severity || 'warning'}`">{{ severityLabel }}</span>
    <span class="counter-title">{{ tile.title }}</span>
    <span v-if="context?.pending" class="counter-count" :title="$gettext('Calcul en cours…')">
      <span aria-hidden="true">…</span><span class="sr-only">{{ $gettext('Calcul en cours…') }}</span>
    </span>
    <span v-else class="counter-count">{{ count }}</span>
    <!-- Bouton toujours présent, invisible (donc ni cliquable ni atteignable au clavier) tant qu'il n'y a
         rien à ouvrir : la ligne garde sa largeur quand le nombre arrive. -->
    <button v-if="context?.clickable" type="button" class="counter-open" :class="{ unavailable: !canOpen }"
      :disabled="!canOpen" @click="$emit('open', tile.domain || [])">
      {{ $gettext('Ouvrir') }}
    </button>
  </div>
</template>

<script setup lang="ts">
// Point à traiter (architecture.md § 28.Q) : le nombre d'enregistrements de la ressource qui vérifient
// le domaine de la tuile — exactement les lignes de la liste qu'ouvre le bouton. Encore en calcul
// (`context.pending`) : « … » et bouton invisible ; à zéro (gardé le temps du chargement) : grisé.
import { computed } from 'vue';
import { $gettext } from '../../i18n';
import { countMatching, type TileConfig } from '../../utils/tiles';

const props = defineProps<{ tile: TileConfig; records?: any[]; context?: { count?: number; pending?: boolean; clickable?: boolean } }>();
defineEmits<{ (e: 'open', domain: any[]): void }>();

const canOpen = computed(() => !props.context?.pending && count.value > 0);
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
.counter-open.unavailable { visibility: hidden; }
.counter-tile.pending .counter-count,
.counter-tile.pending .counter-title,
.counter-tile.empty .counter-count,
.counter-tile.empty .counter-title { color: var(--color-text-muted); }
.counter-tile.empty .severity { opacity: 0.6; }
</style>
