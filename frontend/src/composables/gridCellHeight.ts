// Hauteur d'une case de la grille horaire, en pixels : miroir réactif de la variable CSS
// `--grid-cell-height`, que BaseGrid.vue mesure et pose sur la racine du document. Le volet des cours à
// placer (Sidebar.vue) en tire la hauteur de chaque carte pour sa liste virtualisée
// (composables/useVirtualList.ts, audit FRONT-5) ; la CSS seule ne se lit pas depuis un `computed`.
import { ref } from 'vue';

export const DEFAULT_GRID_CELL_HEIGHT = 75;

export const gridCellHeightPx = ref(DEFAULT_GRID_CELL_HEIGHT);
