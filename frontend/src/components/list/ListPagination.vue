<template>
  <div class="list-pagination">
    <div class="pagination-left">
      <span class="toolbar-badge">{{ displayedCount > 1 ? $gettext('%{count} éléments sur %{total}', { count: displayedCount, total }) : $gettext('%{count} élément sur %{total}', { count: displayedCount, total }) }}</span>
      <label class="per-page-selector">
        <span class="per-page-text">{{ $gettext('Afficher') }}</span>
        <select v-model="perPageModel" class="select-custom">
          <option :value="10">10</option>
          <option :value="20">20</option>
          <option :value="30">30</option>
          <option :value="50">50</option>
          <option :value="100">100</option>
          <option :value="PAGINATION_ALL">{{ $gettext('Tout') }}</option>
        </select>
        <span class="per-page-text">{{ $gettext('par page') }}</span>
      </label>
    </div>
    <div class="pagination-right" v-if="perPage !== PAGINATION_ALL">
      <span class="pagination-info">
        {{ $gettext('Page %{page} sur %{total}', { page, total: totalPages }) }}
      </span>
      <div class="pagination-buttons">
        <BaseButton
          variant="secondary" iconOnly
          :disabled="page === 1"
          :title="$gettext('Première page')" :aria-label="$gettext('Première page')"
          @click="emit('update:page', 1)"
        >
          <template #icon><BaseIcon name="chevrons-left" /></template>
        </BaseButton>
        <BaseButton
          variant="secondary" iconOnly
          :disabled="page === 1"
          :title="$gettext('Page précédente')" :aria-label="$gettext('Page précédente')"
          @click="emit('update:page', page - 1)"
        >
          <template #icon><BaseIcon name="chevron-left" /></template>
        </BaseButton>
        <BaseButton
          variant="secondary" iconOnly
          :disabled="page === totalPages || totalPages === 0"
          :title="$gettext('Page suivante')" :aria-label="$gettext('Page suivante')"
          @click="emit('update:page', page + 1)"
        >
          <template #icon><BaseIcon name="chevron-right" /></template>
        </BaseButton>
        <BaseButton
          variant="secondary" iconOnly
          :disabled="page === totalPages || totalPages === 0"
          :title="$gettext('Dernière page')" :aria-label="$gettext('Dernière page')"
          @click="emit('update:page', totalPages)"
        >
          <template #icon><BaseIcon name="chevrons-right" /></template>
        </BaseButton>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
// Barre du bas de la liste générique (architecture.md § 15.AY) : nombre de lignes, taille de page
// (« Tout » : fenêtrage virtuel), navigation entre les pages. Sortie de GenericList.vue (audit
// d'architecture GEN-1, étape 3).
import { $gettext } from '../../i18n';
import { computed } from 'vue';
import BaseButton from '../BaseButton.vue';
import BaseIcon from '../BaseIcon.vue';
import { PAGINATION_ALL } from './useListQuery';

const props = defineProps<{
  displayedCount: number;
  total: number;
  perPage: number;
  page: number;
  totalPages: number;
}>();

const emit = defineEmits<{
  (e: 'update:perPage', value: number): void;
  (e: 'update:page', value: number): void;
}>();

const perPageModel = computed({
  get: () => props.perPage,
  set: (value: number) => emit('update:perPage', value),
});
</script>

<style scoped>
.list-pagination {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  padding: 4px 12px;
  border-top: 1px solid var(--color-border);
  background-color: var(--color-surface);
  /* R6 : le pied tient sur une ligne. Panneau étroit : les libellés « Afficher / par page » et
     « Page x sur y » s'effacent (le sélecteur garde son nom accessible par son <label>), les
     boutons de page restent. */
  container-type: inline-size;
  white-space: nowrap;
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
}

.pagination-left {
  display: flex;
  align-items: center;
  gap: 16px;
}

/* Même badge que celui de la barre du haut (ListToolbar.vue). `nowrap` : un flex item textuel se voit
   "blockifié" (voir spec CSS Display) dans .pagination-left et pourrait sinon être compressé sur 2
   lignes par flex-shrink, gonflant la hauteur de toute la barre. */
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

.per-page-selector {
  display: flex;
  align-items: center;
  gap: 6px;
}

@container (max-width: 420px) {
  .per-page-text {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
  .pagination-info {
    display: none;
  }
}

.select-custom {
  background-color: var(--color-surface);
  border: 1px solid var(--color-border-control);
  color: var(--color-text);
  padding: 2px 6px;
  border-radius: var(--radius-control);
  cursor: pointer;
  height: var(--target-min);
  font-size: var(--text-xs);
}

.pagination-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

/* Span nu "blockifié" en tant qu'enfant direct de .pagination-right (display:flex) : même repli sur
   2 lignes que .toolbar-badge ci-dessus sans `nowrap`, qui gonflerait la barre au-delà de la hauteur
   de la barre du haut. */
.pagination-info {
  white-space: nowrap;
}

.pagination-buttons {
  display: flex;
  gap: 4px;
}

/* Boutons de page (BaseButton iconOnly, racine du composant : reçoit ce style limité). */
.btn-icon-only {
  width: var(--target-min);
  height: var(--target-min);
  min-width: var(--target-min);
  min-height: var(--target-min);
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: var(--text-xs);
  font-weight: bold;
  background-color: transparent;
  border: 1px solid var(--color-border);
  color: var(--color-text-secondary);
  border-radius: var(--radius-control);
  cursor: pointer;
  transition: all var(--transition-fast);
}

.btn-icon-only:hover:not(:disabled) {
  background-color: var(--color-hover);
  color: var(--color-text);
  border-color: var(--color-border-control);
}

.btn-icon-only:disabled {
  opacity: 0.25;
  cursor: not-allowed;
  border-color: var(--color-border);
  color: var(--color-text-muted);
}
</style>
