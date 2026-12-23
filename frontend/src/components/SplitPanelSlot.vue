<template>
  <slot />
</template>

<script setup lang="ts">
// Enveloppe d'un panneau de SplitPanel.vue : elle donne au contenu du panneau, et à lui seul, le
// moyen de demander son affichage quand les panneaux sont empilés (composables/usePanelFocus.ts).
import { provide } from 'vue';
import { REVEAL_PANEL } from '../composables/usePanelFocus';

const props = defineProps<{ reveal: () => void }>();
provide(REVEAL_PANEL, () => props.reveal());
</script>
