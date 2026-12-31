<!--
  Message d'une cellule de liste en erreur (refus du serveur, list/useInlineEdit.ts ; architecture.md
  § 15.AX, « Refus du serveur ») : une infobulle sous la cellule, ouverte quand la souris est sur la
  cellule ou quand le focus est dedans, refermée par Échap (critère RGAA 10.13). Placée par Floating UI
  (useFloatingDropdown) et téléportée dans <body> : la cellule (overflow: hidden) la rognerait.

  Contrat avec la cellule : le composant est rendu DANS la cellule (<td>), qu'il prend pour ancre (son
  parent) ; la bulle porte role="tooltip" et l'identifiant `id`, auquel le champ de la cellule se
  réfère par aria-describedby — lu avec le champ même bulle fermée.
-->
<template>
  <span ref="markerRef" class="cell-error-anchor" aria-hidden="true"></span>
  <Teleport to="body">
    <div
      :id="id"
      ref="tipRef"
      role="tooltip"
      class="cell-error-tip"
      :class="{ 'cell-error-tip--open': isOpen }"
      :style="dropdownStyle"
    >
      <BaseIcon name="alert-triangle" />
      <span>{{ message }}</span>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import BaseIcon from '../BaseIcon.vue';
import { useFloatingDropdown } from '../../composables/useFloatingDropdown';

defineProps<{
  id: string;
  message: string;
}>();

const markerRef = ref<HTMLElement | null>(null);
const anchorRef = ref<HTMLElement | null>(null);
const tipRef = ref<HTMLElement | null>(null);

const hovered = ref(false);
const focused = ref(false);
// Échap ferme la bulle sans toucher au focus ; elle se rouvre au prochain survol ou focus.
const dismissed = ref(false);
const isOpen = computed(() => !dismissed.value && (hovered.value || focused.value));

const { dropdownStyle } = useFloatingDropdown(anchorRef, tipRef, isOpen, { placement: 'bottom-start', matchAnchorWidth: false });

function onEnter() { dismissed.value = false; hovered.value = true; }
function onLeave() { hovered.value = false; }
function onFocusIn() { dismissed.value = false; focused.value = true; }
function onFocusOut(event: FocusEvent) {
  if (!anchorRef.value?.contains(event.relatedTarget as Node | null)) focused.value = false;
}
function onDocumentKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && isOpen.value) dismissed.value = true;
}

const listeners: Array<[string, EventListener]> = [
  ['mouseenter', onEnter], ['mouseleave', onLeave], ['focusin', onFocusIn], ['focusout', onFocusOut as EventListener],
];

onMounted(() => {
  const anchor = markerRef.value?.parentElement ?? null;
  anchorRef.value = anchor;
  for (const [name, listener] of listeners) anchor?.addEventListener(name, listener);
  // Le focus est peut-être déjà dans la cellule (la saisie refusée vient d'y être faite).
  if (anchor?.contains(document.activeElement)) focused.value = true;
  document.addEventListener('keydown', onDocumentKeydown);
});

onUnmounted(() => {
  for (const [name, listener] of listeners) anchorRef.value?.removeEventListener(name, listener);
  document.removeEventListener('keydown', onDocumentKeydown);
});
</script>

<style scoped>
.cell-error-anchor {
  display: none;
}

/* Même langage que le message d'erreur d'un champ de la fiche (FormFieldCells.vue,
   .form-field-error) : icône et texte en couleur danger, sur une bulle. */
.cell-error-tip {
  visibility: hidden;
  opacity: 0;
  z-index: 9999;
  display: flex;
  align-items: flex-start;
  gap: 6px;
  max-width: 320px;
  padding: 8px 10px;
  background-color: var(--color-surface-raised);
  color: var(--color-danger);
  border: 1px solid var(--color-danger);
  border-radius: var(--radius-container);
  box-shadow: var(--shadow-lg);
  font-size: var(--text-xs);
  line-height: 1.5;
  white-space: normal;
  pointer-events: none;
  transition: opacity 0.15s ease, visibility 0.15s ease;
  --icon-size: 14px;
}

.cell-error-tip--open {
  visibility: visible;
  opacity: 1;
}
</style>
