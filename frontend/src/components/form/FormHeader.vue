<template>
  <!-- En-tête de la fiche (voir architecture.md § 15.AH) : titre à gauche ; à droite, quand les
       actions sont en haut (cas général — l'assistant, lui, garde son pied de page), le menu
       « Actions » (actions métier, impression, puis Supprimer en dernière entrée, à part), puis
       Annuler et Enregistrer en icônes seules. Barre compacte (useCompactToolbar, § 15.AG) : si la
       place manque, « Actions » perd son libellé puis le titre se tronque. Sans actions dans une
       fenêtre : un bouton Fermer. -->
  <div
    ref="headerRef"
    class="form-header"
    :class="{ 'form-header--actions': actionsInHeader, 'is-compact': compact, 'is-inline': inline }"
  >
    <h2 :id="`${formId}-title`" class="form-title" :title="title">{{ title }}</h2>
    <div v-if="actionsInHeader" class="form-header-actions">
      <!-- Actions mises en avant (`highlight`, form/useFormActions.ts) : avant le menu, en bouton
           principal ; même chemin que l'entrée du menu. -->
      <BaseButton
        v-for="item in highlightedItems || []"
        :key="item.id"
        variant="primary"
        class="btn-highlighted-action"
        @click="emit('menu-select', item)"
      >{{ item.label }}</BaseButton>
      <DropdownMenuButton
        v-if="menuItems.length"
        :items="menuItems"
        :loading="menuPending"
        :tooltip="$gettext('Actions')"
        @select="emit('menu-select', $event)"
      >
        <template #icon>
          <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M10.343 3.94c.09-.542.56-.94 1.11-.94h1.093c.55 0 1.02.398 1.11.94l.149.894c.07.424.384.764.78.93.398.164.855.142 1.205-.108l.737-.527a1.125 1.125 0 011.45.12l.773.774c.39.389.44 1.002.12 1.45l-.527.737c-.25.35-.272.806-.107 1.204.165.397.505.71.93.78l.893.15c.543.09.94.559.94 1.109v1.094c0 .55-.397 1.02-.94 1.11l-.894.149c-.424.07-.764.383-.929.78-.165.398-.143.854.107 1.204l.527.738c.32.447.269 1.06-.12 1.45l-.774.773a1.125 1.125 0 01-1.449.12l-.738-.527c-.35-.25-.806-.272-1.203-.107-.398.165-.71.505-.781.929l-.149.894c-.09.542-.56.94-1.11.94h-1.094c-.55 0-1.019-.398-1.11-.94l-.148-.894c-.071-.424-.384-.764-.781-.93-.398-.164-.854-.142-1.204.108l-.738.527c-.447.32-1.06.269-1.45-.12l-.773-.774a1.125 1.125 0 01-.12-1.45l.527-.737c.25-.35.272-.806.108-1.204-.165-.397-.506-.71-.93-.78l-.894-.15c-.542-.09-.94-.56-.94-1.109v-1.094c0-.55.398-1.02.94-1.11l.894-.149c.424-.07.765-.383.93-.78.165-.398.143-.854-.108-1.204l-.526-.738a1.125 1.125 0 01.12-1.45l.773-.773a1.125 1.125 0 011.45-.12l.737.527c.35.25.807.272 1.204.107.397-.165.71-.505.78-.929l.15-.894z" />
            <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
          </svg>
        </template>
        {{ $gettext('Actions') }}
      </DropdownMenuButton>
      <BaseButton
        v-if="showCancel"
        variant="secondary"
        iconOnly
        class="btn-cancel"
        :title="isDirty ? $gettext('Annuler les modifications') : $gettext('Annuler')"
        :aria-label="$gettext('Annuler')"
        @click="emit('cancel')"
      >
        <template #icon>
          <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </template>
      </BaseButton>
      <!-- Hors du <form> : `form` le rattache quand même, pour garder la validation native. -->
      <BaseButton
        v-if="showSave"
        type="submit"
        :form="formId"
        variant="primary"
        iconOnly
        class="btn-save"
        :loading="saving"
        :title="$gettext('Enregistrer (Ctrl+S)')"
        :aria-label="$gettext('Enregistrer')"
      >
        <template #icon>
          <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.4">
            <path stroke-linecap="round" stroke-linejoin="round" d="M4.5 12.75l6 6 9-13.5" />
          </svg>
        </template>
      </BaseButton>
    </div>
    <button v-else-if="!inline" type="button" class="btn-close" :title="$gettext('Fermer')" :aria-label="$gettext('Fermer')" @click="emit('cancel')"><BaseIcon name="x" /></button>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue';
import { $gettext } from '../../i18n';
import BaseButton from '../BaseButton.vue';
import BaseIcon from '../BaseIcon.vue';
import DropdownMenuButton, { type DropdownMenuItem } from '../DropdownMenuButton.vue';
import { useCompactToolbar } from '../../composables/useCompactToolbar';

defineProps<{
  title: string;
  // Préfixe des identifiants de la fiche : titre (`-title`, nom de la fenêtre), formulaire visé par
  // Enregistrer.
  formId: string;
  inline?: boolean;
  actionsInHeader: boolean;
  menuItems: DropdownMenuItem[];
  // Actions mises en avant, en boutons avant le menu (même forme que ses entrées).
  highlightedItems?: DropdownMenuItem[];
  menuPending: boolean;
  showCancel: boolean;
  showSave: boolean;
  saving: boolean;
  isDirty: boolean;
}>();

const emit = defineEmits<{
  (e: 'menu-select', item: DropdownMenuItem): void;
  (e: 'cancel'): void;
}>();

const headerRef = ref<HTMLElement | null>(null);
const { compact } = useCompactToolbar(headerRef);
</script>

<style scoped>
.form-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  border-bottom: 1px solid var(--color-border);
  background-color: var(--color-bg-subtle);
}

