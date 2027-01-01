<template>
  <div class="split-panel-container" :class="{ 'has-bare': shownPanels.some(isBare), 'is-stacked': stacked, 'is-horizontal': horizontal, 'is-nested': nested }" ref="containerRef">
    <!-- Téléphone (usePanelFocus.ts) : un panneau à la fois ; retour au panneau précédent. -->
    <div v-if="stacked && activeIndex > 0" class="split-panel-back">
      <button type="button" class="split-panel-back-btn" @click="shownIndex = activeIndex - 1">
        <BaseIcon name="arrow-left" /> {{ $gettext('Retour à la liste') }}
      </button>
    </div>
    <template v-for="(panel, index) in shownPanels" :key="panel.id">
      <!-- Panel Content -->
      <!-- Chaque panneau est une carte posée sur le fond de page (audit § 5, piste A), sauf un
           panneau « nu » qui dessine lui-même ses cartes (tableau de bord). Empilés (téléphone), les
           panneaux masqués restent montés (v-show) : la liste garde sa page, ses filtres, son
           défilement quand on revient de la fiche. -->
      <div
        v-show="!stacked || index === activeIndex"
        class="split-panel-item"
        :class="{ 'is-card': !isBare(panel) && !isPanelContainer(panel), 'is-container': isPanelContainer(panel) }"
        :style="itemStyle(panel, index)"
      >
        <!-- Conteneur (panneaux imbriqués, utils/panels.ts) : sa propre disposition, ses propres
             panneaux, dessinés par ce même composant ; le contenu de chaque panneau reste fourni par
             l'écran (la fente est retransmise). -->
        <NestedSplitPanel v-if="isPanelContainer(panel)" :panels="panel.panels || []" :layout="panel.layout" nested>
          <template #default="{ panel: innerPanel, index: innerIndex }: { panel: Panel; index: number }">
            <slot :panel="innerPanel" :index="innerIndex"></slot>
          </template>
        </NestedSplitPanel>
        <template v-else>
          <!-- Titre facultatif du panneau (ui.json, `title`) : nomme chaque liste quand un écran en
               superpose plusieurs (ex. Sites, puis Temps de trajet). -->
          <h2 v-if="panel.title" class="split-panel-title">{{ panel.title }}</h2>
          <SplitPanelSlot :reveal="() => { shownIndex = index; }">
            <slot :panel="panel" :index="index"></slot>
          </SplitPanelSlot>
        </template>
      </div>
      
      <!-- Séparateur de 1 px, portant la poignée unifiée (components/ResizeHandle.vue) : il ne prend
           aucune autre place dans la mise en page. -->
      <div v-if="!stacked && index < shownPanels.length - 1" class="split-panel-divider">
        <ResizeHandle edge="center" :orientation="horizontal ? 'horizontal' : 'vertical'" :dragging="activeResizerIndex === index" @start="startDrag($event, index)" />
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, onMounted, watch, type Component } from 'vue';
import type { Panel } from '../types';
import ResizeHandle from './ResizeHandle.vue';
import BaseIcon from './BaseIcon.vue';
import { useDragResize } from '../composables/useDragResize';
import { useViewport } from '../composables/useViewport';
import SplitPanelSlot from './SplitPanelSlot.vue';
import { flattenPanels, isPanelContainer } from '../utils/panels';

import SplitPanelSelf from './SplitPanel.vue';

defineOptions({ name: 'SplitPanel' });
// Le composant se rend lui-même pour un conteneur ; typé sans inférence, qui serait circulaire.
const NestedSplitPanel = SplitPanelSelf as unknown as Component;

const props = defineProps<{
  panels: Panel[];
  // Disposition de l'écran (ui.json, `layout`) : `VERTICAL` (défaut) pose les panneaux côte à
  // côte, séparés par des bordures verticales ; `HORIZONTAL` les empile, séparés par des bordures
  // horizontales — chaque panneau prend alors sa `height` (sinon une part égale de la hauteur).
  layout?: 'VERTICAL' | 'HORIZONTAL';
  // Conteneur dessiné à l'intérieur d'un autre panneau : ni marge ni bascule « téléphone » propres
  // (l'écran entier s'aplatit déjà sur téléphone).
  nested?: boolean;
}>();

const horizontal = computed(() => props.layout === 'HORIZONTAL');

const containerRef = ref<HTMLElement | null>(null);

// Panneaux « nus » : pas de carte autour, pas de marge en plus. Soit ils dessinent eux-mêmes leurs
// cartes (tableau de bord), soit ui.json les déclare `"bare": true` — un poste de travail qui veut
// tout le cadre, comme le visualiseur d'emploi du temps (architecture.md § 15.AL).
const BARE_COMPONENTS = new Set(['GenericDashboard']);
function isBare(panel: Panel): boolean {
  return panel.bare === true || (!!panel.component && BARE_COMPONENTS.has(panel.component));
}
// Taille de chaque panneau le long de l'axe de la disposition : largeur côte à côte, hauteur
// empilés. Exprimée en pourcentage du conteneur.
const widths = ref<(string | undefined)[]>([]);
const activeResizerIndex = ref<number | null>(null);

// Initialiser les tailles par défaut depuis les propriétés des panels
function initWidths() {
  widths.value = shownPanels.value.map(p => (horizontal.value ? p.height : p.width));
}

