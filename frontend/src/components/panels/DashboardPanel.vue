<template>
  <!-- Tableau de bord générique (architecture.md § 28.Q) : des tuiles déclarées dans ui.json
       (`tiles`), autonome comme le tableau croisé. -->
  <section class="admin-main-content">
    <GenericDashboard :tiles="panel.tiles || []" />
  </section>
</template>

<script setup lang="ts">
// Panneau « GenericDashboard » du socle (audit d'architecture GEN-1).
import GenericDashboard from '../GenericDashboard.vue';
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
