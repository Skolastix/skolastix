<!--
  Bouton qui déroule une liste d'entrées — mécanique commune (bouton, menu flottant positionné par
  Floating UI, fermeture au clic extérieur), extraite de ReportPrintMenu.vue quand un second menu
  du même genre est apparu (« Importer / Exporter », voir architecture.md § 29). Le contenu
  du bouton (icône, libellé) et l'action de chaque entrée restent à l'appelant.
-->
<template>
  <div class="dropdown-menu-button" ref="containerRef">
    <BaseButton type="button" variant="secondary" :title="tooltip" :loading="loading" @click.stop="isOpen = !isOpen">
      <template #icon><slot name="icon" /></template>
      <slot />
    </BaseButton>

    <Teleport to="body">
      <div v-if="isOpen" class="dropdown-menu-panel glass-morphism" :style="dropdownStyle" ref="dropdownRef" role="menu">
        <template v-for="(item, index) in items" :key="item.id">
          <!-- Intitulé de section : posé avant la première entrée de chaque section (entrées
               consécutives de même `section`), ex. « Imprimer » dans le menu « Actions » d'un
               formulaire. -->
          <div
            v-if="item.section && item.section !== items[index - 1]?.section"
            class="dropdown-menu-section"
            :class="{ 'dropdown-menu-section--separated': index > 0 }"
          >{{ item.section }}</div>
          <button
            type="button"
            role="menuitem"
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
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue';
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

defineProps<{
  items: DropdownMenuItem[];
  tooltip?: string;
  loading?: boolean;
}>();

const emit = defineEmits<{ (e: 'select', item: DropdownMenuItem): void }>();

const isOpen = ref(false);
const containerRef = ref<HTMLElement | null>(null);
const dropdownRef = ref<HTMLElement | null>(null);
const { dropdownStyle } = useFloatingDropdown(containerRef, dropdownRef, isOpen);

function choose(item: DropdownMenuItem) {
  isOpen.value = false;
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

.dropdown-menu-item:hover:not(:disabled) {
  background-color: var(--color-hover);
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

.dropdown-menu-item--danger:hover:not(:disabled) {
  background-color: var(--color-danger-bg);
}

.dropdown-menu-item--separated {
  margin-top: 4px;
  border-top: 1px solid var(--color-border);
  border-radius: 0 0 var(--radius-control, 4px) var(--radius-control, 4px);
}

.dropdown-menu-item:disabled {
  color: var(--color-text-secondary);
  cursor: default;
}
</style>
