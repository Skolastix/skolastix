<!--
  Choix d'une couleur d'enregistrement (classe, matière…) : palette de 30 teintes nommées
  (utils/recordColors.ts) et saisie libre d'un code hexadécimal. Utilisable entièrement au clavier
  (RGAA 7.1 et 7.3, audit § 3.8) :
  - le déclencheur est un bouton qui montre la pastille ET le nom de la couleur (« Bleu ») et
    annonce le panneau qu'il ouvre (aria-haspopup="dialog", aria-expanded) ;
  - à l'ouverture, le focus va sur la pastille choisie (sinon la première) ; la grille de six
    colonnes se parcourt aux flèches (tabindex itinérant : une seule pastille dans l'ordre de
    tabulation), Début/Fin vont à la première/dernière, Entrée ou Espace choisit ;
  - Échap referme et rend le focus au bouton ; Tab circule dans le panneau.
  Lecture seule : prop `disabled` (bouton désactivé). L'ancienne façon du parent (classe
  `readonly-swatch`, pointer-events: none) bloque toujours la souris, mais pas le clavier.
-->
<template>
  <button
    ref="triggerRef"
    type="button"
    class="swatch-trigger"
    aria-haspopup="dialog"
    :aria-expanded="isOpen ? 'true' : 'false'"
    :aria-controls="isOpen ? panelId : undefined"
    :id="inputId"
    :aria-label="labelId ? undefined : triggerLabel"
    :aria-labelledby="labelId ? `${labelId} ${triggerValueId}` : undefined"
    :aria-describedby="describedBy"
    :disabled="disabled"
    @click="togglePicker"
  >
    <span :id="triggerValueId" class="sr-only">{{ triggerLabel }}</span>
    <span
      class="swatch-dot"
      :class="{ 'swatch-dot--empty': !localValue }"
      :style="localValue ? { backgroundColor: localValue } : {}"
      aria-hidden="true"
    >
      <BaseIcon v-if="!localValue" name="ban" class="swatch-empty-icon" />
    </span>
    <span class="swatch-trigger-name">{{ localValue ? currentName : $gettext('Aucune couleur') }}</span>
    <BaseIcon name="chevron-down" class="swatch-trigger-chevron" />
  </button>

  <!-- Palette téléportée au niveau <body> pour éviter tout problème d'overflow ; l'overlay
       transparent capte le clic extérieur. -->
  <Teleport to="body">
    <div
      v-if="isOpen"
      class="swatch-overlay"
      @mousedown.self="closePicker(true)"
    >
      <div
        :id="panelId"
        ref="panelRef"
        class="swatch-panel"
        role="dialog"
        :aria-label="$gettext('Choisir une couleur')"
        :style="dropdownStyle"
        @keydown="onPanelKeydown"
      >
        <!-- Grille de 30 couleurs nommées -->
        <div class="swatch-grid" role="group" :aria-label="$gettext('Palette')" @keydown="onGridKeydown">
          <button
            v-for="(color, index) in colorPalette"
            :key="color"
            :ref="(el) => { swatchRefs[index] = el as HTMLButtonElement | null; }"
            type="button"
            class="swatch-btn"
            :class="{ active: isCurrent(color) }"
            :style="{ backgroundColor: color }"
            :title="names[color]"
            :aria-label="names[color]"
            :aria-pressed="isCurrent(color) ? 'true' : 'false'"
            :tabindex="index === activeIndex ? 0 : -1"
            @click="selectColor(color)"
            @focus="activeIndex = index"
          ></button>
        </div>
        <!-- Saisie libre du code hex, libellée et contrôlée (une saisie invalide n'est pas émise) -->
        <div class="swatch-hex">
          <label class="hex-label" :for="hexInputId">{{ $gettext('Code hexadécimal') }}</label>
          <div class="swatch-hex-row">
            <input
              :id="hexInputId"
              v-model="hexDraft"
              type="text"
              class="hex-input"
              placeholder="#RRGGBB"
              maxlength="7"
              spellcheck="false"
              autocomplete="off"
              :aria-invalid="hexError ? 'true' : undefined"
              :aria-describedby="hexError ? hexErrorId : undefined"
              @input="hexError = false"
              @change="applyHex"
              @keydown.enter.prevent="applyHex"
            />
            <div class="hex-preview" :style="{ backgroundColor: localValue || 'transparent' }" aria-hidden="true"></div>
          </div>
          <p v-if="hexError" :id="hexErrorId" class="hex-error">
            {{ $gettext('Code invalide : six chiffres hexadécimaux attendus, par exemple 3B82F6.') }}
          </p>
        </div>
        <!-- Bouton Effacer -->
        <button type="button" class="swatch-clear-btn" @click="clearColor">
          <BaseIcon name="ban" /> {{ $gettext('Effacer la couleur') }}
        </button>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, computed, watch, nextTick, onUnmounted, useId } from 'vue';
