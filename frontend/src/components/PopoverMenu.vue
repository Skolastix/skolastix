<!--
  Bouton qui ouvre un menu au contenu libre (menus « Aide » et du compte de la barre du haut,
  sélecteur de base du menu latéral — voir specs/spec.md, « Barre du haut »). Pendant riche de
  DropdownMenuButton.vue, qui ne sait afficher qu'une liste de libellés : ici l'appelant fournit le
  contenu (icônes, sous-titres, boutons radio, sous-menu), ce composant en garde la mécanique.

  - Panneau téléporté en fin de <body>, positionné par Floating UI (useFloatingDropdown), au-dessus
    du tiroir du menu sur téléphone ; pleine largeur sous 640 px (CSS ci-dessous).
  - Motif WAI-ARIA « menu button » : Entrée, Espace ou Flèche bas ouvrent sur la première entrée,
    Flèche haut sur la dernière ; flèches, Début et Fin parcourent les entrées (`role="menuitem"`,
    `menuitemradio` ou `menuitemcheckbox`) ; Échap ferme et rend le focus au bouton ; Tab ferme.
  - Clic extérieur : ferme. Un panneau rattaché (sous-menu) se déclare avec
    `data-popover-owner="<ownerId>"` (fourni au contenu) pour compter comme intérieur.
  - Classes communes des entrées (`popover-menu-item`, `-section`, `-separator`…) : style non scopé
    en bas de fichier, partagé par tous les menus.
-->
<template>
  <div class="popover-menu" ref="containerRef">
    <button
      type="button"
      :class="triggerClass"
      :title="label"
      :aria-label="label"
      aria-haspopup="menu"
      :aria-expanded="isOpen ? 'true' : 'false'"
      :aria-controls="isOpen ? menuId : undefined"
      :disabled="disabled"
      @click.stop="toggle"
      @keydown="onTriggerKeydown"
    >
      <slot name="trigger" :open="isOpen" />
    </button>

    <Teleport to="body">
      <div
        v-if="isOpen"
        :id="menuId"
        ref="panelRef"
        class="popover-menu-panel"
        :class="panelClass"
        :style="dropdownStyle"
        role="menu"
        :aria-label="label"
        :data-popover-owner="menuId"
        @keydown="onPanelKeydown"
      >
        <slot :close="close" :owner-id="menuId" />
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref, useId } from 'vue';
import type { Placement } from '@floating-ui/dom';
import { useFloatingDropdown } from '../composables/useFloatingDropdown';

const props = withDefaults(defineProps<{
  /** Nom du menu : infobulle et nom accessible du bouton, nom du panneau. */
  label: string;
  triggerClass?: string | Record<string, boolean> | (string | Record<string, boolean>)[];
  panelClass?: string;
  placement?: Placement;
  disabled?: boolean;
  /** Élément du panneau à focaliser à l'ouverture (ex. un champ de recherche), avant les entrées. */
  initialFocus?: string;
}>(), { placement: 'bottom-end' });

const emit = defineEmits<{ (e: 'open'): void; (e: 'close'): void }>();

const ITEM_SELECTOR = '[role="menuitem"]:not([disabled]), [role="menuitemradio"]:not([disabled]), [role="menuitemcheckbox"]:not([disabled])';

const isOpen = ref(false);
const containerRef = ref<HTMLElement | null>(null);
const panelRef = ref<HTMLElement | null>(null);
const menuId = useId();
const { dropdownStyle } = useFloatingDropdown(containerRef, panelRef, isOpen, {
  placement: props.placement, matchAnchorWidth: false, fitViewportHeight: true,
});

function trigger(): HTMLButtonElement | null {
  return containerRef.value?.querySelector('button') ?? null;
}

/** Entrées parcourues aux flèches : celles qui sont affichées (une règle CSS peut en masquer). */
function items(): HTMLElement[] {
  return Array.from(panelRef.value?.querySelectorAll<HTMLElement>(ITEM_SELECTOR) ?? [])
    .filter((item) => (typeof item.checkVisibility === 'function' ? item.checkVisibility() : true));
}

function focusItem(position: 'first' | 'last' | number) {
  const entries = items();
  if (!entries.length) return;
  const index = position === 'first' ? 0 : position === 'last' ? entries.length - 1 : position;
  entries[(index + entries.length) % entries.length].focus({ preventScroll: true });
}

