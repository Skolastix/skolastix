<template>
  <div class="split-panel-container" :class="{ 'has-bare': panels.some(isBare) }" ref="containerRef">
    <template v-for="(panel, index) in panels" :key="panel.id">
      <!-- Panel Content -->
      <!-- Chaque panneau est une carte posée sur le fond de page (audit § 5, piste A), sauf un
           panneau « nu » qui dessine lui-même ses cartes (tableau de bord). -->
      <div
        class="split-panel-item"
        :class="{ 'is-card': !isBare(panel) }"
        :style="{ width: widths[index] || panel.width }"
      >
        <slot :panel="panel" :index="index"></slot>
      </div>
      
      <!-- Séparateur de 1 px, portant la poignée unifiée (components/ResizeHandle.vue) : il ne prend
           aucune autre place dans la mise en page. -->
      <div v-if="index < panels.length - 1" class="split-panel-divider">
        <ResizeHandle edge="center" :dragging="activeResizerIndex === index" @start="startDrag($event, index)" />
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, watch } from 'vue';
import type { Panel } from '../types';
import ResizeHandle from './ResizeHandle.vue';
import { useDragResize } from '../composables/useDragResize';

const props = defineProps<{
  panels: Panel[];
}>();

const containerRef = ref<HTMLElement | null>(null);

// Panneaux « nus » : pas de carte autour, pas de marge en plus. Soit ils dessinent eux-mêmes leurs
// cartes (tableau de bord), soit ui.json les déclare `"bare": true` — un poste de travail qui veut
// tout le cadre, comme le visualiseur d'emploi du temps (architecture.md § 15.AL).
const BARE_COMPONENTS = new Set(['GenericDashboard']);
function isBare(panel: Panel): boolean {
  return panel.bare === true || BARE_COMPONENTS.has(panel.component);
}
const widths = ref<string[]>([]);
const activeResizerIndex = ref<number | null>(null);

// Initialiser les largeurs par défaut depuis les propriétés des panels
function initWidths() {
  widths.value = props.panels.map(p => p.width);
}

onMounted(() => {
  initWidths();
});

watch(() => props.panels, () => {
  initWidths();
}, { deep: true });

// Largeur minimale de chaque panneau, de part et d'autre du séparateur.
const MIN_PANEL_WIDTH_PX = 150;

// Glissement d'un séparateur : il déplace la largeur d'un panneau vers son voisin (geste commun,
// composables/useDragResize.ts). Les largeurs restent exprimées en pourcentage du conteneur.
let pendingIndex = 0;
let initialLeftWidth = 0;
let initialRightWidth = 0;

const { start } = useDragResize({
  onStart: () => {
    const items = containerRef.value?.querySelectorAll('.split-panel-item');
    if (!items) return false;
    initialLeftWidth = (items[pendingIndex] as HTMLElement).getBoundingClientRect().width;
    initialRightWidth = (items[pendingIndex + 1] as HTMLElement).getBoundingClientRect().width;
    activeResizerIndex.value = pendingIndex;
  },
  onMove: (deltaX) => {
    if (activeResizerIndex.value === null || !containerRef.value) return;
    // Bornes : chaque panneau garde au moins MIN_PANEL_WIDTH_PX.
    const delta = Math.min(initialRightWidth - MIN_PANEL_WIDTH_PX, Math.max(MIN_PANEL_WIDTH_PX - initialLeftWidth, deltaX));
    const totalContainerWidth = containerRef.value.getBoundingClientRect().width;
    const index = activeResizerIndex.value;
    widths.value[index] = `${((initialLeftWidth + delta) / totalContainerWidth) * 100}%`;
    widths.value[index + 1] = `${((initialRightWidth - delta) / totalContainerWidth) * 100}%`;
  },
  onEnd: () => {
    activeResizerIndex.value = null;
  },
});

function startDrag(event: MouseEvent, index: number) {
  pendingIndex = index;
  start(event);
}
</script>

<style scoped>
.split-panel-container {
  display: flex;
  width: 100%;
  height: 100%;
  overflow: visible;
  position: relative;
  background-color: transparent;
  /* Marge autour des cartes : l'ombre et le fond de page les détachent. */
  padding: var(--spacing-md) var(--spacing-lg) var(--spacing-lg);
  box-sizing: border-box;
}

.split-panel-container.has-bare {
  padding: 0;
}

.split-panel-item {
  height: 100%;
  min-width: 0;
  overflow-x: visible;
  overflow-y: auto;
  position: relative;
  display: flex;
  flex-direction: column;
}

.split-panel-item.is-card {
  background: var(--color-surface);
  border: 1px solid var(--color-card-border);
  border-radius: var(--radius-container);
  box-shadow: var(--shadow-card);
}

/* Espace entre deux cartes, qui porte la poignée de redimensionnement. */
.split-panel-divider {
  position: relative;
  flex: 0 0 var(--spacing-md);
  width: var(--spacing-md);
  height: 100%;
  background-color: transparent;
}
</style>
