<template>
  <!-- Panneau « PeriodTransitionManager » (ui.json de base_school) : le calendrier des périodes du
       type de période choisi dans la liste voisine. -->
  <div class="period-transition-panel">
    <PeriodTransitionManager :periodTypeId="periodTypeId" :schools="schools" @change="onChange" />
  </div>
</template>

<script setup lang="ts">
// Panneau de module (audit d'architecture MOD-2) : il lit la sélection de l'écran par l'hôte
// (`AppHost.selection`) et charge lui-même les établissements — l'application ne les charge plus pour
// lui. Après l'enregistrement du calendrier, la liste voisine (la ressource affichée) est relue.
import { computed } from 'vue';
import { getAppHost } from '../registry';
import { useGenericCache } from '../../composables/useGenericCache';
import PeriodTransitionManager from './PeriodTransitionManager.vue';

defineProps<{ panel: unknown }>();

const host = getAppHost();
const { resourceKey, selectedIds } = host.selection;
// Un seul type de période choisi : son calendrier ; sinon rien (le composant invite à choisir).
const periodTypeId = computed<number | null>(() => (selectedIds.value.length === 1 ? Number(selectedIds.value[0]) : null));
// Établissements tels que le calendrier les lit.
type School = InstanceType<typeof PeriodTransitionManager>['$props']['schools'][number];
// Même entrée de cache que toute liste des établissements de l'application.
const { items: schools } = useGenericCache<School>('schools');

function onChange() {
  void host.invalidateResource(resourceKey.value);
}
</script>

<style scoped>
.period-transition-panel {
  height: 100%;
  display: flex;
  flex-direction: column;
  flex: 1;
  overflow: hidden;
}
</style>
