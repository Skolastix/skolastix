<template>
  <div class="generic-list-container" ref="rootRef">
    <ListToolbar
      :multi-select="isMultiSelectAllowed"
      :selected-count="selectedIds.size"
      :can-select-all-filtered="canExtendSelectionToAllFiltered"
      :selecting-all="selectingAll"
      :total="listTotal"
      :show-group-by="listConfig?.showGroupByWidget !== false && !isTreeMode"
      :group-by="internalGroupBy"
      :groupable-fields="groupableFields"
      :granularities="granularities"
      :show-filter="listConfig?.showFilterWidget !== false"
      :predefined-filters="listConfig?.predefinedFilters || []"
      :custom-filters="customFilters"
      :active-predefined-names="activePredefinedNames"
      :active-custom-ids="activeCustomIds"
      :current-user-id="currentUserId"
      :has-custom-domain="adhocCustomDomain.length > 0"
      :tree-available="!!listConfig?.treeBy"
      :tree-mode="isTreeMode"
      :actions-menu-items="actionsMenuItems"
      :actions-pending="actionsMenuPending || dataExchangePending"
      @select-all-filtered="selectAllFiltered"
      @update:group-by="internalGroupBy = $event"
      @toggle-predefined="filters.togglePredefinedFilter"
      @toggle-custom="filters.toggleCustomFilter"
      @open-custom-builder="filters.openCustomFilterModal(null)"
      @delete-custom-filter="filters.deleteCustomFilter"
      @clear-custom-domain="adhocCustomDomain = []"
      @toggle-tree="tree.toggleTreeMode"
      @action="actions.onActionsMenuSelect"
    />

    <!-- Demande que le serveur refuse (architecture.md § 15.AT) : un filtre enregistré devenu invalide
         (champ qui n'est plus filtrable, valeur mal formée…) affiche ce message à la place des lignes,
         avec de quoi retirer les filtres — jamais un écran cassé. -->
    <div v-if="listError" class="list-error" role="alert">
      <BaseIcon name="alert-triangle" />
      <span class="list-error-text">{{ listError.status === 400
        ? $gettext('Ce filtre ne peut pas être appliqué : %{message}', { message: listError.message })
        : listError.message }}</span>
      <button v-if="listError.status === 400 && activeDomain.length" type="button" class="list-error-action" @click="filters.clearFilters">
        {{ $gettext('Retirer les filtres') }}
      </button>
    </div>

    <!-- Conteneur de table avec scroll -->
    <div v-else class="table-wrapper" :class="{ 'is-scrolled': tableScrolled, 'is-fetching': listData.fetching.value }" ref="tableWrapperRef" @scroll="query.onScroll">
      <table class="premium-table" :style="{ minWidth: totalTableWidth + 'px' }">
        <!-- table-layout: fixed résout normalement les largeurs de colonnes à partir des cellules de
             la PREMIÈRE ligne — avec un en-tête à sur-en-têtes (plusieurs <tr>, rowspan/colspan
             mêlés), cette résolution devient peu fiable : une colonne étroite "cachée" dans un
             colspan de la ligne 0 peut se retrouver bien plus large que sa largeur déclarée. Un
             <colgroup> est la seule source de largeur que l'algorithme "fixed" consulte AVANT toute
             ligne, quelle que soit la structure de l'en-tête. -->
        <colgroup>
          <col v-if="isMultiSelectAllowed" style="width: 40px;" />
          <col v-if="isTreeMode" style="width: 28px;" />
          <col v-for="col in visibleColumns" :key="'colgroup-' + col.key" :style="{ width: (col.width || 150) + 'px' }" />
          <col :style="{ width: actionsColumnWidth + 'px' }" />
        </colgroup>
        <ListHeader
          :columns="visibleColumns"
          :all-columns="columns.internalColumns.value"
          :column-groups="listConfig?.columnGroups"
          :column-groups-active="columns.columnGroupsActive.value"
          :multi-select="isMultiSelectAllowed"
          :tree-mode="isTreeMode"
          :all-selected="selection.isAllSelected.value"
          :some-selected="selection.isSomeSelected.value"
          :frozen-column-count="frozenColumnCount"
          :frozen-left-style="frozenLeftStyle"
          :is-last-frozen-column="isLastFrozenColumn"
          :sort-by="sortBy"
          :sort-desc="sortDesc"
          :is-column-sortable="columns.isColumnSortable"
          :is-column-filterable="columns.isColumnFilterable"
          :is-numeric-column="columns.isNumericColumn"
          @toggle-select-all="selection.toggleSelectAll"
          @sort="query.toggleSort"
          @filter="filters.openCustomFilterModal"
          @resize-start="columns.startResize"
          @drag-start="columns.onDragStart"
          @drag-over="columns.onDragOver"
          @drop="columns.onDrop"
          @toggle-column="toggleColumnVisibility"
        />

        <tbody>
          <!-- Espace virtuel haut -->
          <tr v-if="isVirtualMode && virtualPaddingTop > 0">
            <td :colspan="fullColspan" :style="{ height: virtualPaddingTop + 'px', padding: 0, border: 'none' }"></td>
          </tr>

          <!-- Ligne virtuelle interactive "+ Ajouter une ligne" — clic sur toute la ligne, et un vrai
               bouton pour le clavier (audit RGAA § 2.2) ; .stop : sinon la ligne émettrait « add »
               une seconde fois. -->
          <tr v-if="!listConfig?.disableAdd && (!isVirtualMode || virtualStartIndex === 0)" class="add-row-tr" @click="$emit('add')">
            <td :colspan="fullColspan" class="add-row-td">
              <button type="button" class="add-row-wrapper add-row-btn" @click.stop="$emit('add')">
                <svg xmlns="http://www.w3.org/2000/svg" class="icon-add" fill="none" viewBox="0 0 24 24" stroke="currentColor" width="14" height="14" aria-hidden="true">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M12 4v16m8-8H4" />
                </svg>
                <span>{{ listConfig?.addLabel || $gettext('Ajouter une ligne...') }}</span>
              </button>
            </td>
          </tr>

          <tr v-if="!isGrouped && displayedItems.length === 0" class="empty-tr">
            <td :colspan="fullColspan" class="empty-td">
              {{ listData.loading.value ? $gettext('Chargement en cours...') : $gettext('Aucune donnée à afficher.') }}
            </td>
          </tr>
          <!-- Corps plat (regroupement inactif) : ligne de donnée extraite dans GenericListRow.vue,
               réutilisée à l'identique par le rendu groupé (voir GenericListGroupHeaderRow.vue) —
               contexte partagé par provide()/inject() (genericListRowContext.ts), jamais dupliqué. -->
          <template v-if="!isGrouped">
            <GenericListRow v-for="item in displayedItems" :key="item.id" :item="item">
              <template v-for="(_, slotName) in $slots" #[slotName]="slotProps" :key="slotName">
                <slot :name="slotName" v-bind="slotProps" />
              </template>
            </GenericListRow>
          </template>

          <!-- Corps groupé (voir listConfig.groupBy) : arbre récursif de lignes de groupe, lignes
               feuilles rendues via GenericListRow (même composant, même comportement que ci-dessus).
               La source pagine les groupes de premier niveau. -->
          <template v-else>
            <GenericListGroupHeaderRow v-for="node in listData.groups.value" :key="node.path" :node="node">
              <template v-for="(_, slotName) in $slots" #[slotName]="slotProps" :key="slotName">
                <slot :name="slotName" v-bind="slotProps" />
              </template>
            </GenericListGroupHeaderRow>
            <tr v-if="listData.groups.value.length === 0" class="empty-tr">
              <td :colspan="fullColspan" class="empty-td">
                {{ listData.loading.value ? $gettext('Chargement en cours...') : $gettext('Aucune donnée à afficher.') }}
              </td>
            </tr>
          </template>

          <!-- Espace virtuel bas -->
          <tr v-if="isVirtualMode && virtualPaddingBottom > 0">
            <td :colspan="fullColspan" :style="{ height: virtualPaddingBottom + 'px', padding: 0, border: 'none' }"></td>
          </tr>
        </tbody>

        <!-- Ligne de total en pied de tableau (voir listConfig.showColumnTotals) : total des lignes
             actuellement AFFICHÉES, pas de l'ensemble filtré — toujours en lecture seule. Masquée en
             mode groupé : les sous-totaux par groupe (GenericListGroupHeaderRow) la rendent redondante. -->
        <tfoot v-if="listConfig?.showColumnTotals && !isGrouped && !isTreeMode">
          <tr class="footer-total-tr">
            <td
              v-if="isMultiSelectAllowed"
              class="footer-total-td checkbox-td"
              :class="{ 'column-frozen': frozenColumnCount > 0 }"
              :style="{ width: '40px', borderRight: '1px solid var(--color-border)', ...(frozenColumnCount > 0 ? { position: 'sticky', left: '0px' } : {}) }"
            ></td>
            <td
              v-for="(col, index) in visibleColumns"
              :key="'total-' + col.key"
              class="footer-total-td"
              :class="{ 'column-frozen': frozenLeftStyle(index), 'column-frozen-last': isLastFrozenColumn(index) }"
              :style="frozenLeftStyle(index)"
              :title="totals.columnTotals.value[col.key] !== undefined && totals.columnAggregator(col.key) === 'avg' ? $gettext('Moyenne') : undefined"
            >
              {{ totals.formatColumnTotal(col.key) }}
            </td>
            <td class="footer-total-td actions-td"></td>
          </tr>
        </tfoot>
      </table>
    </div>

    <!-- Pagination — masquée si listConfig.disablePagination : perPage est alors
         forcé à « Tout », cette barre n'aurait plus rien à piloter. -->
    <ListPagination
      v-if="!listConfig?.disablePagination"
      :displayed-count="displayedCount"
      :total="listTotal"
      :per-page="perPage"
      :page="currentPage"
      :total-pages="totalPages"
      @update:per-page="perPage = $event"
      @update:page="currentPage = $event"
    />

    <!-- Export avec choix des colonnes et modèles d'export (menu « Importer / Exporter »). -->
    <DataExportDialog
      v-if="exportDialog"
      :resource="title"
      :ids="exportDialog.ids"
      :default-columns="exportDialog.columns"
      :current-user-id="currentUserId"
      @close="exportDialog = null"
    />

    <!-- Assistant d'import (menu « Importer / Exporter ») : l'assistant générique sur `wizard_data_imports`. -->
    <BaseModal
      :model-value="importWizard !== null"
      :title="$gettext('Importer des données')"
      maxWidth="1200px"
      @update:model-value="(open: boolean) => { if (!open) importWizard = null; }"
    >
      <GenericWizard
        v-if="importWizard"
        :recordId="1"
        :model="importWizard.model"
        resourceKey="wizard_data_imports"
        :steps="importWizard.action.steps"
        @cancel="importWizard = null"
        @success="dataExchange.onImportWizardSuccess"
      />
    </BaseModal>

    <GenericListCustomFilterModal
      v-model="showCustomFilterModal"
      :resource="title"
      :fields="fields || []"
      :initial-domain="adhocCustomDomain"
      :append-field="filters.customFilterAppendField.value"
      :resolve-fields="filters.resolveResourceFields.value"
      @apply="filters.onCustomFilterApplied"
      @saved="filters.onCustomFilterSaved"
    />
  </div>
</template>

<script setup lang="ts">
// Liste générique (architecture.md § 15.AY) : orchestrateur. Chaque responsabilité vit dans un
// composable de components/list/ — champs, colonnes, regroupement, arbre, édition en ligne, filtres,
// totaux, requête (tri, pages, source de données), état d'adresse, sélection, clavier, import/export
// et copier-coller, actions — et l'affichage dans ListToolbar, ListHeader, ListPagination,
// GenericListRow et GenericListGroupHeaderRow. Ce fichier les crée dans l'ordre qui compte (voir les
// commentaires), fournit le contexte des lignes et annonce au parent ce qu'il a besoin de savoir.
// Découpé lors de l'audit d'architecture (GEN-1, étape 3), sans changement de comportement.
import { $gettext } from '../i18n';
import { computed, nextTick, provide, ref, watch } from 'vue';
import BaseIcon from './BaseIcon.vue';
import BaseModal from './BaseModal.vue';
import GenericWizard from './widgets/GenericWizard.vue';
import DataExportDialog from './DataExportDialog.vue';
import GenericListRow from './GenericListRow.vue';
import GenericListGroupHeaderRow from './GenericListGroupHeaderRow.vue';
import GenericListCustomFilterModal from './GenericListCustomFilterModal.vue';
import ListToolbar from './list/ListToolbar.vue';
import ListHeader from './list/ListHeader.vue';
import ListPagination from './list/ListPagination.vue';
import { GENERIC_LIST_ROW_CONTEXT } from './genericListRowContext';
import { GENERIC_LIST_GROUP_CONTEXT } from './genericListGroupContext';
import { listReadFields } from '../utils/listFields';
import { rowDecorationClasses } from '../utils/fieldExpressions';
import { useRevealInPanel } from '../composables/usePanelFocus';
import { useGenericActions } from '../services/genericActions';
import { useListFields } from './list/useListFields';
import { useListColumns } from './list/useListColumns';
import { useListGrouping } from './list/useListGrouping';
import { useListTree } from './list/useListTree';
import { useInlineEdit } from './list/useInlineEdit';
import { useListFilters } from './list/useListFilters';
import { useListTotals } from './list/useListTotals';
import { ROW_HEIGHT, useListQuery } from './list/useListQuery';
import { useListUrlState } from './list/useListUrlState';
import { useListSelection } from './list/useListSelection';
import { useListKeyboard } from './list/useListKeyboard';
import { useListDataExchange } from './list/useListDataExchange';
import { useListActions } from './list/useListActions';
import type { GenericListEmits, GenericListProps, ListItem } from './list/listTypes';

const props = defineProps<GenericListProps>();
const emit = defineEmits<GenericListEmits>();

const rootRef = ref<HTMLElement | null>(null);
const tableWrapperRef = ref<HTMLElement | null>(null);
const isMultiSelectAllowed = computed(() => props.listConfig?.allowMultiSelect !== false);
// Liste d'une ressource, servie par le serveur (composables/listData.ts) — sinon des lignes en mémoire.
const isServerList = computed(() => !!props.source?.resource);

// L'ordre de création compte : les watchers déclenchés par un même changement s'exécutent dans cet
// ordre, et l'état est décrit avant la source de données qui le lit.
const { getFieldDef, isDateGroupField, cellWidget, getDisplayValue } = useListFields(props);
const columns = useListColumns(props, { getFieldDef, isServerList, isMultiSelectAllowed });
const { visibleColumns, totalTableWidth, actionsColumnWidth, frozenColumnCount, frozenLeftStyle, isLastFrozenColumn, toggleColumnVisibility } = columns;
const grouping = useListGrouping(props, { getFieldDef, isDateGroupField, isServerList });
const { internalGroupBy, isGrouped, groupableFields, granularities } = grouping;
const inlineEdit = useInlineEdit(props, emit, rootRef, {
  // Erreur du serveur placée dans une cellule : colonne affichée et modifiable pour la ligne.
  isCellEditable: (key, row) => key !== 'id' && visibleColumns.value.some(column => column.key === key) && !columns.isColumnReadOnly(key, row),
});
const tree = useListTree(props, {
  isGrouped, autoExpandLevel: grouping.autoExpandLevel, beforeToggle: inlineEdit.flushAllPendingUpdates,
});
const { isTreeMode } = tree;
// Actions du modèle (services/genericActions.ts, cache partagé avec la fiche et le tableau croisé).
const modelActions = useGenericActions(() => props.title);
const filters = useListFilters(props, isServerList);
const { customFilters, activePredefinedNames, activeCustomIds, adhocCustomDomain, showCustomFilterModal, activeDomain } = filters;
const totals = useListTotals(props, {
  getFieldDef, isServerList, visibleColumns, displayedItems: () => query.displayedItems.value,
});
const query = useListQuery(props, {
  isServerList, getFieldDef, getDisplayValue, isColumnSortable: columns.isColumnSortable,
  activeDomain, filtersReady: filters.filtersReady,
  internalGroupBy, isGrouped, isPathExpanded: grouping.isPathExpanded,
  autoExpand: () => ({ level: grouping.autoExpandLevel.value, maxGroups: grouping.autoExpandMaxGroups.value }),
  isTreeMode, isTreeNodeExpanded: tree.isTreeNodeExpanded,
  subtotalColumns: totals.subtotalColumns, columnAggregator: totals.columnAggregator, tableWrapperRef,
});
const {
  listData, sortBy, sortDesc, currentPage, perPage, totalPages, listTotal, listError, displayedItems,
  isVirtualMode, tableScrolled, virtualStartIndex, virtualPaddingTop, virtualPaddingBottom,
} = query;

// Champs lus sur une ligne, annoncés au parent (`needed-fields`, utils/listFields.ts) : colonnes
// visibles, filtre appliqué, regroupement, tri, conditions de la configuration et des actions.
// Avant la restauration de l'état d'adresse : la première annonce porte l'état par défaut.
const neededRowFields = computed(() => [...listReadFields({
  columnKeys: visibleColumns.value.map(column => column.key),
  fields: props.fields,
  listConfig: props.listConfig,
  state: {
    domain: activeDomain.value,
    groupBy: internalGroupBy.value.map(level => level.key),
    order: sortBy.value ? [{ key: sortBy.value }] : null,
  },
  conditions: modelActions.value.map(action => action.condition),
})].sort());
watch(neededRowFields, (names, previous) => {
  if (!previous || names.join(',') !== previous.join(',')) emit('needed-fields', names);
}, { immediate: true });

useListUrlState(props, emit, {
  activeDomain, resetFilters: filters.resetFilters, loadCustomFilters: filters.loadCustomFilters,
  internalGroupBy, parseGroupBy: grouping.parseGroupBy, applyConfiguredGroupBy: grouping.applyConfiguredGroupBy,
  isColumnSortable: columns.isColumnSortable, sortBy, sortDesc, perPage, currentPage,
});

// Lignes de la page annoncées au parent (liste servie par le serveur, voir l'émission `rows-change`).
watch(() => listData.rows.value, (rows) => {
  if (isServerList.value) emit('rows-change', rows);
}, { immediate: true });

// Panneaux empilés (téléphone, usePanelFocus.ts) : une liste détail se montre quand une nouvelle
// sélection du maître lui donne ses lignes. Une liste maître ne demande rien (premier panneau).
useRevealInPanel(() => (props.listConfig?.filterFromMasterField ? (isServerList.value ? listData.rows.value : props.items) : null));

// Lignes feuilles des groupes dépliés de la page, dans l'ordre d'affichage (sélection, clavier).
const visibleLeafRows = computed<ListItem[]>(() => (isGrouped.value ? grouping.visibleLeafRows(listData.groups.value) : []));

const selection = useListSelection(props, emit, {
  isServerList, isMultiSelectAllowed, listData, listTotal: query.listTotal, loadedRowsById: query.loadedRowsById,
  isGrouped, isTreeMode, visibleLeafRows, pageRows: query.pageRows, paginatedItems: query.paginatedItems,
});
const { selectedIds, canExtendSelectionToAllFiltered, selectingAll, selectAllFiltered } = selection;

// Sélection demandée de l'extérieur (URL `?id=`, copies d'une duplication) : la liste défile jusqu'à
// la première ligne sélectionnée si elle est hors de vue (2026-12-31 : la 6E4 restait cachée sous les
// niveaux du lycée). Essayé à l'application, puis à l'arrivée des lignes ou des groupes tant que la
// liste charge ; abandonné si la ligne n'est pas affichée (autre page, groupe replié) — jamais un
// défilement tardif, après que l'utilisateur a commencé à lire.
let revealPending = false;
async function revealSelectedRow() {
  await nextTick();
  const wrapper = tableWrapperRef.value;
  if (!revealPending || !wrapper) return;
  let offset: number | null = null;
  if (isVirtualMode.value) {
    // Fenêtrage virtuel : la ligne n'est peut-être pas rendue ; sa place se déduit de son rang.
    const index = query.pageRows.value.findIndex((row) => selectedIds.value.has(row.id as never));
    if (index >= 0) offset = index * ROW_HEIGHT - wrapper.scrollTop;
  } else {
    const row = wrapper.querySelector<HTMLElement>('tr.selected-row');
    if (row) offset = row.getBoundingClientRect().top - wrapper.getBoundingClientRect().top;
  }
  if (offset === null) {
    if (!listData.loading.value) revealPending = false;
    return;
  }
  revealPending = false;
  const height = wrapper.clientHeight;
  // Déjà visible (sous l'en-tête figé) : on ne bouge rien. Sinon, la ligne au milieu de la zone.
  if (offset >= ROW_HEIGHT && offset + ROW_HEIGHT <= height) return;
  wrapper.scrollTop = Math.max(0, wrapper.scrollTop + offset - height / 2 + ROW_HEIGHT / 2);
}
// Immédiat : une liste en mémoire applique la sélection demandée dès son initialisation.
watch(selection.revealRequest, (count) => {
  if (count === 0) return;
  revealPending = true;
  void revealSelectedRow();
}, { immediate: true });
watch([() => listData.groups.value, () => query.pageRows.value, () => listData.loading.value, tableWrapperRef], () => {
  if (revealPending) void revealSelectedRow();
});

// Nombre de lignes réellement affichées (badge « X élément(s) sur Y ») — sauf en mode virtuel
// (« Tout »), où seule une fenêtre des lignes est rendue : le compte affiché est alors celui de toutes
// les lignes de la page.
const displayedCount = computed(() => (isVirtualMode.value ? query.pageRows.value.length : selection.pageSelectableItems.value.length));

const keyboard = useListKeyboard({
  rootRef, isMultiSelectAllowed, isGrouped, visibleLeafRows, displayedItems,
  onRowClick: selection.onRowClick, toggleRowSelection: selection.toggleRowSelection, selectAllFiltered,
  onCopy: (event) => { void dataExchange.copySelectionToClipboard(event); },
});
const dataExchange = useListDataExchange(props, {
  isServerList, isActiveList: keyboard.isActiveList, selectedIds, loadedRowsById: query.loadedRowsById, listData,
  visibleColumns, getFieldDef, getDisplayValue,
});
const { currentUserId, dataExchangePending, exportDialog, importWizard } = dataExchange;
const actions = useListActions(props, emit, {
  modelActions, selectedIds, selectedRecords: selection.selectedRecords, selectedRows: selection.selectedRows,
  selectedNumericIds: selection.selectedNumericIds, dataMenuLabel: dataExchange.dataMenuLabel,
  dataMenuItems: dataExchange.dataMenuItems, canExport: () => dataExchange.capabilities.value.export,
  onDataMenuSelect: dataExchange.onDataMenuSelect,
});
const { actionsMenuItems, actionsMenuPending } = actions;

// Toutes les colonnes du tableau (case, dépli de l'arbre, données, actions) : cellules qui s'étendent
// sur une ligne entière.
const fullColspan = computed(() => visibleColumns.value.length + (isMultiSelectAllowed.value ? 2 : 1) + (isTreeMode.value ? 1 : 0));

// Libellé d'une ligne pour les noms accessibles (case « Sélectionner « 6B » », corbeille, dépli de
// la vue arbre) : même repli que le contrôleur d'écran (display_name, name, code), puis la première
// colonne affichée, puis l'id.
function rowLabel(item: ListItem): string {
  const firstColumn = visibleColumns.value.find(col => col.key !== 'id');
  const label = item.display_name || item.name || item.code || (firstColumn ? getDisplayValue(item, firstColumn.key) : '');
  return String(label || item.id);
}

// --- Contexte partagé avec GenericListRow.vue / GenericListGroupHeaderRow.vue (genericListRowContext.ts,
// genericListGroupContext.ts) : fourni une seule fois, une fois toutes les fonctions définies. ---
provide(GENERIC_LIST_ROW_CONTEXT, {
  resourceKey: () => props.title,
  visibleColumns: () => visibleColumns.value,
  isMultiSelectAllowed: () => isMultiSelectAllowed.value,
  isRowSelected: selection.isRowSelected,
  disableDelete: () => !!props.listConfig?.disableDelete,
  rowDecorations: (item: ListItem) => rowDecorationClasses(props.listConfig?.decorations, { model: item, parent: props.listConfig?.decorationParent }),
  rowActions: actions.rowActionsFor,
  onRowAction: actions.onRowAction,
  isRowActionPending: actions.isRowActionPending,
  getFieldDef,
  cellWidget,
  isColumnReadOnly: columns.isColumnReadOnly,
  isColumnRequired: columns.isColumnRequired,
  columnListConfig: columns.columnListConfig,
  rowSource: inlineEdit.rowSource,
  updateInline: inlineEdit.updateInline,
  commitInline: (item: ListItem) => inlineEdit.commitInline(item.id),
  cellError: inlineEdit.cellError,
  cancelCellEdit: inlineEdit.cancelCellEdit,
  onRowFocusOut: inlineEdit.onRowFocusOut,
  onRowClick: selection.onRowClick,
  rowTabIndex: keyboard.rowTabIndex,
  onRowFocusIn: keyboard.onRowFocusIn,
  onRowKeydown: keyboard.onRowKeydown,
  onRowCheckboxClick: selection.onRowCheckboxClick,
  rowLabel,
  onDeleteItem: (item: ListItem) => emit('delete', item),
  frozenLeftStyle,
  isLastFrozenColumn,
  frozenColumnCount: () => frozenColumnCount.value,
  isTreeMode: () => isTreeMode.value,
  treeMetaFor: (id) => listData.treeMeta(id),
  toggleTreeNode: tree.toggleTreeNode,
});

provide(GENERIC_LIST_GROUP_CONTEXT, {
  isNodeExpanded: grouping.isNodeExpanded,
  toggleNodeExpanded: grouping.toggleNodeExpanded,
  isSummableColumn: totals.isSummableColumn,
  formatSubtotal: totals.formatSubtotal,
  loadMore: (node) => listData.loadMore(node),
});
</script>

<style scoped>
.generic-list-container {
  display: flex;
  flex-direction: column;
  height: 100%;
  width: 100%;
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  overflow: hidden;
  box-shadow: var(--shadow-md);
  backdrop-filter: blur(12px);
}

.list-error {
  display: flex;
  align-items: center;
  gap: var(--spacing-sm);
  margin: var(--spacing-md);
  padding: var(--spacing-sm) var(--spacing-md);
  border: 1px solid var(--color-danger-border);
  border-left-width: 4px;
  border-radius: var(--radius-control);
  background: var(--color-danger-bg);
  color: var(--color-text);
}
.list-error-text { flex: 1; }
.list-error-action {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  color: var(--color-text);
  font: inherit;
  padding: 4px 10px;
  cursor: pointer;
}

/* Table */
.table-wrapper {
  flex: 1;
  position: relative;
  overflow: auto;
}
.table-wrapper.is-fetching tbody { opacity: 0.7; transition: opacity 0.15s ease 0.2s; }

.premium-table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  table-layout: fixed;
}

