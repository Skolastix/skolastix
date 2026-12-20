<template>
  <div ref="root" class="step-trail" :style="{ '--per-row': layout.perRow }">
    <div v-for="(row, rowIndex) in layout.rows" :key="rowIndex" class="trail-row">
      <span
        v-for="line in row.lines"
        :key="`line-${line.index}`"
        class="trail-line"
        :class="{ done: line.done }"
        :style="{ left: colCenter(line.fromCol), width: colWidth(1) }"
        aria-hidden="true"
      ></span>
      <span
        v-if="row.turn"
        class="trail-turn"
        :class="[`side-${row.turn.side}`, { done: row.turn.done }]"
        aria-hidden="true"
      ></span>
      <div v-for="cell in row.cells" :key="cell.index" class="trail-cell" :style="{ gridColumn: cell.col + 1, gridRow: 1 }">
        <slot :index="cell.index" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
// Serpentin des étapes du tableau de bord (architecture.md § 28.Q) : les étapes se suivent sur
// plusieurs lignes, alternativement de gauche à droite et de droite à gauche, reliées par un trait
// coloré jusqu'à la première étape non terminée. Ce composant ne dessine que le trait et la grille ;
// chaque étape est rendue par le panneau (slot), avec le composant de son type.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { trailLayout, type StepState } from '../../utils/tiles';

const props = defineProps<{ states: StepState[] }>();

// Trois étapes par ligne, deux quand la colonne est étroite.
const NARROW_WIDTH = 380;
const root = ref<HTMLElement | null>(null);
const maxPerRow = ref(3);
const layout = computed(() => trailLayout(props.states, maxPerRow.value));

function colCenter(col: number): string {
  return `calc(100% * ${col + 0.5} / var(--per-row))`;
}

function colWidth(cols: number): string {
  return `calc(100% * ${cols} / var(--per-row))`;
}

let observer: ResizeObserver | null = null;
onMounted(() => {
  if (!root.value || typeof ResizeObserver === 'undefined') return;
  observer = new ResizeObserver(([entry]) => {
    maxPerRow.value = entry.contentRect.width < NARROW_WIDTH ? 2 : 3;
  });
  observer.observe(root.value);
});
onBeforeUnmount(() => observer?.disconnect());
</script>

<style scoped>
.step-trail {
  --node-size: 36px;
  --trail-width: 3px;
  --row-gap: var(--spacing-lg);
  display: flex;
  flex-direction: column;
  gap: var(--row-gap);
  padding: var(--spacing-xs) 0;
}
.trail-row {
  position: relative;
  display: grid;
  grid-template-columns: repeat(var(--per-row), minmax(0, 1fr));
}
/* Marge latérale : le texte d'une étape en bout de ligne ne touche pas le virage, dessiné au bord. */
.trail-cell { position: relative; z-index: 1; min-width: 0; padding: 0 var(--spacing-md); }
/* Le trait passe par le centre des pastilles (moitié de --node-size sous le haut de la ligne). */
.trail-line {
  position: absolute;
  top: calc(var(--node-size) / 2 - var(--trail-width) / 2);
  height: var(--trail-width);
  background: var(--border-color-strong);
}
.trail-turn {
  position: absolute;
  top: calc(var(--node-size) / 2 - var(--trail-width) / 2);
  height: calc(100% + var(--row-gap));
  width: calc(50% / var(--per-row));
  box-sizing: border-box;
  border: var(--trail-width) solid var(--border-color-strong);
}
.trail-turn.side-right { right: 0; border-left: none; border-radius: 0 999px 999px 0; }
.trail-turn.side-left { left: 0; border-right: none; border-radius: 999px 0 0 999px; }
.trail-line.done { background: var(--accent-success); }
.trail-turn.done { border-color: var(--accent-success); }
</style>
