<template>
  <!-- Poignée de redimensionnement unique de l'application (voir composables/useDragResize.ts) :
       zone de saisie de 8 px posée à cheval sur la bordure du panneau, sans place dans la mise en
       page ; ligne d'accent de 3 px au survol (après 150 ms) et pendant le glissement. Le parent
       doit être positionné (position: relative) et porter lui-même sa bordure. -->
  <div
    class="resize-handle"
    :class="[`edge-${edge}`, `is-${orientation}`, { dragging }]"
    role="separator"
    :aria-orientation="orientation"
    @mousedown.stop.prevent="emit('start', $event)"
  ><div class="resize-handle-line"></div></div>
</template>

<script setup lang="ts">
withDefaults(defineProps<{
  /** Bordure de l'élément parent sur laquelle se trouve la poignée ; `center` : le parent est
   *  lui-même le séparateur (1 px entre deux panneaux, voir SplitPanel.vue). */
  edge?: 'left' | 'right' | 'center';
  dragging?: boolean;
  /** Orientation de la bordure : `vertical` (défaut, on tire à gauche ou à droite) ou
   *  `horizontal` (panneaux empilés, on tire vers le haut ou le bas ; `edge: center` seulement). */
  orientation?: 'vertical' | 'horizontal';
}>(), { edge: 'right', dragging: false, orientation: 'vertical' });

const emit = defineEmits<{ (e: 'start', event: MouseEvent): void }>();
</script>

<style scoped>
.resize-handle {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 8px;
  cursor: col-resize;
  z-index: 20;
  display: flex;
  justify-content: center;
}

.resize-handle.edge-right { right: -4px; }
.resize-handle.edge-left { left: -4px; }
.resize-handle.edge-center { left: 50%; transform: translateX(-50%); }

.resize-handle-line {
  width: 3px;
  height: 100%;
  background-color: var(--color-accent);
  opacity: 0;
  transition: opacity var(--transition-fast) 0s;
}

.resize-handle:hover .resize-handle-line {
  opacity: 1;
  transition-delay: 150ms;
}

.resize-handle.dragging .resize-handle-line {
  opacity: 1;
  transition-delay: 0s;
}

/* Bordure horizontale (panneaux empilés) : même poignée, tournée d'un quart de tour. */
.resize-handle.is-horizontal {
  top: auto;
  bottom: auto;
  left: 0;
  right: 0;
  width: auto;
  height: 8px;
  cursor: row-resize;
  flex-direction: column;
  justify-content: center;
}
.resize-handle.is-horizontal.edge-center { top: 50%; left: 0; transform: translateY(-50%); }
.resize-handle.is-horizontal .resize-handle-line { width: 100%; height: 3px; }
</style>
