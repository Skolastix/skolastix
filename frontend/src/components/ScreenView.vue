<template>
  <component :is="component" v-if="component" :panel="panel" />
</template>

<script setup lang="ts">
// Vue d'un panneau d'écran (audit d'architecture GEN-1) : le composant nommé par le panneau
// (`component` dans ui.json) est cherché dans le registre UNIQUE des panneaux (modules/registry.ts),
// où le socle (components/panels/) et les modules enregistrent les leurs de la même façon — plus de
// cascade de `v-if` dans App.vue. Sert aux panneaux d'un écran (fente `#panel` de NotebooksTree) et à
// ceux d'un onglet de fiche (nœud `panel` de GenericForm). Un panneau inconnu n'affiche rien.
import { computed } from 'vue';
import { getPanel } from '../modules/registry';
import type { Panel } from '../types';

const props = defineProps<{ panel: Panel }>();
const component = computed(() => getPanel(props.panel?.component));
</script>
