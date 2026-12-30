<template>
  <!-- Tableau croisé générique (architecture.md § 15.L) : entièrement piloté par resourceKey +
       pivotConfig, sans état d'écran (mêmes principes d'autonomie que GenericListModal). -->
  <section class="admin-main-content">
    <GenericPivot v-if="panel.pivotConfig" :resourceKey="panel.resourceKey || ''" :pivotConfig="panel.pivotConfig" />
  </section>
</template>

<script setup lang="ts">
// Panneau « GenericPivot » du socle (audit d'architecture GEN-1).
import GenericPivot from '../GenericPivot.vue';
import type { Panel } from '../../types';

defineProps<{ panel: Panel }>();
</script>

<style scoped>
.admin-main-content {
  flex: 1;
  padding: 0;
  overflow: hidden;
  position: relative;
}
</style>
