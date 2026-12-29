import { onBeforeUnmount, ref, type Ref } from 'vue';

// Redimensionnement par glisser-déposer, partagé par tous les panneaux de l'application (voir
// architecture.md §15, « Redimensionnement unifié », et la poignée components/ResizeHandle.vue) :
// panneaux des écrans de gestion des données (SplitPanel.vue), liste des cours à placer
// (GridContainer.vue), colonnes des jours (BaseGrid.vue), panneau de l'assistant (module llm_base).
//
// Le composable ne connaît que le geste : suivi de la souris image par image
// (requestAnimationFrame), curseur `col-resize` et sélection de texte suspendue pendant le
// glissement, nettoyage garanti. Ce que le déplacement change (une largeur, deux pourcentages)
// appartient à l'appelant, via `onMove(deltaX)`. `useResizableWidth`, plus bas, couvre le cas
// courant d'une seule largeur bornée.

export interface DragResizeHandlers {
  /** Début du glissement : l'appelant mémorise ses largeurs de départ. `false` annule. */
  onStart?: (event: MouseEvent) => boolean | void;
  /** Déplacement depuis le début du glissement, en pixels (au plus une fois par image), le long
   *  de `axis` : horizontal par défaut, vertical pour des panneaux empilés (SplitPanel.vue). */
  onMove: (delta: number) => void;
  onEnd?: () => void;
  /** Axe suivi : `x` (défaut, curseur `col-resize`) ou `y` (curseur `row-resize`). */
  axis?: 'x' | 'y';
}

export function useDragResize(handlers: DragResizeHandlers) {
  const dragging = ref(false);
  const vertical = handlers.axis === 'y';
  const position = (event: MouseEvent) => (vertical ? event.clientY : event.clientX);
  let startX = 0;
  let lastX = 0;
  let frame: number | null = null;

  function onMouseMove(event: MouseEvent) {
    lastX = position(event);
    if (frame !== null) return;
    frame = requestAnimationFrame(() => {
      frame = null;
      if (dragging.value) handlers.onMove(lastX - startX);
    });
  }

  function stop() {
    if (!dragging.value) return;
    dragging.value = false;
    if (frame !== null) {
      cancelAnimationFrame(frame);
      frame = null;
    }
    window.removeEventListener('mousemove', onMouseMove);
    window.removeEventListener('mouseup', stop);
    document.body.style.cursor = '';
    document.body.style.userSelect = '';
    handlers.onEnd?.();
  }

  function start(event: MouseEvent) {
    if (event.button !== 0) return;
    if (handlers.onStart?.(event) === false) return;
    startX = position(event);
    lastX = startX;
    dragging.value = true;
    window.addEventListener('mousemove', onMouseMove);
    window.addEventListener('mouseup', stop);
    document.body.style.cursor = vertical ? 'row-resize' : 'col-resize';
    document.body.style.userSelect = 'none';
  }

  onBeforeUnmount(stop);

  return { dragging, start, stop };
}

export interface ResizableWidthOptions {
  /** Largeur pilotée, en pixels. */
  width: Ref<number>;
  /** Côté de l'élément qui porte la poignée : à gauche, tirer vers la gauche agrandit. */
  edge: 'left' | 'right';
  /** Bornes, évaluées au début de chaque glissement (elles peuvent dépendre de la fenêtre). */
  min: number | (() => number);
  max: number | (() => number);
}

/** Une seule largeur bornée (panneau latéral, liste à côté d'une grille, colonne). */
export function useResizableWidth(options: ResizableWidthOptions) {
  let startWidth = 0;
  let min = 0;
  let max = Infinity;
  const value = (bound: number | (() => number)) => (typeof bound === 'function' ? bound() : bound);

  return useDragResize({
    onStart: () => {
      startWidth = options.width.value;
      min = value(options.min);
      max = Math.max(min, value(options.max));
    },
    onMove: (deltaX) => {
      const signed = options.edge === 'left' ? -deltaX : deltaX;
      options.width.value = Math.round(Math.min(max, Math.max(min, startWidth + signed)));
    },
  });
}
