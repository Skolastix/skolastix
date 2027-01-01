<template>
  <!-- Barre d'actions de LISTE (voir architecture.md §22.D) — TOUJOURS visible : porte le badge de
       sélection, "Regrouper par", "Filtrer", la bascule de la vue arbre et le menu « Actions », pour
       rester visibles sans avoir à faire défiler la table. Même hauteur que la barre de pagination
       (ListPagination.vue) — les deux barres encadrent la table symétriquement. -->
  <!-- Barre compacte (voir architecture.md § 15.AG, useCompactToolbar) : dès que son contenu
       déborde, chaque bouton n'affiche plus que son icône (.toolbar-label masqués). -->
  <div class="list-actions-bar" :class="{ 'is-compact': toolbarCompact }" ref="actionsBarRef">
    <div class="list-actions-left">
      <span
        v-if="multiSelect && selectedCount > 0"
        class="toolbar-badge selection-badge"
        :title="$gettext('%{count} sélectionné(s)', { count: selectedCount })"
      >
        <span class="toolbar-label">{{ $gettext('%{count} sélectionné(s)', { count: selectedCount }) }}</span>
        <span class="toolbar-compact-only"><BaseIcon name="check" /> {{ selectedCount }}</span>
        <button
          v-if="canSelectAllFiltered"
          type="button"
          class="select-all-link"
          :disabled="selectingAll"
          :title="$gettext('Sélectionner les %{count} lignes correspondantes', { count: total })"
          @click="emit('select-all-filtered')"
        >
          <span class="toolbar-label">{{ $gettext('Sélectionner les %{count} lignes correspondantes', { count: total }) }}</span>
          <span class="toolbar-compact-only">{{ $gettext('Tout (%{count})', { count: total }) }}</span>
        </button>
      </span>
      <GenericListGroupByPicker
        v-if="showGroupBy"
        :modelValue="groupBy"
        :candidateFields="groupableFields"
        :granularities="granularities"
        @update:modelValue="emit('update:groupBy', $event)"
      />
      <GenericListFilterPicker
        v-if="showFilter"
        :predefined-filters="predefinedFilters"
        :custom-filters="customFilters"
        :active-predefined-names="activePredefinedNames"
        :active-custom-ids="activeCustomIds"
        :current-user-id="currentUserId"
        :has-custom-domain="hasCustomDomain"
        @toggle-predefined="emit('toggle-predefined', $event)"
        @toggle-custom="emit('toggle-custom', $event)"
        @open-custom-builder="emit('open-custom-builder')"
        @delete-custom-filter="emit('delete-custom-filter', $event)"
        @clear-custom-domain="emit('clear-custom-domain')"
      />
      <!-- Bascule Vue arbre / Vue liste (voir listConfig.treeBy) — seulement si le panneau
           déclare treeBy ; masque le picker de regroupement pendant que l'arbre est actif
           (les deux ne peuvent jamais être affichés en même temps, voir useListTree.ts). -->
      <button
        v-if="treeAvailable"
        type="button"
        class="tree-mode-toggle-btn"
        :class="{ active: treeMode }"
        :title="treeMode ? $gettext('Vue arbre') : $gettext('Vue liste')"
        :aria-label="treeMode ? $gettext('Vue arbre') : $gettext('Vue liste')"
        @click="emit('toggle-tree')"
      >
        <BaseIcon :name="treeMode ? 'git-branch' : 'list'" /> <span class="toolbar-label">{{ treeMode ? $gettext('Vue arbre') : $gettext('Vue liste') }}</span>
      </button>
    </div>
    <!-- Menu « Actions » unique (voir architecture.md § AK), sur le modèle de l'en-tête de la fiche
         (§ AH) : actions groupées métier sur la sélection, rapports (section « Imprimer »), export
         et import (section « Importer / Exporter »), puis Supprimer la sélection, à part et en
         rouge. Absent quand aucune entrée n'est disponible (ex. list_preview sans ressource). -->
    <DropdownMenuButton
      v-if="actionsMenuItems.length"
      class="list-actions-menu"
      :items="actionsMenuItems"
      :loading="actionsPending"
      :tooltip="$gettext('Actions')"
      @select="emit('action', $event)"
    >
      <template #icon><BaseIcon name="cog" /></template>
      {{ $gettext('Actions') }}
    </DropdownMenuButton>
  </div>
</template>

<script setup lang="ts">
// Barre du haut de la liste générique (architecture.md § 15.AY) : affichage seul, l'état vit dans
// GenericList.vue et ses composables. Sortie de GenericList.vue (audit d'architecture GEN-1, étape 3).
import { $gettext } from '../../i18n';
import { ref } from 'vue';
import BaseIcon from '../BaseIcon.vue';
import DropdownMenuButton, { type DropdownMenuItem } from '../DropdownMenuButton.vue';
import GenericListGroupByPicker from '../GenericListGroupByPicker.vue';
import GenericListFilterPicker from '../GenericListFilterPicker.vue';
import { useCompactToolbar } from '../../composables/useCompactToolbar';
import type { DateGroupGranularity, GroupByLevel } from '../../composables/listData';
import type { DomainNode } from '../../utils/domain';
import type { CustomFilterRecord, FieldDef } from './listTypes';