/* .body-tr/.body-td, les cellules d'édition en ligne et les actions de ligne vivent dans
   GenericListRow.vue / GenericListGroupHeaderRow.vue, l'en-tête dans list/ListHeader.vue (frontière
   de scope Vue : un style scoped ne s'applique qu'aux éléments du template DE CE composant, et à la
   racine de ses enfants directs). */

.icon-add {
  width: 16px;
  height: 16px;
}

.add-row-tr {
  background-color: transparent;
  cursor: pointer;
  transition: background-color var(--transition-fast);
  border-bottom: 1px solid var(--color-border);
}

.add-row-tr:hover {
  background-color: var(--color-hover);
}

.add-row-td {
  padding: 8px 16px;
}

.add-row-wrapper {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--color-accent);
  font-size: var(--text-sm);
  font-weight: 600;
}

/* Bouton « Ajouter une ligne… » : aucun habillage de bouton, toute la largeur de la cellule. */
.add-row-btn {
  width: 100%;
  padding: 0;
  border: none;
  background: none;
  font-family: inherit;
  text-align: left;
  cursor: pointer;
}

.empty-td {
  text-align: center;
  padding: 40px;
  color: var(--color-text-muted);
  font-size: var(--text-md);
}

/* Ligne de total (voir listConfig.showColumnTotals). */
.footer-total-tr {
  background-color: var(--color-bg-muted);
  border-top: 2px solid var(--color-border);
}

.footer-total-td {
  padding: 8px 16px;
  font-size: var(--text-sm);
  font-weight: 700;
  color: var(--color-text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  border-right: 1px solid var(--color-border);
  /* Convention comptable, même choix que .inline-number : les colonnes non numériques restent
     vides sur cette ligne, l'alignement n'y change donc rien de visible. */
  text-align: right;
}

.actions-td {
  width: 40px !important;
  min-width: 40px !important;
  max-width: 40px !important;
  padding: 0 4px !important;
  text-align: center;
  position: sticky;
  right: 0;
  background-color: var(--color-surface);
  backdrop-filter: blur(8px);
  z-index: 9;
  border-left: 1px solid var(--color-border);
}

/* Colonnes figées à gauche (voir listConfig.frozenColumns) : au-dessus des cellules non figées de la
   même ligne, opaques pour masquer ce qui défile en dessous ; le positionnement (left) est posé en
   inline. Ligne de démarcation sur la dernière. */
.footer-total-td.column-frozen {
  z-index: 9;
  background-color: var(--color-bg-muted);
}

.footer-total-td.column-frozen-last {
  box-shadow: 1px 0 0 var(--color-border-strong);
}
</style>
