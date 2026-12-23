<!--
  Bouton qui déroule une liste d'entrées — mécanique commune (bouton, menu flottant positionné par
  Floating UI, fermeture au clic extérieur), extraite de ReportPrintMenu.vue quand un second menu
  du même genre est apparu (« Importer / Exporter », voir architecture.md § 29). Le contenu
  du bouton (icône, libellé) et l'action de chaque entrée restent à l'appelant.
-->
<template>
  <div class="dropdown-menu-button" ref="containerRef">
    <!-- Bouton de menu (motif WAI-ARIA « menu button », RGAA 7.1) : il annonce le menu qu'il
         déroule et son état ; Entrée, Espace ou Flèche bas l'ouvrent sur la première entrée,
         Flèche haut sur la dernière. -->
    <BaseButton
      type="button"
      variant="secondary"
      :title="tooltip"
      :aria-label="$slots.default ? undefined : tooltip"
      :loading="loading"
      aria-haspopup="menu"
      :aria-expanded="isOpen ? 'true' : 'false'"
      :aria-controls="isOpen ? menuId : undefined"
      @click.stop="toggle"
      @keydown="onTriggerKeydown"
    >
      <template #icon><slot name="icon" /></template>
      <slot />
    </BaseButton>

    <Teleport to="body">
      <!-- Le menu est téléporté en fin de <body> : Tab ne l'atteindrait jamais. Le focus y est donc
           porté explicitement (entrées en tabindex="-1", parcourues aux flèches), puis rendu au
           bouton à la fermeture (voir onMenuKeydown). -->
      <div
        v-if="isOpen"
        :id="menuId"
        class="dropdown-menu-panel glass-morphism"
        :style="dropdownStyle"
        ref="dropdownRef"
        role="menu"
        @keydown="onMenuKeydown"
      >
        <template v-for="(group, groupIndex) in groups" :key="groupIndex">
          <!-- Section : les entrées consécutives de même `section` forment un groupe nommé par
               leur intitulé (role="group" + aria-labelledby), ex. « Imprimer » dans le menu
               « Actions » d'un formulaire. L'intitulé est posé avant la première entrée ; des
               entrées sans section restent dans un conteneur neutre (role="none"). -->
          <div
            class="dropdown-menu-group"
            :role="group.section ? 'group' : 'none'"
            :aria-labelledby="group.section ? `${menuId}-section-${groupIndex}` : undefined"
          >
            <div
              v-if="group.section"
              :id="`${menuId}-section-${groupIndex}`"
              role="presentation"
              class="dropdown-menu-section"
              :class="{ 'dropdown-menu-section--separated': group.entries[0].index > 0 }"
            >{{ group.section }}</div>
            <template v-for="{ item, index } in group.entries" :key="item.id">
              <div v-if="item.separated && index > 0" role="separator" class="dropdown-menu-separator"></div>
              <button
                type="button"
                role="menuitem"
                tabindex="-1"
                class="dropdown-menu-item"
                :class="{ 'dropdown-menu-item--danger': item.danger, 'dropdown-menu-item--separated': item.separated && index > 0 }"
                :disabled="item.disabled"
                :title="item.title"
                @click="choose(item)"
              >
                {{ item.label }}
              </button>
            </template>
          </div>
        </template>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onUnmounted, useId } from 'vue';
import BaseButton from './BaseButton.vue';
import { useFloatingDropdown } from '../composables/useFloatingDropdown';

export interface DropdownMenuItem {
  id: string;
  label: string;
  title?: string;
  disabled?: boolean;
  /** Intitulé de la section à laquelle appartient l'entrée (affiché une fois, voir le gabarit). */
  section?: string;
  /** Action destructrice (ex. « Supprimer » dans le menu « Actions » d'une fiche) : en rouge. */
  danger?: boolean;
  /** Trait de séparation au-dessus de l'entrée, sans intitulé de section. */
  separated?: boolean;
}

const props = defineProps<{
  items: DropdownMenuItem[];
  tooltip?: string;
  loading?: boolean;
}>();

const emit = defineEmits<{ (e: 'select', item: DropdownMenuItem): void }>();

const isOpen = ref(false);
const containerRef = ref<HTMLElement | null>(null);
const dropdownRef = ref<HTMLElement | null>(null);
const { dropdownStyle } = useFloatingDropdown(containerRef, dropdownRef, isOpen);
// Identifiant stable du menu, pour aria-controls (et les intitulés de section).
const menuId = useId();

/** Entrées regroupées par section consécutive (une section sans intitulé n'est pas un groupe). */
const groups = computed(() => {
  const result: { section?: string; entries: { item: DropdownMenuItem; index: number }[] }[] = [];
  props.items.forEach((item, index) => {
    const last = result[result.length - 1];
    if (last && last.section === item.section) last.entries.push({ item, index });
    else result.push({ section: item.section, entries: [{ item, index }] });
  });
  return result;
});

function triggerElement(): HTMLButtonElement | null {
  return containerRef.value?.querySelector('button') ?? null;
}

/** Entrées actives du menu ouvert, dans l'ordre d'affichage (les entrées désactivées sont sautées). */
function enabledItems(): HTMLButtonElement[] {
  return Array.from(dropdownRef.value?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]:not(:disabled)') ?? []);
}

