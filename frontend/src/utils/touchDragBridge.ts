// Glisser-déposer au doigt (architecture.md § 32.F, specs/archive/plan_pwa_mobile.md lot 4).
//
// Le glisser-déposer de Skolastix est celui du HTML5 (`draggable`, `dragstart`/`dragover`/`drop`,
// `dataTransfer`) : grille horaire, panneau des cours non placés, listes ordonnées, colonnes de liste.
// Fait pour la souris, il ne démarre pas au doigt sur la plupart des navigateurs mobiles. Plutôt que de
// le réécrire partout, ce pont, installé une fois (main.ts), traduit un geste tactile en ces mêmes
// événements : aucun composant ne change, la souris non plus.
//
// - Un APPUI LONG (LONG_PRESS_MS) sur un élément `draggable="true"` saisit l'élément ; bouger le doigt
//   avant fait défiler la page normalement.
// - Pendant le geste : un aperçu de l'élément suit le doigt, décalé au-dessus pour rester visible ;
//   `dragenter`/`dragover`/`dragleave` vont à l'élément sous le doigt ; la zone qui défile sous le
//   doigt défile seule près de ses bords.
// - Au lâcher : `drop` si la dernière cible l'acceptait (`dragover` annulé), puis `dragend`.
// - Si le navigateur sait faire lui-même (glisser-déposer natif au doigt, iPadOS), son `dragstart`
//   arrive pendant l'appui : le pont s'efface.
// Événements synthétiques et `DataTransfer` partagé : `getData` répond au `drop` comme d'habitude.

const LONG_PRESS_MS = 350;
const MOVE_TOLERANCE_PX = 10;
const GHOST_OFFSET_Y = 28;
const EDGE_PX = 48;
const MAX_SCROLL_STEP = 18;

interface DragState {
  source: HTMLElement;
  dataTransfer: DataTransfer;
  ghost: HTMLElement;
  target: Element | null;
  accepted: boolean;
  x: number;
  y: number;
  frame: number;
}

let pending: { source: HTMLElement; x: number; y: number; timer: number } | null = null;
let drag: DragState | null = null;
let installed = false;

function dispatch(type: string, target: EventTarget, state: DragState, relatedTarget: EventTarget | null = null): boolean {
  const event = new DragEvent(type, {
    bubbles: true, cancelable: type !== 'dragleave' && type !== 'dragend', composed: true,
    clientX: state.x, clientY: state.y, dataTransfer: state.dataTransfer, relatedTarget,
  });
  // Un navigateur qui ignore `dataTransfer` à la construction (anciens Safari) le reçoit ainsi.
  if (!event.dataTransfer) Object.defineProperty(event, 'dataTransfer', { value: state.dataTransfer });
  return target.dispatchEvent(event);
}

function draggableFrom(target: EventTarget | null): HTMLElement | null {
  const element = target instanceof Element ? target.closest<HTMLElement>('[draggable="true"]') : null;
  return element && !element.closest('input, textarea, select, [contenteditable="true"]') ? element : null;
}

function makeGhost(source: HTMLElement): HTMLElement {
  const rect = source.getBoundingClientRect();
  const ghost = source.cloneNode(true) as HTMLElement;
  ghost.removeAttribute('id');
  ghost.setAttribute('aria-hidden', 'true');
  Object.assign(ghost.style, {
    position: 'fixed', left: '0', top: '0', width: `${rect.width}px`, height: `${rect.height}px`,
    margin: '0', pointerEvents: 'none', opacity: '0.85', zIndex: '20000',
    boxShadow: 'var(--shadow-lg)', transition: 'none',
  });
  document.body.appendChild(ghost);
  return ghost;
}

function placeGhost(state: DragState) {
  const { width, height } = state.ghost.getBoundingClientRect();
  state.ghost.style.transform = `translate(${state.x - width / 2}px, ${state.y - height - GHOST_OFFSET_Y}px)`;
}

function scrollableAncestor(element: Element | null): HTMLElement | null {
  for (let node = element as HTMLElement | null; node && node !== document.body; node = node.parentElement) {
    const style = getComputedStyle(node);
    const scrollsY = /(auto|scroll)/.test(style.overflowY) && node.scrollHeight > node.clientHeight;
    const scrollsX = /(auto|scroll)/.test(style.overflowX) && node.scrollWidth > node.clientWidth;
    if (scrollsY || scrollsX) return node;
  }
  return null;
}

function edgeStep(position: number, start: number, end: number): number {
  if (position < start + EDGE_PX) return -Math.ceil(MAX_SCROLL_STEP * (1 - (position - start) / EDGE_PX));
  if (position > end - EDGE_PX) return Math.ceil(MAX_SCROLL_STEP * (1 - (end - position) / EDGE_PX));
  return 0;
}

