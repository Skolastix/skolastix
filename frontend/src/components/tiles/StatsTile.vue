<template>
  <div class="stats-tile">
    <div class="tile-head">
      <span class="tile-title">{{ tile.title }}</span>
      <button v-if="context?.clickable" type="button" class="tile-open" @click="$emit('open', tile.domain || [])">
        {{ $gettext('Détail') }}
      </button>
    </div>
    <div v-if="rows.every((row) => row.population === 0)" class="tile-empty">{{ $gettext('Aucune donnée.') }}</div>
    <div v-for="row in rows" v-else :key="row.key" class="stats-row">
      <div class="stats-main">
        <span class="stats-label">{{ row.label }}</span>
        <span class="stats-mean">{{ formatTileValue(row.mean, unit) }}</span>
      </div>
      <div class="stats-sub">
        <span>{{ $gettext('max %{value}', { value: formatTileValue(row.max, unit) }) }}</span>
        <span>· {{ fillTemplate(tile.populationLabel || $gettext('sur %{count}'), { count: formatNumber(row.population) }) }}</span>
        <template v-if="tile.overDomain">
          <span>·</span>
          <button
            v-if="context?.clickable && row.overCount > 0"
            type="button"
            class="stats-over"
            @click="$emit('open', row.overDomain)"
          >{{ $gettext('%{count} au-delà de la tolérance', { count: formatNumber(row.overCount) }) }}</button>
          <span v-else>{{ $gettext('%{count} au-delà de la tolérance', { count: formatNumber(row.overCount) }) }}</span>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
// Statistiques d'un champ numérique (architecture.md § 28.Q) : par groupe, moyenne pondérée sur toute
// la population (lignes à zéro comprises), maximum, et nombre au-delà d'un seuil, cliquable.
import { computed } from 'vue';
import { $gettext } from '../../i18n';
import { formatNumber } from '../../utils/format';
import { fillTemplate, statsRows, type TileConfig } from '../../utils/tiles';
import { formatTileValue } from './format';

const props = defineProps<{ tile: TileConfig; records?: any[]; context?: { clickable?: boolean } }>();
defineEmits<{ (e: 'open', domain: any[]): void }>();

const unit = computed(() => props.tile.unit || 'minutes');
const rows = computed(() => statsRows(props.tile, props.records || []));
</script>

<style scoped>
.stats-tile { display: flex; flex-direction: column; gap: var(--spacing-xs); }
.tile-head { display: flex; align-items: baseline; justify-content: space-between; gap: var(--spacing-sm); }
.tile-title { font-size: 1.1rem; font-weight: 600; color: var(--text-primary); }
.tile-open { border: none; background: transparent; color: var(--accent-primary); font: inherit; font-size: 0.9rem; cursor: pointer; }
.tile-open:hover { text-decoration: underline; }
.tile-empty { color: var(--text-muted); font-size: 0.95rem; }
.stats-row { padding: var(--spacing-md) 0; border-top: 1px solid var(--border-color); }
.stats-main { display: flex; align-items: baseline; justify-content: space-between; gap: var(--spacing-sm); }
.stats-label { color: var(--text-secondary); font-size: 1rem; }
.stats-mean { font-size: 1.6rem; font-weight: 600; color: var(--text-primary); }
.stats-sub { display: flex; flex-wrap: wrap; gap: 4px; font-size: 0.85rem; color: var(--text-muted); }
.stats-over { border: none; background: transparent; padding: 0; color: var(--accent-primary); font: inherit; cursor: pointer; }
.stats-over:hover { text-decoration: underline; }
</style>
