<template>
  <!-- Qualité d'un calcul (spec.md, « Suivre un calcul, puis son bilan ») : valeur actuelle et, en
       optimisation, valeur de départ ; une amélioration en vert. -->
  <table v-if="rows.length" class="quality-table">
    <thead>
      <tr>
        <th scope="col" class="label">{{ caption }}</th>
        <th v-if="withInitial" scope="col">{{ $gettext('Au départ') }}</th>
        <th scope="col">{{ $gettext('Maintenant') }}</th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="row in rows" :key="row.label">
        <th scope="row" class="label">{{ row.label }}</th>
        <td v-if="withInitial" class="initial">{{ row.initial ?? '—' }}</td>
        <td :class="['current', { improved: row.improved }]">{{ row.current }}</td>
      </tr>
    </tbody>
  </table>
</template>

<script setup lang="ts">
import type { QualityRow } from './progress';

defineProps<{ rows: QualityRow[]; withInitial: boolean; caption: string }>();
</script>

<style scoped>
.quality-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-md);
}

.quality-table thead th {
  font-size: var(--text-xs);
  font-weight: 400;
  color: var(--color-text-secondary);
  text-align: right;
  padding-bottom: 2px;
}

.quality-table th.label {
  text-align: left;
  font-weight: 400;
}

.quality-table tbody tr {
  border-top: 1px solid var(--color-border);
}

.quality-table tbody th,
.quality-table td {
  padding: 7px 0;
}

.quality-table td {
  text-align: right;
  padding-left: 16px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.quality-table td.initial {
  color: var(--color-text-secondary);
}

.quality-table td.current {
  font-weight: 600;
}

.quality-table td.improved {
  color: var(--color-success);
}
</style>
