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
import type { DomainNode } from '../../utils/domain';
import { fillTemplate, statsRows, type TileConfig } from '../../utils/tiles';
import { formatTileValue } from './format';

const props = defineProps<{ tile: TileConfig; records?: readonly unknown[]; context?: { clickable?: boolean } }>();
defineEmits<{ (e: 'open', domain: DomainNode): void }>();

const unit = computed(() => props.tile.unit || 'minutes');
const rows = computed(() => statsRows(props.tile, props.records || []));
</script>

<style scoped>
.stats-tile { display: flex; flex-direction: column; gap: var(--spacing-xs); }
.tile-head { display: flex; align-items: baseline; justify-content: space-between; gap: var(--spacing-sm); }
.tile-title { font-size: var(--text-lg); font-weight: 600; color: var(--color-text); }
.tile-open { border: none; background: transparent; color: var(--color-accent); font: inherit; font-size: var(--text-md); cursor: pointer; }
.tile-open:hover { text-decoration: underline; }
.tile-empty { color: var(--color-text-muted); font-size: var(--text-md); }
.stats-row { padding: var(--spacing-md) 0; border-top: 1px solid var(--color-border); }
.stats-main { display: flex; align-items: baseline; justify-content: space-between; gap: var(--spacing-sm); }
.stats-label { color: var(--color-text-secondary); font-size: var(--text-lg); }
.stats-mean { font-size: var(--text-2xl); font-weight: 600; color: var(--color-text); }
.stats-sub { display: flex; flex-wrap: wrap; gap: 4px; font-size: var(--text-sm); color: var(--color-text-muted); }
.stats-over { border: none; background: transparent; padding: 0; color: var(--color-accent); font: inherit; cursor: pointer; }
.stats-over:hover { text-decoration: underline; }
</style>
