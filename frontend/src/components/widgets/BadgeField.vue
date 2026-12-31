<template>
  <!-- Pastille colorée (`widget: "badge"`, le `widget="badge"` d'Odoo) : le libellé de l'option, sur
       la couleur déclarée pour sa valeur. Lecture seule ; rien pour une valeur vide. -->
  <span v-if="label" class="badge-field" :class="`badge-field--${tone}`">{{ label }}</span>
</template>

<script setup lang="ts">
// Widget générique d'affichage d'un champ à options (`select`) en pastille, en liste comme en fiche :
// `widgetParams.colors` associe chaque valeur à un ton — `danger`, `warning`, `success`, `info`,
// `muted` (défaut). Premier usage : le statut de décomposition d'un cours
// (proposition_decomposition_cours.md, P5).
import { computed } from 'vue';

interface BadgeOption { value: unknown; label: string }

const props = defineProps<{
  modelValue?: unknown;
  field?: { options?: BadgeOption[] };
  widgetParams?: { colors?: Record<string, string> };
}>();

const TONES = new Set(['danger', 'warning', 'success', 'info', 'muted']);

const label = computed<string>(() => {
  const value = props.modelValue;
  if (value === undefined || value === null || value === '') return '';
  const option = (props.field?.options || []).find((o) => String(o.value) === String(value));
  return option ? option.label : String(value);
});

const tone = computed<string>(() => {
  const declared = props.widgetParams?.colors?.[String(props.modelValue)];
  return declared && TONES.has(declared) ? declared : 'muted';
});
</script>

<style scoped>
.badge-field {
  display: inline-block;
  border-radius: 999px;
  padding: 1px 8px;
  font-size: var(--text-xs, 11px);
  font-weight: 600;
  line-height: 1.5;
  white-space: nowrap;
  border: 1px solid transparent;
}
.badge-field--danger { background: var(--color-danger-bg); color: var(--color-danger); border-color: var(--color-danger-border); }
.badge-field--warning { background: var(--color-warning-bg); color: var(--color-warning); border-color: var(--color-warning-border); }
.badge-field--success { background: var(--color-success-bg); color: var(--color-success); border-color: var(--color-success-border); }
.badge-field--info { background: var(--color-accent-subtle); color: var(--color-accent); border-color: var(--color-accent-border); }
.badge-field--muted { background: var(--color-bg-subtle); color: var(--color-text-muted); border-color: var(--color-border); }
</style>