import { $gettext } from '../i18n';
import { RECORD_COLOR_PALETTE, HEX_COLOR_PATTERN, colorName, normalizeHexColor, recordColorNames } from '../utils/recordColors';
import { useFloatingDropdown } from '../composables/useFloatingDropdown';
import BaseIcon from './BaseIcon.vue';

const props = defineProps<{
  modelValue: string;
  /** Lecture seule : le bouton est désactivé et le panneau ne s'ouvre pas. */
  disabled?: boolean;
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31) : dans un
  // formulaire, le bouton est nommé par le libellé du champ suivi de la couleur
  // (« Couleur, Couleur : Bleu »).
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
}>();
const triggerValueId = `csp-${useId()}`;

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void;
  (e: 'change', value: string): void;
}>();

/** Largeur de la grille (voir .swatch-grid) : Flèche haut/bas sautent d'une ligne. */
const GRID_COLUMNS = 6;

const colorPalette = RECORD_COLOR_PALETTE;
const names = computed(() => recordColorNames());

const localValue = ref(props.modelValue || '');
const isOpen = ref(false);
const triggerRef = ref<HTMLButtonElement | null>(null);
const panelRef = ref<HTMLElement | null>(null);
// Tableau simple (non réactif) : rempli par les refs de fonction du gabarit à chaque rendu.
const swatchRefs: (HTMLButtonElement | null)[] = [];
/** Pastille qui porte le tabindex="0" de la grille (tabindex itinérant). */
const activeIndex = ref(0);

const baseId = useId();
const panelId = `${baseId}-panel`;
const hexInputId = `${baseId}-hex`;
const hexErrorId = `${baseId}-hex-error`;
const hexDraft = ref('');
const hexError = ref(false);

// Positionnement par Floating UI, comme les autres menus (sous le bouton, retourné au-dessus
// faute de place) ; le panneau garde sa propre largeur.
const { dropdownStyle } = useFloatingDropdown(triggerRef, panelRef, isOpen, { matchAnchorWidth: false });

const currentName = computed(() => colorName(localValue.value));
const triggerLabel = computed(() =>
  localValue.value ? $gettext('Couleur : %{name}', { name: currentName.value }) : $gettext('Aucune couleur'),
);

// Sync prop → local
watch(() => props.modelValue, (v) => {
  localValue.value = v || '';
});

function isCurrent(color: string): boolean {
  return localValue.value.toUpperCase() === color;
}

function focusSwatch(index: number) {
  activeIndex.value = index;
  swatchRefs[index]?.focus({ preventScroll: true });
}

async function openPicker() {
  if (props.disabled) return;
  const selected = colorPalette.findIndex(isCurrent);
  activeIndex.value = selected >= 0 ? selected : 0;
  hexDraft.value = localValue.value ? normalizeHexColor(localValue.value) : '';
  hexError.value = false;
  isOpen.value = true;
  await nextTick();
  focusSwatch(activeIndex.value);
}

function togglePicker() {
  if (isOpen.value) closePicker(true);
  else openPicker();
}

/** Ferme le panneau ; `restoreFocus` rend le focus au bouton déclencheur. */
function closePicker(restoreFocus = false) {
  isOpen.value = false;
  if (restoreFocus) triggerRef.value?.focus();
}

function clearColor() {
  localValue.value = '';
  emit('update:modelValue', '');
  emit('change', '');
  closePicker(true);
}

function selectColor(color: string) {
  localValue.value = color;
  emit('update:modelValue', color);
  emit('change', color);
  closePicker(true);
}

/** Valide la saisie libre : émise seulement si elle forme un code « #RRGGBB ». */
function applyHex() {
  const value = hexDraft.value.trim();
  if (!HEX_COLOR_PATTERN.test(value)) {
    hexError.value = true;
    return;
  }
  const color = normalizeHexColor(value);
  if (color === localValue.value.toUpperCase()) return;
  selectColor(color);
}

function onGridKeydown(event: KeyboardEvent) {
  const last = colorPalette.length - 1;
  const current = activeIndex.value;
  let next: number | null = null;
  switch (event.key) {
    case 'ArrowRight': next = current === last ? 0 : current + 1; break;
    case 'ArrowLeft': next = current === 0 ? last : current - 1; break;
    case 'ArrowDown': next = Math.min(last, current + GRID_COLUMNS); break;
    case 'ArrowUp': next = Math.max(0, current - GRID_COLUMNS); break;
    case 'Home': next = 0; break;
    case 'End': next = last; break;
    // Entrée et Espace : clic natif de la pastille (<button>), donc selectColor().
  }
  if (next === null) return;
  event.preventDefault();
  focusSwatch(next);
}

/** Tab circule dans le panneau : téléporté en fin de <body>, il serait sinon quitté vers la barre
 *  d'adresse, l'overlay masquant toujours le reste de la page. */
