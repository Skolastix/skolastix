<template>
  <!-- Avancement d'un calcul (spec.md, « Suivre un calcul, puis son bilan ») : placés, en conflit,
       non placés — ou, pour les salles, attribuées, en conflit, sans salle. -->
  <div class="progress-block">
    <div
      class="progress-track"
      role="img"
      :aria-label="legend.map((part) => `${part.label} ${part.value}`).join(', ')"
    >
      <div class="part placed" :style="{ width: shares.placed + '%' }"></div>
      <div class="part conflicting" :style="{ width: shares.conflicting + '%' }"></div>
    </div>
    <div class="progress-legend">
      <span v-for="part in legend" :key="part.key">
        <span :class="['swatch', part.key]" aria-hidden="true"></span>{{ part.label }} <strong>{{ part.value }}</strong>
      </span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { $gettext } from '../../i18n';
import { progressShares, type ProgressMetrics } from './progress';

const props = defineProps<{ metrics: ProgressMetrics; roomKind: boolean; final: boolean }>();

const shares = computed(() => progressShares(props.metrics));

const legend = computed(() => {
  const m = props.metrics;
  const unplaced = m.to_place - m.placed;
  // Au bilan, « 442 / 451 (98 %) » : la part réussie se lit d'un coup d'œil.
  const placed = props.final && m.to_place
    ? `${m.placed} / ${m.to_place} (${Math.floor((m.placed / m.to_place) * 100)} %)`
    : String(m.placed);
  return [
    { key: 'placed', label: props.roomKind ? $gettext('Attribuées') : $gettext('Placés'), value: placed },
    { key: 'conflicting', label: $gettext('En conflit'), value: String(m.conflicting) },
    { key: 'unplaced', label: props.roomKind ? $gettext('Sans salle') : $gettext('Non placés'), value: String(unplaced) },
  ];
});
</script>

<style scoped>
.progress-block {
  margin-bottom: 16px;
}

.progress-track {
  display: flex;
  height: 12px;
  border-radius: 6px;
  overflow: hidden;
  background: var(--color-bg-muted);
  margin-bottom: 8px;
}

.part {
  transition: width var(--transition-normal);
}

.part.placed {
  background: var(--color-accent);
}

.part.conflicting {
  background: var(--color-danger);
}

.progress-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 18px;
  font-size: var(--text-sm);
}

.swatch {
  display: inline-block;
  width: 10px;
  height: 10px;
  margin-right: 6px;
  border-radius: 2px;
  vertical-align: -1px;
  border: 1px solid var(--color-border-strong);
}

.swatch.placed {
  background: var(--color-accent);
  border-color: var(--color-accent);
}

.swatch.conflicting {
  background: var(--color-danger);
  border-color: var(--color-danger);
}

.swatch.unplaced {
  background: var(--color-bg-muted);
}
</style>
