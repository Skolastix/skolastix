<template>
  <component :is="component" v-if="component" :panel="panel" />
</template>

<script setup lang="ts">
// Panneau fourni par un module frontend (voir modules/registry.ts) : App.vue délègue ici tout
// panneau dont il ne connaît pas le composant. Les panneaux existants ne passent pas par là.
import { computed } from 'vue';
import { getModulePanel } from '../modules/registry';

const props = defineProps<{ panel: any }>();
const component = computed(() => getModulePanel(props.panel?.component));
</script>