function itemStyle(panel: Panel, index: number): Record<string, string> {
  if (stacked.value) return { width: '100%' };
  if (!horizontal.value) return { width: widths.value[index] || panel.width || '' };
  const height = widths.value[index];
  // Le dernier panneau prend toujours le reste (aucun vide sous lui, quelle que soit la marge du
  // conteneur) ; sans hauteur déclarée ni glissée, les panneaux se partagent la place.
  const isLast = index === shownPanels.value.length - 1;
  return height && !isLast ? { width: '100%', height, flex: '0 1 auto' } : { width: '100%', flex: '1 1 0' };
}

onMounted(() => {
  initWidths();
});

watch([() => props.panels, horizontal], () => {
  initWidths();
}, { deep: true });

// Téléphone : panneaux empilés, un seul affiché — le premier, puis celui qui demande à l'être
// (usePanelFocus.ts). Un nouvel écran repart du premier. Les conteneurs s'aplatissent : un panneau
// à la fois, dans l'ordre de l'arbre.
const { isPhone } = useViewport();
const stacked = computed(() => !props.nested && isPhone.value && flattenPanels(props.panels).length > 1);
const shownPanels = computed<Panel[]>(() => (stacked.value ? flattenPanels(props.panels) : props.panels));
const shownIndex = ref(0);
const activeIndex = computed(() => Math.min(shownIndex.value, shownPanels.value.length - 1));
watch(() => props.panels.map((p) => p.id).join('|'), () => { shownIndex.value = 0; });

// Taille minimale de chaque panneau, de part et d'autre du séparateur.
const MIN_PANEL_WIDTH_PX = 150;
const MIN_PANEL_HEIGHT_PX = 120;

// Glissement d'un séparateur : il déplace la largeur d'un panneau vers son voisin (geste commun,
// composables/useDragResize.ts). Les largeurs restent exprimées en pourcentage du conteneur.
let pendingIndex = 0;
let initialLeftWidth = 0;
let initialRightWidth = 0;

// Un geste par axe : la disposition peut changer d'un écran à l'autre sans recréer le composant.
const size = (element: Element) => {
  const rect = element.getBoundingClientRect();
  return horizontal.value ? rect.height : rect.width;
};

const dragHandlers = {
  onStart: () => {
    // Les panneaux directs seulement : un conteneur imbriqué a ses propres poignées.
    const items = containerRef.value?.querySelectorAll(':scope > .split-panel-item');
    if (!items) return false;
    initialLeftWidth = size(items[pendingIndex]);
    initialRightWidth = size(items[pendingIndex + 1]);
    activeResizerIndex.value = pendingIndex;
  },
  onMove: (deltaX: number) => {
    if (activeResizerIndex.value === null || !containerRef.value) return;
    // Bornes : chaque panneau garde au moins sa taille minimale.
    const min = horizontal.value ? MIN_PANEL_HEIGHT_PX : MIN_PANEL_WIDTH_PX;
    const delta = Math.min(initialRightWidth - min, Math.max(min - initialLeftWidth, deltaX));
    const total = size(containerRef.value);
    const index = activeResizerIndex.value;
    widths.value[index] = `${((initialLeftWidth + delta) / total) * 100}%`;
    widths.value[index + 1] = `${((initialRightWidth - delta) / total) * 100}%`;
  },
  onEnd: () => {
    activeResizerIndex.value = null;
  },
};
const { start: startX } = useDragResize(dragHandlers);
const { start: startY } = useDragResize({ ...dragHandlers, axis: 'y' });

function startDrag(event: MouseEvent, index: number) {
  pendingIndex = index;
  (horizontal.value ? startY : startX)(event);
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

/* Conteneur imbriqué : il occupe la place de son panneau, sans marge ni carte propres. */
.split-panel-container.is-nested {
  padding: 0;
}
.split-panel-item.is-container {
  overflow: visible;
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

/* Téléphone : un panneau à la fois, pleine largeur, sous la barre « Retour ». */
.split-panel-container.is-stacked {
  flex-direction: column;
  padding: var(--spacing-sm);
  gap: var(--spacing-sm);
}
.split-panel-container.is-stacked .split-panel-item { flex: 1; min-height: 0; }
.split-panel-back { flex-shrink: 0; }
.split-panel-back-btn {
  display: inline-flex; align-items: center; gap: 6px;
  min-height: var(--target-min); padding: 0 10px;
  background: none; border: 0; border-radius: var(--radius-control);
  color: var(--color-accent); font: inherit; font-weight: 500; cursor: pointer;
}
.split-panel-back-btn:hover { background: var(--color-hover); }
@media (max-width: 639px) {
  .split-panel-container { padding: var(--spacing-sm); }
}

/* Titre de panneau : même registre que l'en-tête d'une fiche, au-dessus de la barre d'outils. */
.split-panel-title {
  flex-shrink: 0;
  margin: 0;
  padding: var(--spacing-sm) var(--spacing-md) 0;
  font-size: var(--text-md);
  font-weight: 600;
  color: var(--color-text);
}

/* Panneaux empilés (`layout: HORIZONTAL`) : l'un sous l'autre, chacun défile seul. */
.split-panel-container.is-horizontal { flex-direction: column; }
.split-panel-container.is-horizontal > .split-panel-item { min-height: 0; }
.split-panel-container.is-horizontal > .split-panel-divider {
  flex: 0 0 var(--spacing-md);
  width: 100%;
  height: var(--spacing-md);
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