function onPanelKeydown(event: KeyboardEvent) {
  if (event.key !== 'Tab' || !panelRef.value) return;
  const focusables = Array.from(
    panelRef.value.querySelectorAll<HTMLElement>('button:not([disabled]):not([tabindex="-1"]), input'),
  );
  if (!focusables.length) return;
  const first = focusables[0];
  const lastElement = focusables[focusables.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    lastElement.focus();
  } else if (!event.shiftKey && document.activeElement === lastElement) {
    event.preventDefault();
    first.focus();
  }
}

// Fermer sur Escape (écouteur global : le focus peut être sur le fond du panneau après un clic)
function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && isOpen.value) {
    e.stopPropagation(); // une modale parente ne doit pas se fermer avec la palette
    closePicker(true);
  }
}

// Écouteur posé le temps de l'ouverture seulement (un sélecteur par ligne dans une liste), en
// capture : la palette se ferme avant qu'une modale parente ne traite la même touche.
watch(isOpen, (open) => {
  if (open) document.addEventListener('keydown', onKeydown, true);
  else document.removeEventListener('keydown', onKeydown, true);
});
onUnmounted(() => document.removeEventListener('keydown', onKeydown, true));
</script>

<style scoped>
/* Déclencheur : pastille + nom de la couleur + chevron, à la manière d'une liste déroulante. */
.swatch-trigger {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  max-width: 100%;
  /* Même hauteur qu'un many2one fermé (champ .form-input : 36 px) ; dans une cellule de liste,
     GenericListRow.vue la ramène à celle du many2one en ligne (28 px). */
  min-height: 36px;
  padding: 0 10px 0 8px;
  border: 1px solid var(--color-border-control);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  color: var(--color-text);
  font-family: inherit;
  font-size: var(--text-md);
  cursor: pointer;
  transition: background-color var(--transition-fast), border-color var(--transition-fast);
}

.swatch-trigger:hover:not(:disabled) {
  background: var(--color-hover);
}

.swatch-trigger:disabled {
  cursor: default;
  opacity: 0.6;
}

.swatch-dot {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  border: 1px solid color-mix(in srgb, var(--color-text) 20%, transparent);
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.swatch-dot--empty {
  background-color: var(--color-surface);
  border: 1px dashed var(--color-border-control);
  color: var(--color-text-muted);
}

.swatch-trigger-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.swatch-trigger-chevron {
  --icon-size: 14px;
  color: var(--color-text-muted);
}

.swatch-empty-icon {
  --icon-size: 12px;
  user-select: none;
}

/* Overlay transparent qui capte le clic extérieur */
.swatch-overlay {
  position: fixed;
  inset: 0;
  z-index: 9998;
}

/* Panneau de la palette */
.swatch-panel {
  z-index: 9999;
  background: var(--color-surface-raised);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  padding: 12px;
  box-shadow: var(--shadow-lg);
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: 220px;
  animation: fadeIn 0.1s ease;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(-4px); }
  to   { opacity: 1; transform: translateY(0); }
}

.swatch-grid {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 6px;
}

.swatch-btn {
  width: var(--target-min);
  height: var(--target-min);
  border-radius: 50%;
  border: 1px solid color-mix(in srgb, var(--color-text) 15%, transparent);
  cursor: pointer;
  padding: 0;
  transition: transform var(--transition-fast);
}

.swatch-btn:hover {
  transform: scale(1.12);
}

.swatch-btn.active {
  box-shadow: 0 0 0 2px var(--color-surface-raised), 0 0 0 4px var(--color-text);
}

.swatch-hex {
  display: flex;
  flex-direction: column;
  gap: 4px;
  border-top: 1px solid var(--color-border);
  padding-top: 10px;
}

.hex-label {
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  font-weight: 500;
}

.swatch-hex-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.hex-error {
  margin: 0;
  color: var(--color-danger);
  font-size: var(--text-xs);
  line-height: 1.4;
}

.hex-input {
  flex: 1;
  min-width: 0;
  background: var(--color-surface);
  border: 1px solid var(--color-border-control);
  border-radius: var(--radius-control);
  padding: 4px 8px;
  color: var(--color-text);
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  text-transform: uppercase;
}

.hex-input[aria-invalid="true"] {
  border-color: var(--color-danger);
}

.hex-input:focus {
  border-color: var(--color-focus-ring);
  outline: 2px solid var(--color-focus-ring);
  outline-offset: 1px;
}

.hex-preview {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  border: 1px solid color-mix(in srgb, var(--color-text) 15%, transparent);
  flex-shrink: 0;
}

.swatch-clear-btn {
  width: 100%;
  min-height: 32px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  background: var(--color-surface);
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  font-weight: 500;
  font-family: var(--font-sans);
  padding: 4px 8px;
  cursor: pointer;
  transition: background-color var(--transition-fast), color var(--transition-fast);
  --icon-size: 14px;
}

.swatch-clear-btn:hover {
  background: var(--color-danger-bg);
  border-color: var(--color-danger-border);
  color: var(--color-danger);
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
</style>
