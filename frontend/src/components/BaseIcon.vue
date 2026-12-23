<template>
  <!-- Icône du jeu commun (icons.ts). Décorative par défaut (aria-hidden) : le texte voisin ou
       l'aria-label du bouton qui la porte donne le sens. Avec `label`, elle devient une image
       nommée (role="img"), pour une icône qui porte seule une information. -->
  <svg
    class="base-icon"
    viewBox="0 0 24 24"
    fill="none"
    stroke-width="2"
    stroke-linecap="round"
    stroke-linejoin="round"
    focusable="false"
    :aria-hidden="label ? undefined : 'true'"
    :role="label ? 'img' : undefined"
    :aria-label="label || undefined"
    v-html="markup"
  ></svg>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { ICONS, ICON_ALIASES } from './icons';

const props = defineProps<{
  name?: string;
  /** Nom accessible, seulement si l'icône porte seule une information. */
  label?: string;
}>();

const markup = computed(() => {
  const name = props.name ? (ICON_ALIASES[props.name] ?? props.name) : 'circle';
  return ICONS[name] ?? ICONS.circle;
});
</script>

<style scoped>
/* Taille réglable par le parent (--icon-size), 16 px par défaut. */
.base-icon {
  width: var(--icon-size, 16px);
  height: var(--icon-size, 16px);
  stroke: currentColor;
  flex-shrink: 0;
  vertical-align: middle;
}
</style>