async function open(focusOn: 'first' | 'last' = 'first') {
  isOpen.value = true;
  emit('open');
  await nextTick();
  const preferred = props.initialFocus ? panelRef.value?.querySelector<HTMLElement>(props.initialFocus) : null;
  if (preferred) preferred.focus({ preventScroll: true });
  else focusItem(focusOn);
}

/** Ferme le menu ; `restoreFocus` rend le focus au bouton (clavier, choix d'une entrée). */
function close(restoreFocus = false) {
  if (!isOpen.value) return;
  isOpen.value = false;
  emit('close');
  if (restoreFocus) trigger()?.focus();
}

function toggle() {
  if (isOpen.value) close();
  else open('first');
}

function onTriggerKeydown(event: KeyboardEvent) {
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault();
    open(event.key === 'ArrowDown' ? 'first' : 'last');
  } else if (event.key === 'Escape' && isOpen.value) {
    event.preventDefault();
    close(true);
  }
}

function onPanelKeydown(event: KeyboardEvent) {
  if (event.defaultPrevented) return; // déjà traité par le contenu (sous-menu, champ de recherche)
  const entries = items();
  const current = entries.indexOf(document.activeElement as HTMLElement);
  switch (event.key) {
    case 'ArrowDown':
      event.preventDefault();
      focusItem(current + 1);
      break;
    case 'ArrowUp':
      event.preventDefault();
      focusItem(current < 0 ? 'last' : current - 1);
      break;
    case 'Home':
      if (current < 0) return; // dans un champ de saisie, Début garde son sens
      event.preventDefault();
      focusItem('first');
      break;
    case 'End':
      if (current < 0) return;
      event.preventDefault();
      focusItem('last');
      break;
    case 'Escape':
      event.preventDefault();
      event.stopPropagation();
      close(true);
      break;
    case 'Tab':
      close(true);
      break;
  }
}

function onDocumentClick(event: MouseEvent) {
  if (!isOpen.value) return;
  const target = event.target as Element | null;
  if (!target) return;
  if (containerRef.value?.contains(target)) return;
  if (target.closest?.(`[data-popover-owner="${menuId}"]`)) return;
  close();
}

onMounted(() => document.addEventListener('click', onDocumentClick, true));
onUnmounted(() => document.removeEventListener('click', onDocumentClick, true));

defineExpose({ open, close, isOpen, panelRef });
</script>

<style>
/* Non scopé : panneau téléporté, et classes d'entrées partagées par tous les menus de ce type. */
.popover-menu { display: inline-flex; min-width: 0; }

.popover-menu-panel {
  position: fixed;
  z-index: 1300; /* au-dessus du tiroir du menu (1200) */
  min-width: 220px;
  max-width: min(380px, calc(100vw - 16px));
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 4px;
  overflow-y: auto;
  background: var(--color-surface-raised);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  box-shadow: var(--shadow-lg);
  color: var(--color-text);
  font-size: var(--text-sm);
}

/* Téléphone : pleine largeur, sous la barre du haut (règle du composant partagé, pas de l'écran). */
@media (max-width: 639px) {
  .popover-menu-panel { left: 6px !important; right: 6px; width: auto !important; max-width: none; }
}

.popover-menu-item {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  min-height: var(--target-min);
  padding: 7px 10px;
  border: none;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--color-text);
  font: inherit;
  text-align: left;
  text-decoration: none;
  cursor: pointer;
  --icon-size: 15px;
}
.popover-menu-item:hover, .popover-menu-item:focus-visible { background: var(--color-hover); }
.popover-menu-item:focus-visible { outline-offset: -2px; }
.popover-menu-item > .base-icon { color: var(--color-text-secondary); flex-shrink: 0; }
.popover-menu-item-text { display: flex; flex-direction: column; min-width: 0; line-height: 1.3; }
.popover-menu-item-text small { color: var(--color-text-muted); font-size: var(--text-xs); }
.popover-menu-item-end { margin-left: auto; display: inline-flex; align-items: center; gap: 4px; color: var(--color-text-muted); font-size: var(--text-xs); }
.popover-menu-item-end .base-icon { --icon-size: 13px; }
.popover-menu-item[aria-checked="true"] { font-weight: 600; }

.popover-menu-separator { border-top: 1px solid var(--color-border); margin: 3px 0; }
.popover-menu-section {
  padding: 7px 10px 3px;
  font-size: var(--text-xs);
  font-weight: 600;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--color-text-muted);
}
.popover-menu-note {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 7px 10px 5px;
  color: var(--color-text-muted);
  font-size: var(--text-xs);
  line-height: 1.4;
  --icon-size: 14px;
}
</style>