function focusItem(position: 'first' | 'last' | number) {
  const entries = enabledItems();
  if (!entries.length) return;
  const index = position === 'first' ? 0 : position === 'last' ? entries.length - 1 : position;
  // preventScroll : le menu est en position fixe, ancré au bouton ; rien à faire défiler.
  entries[(index + entries.length) % entries.length].focus({ preventScroll: true });
}

async function open(focusOn: 'first' | 'last' = 'first') {
  isOpen.value = true;
  // nextTick : le menu (v-if) n'est monté qu'au rendu suivant.
  await nextTick();
  focusItem(focusOn);
}

/** Ferme le menu ; `restoreFocus` rend le focus au bouton (clavier, choix d'une entrée). */
function close(restoreFocus = false) {
  isOpen.value = false;
  if (restoreFocus) triggerElement()?.focus();
}

function toggle() {
  if (isOpen.value) close();
  else open('first');
}

function onTriggerKeydown(event: KeyboardEvent) {
  // Entrée et Espace passent par le clic natif du bouton (toggle).
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault();
    open(event.key === 'ArrowDown' ? 'first' : 'last');
  } else if (event.key === 'Escape' && isOpen.value) {
    event.preventDefault();
    close(true);
  }
}

function onMenuKeydown(event: KeyboardEvent) {
  const entries = enabledItems();
  const current = entries.indexOf(document.activeElement as HTMLButtonElement);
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
      event.preventDefault();
      focusItem('first');
      break;
    case 'End':
      event.preventDefault();
      focusItem('last');
      break;
    case 'Escape':
      event.preventDefault();
      event.stopPropagation(); // une modale parente ne doit pas se fermer avec le menu
      close(true);
      break;
    case 'Tab':
      // Le focus revient au bouton AVANT l'action par défaut de Tab : le navigateur poursuit
      // donc depuis le bouton (élément suivant, ou précédent avec Maj), et non depuis la fin du
      // <body> où vit le menu téléporté.
      close(true);
      break;
    // Entrée et Espace : clic natif de l'entrée (<button>), donc choose().
  }
}

function choose(item: DropdownMenuItem) {
  // Focus rendu au bouton avant d'émettre : si l'action ouvre une fenêtre, celle-ci prend ensuite
  // le focus elle-même.
  close(true);
  emit('select', item);
}

// Menu téléporté hors de containerRef (voir SearchableMultiSelect.vue::handleClickOutside, même
// raison) — capture (3e argument `true`) pour se fermer avant qu'un autre gestionnaire de clic ne
// s'exécute.
function handleClickOutside(event: MouseEvent) {
  const target = event.target as Node;
  if (!containerRef.value?.contains(target) && !dropdownRef.value?.contains(target)) {
    isOpen.value = false;
  }
}

onMounted(() => document.addEventListener('click', handleClickOutside, true));
onUnmounted(() => document.removeEventListener('click', handleClickOutside, true));
</script>

<style scoped>
.dropdown-menu-button {
  display: inline-flex;
}

.dropdown-menu-panel {
  position: fixed;
  z-index: 1000;
  min-width: 220px;
  max-width: 360px;
  border-radius: var(--radius-control);
  border: 1px solid var(--color-border);
  box-shadow: var(--shadow-md);
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  /* Fond explicite : la classe utilitaire "glass-morphism" est déclarée en CSS non scopé dans
     GenericForm.vue ; ce menu ne doit pas dépendre d'un fichier tiers pour son seul fond (voir
     l'historique de ReportPrintMenu.vue). */
  background-color: var(--color-surface);
}

.dropdown-menu-item {
  display: block;
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  border: none;
  background: transparent;
  border-radius: var(--radius-control, 4px);
  color: var(--color-text);
  /* Un <button> n'hérite pas de la police de la page (feuille de style du navigateur). */
  font-family: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.dropdown-menu-item:hover:not(:disabled),
.dropdown-menu-item:focus-visible {
  background-color: var(--color-hover);
}

/* Anneau de focus (main.css) rentré dans l'entrée : le panneau, serré, le rognerait sinon. */
.dropdown-menu-item:focus-visible {
  outline-offset: -2px;
}

.dropdown-menu-group {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.dropdown-menu-section {
  padding: 6px 10px 2px;
  font-size: var(--text-xs);
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  color: var(--color-text-muted);
}

.dropdown-menu-section--separated {
  margin-top: 4px;
  padding-top: 8px;
  border-top: 1px solid var(--color-border);
}

.dropdown-menu-item--danger {
  color: var(--color-danger);
}

.dropdown-menu-item--danger:hover:not(:disabled),
.dropdown-menu-item--danger:focus-visible {
  background-color: var(--color-danger-bg);
}

/* Trait de séparation (role="separator") posé au-dessus d'une entrée `separated`. */
.dropdown-menu-separator {
  margin-top: 2px;
  border-top: 1px solid var(--color-border);
}

.dropdown-menu-item--separated {
  border-radius: 0 0 var(--radius-control, 4px) var(--radius-control, 4px);
}

.dropdown-menu-item:disabled {
  color: var(--color-text-secondary);
  cursor: default;
}
</style>
