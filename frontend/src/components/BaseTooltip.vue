<!--
  Aide « ? » d'un champ (RGAA 10.13, contenus additionnels au survol ou au focus) : un vrai bouton,
  atteignable au clavier et au doigt, qui ouvre la bulle au survol, au focus et au clic ; Échap la
  referme sans déplacer ni le focus ni la souris, et la souris peut passer sur la bulle sans qu'elle
  disparaisse.

  Contrat avec le champ : la bulle porte role="tooltip" et un identifiant stable — celui de la prop
  `id` si le parent la fournit, sinon un identifiant généré, exposé par `tooltipId` (defineExpose).
  Le champ s'y réfère par aria-describedby : le lecteur d'écran lit l'aide avec le libellé, même
  bulle fermée (une référence aria-describedby lit aussi un contenu masqué).
-->
<template>
  <span
    class="help-tip"
    @click.stop
    @mouseenter="onPointerEnter"
    @mouseleave="onPointerLeave"
  >
    <button
      ref="triggerRef"
      type="button"
      class="help-tip-trigger"
      :aria-label="accessibleName"
      :aria-describedby="tooltipId"
      @click="onClick"
      @focus="onFocus"
      @blur="onBlur"
      @keydown.esc="onEscape"
    >
      <BaseIcon name="help-circle" />
    </button>
    <span
      :id="tooltipId"
      ref="tipRef"
      role="tooltip"
      class="help-tip-bubble"
      :class="{ 'help-tip-bubble--open': isOpen }"
      v-html="htmlContent"
    ></span>
  </span>
</template>

<script setup lang="ts">
import { ref, computed, watch, nextTick, onUnmounted, useId } from 'vue';
import { $gettext } from '../i18n';
import BaseIcon from './BaseIcon.vue';

const props = defineProps<{
  htmlContent: string;
  /** Libellé du champ aidé : complète le nom du bouton (« Aide : Pondération »). */
  label?: string;
  /** Identifiant de la bulle, pour l'aria-describedby du champ (généré à défaut). */
  id?: string;
}>();

const generatedId = useId();
const tooltipId = computed(() => props.id || `${generatedId}-help`);
defineExpose({ tooltipId });

const accessibleName = computed(() =>
  props.label ? $gettext('Aide : %{label}', { label: props.label }) : $gettext('Aide'),
);

const triggerRef = ref<HTMLButtonElement | null>(null);
const tipRef = ref<HTMLElement | null>(null);

// Trois raisons d'ouvrir, cumulables : la bulle reste ouverte tant qu'il en reste une.
const hovered = ref(false);
const focused = ref(false);
const pinned = ref(false); // ouverte au clic (ou au toucher), jusqu'au clic suivant ou Échap
// Échap ferme la bulle même si la souris ou le focus restent dessus (critère 10.13) ; elle se
// rouvrira au prochain survol, focus ou clic.
const dismissed = ref(false);
const isOpen = computed(() => !dismissed.value && (hovered.value || focused.value || pinned.value));

// Délai de fermeture au départ de la souris : le temps de franchir l'écart entre le bouton et la
// bulle, que l'on peut survoler pour la lire ou y sélectionner du texte.
const HIDE_DELAY_MS = 150;
let hideTimer: ReturnType<typeof setTimeout> | null = null;

function cancelHide() {
  if (hideTimer) clearTimeout(hideTimer);
  hideTimer = null;
}

function onPointerEnter() {
  cancelHide();
  if (!hovered.value) dismissed.value = false;
  hovered.value = true;
}

function onPointerLeave() {
  cancelHide();
  hideTimer = setTimeout(() => { hovered.value = false; }, HIDE_DELAY_MS);
}

function onFocus() {
  dismissed.value = false;
  focused.value = true;
}

function onBlur() {
  focused.value = false;
  pinned.value = false;
}

function onClick() {
  if (dismissed.value) {
    dismissed.value = false;
    pinned.value = true;
  } else {
    pinned.value = !pinned.value;
  }
}

function onEscape(event: KeyboardEvent) {
  if (!isOpen.value) return;
  // La touche ne remonte pas plus haut : une modale parente ne doit pas se fermer avec l'aide.
  event.stopPropagation();
  dismiss();
}

function dismiss() {
  dismissed.value = true;
  pinned.value = false;
}

// Échap doit fermer la bulle aussi quand elle est ouverte au seul survol (focus ailleurs).
function onDocumentKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && isOpen.value && !focused.value) dismiss();
}

/** Place la bulle (position fixe) au-dessus du bouton, ou en dessous faute de place. */
function position() {
  const trigger = triggerRef.value;
  const tip = tipRef.value;
  if (!trigger || !tip) return;
  const r = trigger.getBoundingClientRect();
  Object.assign(tip.style, {
    left: Math.max(8, Math.min(r.left, window.innerWidth - 258)) + 'px',
    top: (r.top > tip.offsetHeight + 8 ? r.top - tip.offsetHeight - 8 : r.bottom + 8) + 'px',
  });
}

watch(isOpen, async (open) => {
  if (open) {
    await nextTick();
    position();
    document.addEventListener('keydown', onDocumentKeydown);
  } else {
    document.removeEventListener('keydown', onDocumentKeydown);
  }
});

onUnmounted(() => {
  cancelHide();
  document.removeEventListener('keydown', onDocumentKeydown);
});
</script>

<style scoped>
.help-tip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  margin-left: 4px;
}

/* Icône en texte secondaire (la teinte propre à l'ancienne aide, étrangère à la charte, est
   abandonnée) ; accent au survol et au focus. L'anneau de focus est celui de main.css. */
.help-tip-trigger {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 2px;
  border: none;
  border-radius: 50%;
  background: transparent;
  color: var(--color-text-secondary);
  cursor: help;
  --icon-size: 16px;
  transition: color var(--transition-fast), background-color var(--transition-fast);
}

.help-tip-trigger:hover,
.help-tip-trigger:focus-visible {
  color: var(--color-accent);
  background: var(--color-accent-subtle);
}

.help-tip-bubble {
  visibility: hidden;
  opacity: 0;
  position: fixed;
  top: 0;
  left: 0;
  z-index: 9999;
  width: 250px;
  padding: 10px 12px;
  background-color: var(--color-surface-raised);
  color: var(--color-text);
  text-align: left;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  box-shadow: var(--shadow-lg);
  font-size: var(--text-xs);
  font-weight: normal;
  line-height: 1.5;
  white-space: normal;
  /* Bulle fermée : ne capte pas la souris. Ouverte, elle reste survolable (critère 10.13). */
  pointer-events: none;
  transition: opacity 0.2s ease, visibility 0.2s ease;
}

.help-tip-bubble--open {
  visibility: visible;
  opacity: 1;
  pointer-events: auto;
}

/* Mise en forme du Markdown rendu dans la bulle (v-html : hors portée du style scopé). */
.help-tip-bubble :deep(strong) {
  font-weight: bold;
  color: var(--color-text);
}

.help-tip-bubble :deep(em) {
  font-style: italic;
}

.help-tip-bubble :deep(code) {
  background-color: var(--color-bg-muted);
  color: var(--color-accent);
  padding: 2px 4px;
  border-radius: var(--radius-control);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.help-tip-bubble :deep(ul) {
  margin: 6px 0 0 0;
  padding-left: 16px;
  list-style-type: disc;
}

.help-tip-bubble :deep(li) {
  margin-bottom: 4px;
}
</style>
