<template>
  <!-- Contenu d'une rubrique du menu, à n'importe quel niveau : déplié, il prend sa hauteur réelle
       (grille 0fr → 1fr, sans plafond de hauteur fixe qui couperait une longue rubrique) ; replié, il
       est inerte (ni focus clavier ni lecteur d'écran sur des entrées invisibles). -->
  <div class="menu-children" :class="{ open }" :inert="!open">
    <div class="menu-children-inner">
      <slot />
    </div>
  </div>
</template>

<script setup lang="ts">
defineProps<{ open: boolean }>();
</script>

<style scoped>
.menu-children { display: grid; grid-template-rows: 0fr; transition: grid-template-rows 0.25s cubic-bezier(.4,0,.2,1); }
.menu-children.open { grid-template-rows: 1fr; }
.menu-children-inner { min-height: 0; overflow: hidden; }
@media (prefers-reduced-motion: reduce) {
  .menu-children { transition: none; }
}
</style>