/* Fiche en panneau : sur le fond de la fiche. */
.form-header.is-inline {
  background-color: var(--color-surface);
  padding: 14px 20px;
}

/* Titre de la fiche : il nomme l'enregistrement, il doit se voir (audit § 5, piste A). */
.form-title {
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--color-text);
}

/* En-tête portant les actions (voir architecture.md § 15.AH) : même hauteur que la barre d'actions
   des listes (padding 4px 12px, boutons compacts), pour que les deux panneaux côte à côte aient
   des barres alignées. Barre compacte (useCompactToolbar, § 15.AG) : le titre ne rétrécit pas tant
   que la barre n'est pas compacte — c'est son débordement qui la fait passer en compact ; ensuite
   seulement il se tronque avec des points de suspension. */
.form-header.form-header--actions {
  gap: 8px;
  padding: 4px 12px;
  min-height: 36px;
  box-sizing: border-box;
  white-space: nowrap;
  overflow: hidden;
}
.form-header--actions .form-title {
  flex-shrink: 0;
}
.form-header--actions.is-compact .form-title {
  flex-shrink: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}
.form-header-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  margin-left: auto;
}
.form-header-actions :deep(.btn) {
  padding: 4px 10px;
  font-size: var(--text-xs);
}
.form-header-actions :deep(.btn-icon-only) {
  padding: 5px 7px;
}
.form-header--actions.is-compact :deep(.btn-text) {
  display: none;
}

.btn-close {
  background: transparent;
  border: none;
  color: var(--color-text-muted);
  width: 32px;
  height: 32px;
  display: inline-grid;
  place-items: center;
  border-radius: var(--radius-control);
  cursor: pointer;
  --icon-size: 18px;
  transition: color var(--transition-fast), background-color var(--transition-fast);
}

.btn-close:hover {
  color: var(--color-text);
  background-color: var(--color-hover);
}
</style>