defineProps<{
  multiSelect: boolean;
  selectedCount: number;
  canSelectAllFiltered: boolean;
  selectingAll: boolean;
  total: number;
  showGroupBy: boolean;
  groupBy: GroupByLevel[];
  groupableFields: FieldDef[];
  granularities: DateGroupGranularity[];
  showFilter: boolean;
  predefinedFilters: Array<{ name: string; domain: DomainNode; group?: string | null }>;
  customFilters: CustomFilterRecord[];
  activePredefinedNames: Set<string>;
  activeCustomIds: Set<number>;
  currentUserId: number | null;
  hasCustomDomain: boolean;
  treeAvailable: boolean;
  treeMode: boolean;
  actionsMenuItems: DropdownMenuItem[];
  actionsPending: boolean;
}>();

const emit = defineEmits<{
  (e: 'select-all-filtered'): void;
  (e: 'update:groupBy', levels: GroupByLevel[]): void;
  (e: 'toggle-predefined', name: string): void;
  (e: 'toggle-custom', id: number): void;
  (e: 'open-custom-builder'): void;
  (e: 'delete-custom-filter', id: number): void;
  (e: 'clear-custom-domain'): void;
  (e: 'toggle-tree'): void;
  (e: 'action', item: DropdownMenuItem): void;
}>();

// Barre d'actions compacte (voir architecture.md § 15.AG).
const actionsBarRef = ref<HTMLElement | null>(null);
const { compact: toolbarCompact } = useCompactToolbar(actionsBarRef);
</script>

<style scoped>
/* Barre d'actions de liste — `flex-shrink: 0` pour ne jamais se faire comprimer par la table, qui
   occupe le reste de la hauteur du conteneur flex. Même padding que .list-pagination pour une hauteur
   identique entre les deux barres qui encadrent la table. */
.list-actions-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-shrink: 0;
  gap: 8px;
  padding: 4px 12px;
  border-bottom: 1px solid var(--color-border);
  /* Même fond blanc que la carte qui porte la liste : pas de fond teinté. */
  background-color: var(--color-surface);
}

.list-actions-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

/* Barre compacte (voir architecture.md § 15.AG, useCompactToolbar) : `nowrap` pour qu'un libellé
   trop long fasse déborder la barre (ce que mesure useCompactToolbar) plutôt que de passer à la
   ligne ; `overflow: hidden` pour que rien ne dépasse du panneau pendant la mesure. Sous
   `.is-compact`, chaque bouton n'affiche plus que son icône (et ses compteurs). */
.list-actions-bar {
  white-space: nowrap;
  overflow: hidden;
}
.list-actions-bar :deep(.toolbar-compact-only) {
  display: none;
}
.list-actions-bar.is-compact :deep(.toolbar-label),
.list-actions-bar.is-compact :deep(.btn-text) {
  display: none;
}
.list-actions-bar.is-compact :deep(.toolbar-compact-only) {
  display: inline;
}

.select-all-link {
  margin-left: 6px;
  background: none;
  border: none;
  padding: 0;
  font-size: inherit;
  font-weight: 700;
  color: var(--color-accent);
  text-decoration: underline;
  cursor: pointer;
}

/* Menu « Actions » (DropdownMenuButton.vue, bouton .btn de base) : réduit au gabarit compact des
   autres widgets de la barre (Regrouper par / Filtrer, padding 4px 10px), ciblé depuis l'appelant
   plutôt que par un prop de taille que DropdownMenuButton n'a pas. */
.list-actions-bar .dropdown-menu-button :deep(.btn) {
  padding: 4px 12px;
  font-size: var(--text-xs);
  /* « Importer / Exporter » ne se coupe pas sur deux lignes dans un panneau étroit. */
  white-space: nowrap;
}

/* Même badge que le compteur de la pagination (ListPagination.vue). */
.toolbar-badge {
  background-color: var(--color-bg-muted);
  color: var(--color-text-secondary);
  border: 1px solid var(--color-border);
  font-variant-numeric: tabular-nums;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  font-size: var(--text-xs);
  font-weight: 600;
  white-space: nowrap;
}

/* Dans la barre d'outils, le badge de sélection s'aligne sur la hauteur des boutons (32px). */
.list-actions-bar .selection-badge {
  display: inline-flex;
  align-items: center;
  min-height: 32px;
}

.selection-badge {
  background-color: var(--color-accent-subtle-hover) !important;
  color: var(--color-accent) !important;
  border: 1px solid var(--color-accent) !important;
  font-weight: bold;
}

.tree-mode-toggle-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  /* Même hauteur que les boutons .btn de la barre (min-height 32px), comme Filtrer / Regrouper. */
  min-height: 32px;
  background: var(--color-bg-muted);
  color: var(--color-text-secondary);
  border: 1px solid var(--color-border);
  padding: 4px 10px;
  border-radius: var(--radius-pill);
  font-size: var(--text-xs);
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}

.tree-mode-toggle-btn.active {
  background-color: var(--color-accent-subtle-hover);
  color: var(--color-accent);
  border-color: var(--color-accent-border);
}

/* Icônes du jeu commun (BaseIcon, R5) */
.tree-mode-toggle-btn { --icon-size: 14px; }
.toolbar-compact-only { --icon-size: 12px; display: inline-flex; align-items: center; gap: 2px; }

/* La sélection reste signalée par l'accent (R2) ; les compteurs, eux, sont neutres. */
.toolbar-badge.selection-badge {
  background-color: var(--color-accent-subtle);
  color: var(--color-on-accent-subtle);
  border-color: var(--color-accent-border);
}
</style>
