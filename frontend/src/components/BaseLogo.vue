<template>
  <div class="base-logo" :class="size">
    <div class="base-logo-icon">
      <svg viewBox="0 0 24 24" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 5h12L6 19h12Z"/><path class="base-logo-sand" d="M9 18.6h6L12 15Z" stroke-width="1"/></svg>
    </div>
    <span v-if="showText" class="base-logo-text">{{ label }}</span>
  </div>
</template>

<script setup lang="ts">
withDefaults(defineProps<{
  size?: 'sm' | 'lg';
  showText?: boolean;
  label?: string;
}>(), {
  size: 'sm',
  showText: true,
  label: 'Skolastix',
});
</script>

<style scoped>
.base-logo { display: flex; align-items: center; gap: var(--spacing-sm); overflow: hidden; white-space: nowrap; }
.base-logo-icon { background: var(--color-accent); border-radius: var(--radius-control); display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.base-logo-icon svg { stroke: var(--color-text-on-accent); }
.base-logo-icon .base-logo-sand { fill: var(--color-text-on-accent); }
.base-logo-text { font-weight: 600; color: var(--color-text); white-space: nowrap; }

.base-logo.sm .base-logo-icon { width: 26px; height: 26px; }
.base-logo.sm .base-logo-icon svg { width: 15px; height: 15px; }
.base-logo.sm .base-logo-text { font-size: var(--text-md); }

.base-logo.lg .base-logo-icon { width: 32px; height: 32px; }
.base-logo.lg .base-logo-icon svg { width: 18px; height: 18px; }
.base-logo.lg .base-logo-text { font-size: var(--text-lg); }
</style>