// Défilement automatique près des bords de la zone qui défile sous le doigt, tant que le doigt y reste.
function autoScroll() {
  if (!drag) return;
  const area = scrollableAncestor(drag.target);
  if (area) {
    const rect = area.getBoundingClientRect();
    const dy = edgeStep(drag.y, rect.top, rect.bottom);
    const dx = edgeStep(drag.x, rect.left, rect.right);
    if (dx || dy) {
      area.scrollBy(dx, dy);
      updateTarget();
    }
  }
  drag.frame = requestAnimationFrame(autoScroll);
}

function updateTarget() {
  if (!drag) return;
  const target = document.elementFromPoint(drag.x, drag.y);
  if (target !== drag.target) {
    if (drag.target) dispatch('dragleave', drag.target, drag, target);
    if (target) dispatch('dragenter', target, drag, drag.target);
    drag.target = target;
  }
  // `dragover` annulé = la cible accepte un dépôt (même règle que le navigateur).
  drag.accepted = target ? !dispatch('dragover', target, drag) : false;
}

function startDrag(source: HTMLElement, x: number, y: number) {
  const dataTransfer = new DataTransfer();
  const state: DragState = { source, dataTransfer, ghost: makeGhost(source), target: null, accepted: false, x, y, frame: 0 };
  drag = state;
  // `dragstart` annulé : le composant refuse (cours épinglé…).
  if (!dispatch('dragstart', source, state)) {
    cleanup();
    return;
  }
  navigator.vibrate?.(15);
  placeGhost(state);
  updateTarget();
  state.frame = requestAnimationFrame(autoScroll);
}

function cleanup() {
  if (!drag) return;
  cancelAnimationFrame(drag.frame);
  drag.ghost.remove();
  drag = null;
}

function finish(drop: boolean) {
  if (!drag) return;
  const state = drag;
  if (drop && state.target && state.accepted) dispatch('drop', state.target, state);
  else if (state.target) dispatch('dragleave', state.target, state);
  // La source a pu être retirée du DOM par le dépôt (cours déplacé) : dragend part alors du document.
  dispatch('dragend', state.source.isConnected ? state.source : document, state);
  cleanup();
}

function cancelPending() {
  if (pending) window.clearTimeout(pending.timer);
  pending = null;
}

function onTouchStart(event: TouchEvent) {
  if (event.touches.length !== 1 || drag) {
    cancelPending();
    return;
  }
  const source = draggableFrom(event.target);
  if (!source) return;
  const touch = event.touches[0];
  cancelPending();
  pending = {
    source, x: touch.clientX, y: touch.clientY,
    timer: window.setTimeout(() => {
      const press = pending;
      pending = null;
      if (press) startDrag(press.source, press.x, press.y);
    }, LONG_PRESS_MS),
  };
}

function onTouchMove(event: TouchEvent) {
  const touch = event.touches[0];
  if (pending && touch) {
    if (Math.hypot(touch.clientX - pending.x, touch.clientY - pending.y) > MOVE_TOLERANCE_PX) cancelPending();
    return;
  }
  if (!drag || !touch) return;
  event.preventDefault(); // pas de défilement de la page pendant le glisser
  drag.x = touch.clientX;
  drag.y = touch.clientY;
  placeGhost(drag);
  updateTarget();
}

function onTouchEnd(event: TouchEvent) {
  cancelPending();
  if (!drag) return;
  event.preventDefault(); // pas de clic simulé sur la cible au lâcher
  finish(event.type === 'touchend');
}

// Glisser-déposer natif au doigt (le navigateur le sait) : le pont s'efface.
function onNativeDragStart(event: DragEvent) {
  if (event.isTrusted) cancelPending();
}

export function installTouchDragBridge(): void {
  // Installé même sans `ontouchstart` : Firefox ne l'expose pas toujours alors qu'il émet bien des
  // événements tactiles (écran tactile, vue adaptative avec simulation tactile activée après le
  // chargement). Sans écran tactile, ces écouteurs ne reçoivent simplement rien.
  if (installed || typeof window === 'undefined' || typeof DataTransfer === 'undefined') return;
  installed = true;
  document.addEventListener('touchstart', onTouchStart, { passive: true });
  document.addEventListener('touchmove', onTouchMove, { passive: false });
  document.addEventListener('touchend', onTouchEnd, { passive: false });
  document.addEventListener('touchcancel', onTouchEnd, { passive: false });
  document.addEventListener('dragstart', onNativeDragStart, true);
  // Menu contextuel de l'appui long (Android) sur un élément qu'on va saisir.
  document.addEventListener('contextmenu', (event) => { if (pending || drag) event.preventDefault(); });
}
