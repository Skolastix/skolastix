<template>
  <div class="donut-tile">
    <div class="tile-head">
      <span class="tile-title">{{ tile.title }}</span>
      <button v-if="context?.clickable" type="button" class="tile-open" @click="$emit('open', tile.domain || [])">
        {{ $gettext('Détail') }}
      </button>
    </div>
    <div v-if="data.center === 0 && !data.outside?.value" class="tile-empty">{{ $gettext('Aucune donnée.') }}</div>
    <div v-else class="donut-body">
      <svg class="donut" viewBox="0 0 42 42" role="img" :aria-label="tile.title">
        <circle cx="21" cy="21" r="15.9155" fill="none" class="donut-track" stroke-width="5" />
        <circle
          v-for="arc in arcs"
          :key="arc.label"
          cx="21" cy="21" r="15.9155" fill="none" stroke-width="5"
          :stroke="arc.color"
          :stroke-dasharray="`${arc.length} ${100 - arc.length}`"
          :stroke-dashoffset="arc.offset"
        />
        <text x="21" y="21.5" text-anchor="middle" class="donut-value">{{ formatTileValue(data.center, unit) }}</text>
        <text x="21" y="27" text-anchor="middle" class="donut-label">{{ tile.center?.label || '' }}</text>
      </svg>
      <ul class="donut-legend">
        <li v-for="segment in data.segments" :key="segment.label">
          <span class="swatch" :style="{ background: toneColor(segment.tone) }"></span>
          <span class="legend-label">{{ segment.label }}</span>
          <span class="legend-value">{{ formatTileValue(segment.value, unit) }}</span>
        </li>
        <li v-if="data.outside" class="legend-outside">
          <span class="swatch swatch-outside"></span>
          <span class="legend-label">{{ data.outside.label }}</span>
          <span class="legend-value">{{ formatTileValue(data.outside.value, unit) }}</span>
        </li>
      </ul>
    </div>
    <p v-if="data.compare" class="donut-compare" :class="{ exceeded: data.compare.exceeded }">
      {{ data.compare.label }} : {{ formatTileValue(data.compare.needed, 'minutes') }}
      <template v-if="data.compare.allowed > 0">/ {{ formatTileValue(data.compare.allowed, 'minutes') }} {{ data.compare.allowedLabel }}</template>
      <template v-else>— {{ $gettext('aucune dotation saisie') }}</template>
    </p>
  </div>
</template>

<script setup lang="ts">
// Anneau (architecture.md § 28.Q) : sommes de champs de la ressource, par segment ; au centre, leur
// total ; à part, une valeur hors anneau ; dessous, une comparaison « nécessaire / alloué » lue dans
// une seconde ressource. SVG écrit à la main (arcs stroke-dasharray) : pas de bibliothèque de
// graphiques pour un anneau.
import { computed } from 'vue';
import { $gettext } from '../../i18n';
import type { DomainNode } from '../../utils/domain';
import { donutData, type TileConfig } from '../../utils/tiles';
import { formatTileValue, toneColor } from './format';

const props = defineProps<{ tile: TileConfig; records?: readonly unknown[]; context?: { compareRecords?: readonly unknown[]; clickable?: boolean } }>();
defineEmits<{ (e: 'open', domain: DomainNode): void }>();

const unit = computed(() => props.tile.unit || 'minutes');
const data = computed(() => donutData(props.tile, props.records || [], props.context?.compareRecords || []));
// Le cercle commence en haut (décalage de 25 sur une circonférence de 100), dans le sens horaire.
const arcs = computed(() => {
  let start = 0;
  return data.value.segments.filter((segment) => segment.share > 0).map((segment) => {
    const arc = { label: segment.label, color: toneColor(segment.tone), length: segment.share * 100, offset: 25 - start };
    start += segment.share * 100;
    return arc;
  });
});
</script>

<style scoped>
.donut-tile { display: flex; flex-direction: column; gap: var(--spacing-md); }
.tile-head { display: flex; align-items: baseline; justify-content: space-between; gap: var(--spacing-sm); }
.tile-title { font-size: var(--text-lg); font-weight: 600; color: var(--color-text); }
.tile-open { border: none; background: transparent; color: var(--color-accent); font: inherit; font-size: var(--text-md); cursor: pointer; }
.tile-open:hover { text-decoration: underline; }
.tile-empty { color: var(--color-text-muted); font-size: var(--text-md); }
/* La légende passe sous l'anneau quand la colonne est étroite. */
.donut-body { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: var(--spacing-lg); }
.donut { width: 160px; height: 160px; flex-shrink: 0; }
.donut-track { stroke: var(--color-bg-muted); }
.donut-value { font-size: 6px; font-weight: 600; fill: var(--color-text); }
.donut-label { font-size: 3.4px; fill: var(--color-text-muted); }
.donut-legend { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--spacing-sm); font-size: var(--text-lg); flex: 1 1 220px; min-width: 0; }
.donut-legend li { display: flex; align-items: center; gap: 6px; }
.swatch { width: 12px; height: 12px; border-radius: var(--radius-control); flex-shrink: 0; }
.swatch-outside { background: var(--color-bg-muted); border: 1px dashed var(--color-border-strong); }
.legend-label { flex: 1; min-width: 0; color: var(--color-text-secondary); }
.legend-value { font-weight: 600; color: var(--color-text); white-space: nowrap; }
.legend-outside .legend-label, .legend-outside .legend-value { color: var(--color-text-muted); font-weight: 400; }
.donut-compare { margin: 0; font-size: var(--text-md); color: var(--color-text-secondary); }
.donut-compare.exceeded { color: var(--color-danger); }
</style>
