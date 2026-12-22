<!--
  Bouton qui déroule une liste d'entrées — mécanique commune (bouton, menu flottant positionné par
  Floating UI, fermeture au clic extérieur), extraite de ReportPrintMenu.vue quand un second menu
  du même genre est apparu (« Données » : export et import, voir architecture.md § 29). Le contenu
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
        <button
          v-for="item in items"
          :key="item.id"
          type="button"
          role="menuitem"
          class="dropdown-menu-item"
          :disabled="item.disabled"
          :title="item.title"
          @click="choose(item)"
        >
          {{ item.label }}
        </button>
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
  border-radius: var(--radius-md);
  border: 1px solid var(--border-color);
  box-shadow: var(--shadow-md);
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  /* Fond explicite : la classe utilitaire "glass-morphism" est déclarée en CSS non scopé dans
     GenericForm.vue ; ce menu ne doit pas dépendre d'un fichier tiers pour son seul fond (voir
     l'historique de ReportPrintMenu.vue). */
  background-color: var(--bg-card);
}

.dropdown-menu-item {
  display: block;
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  border: none;
  background: transparent;
  border-radius: var(--radius-sm, 4px);
  color: var(--text-primary);
  /* Un <button> n'hérite pas de la police de la page (feuille de style du navigateur). */
  font-family: inherit;
  font-size: 13px;
  cursor: pointer;
}

.dropdown-menu-item:hover:not(:disabled) {
  background-color: var(--bg-hover, rgba(0, 0, 0, 0.05));
}

.dropdown-menu-item:disabled {
  color: var(--text-secondary);
  cursor: default;
}
</style>
