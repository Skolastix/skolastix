<template>
  <div class="generic-list-container" ref="rootRef">
    <!-- Barre d'actions de LISTE (voir architecture.md §22.D) — TOUJOURS visible (contrairement à
         avant, où elle n'existait que pour une ressource déclarant une action "report") : porte
         désormais aussi le badge de sélection, "Regrouper par" et "Filtrer", remontés depuis la
         barre de pagination du bas pour rester visibles sans avoir à faire défiler la table. Même
         hauteur que .list-pagination (voir CSS) — les deux barres encadrent la table symétriquement. -->
    <!-- Barre compacte (voir architecture.md § 15.AG, useCompactToolbar) : dès que son contenu
         déborde, chaque bouton n'affiche plus que son icône (.toolbar-label masqués). -->
    <div class="list-actions-bar" :class="{ 'is-compact': toolbarCompact }" ref="actionsBarRef">
      <div class="list-actions-left">
        <span
          v-if="isMultiSelectAllowed && selectedIds.size > 0"
          class="toolbar-badge selection-badge"
          :title="$gettext('%{count} sélectionné(s)', { count: selectedIds.size })"
        >
          <span class="toolbar-label">{{ $gettext('%{count} sélectionné(s)', { count: selectedIds.size }) }}</span>
          <span class="toolbar-compact-only"><BaseIcon name="check" /> {{ selectedIds.size }}</span>
          <button
            v-if="canExtendSelectionToAllFiltered"
            type="button"
            class="select-all-link"
            :title="$gettext('Tout sélectionner %{count}', { count: filteredItems.length })"
            @click="selectAllFiltered"
          >
            <span class="toolbar-label">{{ $gettext('Tout sélectionner %{count}', { count: filteredItems.length }) }}</span>
            <span class="toolbar-compact-only">{{ $gettext('Tout (%{count})', { count: filteredItems.length }) }}</span>
          </button>
        </span>
        <GenericListGroupByPicker
          v-if="listConfig?.showGroupByWidget !== false && !isTreeMode"
          :modelValue="internalGroupBy"
          :candidateFields="groupableFields"
          @update:modelValue="internalGroupBy = $event"
        />
        <GenericListFilterPicker
          v-if="listConfig?.showFilterWidget !== false"
          :predefined-filters="listConfig?.predefinedFilters || []"
          :custom-filters="customFilters"
          :active-predefined-names="activePredefinedNames"
          :active-custom-ids="activeCustomIds"
          :current-user-id="currentUserId"
          :has-custom-domain="adhocCustomDomain.length > 0"
          @toggle-predefined="togglePredefinedFilter"
          @toggle-custom="toggleCustomFilter"
          @open-custom-builder="openCustomFilterModal(null)"
          @delete-custom-filter="deleteCustomFilter"
          @clear-custom-domain="adhocCustomDomain = []"
        />
        <!-- Bascule Vue arbre / Vue liste (voir listConfig.treeBy) — seulement si le panneau
             déclare treeBy ; masque le picker de regroupement pendant que l'arbre est actif
             (les deux ne peuvent jamais être affichés en même temps, voir isTreeMode). -->
        <button
          v-if="listConfig?.treeBy"
          type="button"
          class="tree-mode-toggle-btn"
          :class="{ active: isTreeMode }"
          :title="isTreeMode ? $gettext('Vue arbre') : $gettext('Vue liste')"
          :aria-label="isTreeMode ? $gettext('Vue arbre') : $gettext('Vue liste')"
          @click="treeModeEnabled = !treeModeEnabled"
        >
          <BaseIcon :name="isTreeMode ? 'git-branch' : 'list'" /> <span class="toolbar-label">{{ isTreeMode ? $gettext('Vue arbre') : $gettext('Vue liste') }}</span>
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
        :loading="actionsMenuPending || dataExchangePending"
        :tooltip="$gettext('Actions')"
        @select="onActionsMenuSelect"
      >
        <template #icon><BaseIcon name="cog" /></template>
        {{ $gettext('Actions') }}
      </DropdownMenuButton>
    </div>

    <!-- Conteneur de table avec scroll -->
    <div class="table-wrapper" :class="{ 'is-scrolled': tableScrolled }" ref="tableWrapperRef" @scroll="onScroll">
      <table class="premium-table" :style="{ minWidth: totalTableWidth + 'px' }">
        <!-- table-layout: fixed résout normalement les largeurs de colonnes à partir des cellules de
             la PREMIÈRE ligne — avec un en-tête à sur-en-têtes (plusieurs <tr>, rowspan/colspan
             mêlés, voir headerRows), cette résolution devient peu fiable : une colonne étroite
             "cachée" dans un colspan de la ligne 0 peut se retrouver bien plus large que sa largeur
             déclarée (constaté : une colonne à width:32px rendue à ~87px). Un <colgroup> est la
             seule source de largeur que l'algorithme "fixed" consulte AVANT toute ligne, quelle que
             soit la structure de l'en-tête — la solution normale pour ce cas, pas un contournement. -->
        <colgroup>
          <col v-if="isMultiSelectAllowed" style="width: 40px;" />
          <col v-if="isTreeMode" style="width: 28px;" />
          <col v-for="col in visibleColumns" :key="'colgroup-' + col.key" :style="{ width: (col.width || 150) + 'px' }" />
          <col style="width: 40px;" />
        </colgroup>
        <thead>
          <!-- En-tête(s) : une ligne par profondeur de sur-en-tête (voir listConfig.columnGroups /
               headerRows) — une seule ligne, comportement inchangé, quand aucun groupe n'est déclaré. -->
          <tr
            v-for="(row, rowIdx) in headerRows"
            :key="'header-row-' + rowIdx"
            class="header-tr"
          >
            <template v-for="cell in row" :key="cell.kind === 'group' ? cell.key : cell.kind === 'column' ? 'col-' + cell.column.key : cell.kind">
              <!-- Case à cocher de sélection groupée (toujours ligne 0, étirée sur toute la hauteur de l'en-tête) -->
              <th
                v-if="cell.kind === 'checkbox'"
                class="header-th checkbox-th"
                :class="{ 'column-frozen': frozenColumnCount > 0 }"
                :rowspan="cell.rowspan"
                :style="{ width: '40px', textAlign: 'center', padding: '8px 4px', ...(frozenColumnCount > 0 ? { position: 'sticky', left: '0px' } : {}) }"
              >
                <input
                  type="checkbox"
                  :checked="isAllSelected"
                  :aria-label="$gettext('Tout sélectionner')"
                  :ref="(el) => { selectAllCheckbox = el as HTMLInputElement | null }"
                  @change="toggleSelectAll(($event.target as HTMLInputElement).checked)"
                />
              </th>

              <!-- Colonne dépli/repli de la vue arbre (voir listConfig.treeBy) — purement visuelle,
                   pas d'interaction en en-tête, symétrique de la colonne case-à-cocher. -->
              <th
                v-else-if="cell.kind === 'tree-toggle'"
                class="header-th"
                :rowspan="cell.rowspan"
                :style="{ width: '28px' }"
              ></th>

              <!-- Cellule de sur-en-tête (regroupement thématique, non interactive) -->
              <th v-else-if="cell.kind === 'group'" class="header-th header-group-th" :colspan="cell.colspan">
                <span class="th-label">{{ cell.label }}</span>
              </th>

              <!-- Cellule de colonne réelle : tri, redimension, glisser-déposer (désactivé si
                   columnGroupsActive), positionnée à la ligne correspondant à la profondeur de son
                   chemin de groupe et étirée jusqu'en bas via rowspan -->
              <th
                v-else-if="cell.kind === 'column'"
                :style="{ width: cell.column.width ? cell.column.width + 'px' : 'auto', ...(frozenLeftStyle(cell.index) || {}) }"
                class="header-th"
                :class="{ 'column-frozen': frozenLeftStyle(cell.index), 'column-frozen-last': isLastFrozenColumn(cell.index), 'is-numeric': isNumericColumn(cell.column.key), 'is-sorted': sortBy === cell.column.key }"
                :rowspan="cell.rowspan"
                :aria-sort="sortBy === cell.column.key ? (sortDesc ? 'descending' : 'ascending') : undefined"
                :draggable="!columnGroupsActive"
                @dragstart="onDragStart($event, cell.index)"
                @dragover.prevent="onDragOver($event, cell.index)"
                @drop="onDrop($event, cell.index)"
              >
                <!-- Tri (sauf si isColumnSortable renvoie false — voir FormField.sortable /
                     ColumnConfig.sortable) : un vrai <button> pour le clavier et les lecteurs
                     d'écran (audit RGAA § 2.2), annoncé « Nom, bouton, tri croissant » grâce à
                     l'aria-sort du <th>. La souris passe par le <div> qui l'entoure (même
                     toggleSort, qu'Entrée/Espace sur le bouton atteignent aussi par remontée du
                     clic) : le bouton est en pointer-events: none, car Firefox ne démarre jamais un
                     glisser-déposer depuis un <button> — le réordonnancement des colonnes au
                     glisser (draggable du <th>) y serait sinon impossible depuis le libellé. -->
                <div
                  class="th-content"
                  :class="{ 'th-content-not-sortable': !isColumnSortable(cell.column.key) }"
                  @click="toggleSort(cell.column.key)"
                >
                  <component
                    :is="isColumnSortable(cell.column.key) ? 'button' : 'span'"
                    :type="isColumnSortable(cell.column.key) ? 'button' : undefined"
                    class="th-sort-btn"
                  >
                    <span class="th-label">{{ cell.column.label }}</span>
                    <span v-if="cell.column.help" class="help-tooltip-wrapper" @click.stop>
                      <span class="help-icon" aria-hidden="true">?</span>
                      <span class="help-tooltip tooltip-bottom" v-html="renderMarkdown(cell.column.help)"></span>
                    </span>
                    <!-- Pas de placeholder ↕ tant que la colonne n'est pas triée : inutile de
                         réserver sa place, le libellé profite de l'espace libéré (la largeur de la
                         colonne, elle, reste calculée comme avant — voir App.vue::buildColumnsConfig,
                         qui prévoit déjà une marge pour cet indicateur qu'il soit affiché ou non). -->
                    <!-- Flèche de tri : pleine sur la colonne triée ; sur une autre colonne triable,
                         au survol seulement (indice du clic possible), sans réserver sa place. -->
                    <span class="sort-indicator" v-if="sortBy === cell.column.key">
                      <BaseIcon :name="sortDesc ? 'arrow-down' : 'arrow-up'" />
                    </span>
                    <span class="sort-indicator sort-hint" v-else-if="isColumnSortable(cell.column.key)" aria-hidden="true">
                      <BaseIcon name="arrow-up" />
                    </span>
                  </component>
                  <!-- Entonnoir (architecture.md § 15.AO) : au survol de l'en-tête, ou au focus du
                       clavier, sans réserver sa place le reste du temps. Ouvre « Filtre personnalisé »
                       avec une condition sur cette colonne, en ET à la fin, curseur dans la valeur.
                       Le clic s'arrête ici : il ne trie pas la colonne. -->
                  <button
                    v-if="isColumnFilterable(cell.column.key)"
                    type="button"
                    class="th-filter-btn"
                    :title="$gettext('Filtrer sur « %{label} »', { label: cell.column.label })"
                    :aria-label="$gettext('Filtrer sur « %{label} »', { label: cell.column.label })"
                    draggable="false"
                    @click.stop="openCustomFilterModal(cell.column.key)"
                    @mousedown.stop
                  >
                    <BaseIcon name="filter" />
                  </button>
                </div>

                <!-- Poignée de redimensionnement manuel -->
                <div
                  class="resize-handle"
                  @mousedown.stop.prevent="startResize($event, cell.column.key)"
                ></div>
              </th>

              <!-- Colonne Actions / sélecteur de colonnes (toujours ligne 0, étirée sur toute la
                   hauteur de l'en-tête) -->
              <th v-else-if="cell.kind === 'actions'" class="header-th actions-th" :rowspan="cell.rowspan">
                <div class="actions-header-wrapper" style="justify-content: center;">

                  <!-- Sélecteur de colonnes (déplacé dans l'en-tête Action) -->
                  <div class="column-selector-wrapper" :ref="(el) => { dropdownRef = el as HTMLElement | null }">
                    <button
                      type="button"
                      class="btn-icon-only-flat"
                      :title="$gettext('Gérer les colonnes')"
                      :aria-label="$gettext('Gérer les colonnes')"
                      :aria-expanded="showDropdown ? 'true' : 'false'"
                      @click.stop="toggleDropdown"
                    >
                      <svg xmlns="http://www.w3.org/2000/svg" class="icon-columns-settings" fill="none" viewBox="0 0 24 24" stroke="currentColor" width="16" height="16" aria-hidden="true">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6V4m0 2a2 2 0 100 4m0-4a2 2 0 110 4m-6 8a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4m6 6v10m6-2a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4" />
                      </svg>
                    </button>

                    <!-- Téléporté et positionné par Floating UI (voir architecture.md § 15.K) : resté
                         dans la table, il était coupé par la zone défilante qui l'entoure. Prend la
                         hauteur de son contenu, l'ascenseur n'apparaît que si la fenêtre est trop
                         basse (fitViewportHeight). Ref par fonction, comme dropdownRef : posé dans le
                         v-for de l'en-tête, un ref par nom y deviendrait un tableau. -->
                    <Teleport to="body">
                    <div v-if="showDropdown" class="column-dropdown glass-morphism" :style="columnDropdownStyle" :ref="(el) => { columnDropdownRef = el as HTMLElement | null }">
                      <div class="dropdown-header">{{ $gettext('Affichage des colonnes') }}</div>
                      <div class="dropdown-list">
                        <label v-for="col in internalColumns" :key="col.key" class="dropdown-item">
                          <input
                            type="checkbox"
                            :checked="col.visible"
                            @change="toggleColumnVisibility(col.key)"
                          />
                          <span>{{ col.label }}</span>
                        </label>
                      </div>
                    </div>
                    </Teleport>
                  </div>
                </div>
              </th>
            </template>
          </tr>

        </thead>
        
        <tbody>
          <!-- Espace virtuel haut -->
          <tr v-if="isVirtualMode && virtualPaddingTop > 0">
            <td :colspan="visibleColumns.length + (isMultiSelectAllowed ? 2 : 1) + (isTreeMode ? 1 : 0)" :style="{ height: virtualPaddingTop + 'px', padding: 0, border: 'none' }"></td>
          </tr>

          <!-- Ligne virtuelle interactive "+ Ajouter une ligne" — clic sur toute la ligne, et un vrai
               bouton pour le clavier (audit RGAA § 2.2) ; .stop : sinon la ligne émettrait « add »
               une seconde fois. -->
          <tr v-if="!listConfig?.disableAdd && (!isVirtualMode || virtualStartIndex === 0)" class="add-row-tr" @click="$emit('add')">
            <td :colspan="visibleColumns.length + (isMultiSelectAllowed ? 2 : 1) + (isTreeMode ? 1 : 0)" class="add-row-td">
              <button type="button" class="add-row-wrapper add-row-btn" @click.stop="$emit('add')">
                <svg xmlns="http://www.w3.org/2000/svg" class="icon-add" fill="none" viewBox="0 0 24 24" stroke="currentColor" width="14" height="14" aria-hidden="true">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M12 4v16m8-8H4" />
                </svg>
                <span>{{ listConfig?.addLabel || $gettext('Ajouter une ligne...') }}</span>
              </button>
            </td>
          </tr>

          <tr v-if="!isGrouped && displayedItems.length === 0" class="empty-tr">
            <td :colspan="visibleColumns.length + (isMultiSelectAllowed ? 2 : 1) + (isTreeMode ? 1 : 0)" class="empty-td">
              {{ $gettext('Aucune donnée à afficher.') }}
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
               feuilles rendues via GenericListRow (même composant, même comportement que ci-dessus). -->
          <template v-else>
            <GenericListGroupHeaderRow v-for="node in pagedGroupTree" :key="node.path" :node="node">
              <template v-for="(_, slotName) in $slots" #[slotName]="slotProps" :key="slotName">
                <slot :name="slotName" v-bind="slotProps" />
              </template>
            </GenericListGroupHeaderRow>
            <tr v-if="pagedGroupTree.length === 0" class="empty-tr">
              <td :colspan="visibleColumns.length + (isMultiSelectAllowed ? 2 : 1) + (isTreeMode ? 1 : 0)" class="empty-td">
                {{ $gettext('Aucune donnée à afficher.') }}
              </td>
            </tr>
          </template>

          <!-- Espace virtuel bas -->
          <tr v-if="isVirtualMode && virtualPaddingBottom > 0">
            <td :colspan="visibleColumns.length + (isMultiSelectAllowed ? 2 : 1) + (isTreeMode ? 1 : 0)" :style="{ height: virtualPaddingBottom + 'px', padding: 0, border: 'none' }"></td>
          </tr>
        </tbody>

        <!-- Ligne de total en pied de tableau (voir listConfig.showColumnTotals) : somme des
             lignes actuellement AFFICHÉES (displayedItems), pas de l'ensemble filtré — toujours en
             lecture seule, aucun binding d'édition contrairement au corps du tableau. Masqué en
             mode groupé (isGrouped) : les sous-totaux par groupe (voir GenericListGroupHeaderRow)
             le rendent redondant et son calcul (displayedItems) devient sans objet. -->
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
              :title="columnTotals[col.key] !== undefined && columnAggregator(col.key) === 'avg' ? $gettext('Moyenne') : undefined"
            >
              {{ formatColumnTotal(col.key) }}
            </td>
            <td class="footer-total-td actions-td"></td>
          </tr>
        </tfoot>
      </table>
    </div>

    <!-- Système de Pagination — masqué si listConfig.enableFrontEndPagination === false (voir son
         commentaire dans l'interface ListConfig) : perPage est alors forcé à 10000 ("Tout"), donc
         cette barre n'aurait plus rien à piloter (pas de page à naviguer, pas de taille de page à
         choisir). -->
    <div v-if="listConfig?.enableFrontEndPagination !== false" class="list-pagination">
      <div class="pagination-left">
        <span class="toolbar-badge">{{ displayedCount > 1 ? $gettext('%{count} éléments sur %{total}', { count: displayedCount, total: filteredItems.length }) : $gettext('%{count} élément sur %{total}', { count: displayedCount, total: filteredItems.length }) }}</span>
        <label class="per-page-selector">
          <span class="per-page-text">{{ $gettext('Afficher') }}</span>
          <select v-model="perPage" class="select-custom">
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
      <div class="pagination-right" v-if="!isUnlimitedPerPage">
        <span class="pagination-info">
          {{ $gettext('Page %{page} sur %{total}', { page: currentPage, total: totalPages }) }}
        </span>
        <div class="pagination-buttons">
          <BaseButton 
            variant="secondary" iconOnly 
            :disabled="currentPage === 1"
            :title="$gettext('Première page')" :aria-label="$gettext('Première page')"
            @click="currentPage = 1"
          >
            <template #icon><BaseIcon name="chevrons-left" /></template>
          </BaseButton>
          <BaseButton 
            variant="secondary" iconOnly 
            :disabled="currentPage === 1"
            :title="$gettext('Page précédente')" :aria-label="$gettext('Page précédente')"
            @click="currentPage--"
          >
            <template #icon><BaseIcon name="chevron-left" /></template>
          </BaseButton>
          <BaseButton 
            variant="secondary" iconOnly 
            :disabled="currentPage === totalPages || totalPages === 0"
            :title="$gettext('Page suivante')" :aria-label="$gettext('Page suivante')"
            @click="currentPage++"
          >
            <template #icon><BaseIcon name="chevron-right" /></template>
          </BaseButton>
          <BaseButton 
            variant="secondary" iconOnly 
            :disabled="currentPage === totalPages || totalPages === 0"
            :title="$gettext('Dernière page')" :aria-label="$gettext('Dernière page')"
            @click="currentPage = totalPages"
          >
            <template #icon><BaseIcon name="chevrons-right" /></template>
          </BaseButton>
        </div>
      </div>
    </div>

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
        @success="onImportWizardSuccess"
      />
    </BaseModal>

    <GenericListCustomFilterModal
      v-model="showCustomFilterModal"
      :resource="props.title"
      :fields="props.fields || []"
      :initial-domain="adhocCustomDomain"
      :append-field="customFilterAppendField"
      :resolve-fields="resolveResourceFields"
      @apply="onCustomFilterApplied"
      @saved="onCustomFilterSaved"
    />
  </div>
</template>

<script setup lang="ts">
import BaseIcon from './BaseIcon.vue';
import { ref, shallowRef, reactive, computed, watch, nextTick, onMounted, onUnmounted, provide, inject } from 'vue';
import { listReadFields } from '../utils/listFields';
import DurationInput from './DurationInput.vue';
import SearchableSelect from './SearchableSelect.vue';
import SearchableMultiSelect from './SearchableMultiSelect.vue';
import BaseToggle from './BaseToggle.vue';
import BaseButton from './BaseButton.vue';
import OwnedRelationField from './widgets/OwnedRelationField.vue';
import { runReportAction } from '../services/reportPrint';
import DropdownMenuButton, { type DropdownMenuItem } from './DropdownMenuButton.vue';
import BaseModal from './BaseModal.vue';
import GenericWizard from './widgets/GenericWizard.vue';
import { tableToTsv } from '../utils/clipboardTable';
import { pasteToImportUpload } from '../utils/dataExchange';
import DataExportDialog from './DataExportDialog.vue';
import { useNotificationStore } from '../stores/notifications';
import GenericListRow from './GenericListRow.vue';
import GenericListGroupHeaderRow from './GenericListGroupHeaderRow.vue';
import GenericListGroupByPicker from './GenericListGroupByPicker.vue';
import GenericListFilterPicker from './GenericListFilterPicker.vue';
import GenericListCustomFilterModal from './GenericListCustomFilterModal.vue';
import { GENERIC_LIST_ROW_CONTEXT, type RowAction } from './genericListRowContext';
import { GENERIC_LIST_GROUP_CONTEXT } from './genericListGroupContext';
import { resolveWidget } from './widgets/registry';
import { formatDuration, formatNumber } from '../utils/format';
import { isoWeekOf, localDateOfTimestamp, mondayOfWeek } from '../utils/date';
import { evaluateDomain, isFieldFilterableInDomain, type DomainNode } from '../utils/domain';
import { conditionOf, evaluateCondition, rowDecorationClasses, selectionConditionMet, sortByOrder, type UiCondition } from '../utils/fieldExpressions';
import { richTextToPlain } from '../utils/richText';
import { fallbackRelationLabel, relationNameOf, relationNamesOf } from '../utils/relationNames';
import { buildDomainContext, type ResolveResourceFields } from '../utils/domainContext';
import * as api from '../services/api';
import { getAppHost } from '../modules/registry';
import { $gettext, $ngettext } from '../i18n';
import { useFloatingDropdown } from '../composables/useFloatingDropdown';
import { useCompactToolbar } from '../composables/useCompactToolbar';
import { useRevealInPanel } from '../composables/usePanelFocus';

interface ColumnDef {
  key: string;
  label: string;
  width?: number;
  visible?: boolean;
  help?: string;
}

interface FormField {
  key: string;
  label: string;
  type: 'text' | 'number' | 'boolean' | 'date' | 'select' | 'color' | 'duration' | 'multiselect' | 'richtext' | 'json' | 'binary';
  required?: boolean;
  readOnly?: boolean;
  // Condition déclarative (booléen ou domaine sur la ligne, utils/fieldExpressions.ts).
  readOnlyExpr?: UiCondition;
  placeholder?: string;
  min?: number;
  max?: number;
  step?: string;
  options?: Array<{ value: any; label: string }>;
  help?: string;
  resource?: string;
  parentField?: string;
  widget?: string;
  widgetParams?: any;
  // false uniquement si déclaré explicitement côté backend (info={"sortable": False}) — triable
  // par défaut, comme aujourd'hui.
  sortable?: boolean;
  // Même principe que sortable ci-dessus, pour la zone de saisie de la ligne de filtrage (voir
  // isColumnFilterable) — false uniquement si déclaré explicitement (info={"filterable": False}).
  filterable?: boolean;
  // Pour un champ type: "duration" dont 0 minute est une valeur valide ("modalité non utilisée") —
  // voir DurationInput.vue::getDurationOptions.
  durationIncludeZero?: boolean;
  // Texte long (colonne `Text`, generic.py) : cellule multiligne (InlineTextArea.vue).
  multiline?: boolean;
  // Date-heure affichée comme texte (champs techniques, App.vue::technicalFieldDef) : regroupée par
  // jour, semaine, mois… comme une date (isDateGroupField).
  dateTime?: boolean;
  // Capacité publiée par le modèle (generic.py::_publish_capabilities) ; sortable et filterable
  // sont plus haut.
  groupable?: boolean;
  // Champ technique (audit) : champ du modèle comme un autre, absent seulement de la fiche générée
  // sans mise en page (GenericForm.vue).
  technical?: boolean;
}

interface ColumnConfig {
  visibleByDefault?: boolean;
  // Retire la colonne de ce panneau, sélecteur compris. Une entrée qui ne porte que `hidden` ne
  // fait pas de `listConfig.columns` une liste blanche : `{course_ids: {hidden: true}}` garde
  // toutes les autres colonnes (architecture.md § 15.J, « Colonnes retirées »).
  hidden?: boolean;
  overrideLabel?: string;
  // Booléen, ou condition déclarative (domaine sur la ligne, utils/fieldExpressions.ts).
  readOnly?: UiCondition;
  required?: boolean;
  help?: string;
  // Largeur (px) qui prime sur celle de la colonne d'origine (voir defaultColumnWidth) — même
  // convention que ColumnDef.width, surchargeable par panneau via listConfig.columns.
  width?: number;
  // Exclut cette colonne de la ligne de total en pied de tableau (voir ListConfig.showColumnTotals)
  // même si elle est numérique — sans effet si showColumnTotals n'est pas activé.
  hideTotal?: boolean;
  // Agrégat du pied de tableau et des sous-totaux de groupe : `sum` (défaut) ou `avg`, la
  // moyenne des valeurs renseignées (attributs `sum` / `avg` d'une colonne d'Odoo). Se déclare
  // aussi sur la colonne d'un widget relationnel (`widgetParams.columns`).
  aggregator?: 'sum' | 'avg';
  // Surcharge, propre à ce panneau, du sortable déclaré côté backend (FormField.sortable) — un clic
  // sur l'en-tête ne déclenche alors pas de tri (voir isColumnSortable/toggleSort). Sans cette clé,
  // c'est le sortable du champ (par défaut true) qui s'applique.
  sortable?: boolean;
  // Même principe, pour la zone de saisie de la ligne de filtrage (voir isColumnFilterable) —
  // surcharge propre à ce panneau du filterable déclaré côté backend (FormField.filterable).
  filterable?: boolean;
  // Pour une colonne _ids représentant une relation possédée (voir generic.py::parentField) :
  // listConfig complet de la popin CRUD ouverte sur la ressource enfant — même structure que le
  // listConfig d'un panneau GenericList classique (columns, editableInline, disableAdd, ...),
  // simplement imbriquée ici plutôt que déclarée à un nouvel endroit. Voir GenericListModal.vue.
  listConfig?: ListConfig;
}

interface ListConfig {
  // Liste détail (ui.json, panneau `role: "detail"`) : champ du maître qui la filtre — lu par
  // App.vue pour charger les lignes, et ici pour se montrer quand les panneaux sont empilés.
  filterFromMasterField?: string;
  rowActions?: RowAction[];
  editableInline?: boolean;
  allowMultiSelect?: boolean;
  disableAdd?: boolean;
  disableDelete?: boolean;
  // Texte du bouton d'ajout (« Ajouter un responsable »), à la place de « Ajouter une ligne… »
  // (`create_text` d'une liste intégrée, widgetParams.createText).
  addLabel?: string;
  // Ordre des lignes tant que l'utilisateur n'a pas trié par une colonne (`default_order` d'Odoo) :
  // `"begin_date desc, id"`, valeurs vides en dernier.
  defaultOrder?: string;
  // Décorations de ligne (`decoration-*` d'Odoo) : `{ muted: [["state", "=", "past"]] }` ; chaque
  // condition vraie (domaine sur la ligne, utils/fieldExpressions.ts) ajoute sa classe (muted,
  // danger, warning, success, info, bf, it). `parent.<champ>` y désigne un champ de
  // `decorationParent` (fiche d'une liste intégrée).
  decorations?: Record<string, UiCondition>;
  decorationParent?: any;
  // Masque « Dupliquer » pour cet écran (architecture.md § 15.AM), même si le modèle est duplicable.
  disableDuplicate?: boolean;
  disableEditModal?: boolean;
  // Sélectionne toutes les lignes par défaut dès leur premier chargement (voir le watch sur
  // `items` plus bas) — défaut false, sans effet si allowMultiSelect est false. Premier
  // consommateur : ListPreviewField.vue (widget "list_preview", étape de review du wizard
  // d'affectation des professeurs), où tout est proposé pré-coché et l'utilisateur décoche ce
  // qu'il veut exclure — mais c'est un paramètre générique de listConfig, réutilisable par
  // n'importe quel autre panneau/widget qui voudrait le même comportement.
  selectAllLine?: boolean;
  // Affiche une ligne de total en pied de tableau, sommant chaque colonne numérique affichée (voir
  // ColumnConfig.hideTotal pour exclure une colonne précise) — somme sur les lignes actuellement
  // affichées (displayedItems), pas sur l'ensemble filtré.
  showColumnTotals?: boolean;
  // Sur-en-têtes de colonnes (regroupement thématique, imbriqué sur plusieurs niveaux) : une entrée
  // par colonne concernée, du libellé le plus englobant au plus précis. Incompatible avec le
  // réordonnancement des colonnes par glisser-déposer (désactivé automatiquement si non vide) — le
  // sélecteur d'affichage/masquage des colonnes reste, lui, toujours actif.
  columnGroups?: Record<string, string[]>;
  // Fige les N premières colonnes visibles à gauche (façon "volets figés" d'Excel) : au scroll
  // horizontal, elles restent affichées, les autres colonnes défilent "derrière" elles. Fige par
  // POSITION, pas par identité de champ — si l'utilisateur réordonne les colonnes par
  // glisser-déposer, ce sont les nouvelles N premières qui deviennent figées. 0/absent = aucune
  // colonne figée (comportement actuel, inchangé). Voir frozenColumnLeftOffsets/frozenLeftStyle.
  frozenColumns?: number;
  // Regroupement de lignes façon Odoo (voir GROUP_BY_GRANULARITIES / groupTree) : liste ORDONNÉE de
  // clés de champ ("field" ou "field:granularité" pour un champ date, ex "created_at:month") — le
  // premier niveau de nesting est le premier élément. Un champ one2many "possédé", json ou binary
  // est silencieusement ignoré s'il apparaît ici (voir isFieldGroupable) — ce n'est qu'une
  // valeur INITIALE, l'utilisateur peut la changer en direct via le widget (voir showGroupByWidget),
  // sans jamais muter cette prop (voir internalGroupBy).
  groupBy?: string[];
  // Profondeur de regroupement dépliée par défaut au chargement (0 = tout replié, défaut). Un
  // niveau déjà basculé manuellement par l'utilisateur (voir manuallyToggledPaths) prévaut ensuite
  // sur cette valeur par défaut, jusqu'au prochain changement de groupBy.
  autoExpandLevel?: number;
  // Affiche le widget de sélection des champs de regroupement (voir GenericListGroupByPicker.vue),
  // dans la barre du haut, à côté du widget "Filtrer" — true par défaut.
  showGroupByWidget?: boolean;
  // Affiche le widget "Filtrer" (voir GenericListFilterPicker.vue) — true par défaut ; false pour
  // une liste intégrée à une fiche (widget one2many, OwnedRelationField.vue).
  showFilterWidget?: boolean;
  // Filtres prédéfinis proposés dans le widget "Filtrer" (voir GenericListFilterPicker.vue), en plus
  // des filtres personnalisés persistés (CustomFilter, backend/app/core/models/custom_filter.py) — propre
  // au PANEL (pas seulement à la resource : deux panels peuvent partager un resourceKey avec des
  // predefinedFilters différents). Domaine au format arbre ET/OU (voir utils/domain.ts, même
  // notation Odoo que IrModelAccess.domain côté backend), limité aux champs directs de la ressource.
  predefinedFilters?: Array<{ name: string; domain: DomainNode }>;
  // true par défaut : pagination classique, avec sa barre dédiée en bas (nombre par page, "Page X
  // sur Y", navigation). `false` force la ressource entière sur une seule "page" — même mécanisme
  // que l'option "Tout" du sélecteur "Afficher N par page" (voir isVirtualMode : fenêtrage DOM
  // virtuel, pas un vrai rendu de milliers de lignes à la fois) — et masque toute la barre du bas,
  // devenue sans objet (plus de page à naviguer, plus de taille de page à choisir). Pensé pour un
  // panneau qui n'a de toute façon jamais assez de lignes pour justifier une pagination (ex: une
  // liste de préférences bornée par nature), où cette barre ne ferait qu'occuper de la place.
  enableFrontEndPagination?: boolean;
  columns?: Record<string, ColumnConfig>;
  // Émet `update-item` dès updateInline (chaque changement de cellule), au lieu d'attendre que le
  // focus quitte toute la ligne (voir onRowFocusOut) — défaut false, comportement de tout panneau
  // CRUD classique inchangé (le blur-jusqu'à-la-ligne bat plusieurs éditions de cellules en UN
  // seul PATCH). N'a de sens que pour un panneau sans coût réseau par émission, typiquement
  // list_preview (ListPreviewField.vue, lignes transitoires en mémoire, jamais un vrai PATCH) —
  // seul consommateur à ce jour : sans lui, la correction croisée entre lignes
  // (ListPreviewField.vue::applyCrossRowRules) n'apparaît qu'au clic en dehors de la ligne éditée,
  // pas au moment même du choix (bug constaté sur le picker de sous-mode par tag, voir
  // SearchableMultiSelect.vue::itemModeOptions).
  immediateInlineUpdate?: boolean;
  // Vue arbre parent/enfant (voir treeOrderedItems ci-dessous) : nom d'un champ many2one
  // AUTO-RÉFÉRENT de la ressource (ex: "parent_id" pour courses) — chaque ligne dont ce champ
  // pointe vers une autre ligne DU MÊME jeu filtré devient son enfant, dépliable/repliable.
  // Incompatible avec groupBy (voir isTreeMode) : une valeur de champ à regrouper par bucket et une
  // hiérarchie de lignes réelles sont deux idées différentes, jamais actives en même temps —
  // groupBy prévaut si l'utilisateur en choisit un explicitement via le picker pendant que treeBy
  // est configuré. Réutilise GenericListRow.vue tel quel (une ligne = un vrai enregistrement
  // éditable, contrairement au regroupement dont les lignes de tête sont synthétiques) : seule la
  // CONSTRUCTION de l'ordre d'affichage diffère (parent/enfant plutôt que bucket de valeur), le
  // rendu de chaque ligne reste identique au mode plat.
  // Profondeur dépliée par défaut au chargement de CE panneau, partagée avec le regroupement
  // (voir autoExpandLevel/isNodeExpanded plus haut) : 0 = tout replié, valeur par défaut. Les deux
  // modes ont une notion de niveau 0-based comparable (GroupNode.level / TreeMeta.level), pas de
  // raison d'avoir un réglage séparé pour l'arbre. Un nœud déjà basculé manuellement (voir
  // treeExpandedIds) prévaut ensuite sur cette valeur par défaut.
  treeBy?: string;
}

// Granularités de troncature disponibles pour regrouper par un champ "date" (suffixe
// "field:granularité" dans ListConfig.groupBy, voir GroupByLevel/parseGroupByLevel) — "month" est la
// maille par défaut si omise sur un champ date, comme Odoo (DEFAULT_INTERVAL du client web).
type DateGroupGranularity = 'day' | 'week' | 'month' | 'quarter' | 'year';

// Un niveau de regroupement résolu (une entrée de `internalGroupBy`, dérivée d'une chaîne
// ListConfig.groupBy) — `granularity` n'a de sens que pour un champ FormField.type === 'date'.
interface GroupByLevel {
  key: string;
  granularity?: DateGroupGranularity;
}

function renderMarkdown(md: string | undefined): string {
  if (!md) return '';
  let html = md;
  html = html.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  
  // Echap HTML pour securite
  html = html
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');

  // Inline markdown
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/\*([^*]+)\*/g, '<em>$1</em>');
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  
  // Listes et retours ligne
  const lines = html.split('\n');
  let inList = false;
  const processedLines: string[] = [];
  
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();
    if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
      const content = trimmed.substring(2);
      if (!inList) {
        inList = true;
        processedLines.push('<ul><li>' + content + '</li>');
      } else {
        processedLines.push('<li>' + content + '</li>');
      }
    } else {
      if (inList) {
        inList = false;
        processedLines.push('</ul>');
      }
      processedLines.push(trimmed + (i < lines.length - 1 && trimmed ? '<br/>' : ''));
    }
  }
  if (inList) {
    processedLines.push('</ul>');
  }
  
  return processedLines.join('\n');
}

const props = defineProps<{
  // Exécution d'une action de ligne par le parent (liste intégrée sans ressource propre, voir
  // RowAction) ; à défaut, appel de la méthode sur l'enregistrement de la ligne (ressource `title`).
  rowActionHandler?: (action: RowAction, item: any) => Promise<void>;
  title: string;
  columns: ColumnDef[];
  items: any[];
  fields?: FormField[];
  listConfig?: ListConfig;
  // Restauration de sélection depuis l'URL (voir architecture.md, "URLs profondes") — appliquée
  // une seule fois dès que `items` se peuple pour cette ressource (voir watch dédié plus bas),
  // puis la sélection redevient un état purement interactif classique.
  initialSelectedIds?: Array<string | number>;
  // Restauration du reste de l'état d'URL (domaine de filtre, regroupement, tri, pagination) — voir
  // urlState.ts::UrlListState. Contrairement à initialSelectedIds, ne dépend d'aucune donnée déjà
  // chargée : appliqué de façon synchrone dès le changement de ressource (voir watch dédié plus
  // bas), pas gating sur `items`.
  initialListState?: {
    domain?: DomainNode;
    groupBy?: string[];
    sort?: { key: string; desc: boolean } | null;
    perPage?: number | null;
    page?: number | null;
  };
  // Demandé avant d'appliquer un changement de sélection (voir architecture.md § 15.AI) : la
  // liste principale d'une feuille « liste + formulaire » le reçoit d'App.vue (confirmLeave), pour
  // qu'un clic sur une autre ligne ne fasse pas perdre la saisie en cours du formulaire. `false` :
  // la sélection revient à ce qu'elle était.
  beforeSelectionChange?: () => Promise<boolean>;
  // Le parent sait supprimer une sélection (écoute `delete-many`) : la barre d'actions affiche
  // alors « Supprimer » dès qu'une ligne est sélectionnée (voir architecture.md § 15.AJ).
  bulkDelete?: boolean;
  // Le parent sait dupliquer une sélection (écoute `duplicate`) et le modèle le permet (schéma,
  // droit de création) : le menu « Actions » propose « Dupliquer » (voir architecture.md § 15.AM).
  duplicable?: boolean;
}>();

const emit = defineEmits<{
  (e: 'add'): void;
  (e: 'edit', item: any): void;
  (e: 'delete', item: any): void;
  // Suppression des lignes sélectionnées (voir architecture.md § 15.AJ) — bouton « Supprimer » de
  // la barre d'actions, présent seulement si le parent la gère (prop bulkDelete).
  (e: 'delete-many', items: any[]): void;
  // Duplication des lignes sélectionnées (voir architecture.md § 15.AM) — prop `duplicable`.
  (e: 'duplicate', items: any[]): void;
  (e: 'update-item', item: any): void;
  (e: 'row-click', item: any): void;
  (e: 'selection-change', ids: any[]): void;
  // Accusé de réception de initialSelectedIds — voir architecture.md, "URLs profondes". Sans ça,
  // App.vue n'a aucun moyen de savoir quand une sélection restaurée depuis l'URL a été consommée
  // : la même instance de GenericList (réutilisée pour toute ressource affichée dans ce panneau,
  // voir App.vue) recevrait sinon indéfiniment le même initialSelectedIds périmé à chaque
  // changement de ressource suivant, et l'appliquerait à nouveau à tort (bug réel observé : une
  // sélection restaurée sur les Classes se retrouvait réappliquée en changeant d'onglet vers les
  // Enseignants).
  (e: 'initial-selection-applied'): void;
  // Accusé de réception de initialListState — même raison d'être que initial-selection-applied
  // ci-dessus, pour le domaine/regroupement/tri/pagination restaurés depuis l'URL.
  (e: 'initial-list-state-applied'): void;
  // Émis à chaque changement de domaine/regroupement/tri/pagination — App.vue les reflète dans
  // l'URL (voir services/urlState.ts), même principe que selection-change pour les ids.
  (e: 'list-state-change', state: {
    domain: DomainNode;
    groupBy: string[];
    sort: { key: string; desc: boolean } | null;
    perPage: number;
    page: number;
  }): void;
  // Champs lus sur une ligne (colonnes visibles, filtre, regroupement, tri, conditions) : le parent
  // qui charge des lignes projetées (`?fields=`, App.vue) les redemande avec ceux qui manquent
  // (utils/listFields.ts, audit FRONT-1).
  (e: 'needed-fields', names: string[]): void;
}>();

const isMultiSelectAllowed = computed(() => {
  return props.listConfig?.allowMultiSelect !== false;
});

const isEditableInline = computed(() => {
  return props.listConfig?.editableInline !== false;
});

const totalTableWidth = computed(() => {
  const colsWidth = visibleColumns.value.reduce((acc, col) => acc + (col.width || 150), 0);
  const checkboxWidth = isMultiSelectAllowed.value ? 40 : 0;
  const actionsWidth = 40;
  return colsWidth + checkboxWidth + actionsWidth;
});

// Voir listConfig.frozenColumns.
const frozenColumnCount = computed(() => Math.max(0, props.listConfig?.frozenColumns || 0));

// Offset gauche cumulé (px) de chaque colonne visible qui EST effectivement figée (les
// frozenColumnCount premières) — undefined pour une colonne non figée. Inclut la largeur de la
// case à cocher (si présente) comme point de départ : dès qu'au moins une colonne est figée, la
// case à cocher doit elle aussi rester visible, sans quoi les colonnes figées se retrouveraient
// détachées à droite d'une case à cocher qui a défilé.
const frozenColumnLeftOffsets = computed<(number | undefined)[]>(() => {
  const count = frozenColumnCount.value;
  const offsets: (number | undefined)[] = [];
  let acc = count > 0 && isMultiSelectAllowed.value ? 40 : 0;
  visibleColumns.value.forEach((col, idx) => {
    if (idx < count) {
      offsets.push(acc);
      acc += (col.width || 150);
    } else {
      offsets.push(undefined);
    }
  });
  return offsets;
});

// Style à appliquer à la cellule (th/td) d'index `index` dans visibleColumns si elle est figée,
// undefined sinon — même mécanisme sticky que la colonne Actions, déjà figée à droite (voir
// .actions-th/.actions-td), mais côté gauche et sur un nombre de colonnes variable.
function frozenLeftStyle(index: number): { position: 'sticky'; left: string } | undefined {
  const left = frozenColumnLeftOffsets.value[index];
  return left === undefined ? undefined : { position: 'sticky', left: left + 'px' };
}

function isLastFrozenColumn(index: number): boolean {
  return frozenColumnCount.value > 0 && index === frozenColumnCount.value - 1;
}

function isColumnReadOnly(key: string, item?: any): boolean {
  if (!isEditableInline.value) return true;
  const colConf = props.listConfig?.columns?.[key];
  if (colConf?.readOnly === true) return true;
  // Condition déclarative de la colonne (domaine sur la ligne, utils/fieldExpressions.ts — audit
  // SEP-2), `parent` étant la fiche qui contient la liste.
  const scope = { model: item, parent: props.listConfig?.decorationParent };
  if (conditionOf(colConf?.readOnly) && item && evaluateCondition(colConf?.readOnly, scope)) return true;
  // Repli sur le readOnly déclaré côté backend (ex: related_field readOnly=True) — statique, ou
  // une expression PAR LIGNE (`model` = la ligne courante), même convention que GenericForm.vue
  // (voir ui.json, ex. Teacher.preferred_subject_id) : déclarée une seule fois sur le modèle
  // Python (info={"readOnlyExpr": ...}), elle s'applique alors identiquement à toute vue qui
  // liste cette ressource, formulaire ou liste, sans rien à redéclarer côté appelant.
  const fieldDef = getFieldDef(key);
  if (fieldDef?.readOnly === true) return true;
  return !!item && evaluateCondition(fieldDef?.readOnlyExpr, scope);
}

// Capacité publiée par le modèle pour chaque champ (generic.py::_publish_capabilities : jamais une
// relation multiple, qui n'a pas d'ordre), que ce panneau peut surcharger
// (listConfig.columns[key].sortable, prioritaire).
function isColumnSortable(key: string): boolean {
  const colConf = props.listConfig?.columns?.[key];
  if (colConf?.sortable === false) return false;
  if (colConf?.sortable === true) return true;
  return getFieldDef(key)?.sortable !== false;
}

function isColumnRequired(key: string): boolean {
  const colConf = props.listConfig?.columns?.[key];
  return colConf?.required === true;
}

// Clic sur une ligne — ou touche Entrée sur la ligne focalisée (voir onRowKeydown) : un
// KeyboardEvent porte les mêmes target/ctrlKey/metaKey/shiftKey, donc le même comportement.
function onRowClick(item: any, event: MouseEvent | KeyboardEvent) {
  const target = event.target as HTMLElement;

  // Si c'est un clic d'action (boutons, swatches), on ignore pour l'action spécifique
  if (
    target.closest('button') || 
    target.closest('.inline-color-swatch-wrapper') || 
    target.closest('.btn-action')
  ) {
    return;
  }

  const isCheckboxClick = !!target.closest('.checkbox-td');
  const isSelectionShortcut = event.ctrlKey || event.metaKey || event.shiftKey;

  // Si c'est un clic normal sur un input ou un select (hors checkbox-td), on ignore pour laisser l'édition en ligne
  if (!isCheckboxClick && (target.closest('input') || target.closest('select'))) {
    const inputEl = (target.closest('input') || target.closest('select')) as HTMLInputElement | HTMLSelectElement;
    // readOnly n'existe pas sur HTMLSelectElement (l'attribut HTML readonly est d'ailleurs ignoré
    // par tous les navigateurs sur <select> — seul disabled compte pour cet élément).
    const isReadOnly = inputEl instanceof HTMLInputElement && inputEl.readOnly;
    if (inputEl && !inputEl.disabled && !isReadOnly) {
      if (!isSelectionShortcut) {
        return;
      }
    }
  }

  if (!isMultiSelectAllowed.value) {
    selectedIds.value.clear();
    selectedIds.value.add(item.id);
    lastClickedItem.value = item;
    emit('row-click', item);
    return;
  }

  // Si clic sur la checkbox ou sa cellule : 
  // - Clic normal ou Ctrl+Clic : coche/décoche la ligne, mais n'ouvre pas le formulaire d'édition
  // - Shift+Clic : sélectionne la plage de lignes correspondante
  if (isCheckboxClick && isMultiSelectAllowed.value) {
    event.preventDefault();
    toggleRowSelection(item, event.shiftKey);
    return;
  }

  // EDT Raccourcis page 41 pour le clic hors checkbox
  if ((event.ctrlKey || event.metaKey) && isMultiSelectAllowed.value) {
    event.preventDefault();
    if (selectedIds.value.has(item.id)) {
      selectedIds.value.delete(item.id);
    } else {
      selectedIds.value.add(item.id);
    }
    lastClickedItem.value = item;
    return;
  }

  if (event.shiftKey && isMultiSelectAllowed.value) {
    event.preventDefault();
    if (lastClickedItem.value) {
      const rangeItems = rangeSelectableItems();
      const idx1 = rangeItems.findIndex(x => x.id === lastClickedItem.value.id);
      const idx2 = rangeItems.findIndex(x => x.id === item.id);
      if (idx1 !== -1 && idx2 !== -1) {
        const start = Math.min(idx1, idx2);
        const end = Math.max(idx1, idx2);
        for (let i = start; i <= end; i++) {
          selectedIds.value.add(rangeItems[i].id);
        }
      } else {
        selectedIds.value.add(item.id);
      }
    } else {
      selectedIds.value.add(item.id);
    }
    lastClickedItem.value = item;
    return;
  }

  // Clic normal sur le reste de la ligne -> sélectionne uniquement cette ligne et ouvre le formulaire d'édition
  selectedIds.value.clear();
  selectedIds.value.add(item.id);
  lastClickedItem.value = item;
  emit('row-click', item);
}

// Bascule la sélection d'UNE ligne comme sa case à cocher : Maj étend la plage depuis la dernière
// ligne cliquée (sans jamais rien désélectionner), sinon coche ou décoche la ligne seule. Un seul
// chemin pour le clic dans la cellule de la case (onRowClick), la case elle-même
// (onRowCheckboxClick) et la touche Espace sur une ligne focalisée (onRowKeydown).
function toggleRowSelection(item: any, extendRange: boolean) {
  if (extendRange) {
    if (lastClickedItem.value) {
      const rangeItems = rangeSelectableItems();
      const idx1 = rangeItems.findIndex(x => x.id === lastClickedItem.value.id);
      const idx2 = rangeItems.findIndex(x => x.id === item.id);
      if (idx1 !== -1 && idx2 !== -1) {
        const start = Math.min(idx1, idx2);
        const end = Math.max(idx1, idx2);
        for (let i = start; i <= end; i++) {
          selectedIds.value.add(rangeItems[i].id);
        }
      } else {
        selectedIds.value.add(item.id);
      }
    } else {
      selectedIds.value.add(item.id);
    }
  } else if (selectedIds.value.has(item.id)) {
    selectedIds.value.delete(item.id);
  } else {
    selectedIds.value.add(item.id);
  }
  lastClickedItem.value = item;
}

// Case à cocher d'une ligne (clic, ou Espace quand elle a le focus). Pas de preventDefault : il
// annulerait le basculement natif APRÈS le rendu de Vue et désynchroniserait la case de la
// sélection (le défaut constaté par l'audit RGAA § 2.2). On recale plutôt la case sur la
// sélection, qui diffère de son état natif dans un seul cas : un Maj+clic sur une ligne déjà
// sélectionnée (la plage ne désélectionne jamais, voir toggleRowSelection).
function onRowCheckboxClick(item: any, event: MouseEvent) {
  toggleRowSelection(item, event.shiftKey);
  (event.target as HTMLInputElement).checked = selectedIds.value.has(item.id);
}

function getFieldDef(key: string): FormField | undefined {
  return props.fields?.find(f => f.key === key);
}

// Champ découpé par jour, semaine, mois… au regroupement : une date, ou une date-heure (`dateTime`,
// champs techniques — voir App.vue::technicalFieldDef).
function isDateGroupField(field: FormField | undefined): boolean {
  return field?.type === 'date' || field?.dateTime === true;
}

// Widget d'une colonne (widgets/registry.ts::resolveWidget) : celui déclaré par le champ, sinon le
// défaut de sa nature relationnelle ; null pour un champ rendu d'après son type.
function resolvedCellWidget(key: string) {
  const field = getFieldDef(key);
  return field ? resolveWidget(field.widget, field, 'list') : null;
}

function getWidgetComponent(key: string): any {
  return resolvedCellWidget(key)?.component ?? null;
}

function getWidgetName(key: string): string | undefined {
  return resolvedCellWidget(key)?.name;
}

// Colonne triée sur ce qu'elle affiche et non sur sa valeur : une liste de choix (libellé de
// l'option) ou une relation (nom de l'enregistrement lié, lu dans `relation_names`) — trier une
// colonne « Professeur » par identifiant donnait un ordre sans rapport avec les noms affichés.
function sortsByLabel(fieldDef: FormField | undefined): boolean {
  return Boolean(fieldDef && (fieldDef.type === 'select' || fieldDef.options || fieldDef.resource));
}

function getDisplayValue(item: any, key: string): string {
  const val = item[key];
  if (val === undefined || val === null) return '';
  const fieldDef = getFieldDef(key);
  if (fieldDef && (fieldDef.options || fieldDef.resource)) {
    // Libellé d'une option, sinon, pour une relation, le nom lu dans la ligne (`relation_names`).
    const labelOf = (v: any): string | undefined => fieldDef.options?.find(o => String(o.value) === String(v))?.label
      ?? (fieldDef.resource ? relationNameOf(item, key, v) : undefined);
    if (Array.isArray(val)) return val.map(v => labelOf(v) ?? String(v)).join(', ');
    const label = labelOf(val);
    if (label !== undefined) return label;
  }
  // Texte mis en forme : son texte brut (copie, tri, filtre local), jamais ses balises.
  if (fieldDef?.type === 'richtext') return richTextToPlain(String(val));
  return String(val);
}

// Un champ est regroupable (listConfig.groupBy / GenericListGroupByPicker.vue) si le modèle le dit :
// capacité publiée pour chaque champ (generic.py::_publish_capabilities, comme `groupable` chez
// Odoo) — ni un one2many, ni un JSON, ni un fichier, ni un texte long. Un many2many l'est : il met
// la ligne dans chacun de ses groupes (voir bucketRows).
function isFieldGroupable(field: FormField): boolean {
  return field.groupable !== false;
}

const GROUP_BY_GRANULARITIES: DateGroupGranularity[] = ['day', 'week', 'month', 'quarter', 'year'];

// Parse une entrée ListConfig.groupBy ("field" ou "field:granularité") en GroupByLevel, en
// ignorant silencieusement une clé de champ inconnue ou non regroupable (voir isFieldGroupable) —
// listConfig.groupBy n'est qu'une valeur initiale, jamais revalidée à la main par l'appelant.
function parseGroupByEntry(entry: string): GroupByLevel | null {
  const [key, granRaw] = entry.split(':');
  const field = getFieldDef(key);
  if (!field || !isFieldGroupable(field)) return null;
  if (!isDateGroupField(field)) return { key };
  const granularity = GROUP_BY_GRANULARITIES.includes(granRaw as DateGroupGranularity)
    ? (granRaw as DateGroupGranularity)
    : 'month';
  return { key, granularity };
}

// reactive() (pas un Map brut) : les lectures via rowSource() dans le template doivent redéclencher
// un rendu quand une édition est mise en brouillon (voir updateInline ci-dessous).
const pendingUpdates = reactive(new Map<string, any>());

// Source de lecture d'une cellule éditable : le brouillon en attente s'il existe, sinon l'item
// lui-même. Nécessaire car `item` peut être un proxy Vue en LECTURE SEULE (ex: items sourcés depuis
// useQuery() côté App.vue, voir son commentaire sur genericListQuery) — le muter en place échoue
// silencieusement (avertissement "Set operation ... failed: target is readonly", sans exception),
// ce qui envoyait jusqu'ici la valeur D'AVANT l'édition au serveur (l'ancien mécanisme mutait
// `item` puis recopiait aussitôt cet `item` non modifié dans pendingUpdates).
function rowSource(item: any): any {
  return pendingUpdates.get(item.id) || item;
}

function flushPendingUpdate(itemId: any) {
  if (pendingUpdates.has(itemId)) {
    emit('update-item', pendingUpdates.get(itemId));
    pendingUpdates.delete(itemId);
  }
}

// Filet de sécurité générique : flush de TOUT brouillon d'édition en attente, pas seulement celui
// d'une ligne précise — voir onUnmounted plus bas pour le premier appelant (démontage du
// composant) et toggleTreeNode (vue arbre) pour le second. Nécessaire partout où focusout n'est
// pas un signal fiable à 100% (l'ordre exact mousedown -> blur -> réorganisation du DOM peut
// varier), jamais un simple copier-coller de la boucle entre ces deux appelants.
function flushAllPendingUpdates() {
  for (const [, draft] of pendingUpdates) {
    emit('update-item', draft);
  }
  pendingUpdates.clear();
}

function updateInline(item: any, key: string, value: any) {
  const current = rowSource(item);
  if (current[key] === value) return;
  pendingUpdates.set(item.id, { ...current, [key]: value });
  // Voir ListConfig.immediateInlineUpdate : pas de blur à attendre pour un panneau sans coût
  // réseau par émission (list_preview) — le brouillon est de toute façon flushé immédiatement,
  // le passage par pendingUpdates ci-dessus ne sert alors qu'à fusionner plusieurs clés modifiées
  // dans le même tick (rowSource ci-dessus).
  if (props.listConfig?.immediateInlineUpdate) {
    flushPendingUpdate(item.id);
  }
}

function onRowFocusOut(item: any, event: FocusEvent) {
  const tr = event.currentTarget as HTMLElement;
  // Le focus passe d'un champ à un autre de la même ligne : on attend, pour envoyer toutes ses
  // modifications en un seul PATCH. Le <tr> lui-même ne compte pas (focalisable depuis la
  // navigation au clavier, voir onRowKeydown) : revenir sur la ligne, au clic sur une cellule non
  // éditable comme au clavier, c'est quitter l'édition — le brouillon part, comme avant que la
  // ligne ne soit focalisable (le focus allait alors au <body>).
  if (event.relatedTarget && event.relatedTarget !== tr && tr.contains(event.relatedTarget as Node)) {
    return;
  }

  flushPendingUpdate(item.id);
}

// Largeur par défaut pour un type de colonne intrinsèquement étroit (voir totalTableWidth/
// startResize : sans width explicite, une colonne retombe sur un partage ~150px, beaucoup trop
// large pour un simple nombre ou un bouton d'icône) — seulement un repli, une largeur explicite
// (ui.json ColumnConfig.width, ou déjà posée sur la colonne d'origine) garde toujours priorité.
function defaultColumnWidth(key: string): number | undefined {
  const fieldDef = getFieldDef(key);
  if (!fieldDef) return undefined;
  if (fieldDef.widget === 'relation_browser') return 70;
  if (fieldDef.type === 'number') return 100;
  return undefined;
}

// Gestion des colonnes internes (pour réordonner/redimensionner localement)
const internalColumns = ref<ColumnDef[]>([]);

// Sans `deep` (audit FRONT-2) : `fields` porte les options des relations, donc l'enregistrement complet
// de chaque ressource liée (`rawData`) ; un `watch` profond les parcourait tous à chaque rendu. Les
// trois sources ne sont jamais modifiées sur place (configuration des écrans, champs recalculés par
// App.vue à chaque rendu) : un changement de référence suffit.
watch([() => props.columns, () => props.listConfig, () => props.fields], () => {
  const columnsConfig = props.listConfig?.columns || {};
  // Colonnes retirées par le panneau (`hidden: true`) : jamais affichées ni proposées.
  const removedKeys = new Set(Object.keys(columnsConfig).filter(key => columnsConfig[key]?.hidden === true));
  // Liste blanche seulement si une entrée au moins décrit une colonne à garder : une config faite
  // uniquement de colonnes retirées laisse toutes les autres en place.
  const configKeys = Object.keys(columnsConfig).filter(key => !removedKeys.has(key));
  if (configKeys.length > 0) {
    // Si la config spécifie des colonnes précises, on filtre et on réordonne selon la config
    const mapped: ColumnDef[] = [];

    configKeys.forEach(key => {
      const originalCol = props.columns.find(c => c.key === key);
      if (originalCol) {
        const colConf = columnsConfig[key];
        const isVisible = colConf.visibleByDefault !== undefined
          ? colConf.visibleByDefault
          : true;

        const overrideLabel = colConf.overrideLabel || originalCol.label;

        mapped.push({
          ...originalCol,
          label: overrideLabel,
          width: colConf.width || originalCol.width || defaultColumnWidth(key) || undefined,
          visible: isVisible,
          help: colConf.help || originalCol.help
        });
      }
    });

    internalColumns.value = mapped;
  } else {
    // Comportement par défaut (conserver toutes les colonnes d'origine, sauf celles retirées)
    internalColumns.value = props.columns.filter(c => !removedKeys.has(c.key)).map(c => {
      return {
        ...c,
        width: c.width || defaultColumnWidth(c.key) || undefined,
        visible: c.visible !== false,
        help: c.help
      };
    });
  }
}, { immediate: true });

const visibleColumns = computed(() => {
  return internalColumns.value.filter(c => c.visible);
});

// Candidats du sélecteur de regroupement (GenericListGroupByPicker.vue) : TOUS les champs
// regroupables, y compris ceux dont la colonne n'est pas affichée (candidats = props.fields en
// entier, jamais visibleColumns — demandé explicitement).
const groupableFields = computed(() => (props.fields || []).filter(isFieldGroupable));

// Copie locale mutable de listConfig.groupBy (même patron que internalColumns ci-dessus) : la prop
// n'est qu'une valeur INITIALE, l'utilisateur la change en direct via GenericListGroupByPicker.vue
// sans jamais la muter. Une entrée invalide/non regroupable est silencieusement filtrée (voir
// parseGroupByEntry).
const internalGroupBy = ref<GroupByLevel[]>([]);

function applyConfiguredGroupBy() {
  internalGroupBy.value = (props.listConfig?.groupBy || [])
    .map(parseGroupByEntry)
    .filter((l): l is GroupByLevel => l !== null);
}
watch(() => props.listConfig?.groupBy, applyConfiguredGroupBy, { immediate: true, deep: true });
// Les champs arrivés après coup (schéma chargé) : le regroupement par défaut, écarté faute de champ
// connu, est réappliqué — mais seulement si aucun regroupement n'est actif, et seulement quand
// l'ENSEMBLE des champs change, jamais leurs options : les libellés d'une relation chargés après la
// restauration depuis l'URL (`?groupBy=teacher_ids`), ou rechargés après une modification,
// effaçaient sinon le regroupement en cours.
watch(() => (props.fields || []).map(f => f.key).join(','), () => {
  if (internalGroupBy.value.length === 0) applyConfiguredGroupBy();
});

const isGrouped = computed(() => internalGroupBy.value.length > 0);

// --- Vue arbre parent/enfant (voir ListConfig.treeBy) ---

// Bascule utilisateur "Vue arbre" / "Vue liste" (bouton toolbar, voir template) — treeBy configure
// la CAPACITÉ, ce booléen l'ACTIVATION effective ; true par défaut (l'intérêt de déclarer treeBy
// est de voir l'arbre au chargement), réversible sans perdre la config du panneau.
const treeModeEnabled = ref(true);

// isGrouped prévaut : si l'utilisateur choisit explicitement un regroupement par valeur via le
// picker (GenericListGroupByPicker.vue) pendant que treeBy est configuré, le regroupement gagne —
// jamais les deux rendus en même temps (voir ListConfig.treeBy).
const isTreeMode = computed(() => !!props.listConfig?.treeBy && treeModeEnabled.value && !isGrouped.value);

const TREE_ROOT_KEY = '__tree_root__';

// Regroupe filteredItems par valeur du champ treeBy — une ligne dont la valeur ne pointe vers
// AUCUNE autre ligne du jeu filtré (parent hors filtre/recherche, ou valeur nulle) est promue
// racine plutôt qu'orpheline invisible : le filtrage/tri texte existant (filteredItems) reste donc
// utilisable tel quel en amont, sans jamais faire disparaître silencieusement une ligne enfant.
const treeChildrenMap = computed(() => {
  const map = new Map<any, any[]>();
  if (!isTreeMode.value) return map;
  const field = props.listConfig!.treeBy!;
  const idsInSet = new Set(filteredItems.value.map(r => r.id));
  for (const row of filteredItems.value) {
    const parentId = row[field];
    const key = (parentId === null || parentId === undefined || !idsInSet.has(parentId)) ? TREE_ROOT_KEY : parentId;
    if (!map.has(key)) map.set(key, []);
    map.get(key)!.push(row);
  }
  return map;
});

const treeRootRows = computed(() => treeChildrenMap.value.get(TREE_ROOT_KEY) || []);

// État de dépli/repli par id de ligne (pas par path comme manuallyToggledPaths : un id de ligne
// réelle est déjà une clé stable à travers les reconstructions, contrairement à un bucket de
// regroupement). Un clic utilisateur inverse le défaut (autoExpandLevel) pour CE nœud.
const treeExpandedIds = ref<Set<any>>(new Set());

// Même seuil que le regroupement (autoExpandLevel, voir isNodeExpanded/ListConfig ci-dessus) —
// un seul paramètre "profondeur dépliée par défaut" pour les deux modes plutôt qu'un booléen
// séparé pour l'arbre : les deux ont une notion de niveau 0-based comparable (GroupNode.level /
// TreeMeta.level, racine = 0), pas de raison de dupliquer ce réglage.
function isTreeNodeExpanded(id: any, level: number): boolean {
  const manuallyToggled = treeExpandedIds.value.has(id);
  const defaultExpanded = level < autoExpandLevel.value;
  return manuallyToggled ? !defaultExpanded : defaultExpanded;
}

function toggleTreeNode(id: any) {
  // Flush AVANT de réorganiser l'arbre, jamais après : déplier/replier change la liste de lignes
  // affichées autour de CETTE ligne (ses enfants apparaissent/disparaissent juste en dessous
  // d'elle dans displayedItems), un remaniement de structure de la même famille que le démontage
  // du composant (voir onUnmounted/flushAllPendingUpdates) — sur lequel focusout seul n'est déjà
  // pas fiable à 100% (voir son commentaire). Un brouillon d'édition en attente sur N'IMPORTE
  // QUELLE ligne actuellement affichée ne doit jamais dépendre de l'ordre exact entre ce clic et
  // un éventuel focusout, donc flush total plutôt que scopé à la seule ligne togglée.
  flushAllPendingUpdates();
  const next = new Set(treeExpandedIds.value);
  if (next.has(id)) {
    next.delete(id);
  } else {
    next.add(id);
  }
  treeExpandedIds.value = next;
}

interface TreeMeta { level: number; hasChildren: boolean; expanded: boolean; }

// Métadonnées (profondeur, présence d'enfants, état déplié) par id de ligne — calculées sur
// L'INTÉGRALITÉ de l'arbre (pas seulement la page courante, voir pagedTreeRootRows) : une ligne
// doit connaître son niveau même repliée, pour l'indentation au moment où son parent est déplié.
const treeMetaById = computed(() => {
  const metaMap = new Map<any, TreeMeta>();
  if (!isTreeMode.value) return metaMap;
  const childrenMap = treeChildrenMap.value;
  function walk(parentKey: any, level: number) {
    for (const row of (childrenMap.get(parentKey) || [])) {
      metaMap.set(row.id, { level, hasChildren: childrenMap.has(row.id), expanded: isTreeNodeExpanded(row.id, level) });
      walk(row.id, level + 1);
    }
  }
  walk(TREE_ROOT_KEY, 0);
  return metaMap;
});

function treeMetaFor(id: any): TreeMeta | null {
  return treeMetaById.value.get(id) || null;
}

// Dropdown colonnes
const showDropdown = ref(false);
const dropdownRef = ref<HTMLElement | null>(null);
const columnDropdownRef = ref<HTMLElement | null>(null);
const { dropdownStyle: columnDropdownStyle } = useFloatingDropdown(dropdownRef, columnDropdownRef, showDropdown, {
  placement: 'bottom-end',
  matchAnchorWidth: false,
  fitViewportHeight: true,
});

function toggleDropdown() {
  showDropdown.value = !showDropdown.value;
}

function toggleColumnVisibility(key: string) {
  const col = internalColumns.value.find(c => c.key === key);
  if (col) {
    col.visible = !col.visible;
  }
}

// Click outside pour fermer le dropdown
function handleClickOutside(event: MouseEvent) {
  const target = event.target as Node;
  // Le menu est téléporté hors de dropdownRef : un clic DANS le menu n'est pas un clic extérieur.
  if (dropdownRef.value && !dropdownRef.value.contains(target) && !columnDropdownRef.value?.contains(target)) {
    showDropdown.value = false;
  }
}

// Multisélection (Actions groupées & Raccourcis EDT p.41)
const selectedIds = ref<Set<number | string>>(new Set());
const lastClickedItem = ref<any>(null);
const selectAllCheckbox = ref<HTMLInputElement | null>(null);

// Dernière sélection annoncée au parent — pour la rétablir si beforeSelectionChange refuse.
let lastEmittedSelection: Array<number | string> = [];
let revertingSelection = false;

function sameSelection(a: Array<number | string>, b: Array<number | string>): boolean {
  if (a.length !== b.length) return false;
  const set = new Set(a);
  return b.every(id => set.has(id));
}

watch(selectedIds, async (newVal) => {
  if (revertingSelection) {
    revertingSelection = false;
    return;
  }
  let ids = Array.from(newVal);
  if (props.beforeSelectionChange) {
    // Même sélection (ex. : re-clic sur la ligne déjà ouverte) : rien à annoncer — le parent
    // rechargerait la fiche par-dessus la saisie en cours.
    if (sameSelection(ids, lastEmittedSelection)) return;
    if (!(await props.beforeSelectionChange())) {
      revertingSelection = true;
      selectedIds.value = new Set(lastEmittedSelection);
      return;
    }
    ids = Array.from(selectedIds.value);
  }
  lastEmittedSelection = ids;
  emit('selection-change', ids);
}, { deep: true });

// ==========================================
// ACTIONS DE LISTE (voir architecture.md §22.D)
// ==========================================
// Déclarées dans __actions__ côté modèle avec scope="list" — même source que les actions de
// GenericForm.vue (GET /api/generic/{resource}/actions), simplement filtrée sur la portée : une
// action de LISTE n'a rien à faire sur un formulaire mono-enregistrement, et réciproquement.
// `props.title` EST la clé de ressource (App.vue lui passe activeAdminModel), d'où l'absence de
// prop supplémentaire à ajouter ici et à câbler dans App.vue.
const modelActions = ref<any[]>([]);
watch(() => props.title, async (resourceKey) => {
  modelActions.value = [];
  if (!resourceKey) return;
  try {
    modelActions.value = await api.fetchGenericActions(resourceKey);
  } catch {
    // Une ressource sans actions n'est pas une anomalie : la barre reste simplement masquée.
    modelActions.value = [];
  }
}, { immediate: true });

// Rapports disponibles pour cette ressource — plus de filtre sur `scope` (voir architecture.md
// §22.D) : une action "report" est désormais imprimable depuis n'importe quelle vue, seule la
// résolution des ids ci-dessous est propre à ce composant.
const listActions = computed(() =>
  modelActions.value.filter((action: any) => action.type === 'report')
);

// Sélection vide = toute la liste accessible (une RECHERCHE, filtrage silencieux par le moteur
// de droits). Sélection non vide = une DÉSIGNATION, et le backend refuse alors si l'un des
// identifiants est inaccessible plutôt que de rendre un document amputé (voir base.py::browse).
function resolveListPrintIds(): number[] {
  return Array.from(selectedIds.value)
    .map(Number)
    .filter((id) => !Number.isNaN(id));
}

// Restauration de sélection depuis l'URL — une seule fois par chargement de ressource (voir
// hasAppliedInitialSelection, réarmé plus bas au changement de `title`). Le `watch(selectedIds)`
// ci-dessus émet ensuite `selection-change` normalement : toute la chaîne en aval (App.vue,
// panneau détail maître/détail, PreferenceGrid, formulaire) réagit exactement comme pour un clic
// utilisateur, sans code spécifique à écrire pour ces cas.
const hasAppliedInitialSelection = ref(false);
// Le parent peut aussi demander une sélection en cours de route — ex. les copies juste créées par
// « Dupliquer » (App.vue::duplicateRecords, architecture.md § 15.AM) : un nouveau
// initialSelectedIds non vide réarme la restauration, appliquée aussitôt sur les lignes affichées.
watch(() => props.initialSelectedIds, (ids, previous) => {
  if (!ids || ids.length === 0 || ids === previous) return;
  hasAppliedInitialSelection.value = false;
  applyInitialSelection(props.items);
});
// Panneaux empilés (téléphone, usePanelFocus.ts) : une liste détail se montre quand une nouvelle
// sélection du maître lui donne ses lignes. Une liste maître ne demande rien (premier panneau).
useRevealInPanel(() => (props.listConfig?.filterFromMasterField ? props.items : null));
watch(() => props.items, (newItems) => applyInitialSelection(newItems), { immediate: true });

function applyInitialSelection(newItems: any[] | undefined) {
  if (hasAppliedInitialSelection.value) return;
  if (!newItems || newItems.length === 0) return;

  if (props.initialSelectedIds && props.initialSelectedIds.length > 0) {
    const validIds = newItems
      .map(item => item.id)
      .filter(id => props.initialSelectedIds!.some(rid => String(rid) === String(id)));
    hasAppliedInitialSelection.value = true;
    emit('initial-selection-applied');
    if (validIds.length === 0) return;
    // Une vue non multi-sélectionnable ne garde jamais que la première valeur valide, comme pour
    // un simple clic (voir onRowClick) — sans quoi une URL fournissant plusieurs ids sur une liste
    // à sélection unique laisserait un Set incohérent avec ce que l'UI peut normalement produire.
    selectedIds.value = new Set(isMultiSelectAllowed.value ? validIds : validIds.slice(0, 1));
    return;
  }

  // listConfig.selectAllLine (voir son commentaire dans l'interface ListConfig) : à défaut de
  // restauration depuis l'URL, sélectionne tout par défaut — sans effet si le multi-select est
  // désactivé, une vue à sélection unique n'a pas de notion cohérente de "tout sélectionné".
  if (props.listConfig?.selectAllLine && isMultiSelectAllowed.value) {
    hasAppliedInitialSelection.value = true;
    selectedIds.value = new Set(newItems.map(item => item.id));
  }
}

// Pagination — PAGINATION_ALL est un SENTINEL de position dans le sélecteur "Afficher N par page"
// ("Tout"), jamais une taille de page réelle : chaque endroit qui pagine sur perPage doit d'abord
// tester isUnlimitedPerPage et renvoyer l'ensemble COMPLET, non tronqué, sans jamais s'en servir
// comme borne de .slice()/Math.min() — une ressource peut légitimement dépasser cette valeur (voir
// totalPages/paginatedItems/pagedTreeRootRows/pagedGroupTree plus bas, qui suivent tous cette règle).
// listConfig.enableFrontEndPagination === false force ce sentinel dès l'initialisation ; voir aussi
// la restauration depuis l'URL plus bas (watch sur props.title), qui doit appliquer la même
// contrainte plutôt que de laisser un perPage restauré la contourner.
const PAGINATION_ALL = 10000;
const currentPage = ref(1);
const perPage = ref(props.listConfig?.enableFrontEndPagination === false ? PAGINATION_ALL : 30);
const isUnlimitedPerPage = computed(() => perPage.value === PAGINATION_ALL);

// ==========================================
// FILTRES (arbre ET/OU façon Odoo, voir GenericListFilterPicker.vue / utils/domain.ts)
// ==========================================
// Remplace l'ancienne recherche par colonne (une ligne de champs texte, filtrage substring) —
// combine : (a) les filtres prédéfinis de ce panel (listConfig.predefinedFilters, statiques), (b)
// les CustomFilter propres/partagés persistés (modèle backend, chargés par ressource), (c) un
// éventuel filtre construit dans la popin mais volontairement non enregistré ("filtre personnalisé
// actif"). (a)+(b) cochés se combinent en OU entre eux, puis en ET avec (c) — même hiérarchie que
// la barre de recherche Odoo (facettes cochées = OU, combinées en ET avec le champ de recherche
// libre).
interface CustomFilterRecord {
  id: number;
  name: string;
  domain: string | null;
  is_shared: boolean;
  is_auto_apply: boolean;
  user_id: number;
}

const customFilters = ref<CustomFilterRecord[]>([]);
const currentUserId = ref<number | null>(null);
const activePredefinedNames = ref<Set<string>>(new Set());
const activeCustomIds = ref<Set<number>>(new Set());
const adhocCustomDomain = ref<DomainNode>([]);
const showCustomFilterModal = ref(false);
// Champs d'une autre ressource (App.vue::getFormFieldsConfig) : sous-filtre d'un `any` sur une liste
// multiple, et contexte d'évaluation imbriqué. Absent hors de l'application (tests, aperçus) :
// l'opérateur « correspond à » n'est alors pas proposé.
const resolveResourceFields = inject<ResolveResourceFields | null>('resolveResourceFields', null);
// Enregistrements d'une ressource liée, lus à la demande pour un sous-filtre « correspond à »
// (`any`) appliqué (App.vue) : plus aucune ressource liée préchargée (audit FRONT-1).
const loadResourceRecords = inject<((resource: string) => Promise<Array<Record<string, unknown>>>) | null>('loadResourceRecords', null);
const relatedRecordsByResource = shallowRef<Record<string, Array<Record<string, unknown>>>>({});
const requestedRelatedResources = new Set<string>();
// Ressources liées que les `any` du filtre appliqué parcourent (sous-filtres imbriqués compris).
function anyResourcesOf(domain: unknown, fields: Array<{ key: string; resource?: string }> | undefined, found: Set<string>) {
  if (!Array.isArray(domain)) return;
  for (const token of domain) {
    if (!Array.isArray(token) || token[1] !== 'any') continue;
    const resource = fields?.find(f => f.key === token[0])?.resource;
    if (!resource) continue;
    found.add(resource);
    anyResourcesOf(token[2], resolveResourceFields?.(resource), found);
  }
}

// Colonne dont l'entonnoir a ouvert la popin (null : bouton « Filtre personnalisé… »).
const customFilterAppendField = ref<string | null>(null);

function openCustomFilterModal(fieldKey: string | null) {
  customFilterAppendField.value = fieldKey;
  showCustomFilterModal.value = true;
}

// Entonnoir d'en-tête : seulement pour une colonne dont le champ peut entrer dans un filtre — même
// règle que la liste des champs de la popin (isFieldFilterableInDomain).
function isColumnFilterable(key: string): boolean {
  const colConf = props.listConfig?.columns?.[key];
  if (colConf?.filterable === false) return false;
  const field = (props.fields || []).find(f => f.key === key);
  return !!field && isFieldFilterableInDomain(field);
}
const hasAppliedAutoFilters = ref(false);

const capabilities = ref<{ export: boolean; import: boolean }>({ export: false, import: false });
api.fetchWhoAmICached().then(who => {
  currentUserId.value = who.id;
  capabilities.value = who.capabilities ?? { export: false, import: false };
}).catch(() => {});

// ==========================================
// IMPORT ET EXPORT (menu « Importer / Exporter », Ctrl+C — voir architecture.md § 29)
// ==========================================
const notificationStore = useNotificationStore();
const dataExchangePending = ref(false);

// Lignes concernées, dans l'ordre affiché (filtres et tri appliqués, toutes pages confondues) : la
// sélection si elle existe, sinon toute la liste filtrée. Toujours des identifiants désignés : le
// filtrage de l'écran est évalué côté navigateur, le serveur ne pourrait pas le reproduire.
function displayedTargetItems(): any[] {
  if (selectedIds.value.size === 0) return filteredItems.value;
  return filteredItems.value.filter(item => selectedIds.value.has(item.id));
}

// Colonnes exportables : les colonnes visibles qui correspondent à un champ du modèle (les
// colonnes purement décoratives ou calculées côté navigateur n'ont pas d'équivalent serveur).
function exportableColumns() {
  return visibleColumns.value.filter(column => !!getFieldDef(column.key));
}

// Libellé selon ce que le compte peut faire : jamais d'action annoncée qu'il ne pourrait pas lancer.
const dataMenuLabel = computed(() => {
  if (capabilities.value.export && capabilities.value.import && !props.listConfig?.disableAdd) {
    return $gettext('Importer / Exporter');
  }
  return capabilities.value.export ? $gettext('Exporter') : $gettext('Importer');
});

const dataMenuItems = computed<DropdownMenuItem[]>(() => {
  if (!props.title) return [];
  const items: DropdownMenuItem[] = [];
  if (capabilities.value.export) {
    items.push(
      { id: 'export:xlsx', label: $gettext('Exporter (Excel, .xlsx)') },
      { id: 'export:ods', label: $gettext('Exporter (LibreOffice, .ods)') },
      { id: 'export:csv', label: $gettext('Exporter (CSV)') },
      { id: 'export-choose', label: $gettext('Exporter en choisissant les colonnes…') },
      {
        id: 'export-compatible:xlsx',
        label: $gettext('Exporter pour réimporter (Excel, .xlsx)'),
        title: $gettext('Avec la colonne « id » et les relations par identifiant : modifiez le fichier, puis réimportez-le pour mettre à jour ces lignes.'),
      },
    );
  }
  if (capabilities.value.import && !props.listConfig?.disableAdd) {
    items.push({ id: 'import', label: $gettext('Importer…') });
  }
  return items;
});

async function onDataMenuSelect(item: DropdownMenuItem) {
  const [kind, format] = item.id.split(':');
  if (kind === 'export') await exportList(format as api.ExportFormat);
  if (kind === 'export-compatible') await exportList(format as api.ExportFormat, true);
  if (kind === 'import') await openImportWizard();
  if (kind === 'export-choose') openExportDialog();
}

// --- Menu « Actions » de la barre (voir architecture.md § AK) ---
// Un seul menu, comme l'en-tête de la fiche (§ AH) : actions groupées métier, impression, export /
// import, puis Supprimer la sélection en dernière entrée, à part et en rouge.

// Enregistrements sélectionnés (objets complets), pour les conditions des actions groupées.
const selectedRecords = computed(() => {
  const byId = new Map(props.items.map((item: any) => [item.id, item]));
  return [...selectedIds.value].map(id => byId.get(id)).filter(Boolean);
});

// Actions groupées métier : `bulk_api` (méthode de classe, comme dans GenericPivot.vue, § 15.L) et
// `bulk_wizard` (assistant d'une autre ressource, ouvert sur la sélection, § 15.AK). Seulement sur
// une sélection, et si leur `condition` (évaluée sur le tableau `records`) est vraie.
const BULK_ACTION_TYPES = new Set(['bulk_api', 'bulk_wizard']);
const bulkActions = computed(() => {
  if (!selectedRecords.value.length) return [];
  return modelActions.value.filter((action: any) => BULK_ACTION_TYPES.has(action.type)).filter((action: any) => {
    // Condition déclarative sur la sélection (utils/fieldExpressions.ts — audit SEP-2).
    return selectionConditionMet(action.condition, selectedRecords.value);
  });
});

const actionsMenuItems = computed<DropdownMenuItem[]>(() => {
  const items: DropdownMenuItem[] = [];
  const count = selectedIds.value.size;
  for (const action of bulkActions.value) {
    items.push({ id: `bulk:${action.id}`, label: action.label || action.name });
  }
  // Rapports : la sélection si elle existe, sinon toute la liste accessible (resolveListPrintIds).
  const printSection = count ? `${$gettext('Imprimer')} (${count})` : $gettext('Imprimer');
  const printTitle = count
    ? $gettext('Imprimer uniquement les %{count} ligne(s) sélectionnée(s)', { count })
    : $gettext('Imprimer toute la liste (aucune ligne sélectionnée)');
  for (const action of listActions.value) {
    items.push({ id: `report:${action.id}`, label: action.label || action.name, section: printSection, title: printTitle });
  }
  // Export / import : même portée que l'impression pour l'export (sélection, sinon liste affichée).
  const dataSection = count && capabilities.value.export ? `${dataMenuLabel.value} (${count})` : dataMenuLabel.value;
  const exportTitle = count
    ? $gettext('Exporter uniquement les %{count} ligne(s) sélectionnée(s)', { count })
    : $gettext('Exporter toute la liste affichée (aucune ligne sélectionnée)');
  for (const item of dataMenuItems.value) {
    items.push({ ...item, id: `data:${item.id}`, section: dataSection, title: item.title || (item.id === 'import' ? undefined : exportTitle) });
  }
  // Dupliquer la sélection (§ 15.AM) : une seule requête, tout ou rien (App.vue).
  if (canDuplicate.value) {
    items.push({
      id: 'duplicate',
      label: $ngettext('Dupliquer la ligne sélectionnée', 'Dupliquer les %{count} lignes sélectionnées', count, { count }),
      separated: true,
    });
  }
  // Supprimer la sélection (§ 15.AJ) : une seule requête, tout ou rien, après confirmation (App.vue).
  if (canBulkDelete.value) {
    items.push({
      id: 'delete-many',
      label: $ngettext('Supprimer la ligne sélectionnée', 'Supprimer les %{count} lignes sélectionnées', count, { count }),
      danger: true,
      separated: true,
    });
  }
  return items;
});

const actionsMenuPending = ref(false);

async function onActionsMenuSelect(item: DropdownMenuItem) {
  if (item.id === 'delete-many') {
    emitDeleteSelection();
    return;
  }
  if (item.id === 'duplicate') {
    const items = selectedRows();
    if (items.length) emit('duplicate', items);
    return;
  }
  const separator = item.id.indexOf(':');
  const kind = item.id.slice(0, separator);
  const rest = item.id.slice(separator + 1);
  if (kind === 'data') {
    await onDataMenuSelect({ ...item, id: rest });
    return;
  }
  actionsMenuPending.value = true;
  try {
    if (kind === 'report') {
      const report = listActions.value.find((candidate: any) => String(candidate.id) === rest);
      if (report) await runReportAction(report, resolveListPrintIds());
    } else if (kind === 'bulk') {
      const action = bulkActions.value.find((candidate: any) => String(candidate.id) === rest);
      if (action) await runBulkAction(action);
    }
  } finally {
    actionsMenuPending.value = false;
  }
}

// `bulk_api` : même appel que GenericPivot.vue — `kwargs` (jamais `args`, collision avec
// l'injection de `db`) et le nom de paramètre générique `ids` (§ 15.L).
// `bulk_wizard` : ouvre l'assistant désigné par le même chemin qu'une feuille `action` du menu,
// avec la sélection en contexte (`active_model`, `active_ids`, § 15.AK). Le rechargement viendra de
// l'assistant lui-même (`resource:mutated` à sa dernière étape), pas d'ici : à ce stade rien n'a
// encore changé, l'utilisateur peut annuler.
async function runBulkAction(action: any) {
  if (action.type === 'bulk_wizard') {
    try {
      await getAppHost().triggerAction({
        resourceKey: action.resourceKey,
        actionId: action.actionId,
        context: { active_model: props.title, active_ids: resolveListPrintIds() },
      });
    } catch (error: any) {
      notificationStore.showNotification('error', error?.message || $gettext("Impossible d'ouvrir l'assistant."));
    }
    return;
  }
  try {
    await api.callClassMethod(props.title, action.id, { kwargs: { ids: resolveListPrintIds() } });
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: props.title } }));
  } catch (error: any) {
    notificationStore.showNotification('error', error?.message || $gettext("Échec de l'action."));
  }
}

// Export avec choix des colonnes et modèles d'export (DataExportDialog.vue).
const exportDialog = ref<{ ids: number[]; columns: { path: string; label: string }[] } | null>(null);

function openExportDialog() {
  exportDialog.value = {
    ids: displayedTargetItems().map(item => Number(item.id)).filter(id => !Number.isNaN(id)),
    columns: exportableColumns().map(column => ({ path: column.key, label: column.label })),
  };
}

// Ctrl+V (Cmd+V) : des lignes copiées depuis un tableur ouvrent l'assistant d'import, avec le
// collage comme fichier — colonnes associées dans l'ordre aux colonnes visibles de la liste (voir
// utils/dataExchange.ts::pasteToImportUpload). Mêmes conditions que Ctrl+C (liste que l'utilisateur
// vient de toucher, pas de champ de saisie), et la capacité d'import.
async function onPaste(event: ClipboardEvent) {
  if (!isActiveList.value || !props.title || !capabilities.value.import || props.listConfig?.disableAdd) return;
  const target = event.target as HTMLElement | null;
  if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable)) return;
  const text = event.clipboardData?.getData('text/plain') || '';
  const prepared = pasteToImportUpload(text, exportableColumns().map(column => ({ key: column.key, label: column.label })));
  if (!prepared) return;
  event.preventDefault();
  await openImportWizard({ data_file: prepared.upload });
  if (importWizard.value) {
    notificationStore.showNotification('info', $gettext('%{count} ligne(s) collée(s) : vérifiez la correspondance, testez, puis importez.', { count: prepared.rows }));
  }
}

// Assistant d'import : l'assistant générique (GenericWizard.vue), dans une fenêtre, sur la
// ressource du socle `wizard_data_imports` — aucun composant dédié (architecture.md § 29.J).
const importWizard = ref<{ action: any; model: Record<string, any> } | null>(null);

// `initial` : valeurs de départ de l'assistant (ex. le fichier d'un collage) — données AVANT son
// ouverture, GenericWizard.vue ne lisant son état initial qu'une fois, à sa création.
async function openImportWizard(initial: Record<string, any> = {}) {
  dataExchangePending.value = true;
  try {
    const wizard = await api.fetchImportWizard(props.title);
    importWizard.value = { ...wizard, model: { ...wizard.model, ...initial } };
  } catch (error: any) {
    notificationStore.showNotification('error', error?.message || $gettext("Impossible d'ouvrir l'import."));
  } finally {
    dataExchangePending.value = false;
  }
}

function onImportWizardSuccess() {
  importWizard.value = null;
  // Même signal que toute écriture : App.vue recharge la liste et les caches de cette ressource.
  window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: props.title } }));
}

async function exportList(format: api.ExportFormat, importCompatible = false) {
  const columns = exportableColumns();
  if (!columns.length) {
    notificationStore.showNotification('info', $gettext('Aucune colonne à exporter.'));
    return;
  }
  dataExchangePending.value = true;
  try {
    await api.downloadExport(props.title, {
      format,
      fields: columns.map(column => column.key),
      labels: Object.fromEntries(columns.map(column => [column.key, column.label])),
      ids: displayedTargetItems().map(item => Number(item.id)).filter(id => !Number.isNaN(id)),
      ...(importCompatible ? { import_compatible: true } : {}),
    });
  } catch (error: any) {
    notificationStore.showNotification('error', error?.message || $gettext("Erreur lors de l'export."));
  } finally {
    dataExchangePending.value = false;
  }
}

// Ctrl+C (Cmd+C) : copie les lignes SÉLECTIONNÉES (colonnes visibles, valeurs affichées) en texte
// séparé par des tabulations, que les tableurs collent en cellules. Même droit que l'export. Sans
// effet si du texte est sélectionné (copie native du navigateur), si le focus est dans un champ de
// saisie (filtré par handleGlobalKeyDown), ou si la liste n'est pas celle que l'utilisateur vient
// de toucher — plusieurs listes peuvent être affichées côte à côte (maître/détail).
const isActiveList = ref(false);
function trackActiveList(event: PointerEvent) {
  isActiveList.value = !!rootRef.value?.contains(event.target as Node);
}

async function copySelectionToClipboard(event: KeyboardEvent) {
  if (!isActiveList.value || selectedIds.value.size === 0 || !capabilities.value.export) return;
  if (window.getSelection()?.toString()) return;
  event.preventDefault();
  const columns = visibleColumns.value;
  const rows = displayedTargetItems().map(item => columns.map(column => getDisplayValue(item, column.key)));
  try {
    await navigator.clipboard.writeText(tableToTsv(columns.map(column => column.label), rows));
    notificationStore.showNotification('success', $gettext('%{count} ligne(s) copiée(s) : collez-les dans un tableur.', { count: rows.length }));
  } catch {
    notificationStore.showNotification('error', $gettext("Le navigateur a refusé l'accès au presse-papiers."));
  }
}

function togglePredefinedFilter(name: string) {
  const next = new Set(activePredefinedNames.value);
  if (next.has(name)) next.delete(name); else next.add(name);
  activePredefinedNames.value = next;
}

function toggleCustomFilter(id: number) {
  const next = new Set(activeCustomIds.value);
  if (next.has(id)) next.delete(id); else next.add(id);
  activeCustomIds.value = next;
}

async function deleteCustomFilter(id: number) {
  try {
    await api.deleteGenericItem('custom_filters', id);
    customFilters.value = customFilters.value.filter(f => f.id !== id);
    const next = new Set(activeCustomIds.value);
    next.delete(id);
    activeCustomIds.value = next;
  } catch (e: any) {
    alert(e?.message || $gettext('Échec de la suppression du filtre.'));
  }
}

function onCustomFilterApplied(domain: DomainNode) {
  adhocCustomDomain.value = domain;
}

function onCustomFilterSaved(record: CustomFilterRecord) {
  customFilters.value = [...customFilters.value, record];
  // Le filtre enregistré devient LE filtre actif (coché), à la place du domaine ad hoc qui vient
  // de produire le même résultat — sans ça, le widget afficherait deux indicateurs redondants
  // ("Ma classe test" ET "Filtre personnalisé actif") pour un seul et même domaine.
  activeCustomIds.value = new Set([...activeCustomIds.value, record.id]);
  adhocCustomDomain.value = [];
}

function combineDomains(domains: DomainNode[], connector: '&' | '|'): DomainNode {
  const nonEmpty = domains.filter(d => d && d.length > 0);
  if (nonEmpty.length === 0) return [];
  if (nonEmpty.length === 1) return nonEmpty[0];
  return [...new Array(nonEmpty.length - 1).fill(connector), ...nonEmpty.flat()];
}

const activeDomain = computed<DomainNode>(() => {
  const orTerms: DomainNode[] = [];
  for (const f of props.listConfig?.predefinedFilters || []) {
    if (activePredefinedNames.value.has(f.name)) orTerms.push(f.domain);
  }
  for (const f of customFilters.value) {
    if (activeCustomIds.value.has(f.id) && f.domain) {
      try {
        orTerms.push(JSON.parse(f.domain));
      } catch {
        // Domaine corrompu en base : ignoré plutôt que de faire planter le filtrage de toute la liste.
      }
    }
  }
  return combineDomains([combineDomains(orTerms, '|'), adhocCustomDomain.value], '&');
});

// Sous-filtre « correspond à » appliqué : les enregistrements de la ressource liée, une fois.
watch(() => activeDomain.value, (domain) => {
  if (!loadResourceRecords) return;
  const found = new Set<string>();
  anyResourcesOf(domain, props.fields, found);
  for (const resource of found) {
    if (requestedRelatedResources.has(resource)) continue;
    requestedRelatedResources.add(resource);
    loadResourceRecords(resource).then((records) => {
      relatedRecordsByResource.value = { ...relatedRecordsByResource.value, [resource]: records };
    }, (error) => console.error(`Lecture de ${resource} impossible`, error));
  }
}, { immediate: true });

// Tri
const sortBy = ref<string | null>(null);
const sortDesc = ref(false);

// Champs lus sur une ligne, annoncés au parent (`needed-fields`, utils/listFields.ts) : colonnes
// visibles, filtre appliqué, regroupement, tri, conditions de la configuration et des actions.
const neededRowFields = computed(() => [...listReadFields({
  columnKeys: visibleColumns.value.map(column => column.key),
  fields: props.fields,
  listConfig: props.listConfig,
  state: {
    domain: activeDomain.value,
    groupBy: internalGroupBy.value.map(level => level.key),
    order: sortBy.value ? [{ key: sortBy.value }] : null,
  },
  conditions: modelActions.value.map((action: { condition?: unknown }) => action.condition),
})].sort());
watch(neededRowFields, (names, previous) => {
  if (!previous || names.join(',') !== previous.join(',')) emit('needed-fields', names);
}, { immediate: true });

function toggleSort(key: string) {
  if (!isColumnSortable(key)) return;
  if (sortBy.value === key) {
    if (!sortDesc.value) {
      sortDesc.value = true;
    } else {
      sortBy.value = null;
      sortDesc.value = false;
    }
  } else {
    sortBy.value = key;
    sortDesc.value = false;
  }
}

// Options valides du sélecteur "Afficher N par page" (voir template) — sert aussi à valider un
// perPage restauré depuis l'URL (initialListState.perPage) : une valeur inconnue retombe sur 30
// plutôt que de désynchroniser le <select> (voir watch ci-dessous).
const PER_PAGE_OPTIONS = [10, 20, 30, 50, 100, PAGINATION_ALL];

// Empêche le watcher de reset de page (plus bas, sur activeDomain/perPage/internalGroupBy) d'écraser
// la page restaurée pendant que le bloc ci-dessous assigne ces mêmes refs en une fois.
const isApplyingInitialListState = ref(false);

// Restauration depuis l'URL (voir App.vue::initialListState, urlState.ts::UrlListState) + chargement
// des CustomFilter de cette ressource — un seul watcher pour garantir que la restauration (§1,
// synchrone) s'applique AVANT que l'auto-application des filtres (§3) ne décide s'il reste quelque
// chose à faire, plutôt que deux watchers dont l'ordre d'exécution relatif ne serait pas garanti.
watch(() => props.title, async (resourceKey) => {
  // 1. Restauration depuis l'URL — contrairement à initialSelectedIds (qui doit attendre `items`
  // pour valider les ids), domain/groupBy/sort/perPage/page ne dépendent d'aucune donnée chargée.
  isApplyingInitialListState.value = true;
  const restored = props.initialListState;
  activePredefinedNames.value = new Set();
  activeCustomIds.value = new Set();
  adhocCustomDomain.value = restored?.domain && restored.domain.length ? restored.domain : [];
  // Sans regroupement dans l'URL, celui déclaré par l'écran (listConfig.groupBy).
  if (restored?.groupBy && restored.groupBy.length) {
    internalGroupBy.value = restored.groupBy
      .map(entry => parseGroupByEntry(entry))
      .filter((level): level is GroupByLevel => level !== null);
  } else {
    applyConfiguredGroupBy();
  }
  // Un tri restauré sur une colonne non triable (URL ancienne ou écrite à la main) est ignoré, comme
  // l'ordre demandé sur une relation multiple chez Odoo.
  if (restored?.sort && isColumnSortable(restored.sort.key)) {
    sortBy.value = restored.sort.key;
    sortDesc.value = restored.sort.desc;
  } else {
    sortBy.value = null;
    sortDesc.value = false;
  }
  perPage.value = props.listConfig?.enableFrontEndPagination === false
    ? PAGINATION_ALL
    : (restored?.perPage && PER_PAGE_OPTIONS.includes(restored.perPage) ? restored.perPage : 30);
  currentPage.value = restored?.page && restored.page >= 1 ? restored.page : 1;
  emit('initial-list-state-applied');
  // Laisse le watcher de reset de page (déclenché par les assignations ci-dessus) s'exécuter et se
  // voir absorbé par le flag AVANT de le lever — sans ce tick, il s'exécuterait après coup (watchers
  // Vue par défaut asynchrones/`flush: 'pre'`) et écraserait silencieusement `page` restauré.
  await nextTick();
  isApplyingInitialListState.value = false;

  // 2. Filtres personnalisés (custom_filters) de cette ressource.
  customFilters.value = [];
  hasAppliedAutoFilters.value = false;
  if (!resourceKey) return;
  try {
    const { items } = await api.fetchAllGenericItems('custom_filters', undefined, { resource: resourceKey });
    customFilters.value = items as CustomFilterRecord[];
  } catch {
    customFilters.value = [];
  }

  // 3. Application automatique (CustomFilter.is_auto_apply) — seulement si l'URL n'a restauré aucun
  // domaine ET que rien n'est déjà actif : l'URL prime toujours sur l'auto-application.
  const urlProvidedDomain = !!(restored?.domain && restored.domain.length);
  if (!urlProvidedDomain && !hasAppliedAutoFilters.value && activePredefinedNames.value.size === 0 && activeCustomIds.value.size === 0) {
    hasAppliedAutoFilters.value = true;
    const autoIds = customFilters.value.filter(f => f.is_auto_apply).map(f => f.id);
    if (autoIds.length) activeCustomIds.value = new Set(autoIds);
  }
}, { immediate: true });

// Filtrage et Tri
const filteredItems = computed(() => {
  let result: any[];

  // 1. Filtrage (voir activeDomain ci-dessus) — un domaine malformé (URL bricolée à la main,
  // conversion arbre<->préfixe en échec) ne doit jamais vider silencieusement toute la liste : on
  // retombe sur l'ensemble non filtré plutôt que de laisser planter tout le composant.
  if (activeDomain.value.length === 0) {
    result = [...props.items];
  } else {
    try {
      // Enregistrements liés des listes multiples (ilike, any) : options fournies, sinon les
      // enregistrements lus à la demande pour un `any` (voir loadResourceRecords) ; le nom d'une
      // valeur, pour `ilike`, est aussi celui de la ligne (`relation_names`).
      const related = relatedRecordsByResource.value;
      const ctx = buildDomainContext(() => props.fields, resolveResourceFields, (resource) => related[resource]);
      result = props.items.filter(item => evaluateDomain(item, activeDomain.value, ctx));
    } catch (e) {
      console.warn('Domaine de filtre invalide, filtrage ignoré.', e);
      result = [...props.items];
    }
  }

  // 2. Tri — sans tri choisi, l'ordre par défaut de la liste (listConfig.defaultOrder).
  if (!sortBy.value && props.listConfig?.defaultOrder) {
    result = sortByOrder(result, props.listConfig.defaultOrder, (item, key) => (
      sortsByLabel(getFieldDef(key)) ? getDisplayValue(item, key) : item[key]
    ));
  }
  if (sortBy.value) {
    const key = sortBy.value;
    const isSelect = sortsByLabel(getFieldDef(key));

    result.sort((a, b) => {
      let valA = a[key];
      let valB = b[key];

      if (valA === undefined || valA === null) return 1;
      if (valB === undefined || valB === null) return -1;

      if (isSelect) {
        const displayA = getDisplayValue(a, key);
        const displayB = getDisplayValue(b, key);
        return sortDesc.value 
          ? displayB.localeCompare(displayA)
          : displayA.localeCompare(displayB);
      }

      if (typeof valA === 'string') {
        return sortDesc.value 
          ? valB.localeCompare(valA)
          : valA.localeCompare(valB);
      } else {
        return sortDesc.value 
          ? (valB - valA)
          : (valA - valB);
      }
    });
  }

  return result;
});

// --- Regroupement de lignes (voir listConfig.groupBy / architecture.md) ---

interface GroupNode {
  level: number;
  fieldKey: string;
  rawValue: any;
  label: string;
  // Clé stable identifiant ce nœud à travers les reconstructions de l'arbre (computed re-exécuté à
  // chaque changement de filteredItems, y compris une simple édition en ligne sans rapport avec le
  // regroupement) — JSON.stringify de la liste ordonnée des valeurs BRUTES des ancêtres + celle-ci,
  // jamais des libellés résolus (résolus en asynchrone après montage, voir loadFkOptionsForModel
  // côté App.vue) ni une simple concaténation (collisions possibles entre chaînes différentes).
  path: string;
  // Nombre d'éléments du niveau IMMÉDIATEMENT inférieur — sous-groupes si ce n'est pas le dernier
  // niveau, lignes du bucket sinon. Jamais un total récursif de lignes descendantes.
  directChildCount: number;
  children: GroupNode[] | null; // non-null sauf au dernier niveau de regroupement
  rows: any[] | null;           // non-null seulement au dernier niveau de regroupement
  subtotals: Record<string, number>;
}

const NULL_GROUP_BUCKET_KEY = '\u0000__null__';

function truncateDateForGrouping(iso: string, granularity: DateGroupGranularity): string {
  const d = new Date(iso + 'T00:00:00');
  if (isNaN(d.getTime())) return iso;
  switch (granularity) {
    case 'day':
      return iso;
    case 'week':
      return mondayOfWeek(iso);
    case 'month':
      return iso.slice(0, 7);
    case 'quarter':
      return `${d.getFullYear()}-T${Math.floor(d.getMonth() / 3) + 1}`;
    case 'year':
      return String(d.getFullYear());
  }
}

const MONTH_LABELS = [$gettext('Janvier'), $gettext('Février'), $gettext('Mars'), $gettext('Avril'), $gettext('Mai'), $gettext('Juin'), $gettext('Juillet'), $gettext('Août'), $gettext('Septembre'), $gettext('Octobre'), $gettext('Novembre'), $gettext('Décembre')];

function formatDateGroupLabel(truncated: string, granularity: DateGroupGranularity): string {
  switch (granularity) {
    case 'day':
      return truncated;
    case 'week': {
      // Libellé d'Odoo (READ_GROUP_DISPLAY_FORMAT, "'W'w YYYY") : « W53 2026 », semaine ISO.
      const { week, year } = isoWeekOf(truncated);
      return $gettext('W%{week} %{year}', { week: String(week), year: String(year) });
    }
    case 'month': {
      const [y, m] = truncated.split('-');
      return `${MONTH_LABELS[Number(m) - 1] || m} ${y}`;
    }
    case 'quarter': {
      const [year, quarter] = truncated.split('-T');
      return $gettext('%{year} - T%{quarter}', { year, quarter });
    }
    case 'year':
      return truncated;
  }
}

// Résout la clé de bucket (regroupe deux valeurs équivalentes ensemble), le libellé affiché et la
// valeur "brute" normalisée (tronquée pour un champ date+granularité, telle quelle sinon) à partir
// de la valeur brute stockée sur la ligne — null/undefined devient toujours un bucket dédié
// "Aucune valeur", dépliable comme n'importe quel autre (jamais exclu du regroupement).
// Libellés de groupe d'une relation (many2one, many2many) dont les options ne sont pas encore
// chargées (une grande ressource, les élèves d'une cité scolaire, met parfois plusieurs secondes à
// arriver en entier) ou ne contiennent pas la valeur (droit de lecture restreint) : le nom lu dans
// les lignes elles-mêmes (`relation_names`, utils/relationNames.ts), comme la cellule. Aucune
// requête : clé `champ/id`, calculée seulement pour les niveaux de regroupement sur une relation.
const rowRelationLabels = computed<Record<string, string>>(() => {
  const labels: Record<string, string> = {};
  if (!isGrouped.value) return labels;
  const keys = internalGroupBy.value.map(level => level.key).filter(key => !!getFieldDef(key)?.resource);
  if (!keys.length) return labels;
  for (const row of filteredItems.value) {
    for (const key of keys) {
      for (const [id, name] of Object.entries(relationNamesOf(row, key))) labels[`${key}/${id}`] = name;
    }
  }
  return labels;
});

function hasOptionFor(field: FormField | undefined, value: any): boolean {
  return !!field?.options?.some(o => String(o.value) === String(value));
}

function resolveGroupBucket(level: GroupByLevel, rawValue: any): { bucketKey: string; label: string; value: any } {
  if (rawValue === null || rawValue === undefined) {
    return { bucketKey: NULL_GROUP_BUCKET_KEY, label: $gettext('Aucune valeur'), value: null };
  }
  const field = getFieldDef(level.key);
  if (isDateGroupField(field) && level.granularity) {
    // Une date-heure est en UTC (horodatage du serveur) : son jour est celui de l'heure locale.
    const day = field?.dateTime ? localDateOfTimestamp(String(rawValue)) : String(rawValue);
    const truncated = truncateDateForGrouping(day, level.granularity);
    return { bucketKey: truncated, label: formatDateGroupLabel(truncated, level.granularity), value: truncated };
  }
  if (field?.resource && !hasOptionFor(field, rawValue)) {
    // Relation dont les options n'ont pas la valeur : le nom lu dans les lignes, « Élément n° 12 »
    // à défaut (jamais l'identifiant brut, qui ne dit rien à l'utilisateur).
    const label = rowRelationLabels.value[`${level.key}/${rawValue}`] ?? fallbackRelationLabel(rawValue);
    return { bucketKey: String(rawValue), label, value: rawValue };
  }
  const label = getDisplayValue({ [level.key]: rawValue }, level.key) || String(rawValue);
  return { bucketKey: String(rawValue), label, value: rawValue };
}

interface GroupBucket { value: any; label: string; rows: any[]; }

// Regroupe `rows` par la valeur résolue de `level`, en préservant l'ordre de première apparition
// (cohérent avec le tri global actif, voir filteredItems) puis en plaçant le bucket "Aucune valeur"
// toujours en dernier — les autres, par libellé (cohérent avec un regroupement humainement lisible,
// ex: noms d'établissement, plutôt que par id brut).
// Un many2many (liste de valeurs) met la ligne dans le groupe de CHACUNE de ses valeurs, et dans
// « Aucune valeur » s'il est vide — comme le regroupement par many2many d'Odoo (jointure sur la
// table de liaison, `_field_to_sql`).
function bucketRows(rows: any[], level: GroupByLevel): GroupBucket[] {
  const buckets = new Map<string, GroupBucket>();
  const isMultiValued = getFieldDef(level.key)?.type === 'multiselect';
  for (const row of rows) {
    const raw = row[level.key];
    const values = isMultiValued ? (Array.isArray(raw) && raw.length > 0 ? raw : [null]) : [raw];
    for (const rawValue of values) {
      const { bucketKey, label, value } = resolveGroupBucket(level, rawValue);
      let bucket = buckets.get(bucketKey);
      if (!bucket) {
        bucket = { value, label, rows: [] };
        buckets.set(bucketKey, bucket);
      }
      bucket.rows.push(row);
    }
  }
  return Array.from(buckets.values()).sort((a, b) => {
    if (a.value === null && b.value === null) return 0;
    if (a.value === null) return 1;
    if (b.value === null) return -1;
    return a.label.localeCompare(b.label, undefined, { numeric: true, sensitivity: 'base' });
  });
}

function buildGroupNode(level: number, bucket: GroupBucket, ancestorValues: any[], levels: GroupByLevel[]): GroupNode {
  const currentLevel = levels[level];
  const thisPath = [...ancestorValues, bucket.value];
  const path = JSON.stringify(thisPath);
  const isLastLevel = level === levels.length - 1;
  const subtotals: Record<string, number> = {};
  let children: GroupNode[] | null = null;
  let leafRows: any[] | null = null;
  let directChildCount: number;

  if (isLastLevel) {
    leafRows = bucket.rows;
    directChildCount = bucket.rows.length;
    for (const col of visibleColumns.value) {
      if (!isSummableColumn(col.key)) continue;
      subtotals[col.key] = aggregateColumn(col.key, bucket.rows);
    }
  } else {
    const childBuckets = bucketRows(bucket.rows, levels[level + 1]);
    children = childBuckets.map(b => buildGroupNode(level + 1, b, thisPath, levels));
    directChildCount = children.length;
    // Bas en haut, un seul passage : somme des subtotals déjà calculés des enfants, jamais un
    // nouveau parcours du sous-arbre complet à ce niveau. Une moyenne, elle, ne se compose pas :
    // elle est recalculée sur toutes les lignes du groupe.
    for (const col of visibleColumns.value) {
      if (!isSummableColumn(col.key)) continue;
      subtotals[col.key] = columnAggregator(col.key) === 'avg'
        ? aggregateColumn(col.key, bucket.rows)
        : children.reduce((acc, c) => acc + (c.subtotals[col.key] || 0), 0);
    }
  }

  return {
    level, fieldKey: currentLevel.key, rawValue: bucket.value, label: bucket.label,
    path, directChildCount, children, rows: leafRows, subtotals,
  };
}

// Arbre de regroupement — construit sur filteredItems (après filtres texte + tri existants, sur
// l'INTÉGRALITÉ du jeu de données déjà chargé, pas seulement la page affichée : voir le contexte du
// plan, props.items contient déjà toute la ressource). Racine = tableau de nœuds de premier niveau,
// paginé séparément (voir pagedGroupTree) — la pagination porte sur le NOMBRE DE GROUPES de premier
// niveau, pas sur les lignes, quand le regroupement est actif.
const groupTree = computed<GroupNode[]>(() => {
  if (!isGrouped.value) return [];
  const levels = internalGroupBy.value;
  return bucketRows(filteredItems.value, levels[0]).map(b => buildGroupNode(0, b, [], levels));
});

// État de dépli/repli — volontairement PAS une propriété sur les nœuds de groupTree : ce dernier
// est un computed(), reconstruit (nouvelles instances d'objets) à chaque changement de
// filteredItems, y compris une simple édition en ligne sans rapport avec le regroupement. Si l'état
// déplié vivait sur les nœuds, toute édition en ligne replierait tous les groupes. À la place, un
// Set des chemins (node.path) manuellement basculés par l'utilisateur — toujours réassigné (jamais
// muté en place), même patron que selectedCells dans GenericPivot.vue.
const manuallyToggledPaths = ref<Set<string>>(new Set());

// listConfig.autoExpandLevel : profondeur dépliée par défaut (0 = tout replié). Un clic utilisateur
// inverse cet état par défaut pour le chemin concerné — la clé stable (path, basée sur les valeurs
// BRUTES des ancêtres) fait survivre ce choix aux reconstructions de l'arbre tant que les mêmes
// buckets existent toujours après une édition.
const autoExpandLevel = computed(() => props.listConfig?.autoExpandLevel ?? 0);

function isNodeExpanded(node: GroupNode): boolean {
  const manuallyToggled = manuallyToggledPaths.value.has(node.path);
  const defaultExpanded = node.level < autoExpandLevel.value;
  return manuallyToggled ? !defaultExpanded : defaultExpanded;
}

function toggleNodeExpanded(node: GroupNode) {
  const next = new Set(manuallyToggledPaths.value);
  if (next.has(node.path)) {
    next.delete(node.path);
  } else {
    next.add(node.path);
  }
  manuallyToggledPaths.value = next;
}

// Changer les champs de regroupement (réordonner, ajouter, retirer un niveau) change ce qu'un path
// représente conceptuellement — les anciennes entrées n'ont plus de sens et doivent être purgées,
// sans quoi elles s'accumulent indéfiniment sur une session longue.
watch(internalGroupBy, () => {
  manuallyToggledPaths.value = new Set();
});

// Pagination et Virtualisation
const tableWrapperRef = ref<HTMLElement | null>(null);
const rootRef = ref<HTMLElement | null>(null);
// Barre d'actions compacte (voir architecture.md § 15.AG).
const actionsBarRef = ref<HTMLElement | null>(null);
const { compact: toolbarCompact } = useCompactToolbar(actionsBarRef);

// En mode groupé, la pagination porte sur le nombre de groupes de premier niveau (typiquement bien
// plus petit que le nombre de lignes brutes) — le fenêtrage virtuel, conçu pour une liste PLATE de
// nombreuses lignes, ne s'applique donc jamais en mode groupé (voir pagedGroupTree). Limitation v1
// assumée : aucune virtualisation À L'INTÉRIEUR d'un groupe déplié, même très grand.
const isVirtualMode = computed(() => isUnlimitedPerPage.value && !isGrouped.value && !isTreeMode.value);
const rowHeight = 44; // Hauteur estimée d'une ligne
const overscan = 10; // Nombre de lignes pré-rendues hors écran

const scrollTop = ref(0);

// Tableau défilé vers le bas : l'en-tête, figé, porte une ombre légère qui le détache des lignes.
const tableScrolled = ref(false);

function onScroll(e: Event) {
  const top = (e.target as HTMLElement).scrollTop;
  tableScrolled.value = top > 0;
  if (isVirtualMode.value) {
    scrollTop.value = top;
  }
}

// Colonne numérique (nombre, durée) : libellé calé à droite, comme ses valeurs.
function isNumericColumn(key: string): boolean {
  const type = getFieldDef(key)?.type;
  return type === 'number' || type === 'duration';
}

const virtualStartIndex = computed(() => {
  if (!isVirtualMode.value) return 0;
  return Math.max(0, Math.floor(scrollTop.value / rowHeight) - overscan);
});

const virtualVisibleCount = computed(() => {
  if (!isVirtualMode.value) return filteredItems.value.length;
  // Suppose container height ~800px if not perfectly measured
  const containerHeight = tableWrapperRef.value ? tableWrapperRef.value.clientHeight : 800;
  return Math.ceil(containerHeight / rowHeight) + (overscan * 2);
});

const virtualEndIndex = computed(() => {
  if (!isVirtualMode.value) return filteredItems.value.length;
  return Math.min(filteredItems.value.length, virtualStartIndex.value + virtualVisibleCount.value);
});

const virtualPaddingTop = computed(() => {
  return virtualStartIndex.value * rowHeight;
});

const virtualPaddingBottom = computed(() => {
  return (filteredItems.value.length - virtualEndIndex.value) * rowHeight;
});

const totalPages = computed(() => {
  if (isGrouped.value) {
    if (isUnlimitedPerPage.value) return 1;
    return Math.ceil(groupTree.value.length / perPage.value) || 1;
  }
  if (isTreeMode.value) {
    if (isUnlimitedPerPage.value) return 1;
    return Math.ceil(treeRootRows.value.length / perPage.value) || 1;
  }
  if (isVirtualMode.value) return 1;
  return Math.ceil(filteredItems.value.length / perPage.value);
});

const paginatedItems = computed(() => {
  if (isVirtualMode.value) {
    return filteredItems.value.slice(virtualStartIndex.value, virtualEndIndex.value);
  }
  const start = (currentPage.value - 1) * perPage.value;
  return filteredItems.value.slice(start, start + perPage.value);
});

// Pagination en mode arbre : porte sur le NOMBRE DE RACINES, pas sur le nombre de lignes affichées
// (même principe que pagedGroupTree pour le regroupement) — un enfant déplié d'une racine de la
// page courante ne se retrouve donc jamais coupé sur la page suivante.
const pagedTreeRootRows = computed(() => {
  if (isUnlimitedPerPage.value) return treeRootRows.value;
  const start = (currentPage.value - 1) * perPage.value;
  return treeRootRows.value.slice(start, start + perPage.value);
});

const treeOrderedItems = computed(() => {
  if (!isTreeMode.value) return [];
  const childrenMap = treeChildrenMap.value;
  const result: any[] = [];
  function walk(row: any, level: number) {
    result.push(row);
    if (childrenMap.has(row.id) && isTreeNodeExpanded(row.id, level)) {
      for (const child of childrenMap.get(row.id)!) walk(child, level + 1);
    }
  }
  for (const root of pagedTreeRootRows.value) walk(root, 0);
  return result;
});

const displayedItems = computed(() => (isTreeMode.value ? treeOrderedItems.value : paginatedItems.value));

// Pagination en mode groupé : porte sur le NOMBRE DE GROUPES DE PREMIER NIVEAU, pas sur le nombre
// de lignes (demandé explicitement) — même calcul de tranche que le mode plat (paginatedItems),
// appliqué à groupTree plutôt qu'à filteredItems. perPage === 10000 ("Tout") : tous les groupes de
// premier niveau sur une page unique (voir isVirtualMode ci-dessus, jamais actif en mode groupé).
const pagedGroupTree = computed<GroupNode[]>(() => {
  if (isUnlimitedPerPage.value) return groupTree.value;
  const start = (currentPage.value - 1) * perPage.value;
  return groupTree.value.slice(start, start + perPage.value);
});

function flattenVisibleLeafRows(nodes: GroupNode[]): any[] {
  const result: any[] = [];
  for (const node of nodes) {
    if (!isNodeExpanded(node)) continue;
    if (node.children) {
      result.push(...flattenVisibleLeafRows(node.children));
    } else if (node.rows) {
      result.push(...node.rows);
    }
  }
  return result;
}

// Ordre RÉEL d'affichage des lignes feuilles actuellement visibles (page de groupes courante,
// groupes dépliés uniquement) — nécessaire pour le shift-clic (voir onRowClick) : en mode groupé,
// deux lignes visuellement adjacentes ne sont PLUS adjacentes dans filteredItems (le regroupement
// les réordonne/éclate en buckets), un shift-clic basé sur filteredItems sélectionnerait donc une
// plage arbitraire et fausse.
const visibleLeafRowsFlat = computed<any[]>(() => {
  if (!isGrouped.value) return [];
  return flattenVisibleLeafRows(pagedGroupTree.value);
});

// Ensemble sur lequel calculer une plage de shift-clic (voir onRowClick) — les lignes feuilles
// visibles aplaties en mode groupé, l'ordre arbre affiché (page de racines courante, nœuds
// dépliés uniquement, même raisonnement que visibleLeafRowsFlat) en mode arbre, filteredItems
// sinon (comportement inchangé).
function rangeSelectableItems(): any[] {
  if (isGrouped.value) return visibleLeafRowsFlat.value;
  if (isTreeMode.value) return treeOrderedItems.value;
  return filteredItems.value;
}

// Prédicat partagé : une colonne est "à totaliser" si son type déclaré est 'number', OU par repli
// sur le type JS réel d'au moins une valeur de l'ensemble FILTRÉ (filteredItems, pas seulement la
// page affichée — une colonne reste numérique même si la page courante n'en montre aucune valeur,
// ce qui compte désormais aussi pour les sous-totaux de groupe ci-dessous) — SAUF 'select'/
// 'multiselect' (clé étrangère), jamais sommés même si leurs valeurs sont des ids numériques : ce
// sont les deux seuls types où une déclaration de champ fait autorité contre le typeof runtime (une
// relation sans "type" explicite, ex: related_field non typé, retombe sur 'text' par défaut côté
// App.vue — un défaut de rendu de formulaire, pas une vraie déclaration — donc le repli typeof doit
// rester actif pour ne pas cesser de sommer un champ related réellement numérique).
// ColumnConfig.hideTotal exclut une colonne précise même si elle est numérique. Réutilisé par
// columnTotals (pied de page, somme sur displayedItems) ET par les sous-totaux de groupe (somme sur
// le sous-arbre complet, voir groupTree) — même règle "colonne numérique", ensembles de lignes
// différents.
function isSummableColumn(key: string): boolean {
  if (props.listConfig?.columns?.[key]?.hideTotal || (getFieldDef(key) as any)?.hideTotal) return false;
  const declaredType = getFieldDef(key)?.type;
  if (declaredType === 'select' || declaredType === 'multiselect') return false;
  if (declaredType === 'number') return true;
  return filteredItems.value.some(item => typeof item[key] === 'number');
}

// Agrégat d'une colonne (ColumnConfig.aggregator, sur le panneau ou sur la colonne d'un widget
// relationnel) : somme par défaut, ou moyenne des valeurs renseignées.
function columnAggregator(key: string): 'sum' | 'avg' {
  return (props.listConfig?.columns?.[key]?.aggregator ?? (getFieldDef(key) as any)?.aggregator) === 'avg' ? 'avg' : 'sum';
}

function aggregateColumn(key: string, rows: any[]): number {
  const values = rows.map(r => r[key]).filter((v): v is number => typeof v === 'number');
  const sum = values.reduce((acc, v) => acc + v, 0);
  if (columnAggregator(key) !== 'avg') return sum;
  if (!values.length) return 0;
  // Moyenne arrondie : à la minute pour une durée, au centième sinon.
  const avg = sum / values.length;
  return getFieldDef(key)?.type === 'duration' ? Math.round(avg) : Math.round(avg * 100) / 100;
}

// Somme de chaque colonne numérique visible, sur les lignes actuellement affichées (displayedItems
// — voir listConfig.showColumnTotals). Masqué (voir <tfoot> dans le template) dès que le
// regroupement est actif : les sous-totaux par groupe le rendent redondant.
const columnTotals = computed<Record<string, number>>(() => {
  const totals: Record<string, number> = {};
  if (!props.listConfig?.showColumnTotals) return totals;
  for (const col of visibleColumns.value) {
    if (!isSummableColumn(col.key)) continue;
    totals[col.key] = aggregateColumn(col.key, displayedItems.value);
  }
  return totals;
});

// Une colonne "duration" reste sommée comme n'importe quel nombre (columnTotals ci-dessus, minutes
// additives) — seul l'AFFICHAGE du total suit le format Xh/XhYY de la colonne, cohérent avec ses
// propres cellules (sinon un total de minutes brutes apparaîtrait à côté de valeurs déjà formatées).
function formatColumnTotal(key: string): string | number {
  const total = columnTotals.value[key];
  if (total === undefined) return '';
  return getFieldDef(key)?.type === 'duration' ? formatDuration(total) : formatNumber(total);
}

// Sur-en-têtes de colonnes (voir listConfig.columnGroups) : true dès qu'au moins une entrée est
// déclarée, indépendamment des colonnes visibles — pilote la désactivation du glisser-déposer.
const columnGroupsActive = computed(() => {
  return !!(props.listConfig?.columnGroups && Object.keys(props.listConfig.columnGroups).length);
});

// Profondeur max des chemins de groupe parmi les colonnes VISIBLES (0 si columnGroupsActive est
// faux, ou si aucune colonne visible n'a de chemin déclaré) — nombre de lignes de sur-en-tête
// au-dessus de la ligne d'en-tête profonde.
const maxGroupDepth = computed(() => {
  if (!columnGroupsActive.value) return 0;
  let max = 0;
  for (const col of visibleColumns.value) {
    const path = props.listConfig?.columnGroups?.[col.key] || [];
    if (path.length > max) max = path.length;
  }
  return max;
});

interface HeaderGroupCell { kind: 'group'; key: string; label: string; colspan: number; }
interface HeaderColumnCell { kind: 'column'; column: ColumnDef; index: number; rowspan: number; }
interface HeaderCheckboxCell { kind: 'checkbox'; rowspan: number; }
interface HeaderTreeToggleCell { kind: 'tree-toggle'; rowspan: number; }
interface HeaderActionsCell { kind: 'actions'; rowspan: number; }
type HeaderCell = HeaderGroupCell | HeaderColumnCell | HeaderCheckboxCell | HeaderTreeToggleCell | HeaderActionsCell;

// Matrice des lignes d'en-tête (une ligne par profondeur 0..maxGroupDepth). Un cellule HTML avec
// rowspan doit démarrer sur la PREMIÈRE ligne qu'elle occupe (un rowspan ne s'étend que vers le
// bas) : une colonne dont le chemin de groupe est plus court que maxGroupDepth (ou absent) place
// donc sa cellule interactive réelle (tri, redimension, glisser-déposer) à la ligne correspondant
// à la profondeur de son chemin, étirée jusqu'en bas via rowspan — pas systématiquement sur la
// dernière ligne. Les cellules 'group' regroupent les colonnes visibles consécutives partageant le
// même préfixe de chemin à ce niveau ; leur colspan se recalcule automatiquement au masquage d'une
// colonne (réactif via visibleColumns).
const headerRows = computed<HeaderCell[][]>(() => {
  const depth = maxGroupDepth.value;
  const rows: HeaderCell[][] = Array.from({ length: depth + 1 }, () => []);

  function processSegment(seg: { col: ColumnDef; index: number }[], level: number) {
    let i = 0;
    while (i < seg.length) {
      const path = props.listConfig?.columnGroups?.[seg[i].col.key] || [];
      if (level < path.length) {
        const label = path[level];
        const members: typeof seg = [];
        let j = i;
        while (j < seg.length) {
          const p2 = props.listConfig?.columnGroups?.[seg[j].col.key] || [];
          if (level < p2.length && p2[level] === label) {
            members.push(seg[j]);
            j++;
          } else {
            break;
          }
        }
        rows[level].push({ kind: 'group', key: `g-${level}-${members[0].index}`, label, colspan: members.length });
        processSegment(members, level + 1);
        i = j;
      } else {
        rows[level].push({ kind: 'column', column: seg[i].col, index: seg[i].index, rowspan: depth - level + 1 });
        i++;
      }
    }
  }

  processSegment(visibleColumns.value.map((col, index) => ({ col, index })), 0);

  if (isTreeMode.value) {
    rows[0].unshift({ kind: 'tree-toggle', rowspan: depth + 1 });
  }
  if (isMultiSelectAllowed.value) {
    rows[0].unshift({ kind: 'checkbox', rowspan: depth + 1 });
  }
  rows[0].push({ kind: 'actions', rowspan: depth + 1 });

  return rows;
});

// Multisélection (Actions groupées & Raccourcis EDT p.41) — la case à cocher d'en-tête ne porte que
// sur ce qui est RÉELLEMENT affiché à l'écran (page courante en mode plat, feuilles dépliées de la
// page de groupes/racines courante sinon — même ensemble que rangeSelectableItems, hors mode plat où
// celui-ci reste sciemment filteredItems pour le shift-clic, une notion différente) : façon Odoo, la
// case ne sélectionne que la page, un lien dédié (voir canExtendSelectionToAllFiltered) permet
// d'étendre à tout l'ensemble filtré.
const pageSelectableItems = computed(() => {
  if (isGrouped.value) return visibleLeafRowsFlat.value;
  if (isTreeMode.value) return treeOrderedItems.value;
  return paginatedItems.value;
});

// Nombre de lignes réellement affichées (badge "X élément(s) sur Y", barre de pagination) —
// pageSelectableItems, SAUF en mode virtuel (perPage "Tout", voir isVirtualMode) où
// pageSelectableItems ne reflète que la fenêtre DOM rendue pour la performance (quelques dizaines
// de lignes), jamais l'intégralité : "Tout" doit afficher le total filtré comme compte affiché,
// pas la taille de cette fenêtre technique.
const displayedCount = computed(() => (isVirtualMode.value ? filteredItems.value.length : pageSelectableItems.value.length));

const isAllSelected = computed(() => {
  if (pageSelectableItems.value.length === 0) return false;
  return pageSelectableItems.value.every(item => selectedIds.value.has(item.id));
});

const isSomeSelected = computed(() => {
  if (pageSelectableItems.value.length === 0) return false;
  const numSelected = pageSelectableItems.value.filter(item => selectedIds.value.has(item.id)).length;
  return numSelected > 0 && numSelected < pageSelectableItems.value.length;
});

function toggleSelectAll(checked: boolean) {
  if (checked) {
    pageSelectableItems.value.forEach(item => {
      selectedIds.value.add(item.id);
    });
  } else {
    pageSelectableItems.value.forEach(item => {
      selectedIds.value.delete(item.id);
    });
  }
}

// "Tout sélectionner Y" (voir badge de sélection, barre du haut) : n'apparaît que si toute la page
// courante est cochée ET qu'il reste au moins une ligne filtrée non encore sélectionnée (pas
// seulement "hors de cette page" — sans quoi le lien resterait affiché même après avoir cliqué
// dessus, une fois les autres pages déjà toutes sélectionnées une à une).
const canExtendSelectionToAllFiltered = computed(() =>
  isAllSelected.value && selectedIds.value.size < filteredItems.value.length
);

function selectAllFiltered() {
  filteredItems.value.forEach(item => {
    selectedIds.value.add(item.id);
  });
}

function toggleSelectRow(item: any, checked: boolean) {
  if (checked) {
    selectedIds.value.add(item.id);
  } else {
    selectedIds.value.delete(item.id);
  }
  lastClickedItem.value = item;
}

function handleGlobalKeyDown(event: KeyboardEvent) {
  const target = event.target as HTMLElement;
  if (
    target.tagName === 'INPUT' ||
    target.tagName === 'TEXTAREA' ||
    target.tagName === 'SELECT' ||
    target.isContentEditable
  ) {
    return;
  }

  // Ctrl+C ou Cmd+C : copie de la sélection (voir copySelectionToClipboard)
  if ((event.ctrlKey || event.metaKey) && (event.key === 'c' || event.key === 'C')) {
    copySelectionToClipboard(event);
    return;
  }

  // Ctrl+A ou Cmd+A
  if ((event.ctrlKey || event.metaKey) && (event.key === 'a' || event.key === 'A') && isMultiSelectAllowed.value) {
    event.preventDefault();
    filteredItems.value.forEach(item => {
      selectedIds.value.add(item.id);
    });
  }
}

watch(isSomeSelected, (val) => {
  if (selectAllCheckbox.value) {
    selectAllCheckbox.value.indeterminate = val;
  }
});

watch(() => props.title, () => {
  selectedIds.value.clear();
  lastClickedItem.value = null;
  // Réarme la restauration depuis l'URL : si l'utilisateur navigue vers une autre ressource puis
  // revient (bouton Précédent) sur celle-ci avec initialSelectedIds à nouveau pertinent, il faut
  // pouvoir la réappliquer plutôt que la considérer comme déjà consommée.
  hasAppliedInitialSelection.value = false;
});

// Sélection purgée des lignes disparues. Sans `deep` (audit FRONT-2 : 363 à 436 ms à chaque
// remplacement de la liste des cours) : seuls les identifiants comptent, et le tableau est remplacé
// à chaque rechargement ; sa longueur est suivie en plus, pour une ligne retirée sur place.
watch([() => props.items, () => props.items.length], ([newItems]) => {
  const validIds = new Set(newItems.map(item => item.id));
  const toDelete: any[] = [];
  selectedIds.value.forEach(id => {
    if (!validIds.has(id)) {
      toDelete.push(id);
    }
  });
  toDelete.forEach(id => selectedIds.value.delete(id));
  if (lastClickedItem.value && !validIds.has(lastClickedItem.value.id)) {
    lastClickedItem.value = null;
  }
});

// Filet de sécurité supplémentaire (voir onUnmounted/flushAllPendingUpdates ci-dessous, même
// raison d'être) : un clic qui commence EN DEHORS de ce panneau entier signale sans ambiguïté que
// l'utilisateur en a fini avec l'édition en cours, indépendamment de la fiabilité du focusout natif
// de la ligne éditée elle-même (dont l'ordre exact d'évènements peut varier selon le widget cliqué
// — voir SearchableSelect.vue/SearchableMultiSelect.vue, qui posent déjà un garde document-level
// similaire pour leurs propres dropdowns téléportés). Mousedown plutôt que click : au plus tôt,
// avant qu'un widget voisin ne consomme/stoppe la propagation de son propre clic.
//
// Exclusion .options-dropdown/.swatch-overlay : les popups de SearchableSelect/
// SearchableMultiSelect (options-dropdown) et ColorSwatchPicker (swatch-overlay) sont
// <Teleport to="body">, donc physiquement hors de rootRef même quand ils appartiennent à UNE
// ligne de CE panneau — sans cette exclusion, choisir une 2e option d'un multiselect ou une
// couleur serait vu comme "quitter la liste" et flusherait prématurément le brouillon en cours
// AVANT que le nouveau choix ne soit pris en compte, cassant le fusionnement de plusieurs
// modifications de la même ligne en un seul PATCH (voir updateInline/rowSource).
function handleMousedownOutsideList(event: MouseEvent) {
  if (pendingUpdates.size === 0) return;
  const target = event.target as HTMLElement;
  if (target.closest('.options-dropdown') || target.closest('.swatch-overlay')) return;
  if (rootRef.value && !rootRef.value.contains(target)) {
    flushAllPendingUpdates();
  }
}

onMounted(() => {
  document.addEventListener('mousedown', handleClickOutside);
  document.addEventListener('mousedown', handleMousedownOutsideList, true);
  window.addEventListener('keydown', handleGlobalKeyDown);
  document.addEventListener('pointerdown', trackActiveList, true);
  document.addEventListener('paste', onPaste);
});

onUnmounted(() => {
  document.removeEventListener('pointerdown', trackActiveList, true);
  document.removeEventListener('paste', onPaste);
  document.removeEventListener('mousedown', handleClickOutside);
  document.removeEventListener('mousedown', handleMousedownOutsideList, true);
  window.removeEventListener('keydown', handleGlobalKeyDown);
  // Filet de sécurité : flush de tout brouillon d'édition en attente (voir pendingUpdates/
  // onRowFocusOut/flushAllPendingUpdates plus haut) qui n'aurait pas été envoyé via le focusout
  // natif — celui-ci dépend de l'ordre exact des évènements du navigateur (mousedown -> blur ->
  // démontage), qui peut varier selon le navigateur ou la façon dont l'utilisateur ferme le
  // conteneur (bouton dédié, clic en dehors d'une popin, touche Échap...). Ne PAS dépendre
  // uniquement de focusout pour un mécanisme aussi central : le démontage du composant est le
  // dernier moment garanti où ce brouillon existe encore, quelle que soit la cause de la fermeture.
  flushAllPendingUpdates();
});

// Reset page on filter/limit/grouping changes — activer/désactiver/modifier le regroupement change
// radicalement le dénominateur de pagination (pages de groupes vs pages de lignes), sans quoi
// l'utilisateur peut atterrir sur une page vide hors bornes. Absorbé pendant la restauration depuis
// l'URL (voir isApplyingInitialListState) : sinon la page restaurée serait écrasée par ce reset.
watch([activeDomain, perPage, internalGroupBy], () => {
  if (isApplyingInitialListState.value) return;
  currentPage.value = 1;
}, { deep: true });

// Reflète domaine/regroupement/tri/pagination dans l'URL (voir App.vue::onListStateChange,
// services/urlState.ts) — même principe que le watch(selectedIds) plus haut pour selection-change.
// PAS absorbé par isApplyingInitialListState (contrairement au watcher de reset de page ci-dessus) :
// l'émission doit au contraire refléter l'état qui vient d'être restauré (ou remis à défaut pour une
// nouvelle ressource sans état à restaurer), exactement comme selection-change le fait déjà pour les
// ids — Vue regroupe les assignations synchrones du bloc de restauration en un seul déclenchement.
watch([activeDomain, internalGroupBy, sortBy, sortDesc, perPage, currentPage], () => {
  emit('list-state-change', {
    domain: activeDomain.value,
    groupBy: internalGroupBy.value.map(level => level.granularity ? `${level.key}:${level.granularity}` : level.key),
    sort: sortBy.value ? { key: sortBy.value, desc: sortDesc.value } : null,
    perPage: perPage.value,
    page: currentPage.value,
  });
}, { deep: true });

// Redimensionnement de colonnes
let startX = 0;
let startWidth = 0;
let resizingKey: string | null = null;

function startResize(event: MouseEvent, key: string) {
  startX = event.clientX;
  resizingKey = key;
  const col = internalColumns.value.find(c => c.key === key);
  if (col) {
    startWidth = col.width || 150;
  }
  document.addEventListener('mousemove', onResize);
  document.addEventListener('mouseup', stopResize);
  document.body.style.cursor = 'col-resize';
  document.body.style.userSelect = 'none';
}

function onResize(event: MouseEvent) {
  if (!resizingKey) return;
  const diff = event.clientX - startX;
  const col = internalColumns.value.find(c => c.key === resizingKey);
  if (col) {
    col.width = Math.max(50, startWidth + diff);
  }
}

function stopResize() {
  document.removeEventListener('mousemove', onResize);
  document.removeEventListener('mouseup', stopResize);
  resizingKey = null;
  document.body.style.cursor = '';
  document.body.style.userSelect = '';
}

// Drag & Drop de colonnes (Réordonnancement)
let draggedIdx: number | null = null;

function onDragStart(event: DragEvent, index: number) {
  if (columnGroupsActive.value) return;
  draggedIdx = index;
  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move';
  }
}

function onDragOver(event: DragEvent, index: number) {
  if (columnGroupsActive.value) return;
  event.preventDefault();
}

function onDrop(event: DragEvent, index: number) {
  if (columnGroupsActive.value) return;
  if (draggedIdx === null || draggedIdx === index) return;
  
  // Retrouver les colonnes réelles correspondantes
  const visibleCols = [...visibleColumns.value];
  const targetCol = visibleCols[index];
  const sourceCol = visibleCols[draggedIdx];
  
  // Repositionner dans le tableau internalColumns
  const sourceIdx = internalColumns.value.findIndex(c => c.key === sourceCol.key);
  const targetIdx = internalColumns.value.findIndex(c => c.key === targetCol.key);
  
  if (sourceIdx !== -1 && targetIdx !== -1) {
    const col = internalColumns.value.splice(sourceIdx, 1)[0];
    internalColumns.value.splice(targetIdx, 0, col);
  }

  draggedIdx = null;
}

// --- Contexte partagé avec GenericListRow.vue / GenericListGroupHeaderRow.vue (voir
// genericListRowContext.ts) : provide() une seule fois, en fin de configuration, une fois toutes
// les fonctions/computed référencées définies plus haut dans ce fichier. ---

function isRowSelected(id: number | string): boolean {
  return selectedIds.value.has(id);
}

function onDeleteItem(item: any) {
  emit('delete', item);
}

// Actions par ligne (voir RowAction) : visibles selon leur domaine, exécutées par le parent s'il
// le demande (liste intégrée), sinon sur l'enregistrement de la ligne.
const rowActionPending = ref<string | null>(null);

function rowActionsFor(item: any): RowAction[] {
  const actions = props.listConfig?.rowActions || [];
  return actions.filter(action => !action.domain || evaluateDomain(item, action.domain));
}

async function onRowAction(action: RowAction, item: any) {
  if (rowActionPending.value) return;
  if (action.confirm && !window.confirm(action.confirm)) return;
  rowActionPending.value = `${action.id}:${item.id}`;
  try {
    if (props.rowActionHandler) {
      await props.rowActionHandler(action, item);
    } else {
      await api.callInstanceMethod(props.title, item.id, action.method);
      window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: props.title } }));
    }
  } catch (error: any) {
    notificationStore.showNotification('error', error?.message || $gettext("Échec de l'action."));
  } finally {
    rowActionPending.value = null;
  }
}

// Dupliquer la sélection (voir architecture.md § 15.AM) : seulement si le parent la gère et que le
// modèle le permet (prop `duplicable`, calculée par App.vue), sauf listConfig.disableDuplicate.
const canDuplicate = computed(() =>
  !!props.duplicable && !props.listConfig?.disableDuplicate && selectedIds.value.size > 0
);
// Supprimer la sélection (voir architecture.md § 15.AJ) : seulement si le parent la gère et que
// la suppression n'est pas désactivée (droits en lecture seule, listConfig.disableDelete).
const canBulkDelete = computed(() =>
  !!props.bulkDelete && !props.listConfig?.disableDelete && selectedIds.value.size > 0
);

function selectedRows(): any[] {
  const byId = new Map(props.items.map((item: any) => [item.id, item]));
  return [...selectedIds.value].map(id => byId.get(id)).filter(Boolean);
}

function emitDeleteSelection() {
  const items = selectedRows();
  if (items.length) emit('delete-many', items);
}

function columnListConfig(key: string): any {
  return props.listConfig?.columns?.[key]?.listConfig;
}

// --- Clavier et lecteurs d'écran sur les lignes de donnée (audit RGAA § 2.2, critère 7.3) ---

// Tabindex itinérant : une seule ligne de donnée dans l'ordre de tabulation — la dernière ligne
// focalisée (au clavier comme à la souris, voir onRowFocusIn), sinon la première ligne affichée.
// Tab entre ainsi dans la liste puis en sort d'un seul coup ; les flèches parcourent les lignes.
const activeRowId = ref<number | string | null>(null);

const tabbableRowId = computed<number | string | null>(() => {
  const rows: any[] = isGrouped.value ? visibleLeafRowsFlat.value : displayedItems.value;
  if (activeRowId.value !== null && rows.some(row => row.id === activeRowId.value)) return activeRowId.value;
  return rows[0]?.id ?? null;
});

function rowTabIndex(id: number | string): 0 | -1 {
  return id === tabbableRowId.value ? 0 : -1;
}

function onRowFocusIn(item: any) {
  activeRowId.value = item.id;
}

// Lignes de donnée sœurs, dans l'ordre réel d'affichage — lues dans le DOM plutôt que recalculées :
// le même code couvre ainsi le corps plat, le regroupement (lignes de groupe intercalées, ignorées
// car sans .body-tr), la vue arbre et la fenêtre du mode virtuel. Enfants directs du <tbody>
// seulement : jamais les lignes d'une liste imbriquée dans une cellule.
function siblingDataRows(tr: HTMLElement): HTMLElement[] {
  return Array.from(tr.parentElement?.children ?? [])
    .filter((el): el is HTMLElement => el instanceof HTMLElement && el.classList.contains('body-tr'));
}

// Flèches haut/bas : ligne précédente/suivante ; Début/Fin : première/dernière ligne affichée ;
// Entrée : exactement le clic sur la ligne (onRowClick) ; Espace : exactement la case à cocher
// (toggleRowSelection), sans faire défiler la page. Seulement quand la ligne ELLE-MÊME a le focus :
// dans un champ d'édition en ligne, un bouton ou la case de la ligne, ces touches gardent leur rôle
// natif (curseur, liste déroulante, activation du bouton…).
function onRowKeydown(item: any, event: KeyboardEvent) {
  if (event.target !== event.currentTarget || event.altKey) return;
  const tr = event.currentTarget as HTMLElement;
  switch (event.key) {
    case 'ArrowDown':
    case 'ArrowUp':
    case 'Home':
    case 'End': {
      event.preventDefault();
      const rows = siblingDataRows(tr);
      const index = rows.indexOf(tr);
      const next = event.key === 'Home' ? rows[0]
        : event.key === 'End' ? rows[rows.length - 1]
        : rows[index + (event.key === 'ArrowDown' ? 1 : -1)];
      next?.focus();
      return;
    }
    case 'Enter':
      event.preventDefault();
      onRowClick(item, event);
      return;
    case ' ':
      if (!isMultiSelectAllowed.value) return;
      event.preventDefault();
      toggleRowSelection(item, event.shiftKey);
      return;
  }
}

// Libellé d'une ligne pour les noms accessibles (case « Sélectionner « 6B » », corbeille, dépli de
// la vue arbre) : même repli que App.vue (display_name, name, code), puis la première colonne
// affichée, puis l'id.
function rowLabel(item: any): string {
  const firstColumn = visibleColumns.value.find(col => col.key !== 'id');
  const label = item.display_name || item.name || item.code || (firstColumn ? getDisplayValue(item, firstColumn.key) : '');
  return String(label || item.id);
}

provide(GENERIC_LIST_ROW_CONTEXT, {
  resourceKey: () => props.title,
  visibleColumns: () => visibleColumns.value,
  isMultiSelectAllowed: () => isMultiSelectAllowed.value,
  isRowSelected,
  disableDelete: () => !!props.listConfig?.disableDelete,
  rowDecorations: (item: any) => rowDecorationClasses(props.listConfig?.decorations, { model: item, parent: props.listConfig?.decorationParent }),
  rowActions: rowActionsFor,
  onRowAction,
  isRowActionPending: (action: RowAction, item: any) => rowActionPending.value === `${action.id}:${item.id}`,
  getFieldDef,
  getWidgetComponent,
  getWidgetName,
  isColumnReadOnly,
  isColumnRequired,
  columnListConfig,
  rowSource,
  updateInline,
  commitInline: (item: any) => flushPendingUpdate(item.id),
  onRowFocusOut,
  onRowClick,
  rowTabIndex,
  onRowFocusIn,
  onRowKeydown,
  onRowCheckboxClick,
  rowLabel,
  onDeleteItem,
  frozenLeftStyle,
  isLastFrozenColumn,
  frozenColumnCount: () => frozenColumnCount.value,
  isTreeMode: () => isTreeMode.value,
  treeMetaFor,
  toggleTreeNode,
});

function formatSubtotal(key: string, value: number): string | number {
  return getFieldDef(key)?.type === 'duration' ? formatDuration(value) : formatNumber(value);
}

provide(GENERIC_LIST_GROUP_CONTEXT, {
  isNodeExpanded,
  toggleNodeExpanded,
  isSummableColumn,
  formatSubtotal,
});
</script>

<style scoped>
/* Barre d'actions de liste — `flex-shrink: 0` pour ne jamais se faire comprimer par la table, qui
   occupe le reste de la hauteur du conteneur flex. Toujours visible désormais (porte aussi le badge
   de sélection, "Regrouper par" et "Filtrer" — voir GenericListFilterPicker.vue) ; même padding que
   .list-pagination pour une hauteur identique entre les deux barres qui encadrent la table. */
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

.list-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  border-bottom: 1px solid var(--color-border);
  background-color: var(--color-bg-muted);
}

.toolbar-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.toolbar-title {
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--color-text);
}

.toolbar-badge {
  background-color: var(--color-bg-muted);
  color: var(--color-text-secondary);
  border: 1px solid var(--color-border);
  font-variant-numeric: tabular-nums;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  font-size: var(--text-xs);
  font-weight: 600;
  /* "X élément(s) sur Y" (voir filteredItems.length) est plus long que l'ancien "X éléments" — sans
     ceci, un flex item textuel se voit "blockifié" (voir spec CSS Display) dans .pagination-left
     (display:flex) et peut se retrouver compressé sur 2 lignes par flex-shrink, gonflant la hauteur
     de toute la barre au lieu de rester sur une seule ligne comme les badges voisins. */
  white-space: nowrap;
}

/* Dans la barre d'outils, le badge de sélection s'aligne sur la hauteur des boutons (32px) ; le
   compteur de la pagination (.toolbar-badge seul) garde sa hauteur naturelle. */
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

.toolbar-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.icon-selector, .icon-add {
  width: 16px;
  height: 16px;
}

/* Dropdown Colonnes */
.column-selector-wrapper {
  position: relative;
}

.column-dropdown {
  /* position/top/left/max-height posés par useFloatingDropdown (voir columnDropdownStyle). */
  width: 220px;
  box-sizing: border-box;
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  box-shadow: var(--shadow-lg);
  /* Même niveau que les autres menus téléportés (DropdownMenuButton.vue). */
  z-index: 1000;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  animation: fadeIn var(--transition-fast);
}

.dropdown-header {
  font-size: var(--text-xs);
  font-weight: 700;
  text-transform: uppercase;
  color: var(--color-text-muted);
  letter-spacing: 0.5px;
  border-bottom: 1px solid var(--color-border);
  padding-bottom: 6px;
}

.dropdown-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  /* Plus de plafond fixe (200 px) : la liste prend la hauteur de toutes ses lignes, et défile
     seulement quand le menu atteint la hauteur disponible dans la fenêtre (max-height posé par
     useFloatingDropdown, fitViewportHeight). */
  min-height: 0;
  overflow-y: auto;
}

.dropdown-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-sm);
  color: var(--color-text);
  cursor: pointer;
  padding: 4px;
  border-radius: var(--radius-control);
  transition: background-color var(--transition-fast);
}

.dropdown-item:hover {
  background-color: var(--color-bg-subtle);
}

.dropdown-item input[type="checkbox"] {
  accent-color: var(--color-accent);
  width: 15px;
  height: 15px;
}

/* Table */
.table-wrapper {
  flex: 1;
  position: relative;
  overflow: auto;
}

.premium-table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  table-layout: fixed;
}

.header-tr {
  background-color: var(--color-surface);
}

.header-th {
  /* position: sticky établit déjà un bloc de confinement pour les descendants absolus (comme
     position: relative, voir .resize-handle plus bas) — pas besoin des deux. Une redéclaration
     `position: relative` traînait ici et écrasait silencieusement le sticky (même règle, propriété
     répétée = la dernière gagne) : la ligne d'en-tête entière défilait avec le corps du tableau,
     seule .actions-th (position: sticky propre, voir plus bas) restait visiblement figée en haut —
     d'où l'icône de gestion des colonnes qui semblait "détachée" du reste de l'en-tête au scroll. */
  position: sticky;
  top: 0;
  /* En-tête blanc comme la carte, libellés à l'encre du module (audit § 5, piste D) : sarcelle
     foncé dans Klepsydrix ; texte secondaire hors de la zone principale (fenêtre). */
  background-color: var(--color-surface);
  z-index: 10;
  color: var(--hue-ink, var(--color-text-secondary));
  font-size: var(--text-xs);
  font-weight: 700;
  padding: 9px 10px;
  user-select: none;
  /* box-shadow inset plutôt que border-right/border-bottom : sous border-collapse, une cellule à
     rowspan (colonne sans groupe, étirée sur toute la hauteur de l'en-tête) et une cellule à
     colspan (sur-en-tête) voisines ne partagent pas le même "segment" de bordure au sens de
     l'algorithme de fusion des bordures — deux cellules déclarant pourtant la MÊME couleur peuvent
     alors se peindre avec un gris légèrement différent selon la cellule "gagnante" du conflit à
     chaque jonction (bug constaté, pas une différence de configuration : voir git blame). Un
     box-shadow inset est peint par chaque cellule indépendamment, sans fusion ni conflit avec ses
     voisines — un même --color-border-strong partout, garanti pixel pour pixel. Bénéfice
     secondaire : plus besoin de distinguer "dernière ligne d'en-tête" (ex-.header-tr-last) pour la
     séparation avec le corps du tableau — une cellule à rowspan porte déjà son propre bord bas
     exactement là où elle se termine, qu'elle couvre une ou plusieurs lignes d'en-tête. */
  /* Un seul filet, en bas : plus de filets verticaux entre colonnes (la liste ne doit pas
     ressembler à un tableur ; la poignée de redimensionnement apparaît au survol). */
  box-shadow: inset 0 -1px 0 0 var(--color-border-strong);
}

.table-wrapper.is-scrolled .header-th {
  box-shadow: inset 0 -1px 0 0 var(--color-border-strong), var(--shadow-sm);
}

.header-th:hover {
  z-index: 100;
}

/* Cellule de sur-en-tête (voir listConfig.columnGroups) : non interactive, pas de hover/cursor.
   Bordures héritées de .header-th (--color-border-strong), pas de traitement visuel distinct —
   un fond plus soutenu a été essayé puis abandonné (n'aidait pas à distinguer les groupes). */
.header-group-th {
  text-align: center;
  cursor: default;
  user-select: none;
}

.th-content {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 6px;
  cursor: pointer;
  transition: color var(--transition-fast);
}

.th-content:hover {
  color: var(--color-text);
}

/* Bouton de tri (voir le template) : aucun habillage de bouton, toute la largeur de l'en-tête.
   pointer-events: none — la souris passe par .th-content, voir le commentaire du template ; la
   bulle d'aide, elle, doit continuer de réagir au survol. */
.th-sort-btn {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 6px;
  /* Largeur de son contenu : l'entonnoir de filtre se place juste après le libellé (le clic sur le
     reste de l'en-tête trie toujours, il passe par .th-content). */
  flex: 0 1 auto;
  min-width: 0;
  padding: 0;
  border: none;
  background: none;
  color: inherit;
  font: inherit;
  pointer-events: none;
}

.th-sort-btn .help-tooltip-wrapper {
  pointer-events: auto;
}

/* Colonne non triable (voir isColumnSortable) : le clic ne fait rien, l'en-tête ne doit donc pas se
   présenter comme cliquable. */
.th-content-not-sortable {
  cursor: default;
}

.th-content-not-sortable:hover {
  color: inherit;
}

.th-label {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.sort-indicator {
  color: var(--color-accent);
  font-size: var(--text-xs);
}

.resize-handle {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  width: 5px;
  cursor: col-resize;
  background-color: transparent;
  transition: background-color var(--transition-fast);
}

.resize-handle:hover {
  background-color: var(--color-accent);
}

/* Colonne numérique : libellé calé à droite, comme ses valeurs. */
.header-th.is-numeric .th-content,
.header-th.is-numeric .th-sort-btn {
  justify-content: flex-end;
}

/* Frontière entre colonnes : visible au survol de l'en-tête seulement, là où l'on redimensionne. */
.header-th:hover .resize-handle {
  background-color: var(--color-border-strong);
}

/* Entonnoir de filtre (voir le template) : masqué sans réserver sa place, comme la flèche de tri ;
   visible au survol de l'en-tête ou quand le focus du clavier y est. */
.th-filter-btn {
  --icon-size: 13px;
  display: none;
  flex: none;
  place-items: center;
  min-width: var(--target-min);
  min-height: var(--target-min);
  padding: 0;
  border: none;
  border-radius: var(--radius-control);
  background: none;
  color: var(--color-text-muted);
  cursor: pointer;
}
.header-th:hover .th-filter-btn,
.header-th:focus-within .th-filter-btn {
  display: inline-grid;
}
.th-filter-btn:hover,
.th-filter-btn:focus-visible {
  color: var(--color-accent);
  background-color: var(--color-bg-subtle);
}

.sort-indicator.sort-hint {
  display: none;
  color: var(--color-text-muted);
}
.th-content:hover .sort-indicator.sort-hint {
  display: inline-flex;
}

/* Filtres */
.filter-tr {
  background-color: var(--color-bg-muted);
}

.filter-td {
  padding: 3px 6px;
  border-bottom: 1px solid var(--color-border);
  border-right: 1px solid var(--color-border);
}

.filter-input {
  width: 100%;
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  padding: 5px 10px;
  color: var(--color-text);
  font-size: var(--text-xs);
  font-family: var(--font-sans);
  transition: border-color var(--transition-fast);
}

.filter-input:focus {
  border-color: var(--color-accent);
}

/* .body-tr/.body-td (base + hover/selected/has-select) : déplacées dans GenericListRow.vue /
   GenericListGroupHeaderRow.vue — plus rendues par ce composant depuis l'extraction du volet
   regroupement (voir architecture.md, section Z) ; le CSS scoped de CE fichier ne les ciblerait
   plus (frontière de scope Vue : un style scoped ne s'applique qu'aux éléments du template DE CE
   composant, jamais à ceux rendus par un composant enfant). */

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
     vides sur cette ligne (voir columnTotals), l'alignement n'y change donc rien de visible. */
  text-align: right;
}

.empty-td {
  text-align: center;
  padding: 40px;
  color: var(--color-text-muted);
  font-size: var(--text-md);
}

.actions-th {
  width: 40px !important;
  min-width: 40px !important;
  max-width: 40px !important;
  padding: 8px 4px !important;
  text-align: center;
  position: sticky;
  right: 0;
  background-color: var(--color-surface);
  z-index: 11;
  border-left: 1px solid var(--color-border);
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

/* .actions-group/.btn-action et les variantes .body-td.column-frozen (base + hover/selected) sont
   déplacées dans GenericListRow.vue / GenericListGroupHeaderRow.vue, comme .body-tr/.body-td plus
   haut — .actions-td lui-même RESTE ici (encore utilisé par les combos filter-td/footer-total-td
   ci-dessous, propres au template de CE composant), en plus d'être dupliqué (règle purement
   visuelle, sans risque) dans les deux composants enfants pour leur propre cellule actions. */

/* Colonnes figées à gauche (voir listConfig.frozenColumns) — même mécanisme sticky que la colonne
   Actions ci-dessus (déjà figée à droite), mais côté gauche et sur un nombre de colonnes variable ;
   mêmes conventions de z-index/fond reprises à l'identique (au-dessus des cellules non figées de
   la même ligne, opaque pour masquer ce qui défile en dessous). Le positionnement (left) est posé
   en inline via frozenLeftStyle, ces règles ne portent que ce que CSS seul ne peut pas exprimer
   (z-index, fond, conditionné par ligne/état). */
.header-th.column-frozen {
  z-index: 11;
}

.filter-td.column-frozen {
  z-index: 9;
  background-color: var(--color-bg-muted);
}

.footer-total-td.column-frozen {
  z-index: 9;
  background-color: var(--color-bg-muted);
}

/* Ligne de démarcation sur la dernière colonne figée (comme le "mur" entre volets figés/non figés
   sous Excel ou Google Sheets), pour bien marquer où s'arrête la zone figée. Écrit à part pour
   .header-th (sélecteur à deux classes, plus spécifique que .header-th seul) car .header-th porte
   déjà sa bordure via box-shadow (voir plus haut) — un box-shadow déclaré ici écraserait l'autre au
   lieu de s'y ajouter si on ne les combinait pas dans une seule et même déclaration. */
.header-th.column-frozen-last {
  box-shadow: inset -1px -1px 0 0 var(--color-border-strong);
}

.filter-td.column-frozen-last,
.footer-total-td.column-frozen-last {
  box-shadow: 1px 0 0 var(--color-border-strong);
}

/* Badges */
.badge-boolean {
  padding: 2px 6px;
  border-radius: var(--radius-control);
  font-size: var(--text-xs);
  font-weight: 700;
}

.badge-true {
  background-color: var(--color-success-bg);
  color: var(--color-success);
  border: 1px solid var(--color-success-border);
}

.badge-false {
  background-color: var(--color-danger-bg);
  color: var(--color-danger);
  border: 1px solid var(--color-danger-border);
}

/* Pagination */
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

/* Span nu sans autre règle dédiée : "blockifié" (voir spec CSS Display) en tant qu'enfant direct de
   .pagination-right (display:flex) et vulnérable au même repli sur 2 lignes que .toolbar-badge
   ci-dessus dès que l'espace flex disponible se resserre — gonflait alors .list-pagination bien
   au-delà de sa hauteur normale, empêchant la parité de hauteur voulue avec .list-actions-bar. */
.pagination-info {
  white-space: nowrap;
}

.pagination-buttons {
  display: flex;
  gap: 4px;
}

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

.glass-morphism {
  background: var(--color-surface);
  backdrop-filter: blur(12px);
}

/* .immutable-id/.inline-input/.inline-json-summary/.inline-binary-badge/.inline-number/
   .inline-checkbox-wrapper/.inline-color-swatch-wrapper/.readonly-swatch (styles Airtable-style
   pour l'édition en ligne) sont déplacées dans GenericListRow.vue, comme .body-tr/.body-td plus
   haut — même raison (frontière de scope Vue). */

/* Sélecteur de couleur unifié standard */
.inline-color-select-wrapper {
  width: 100%;
  display: flex;
  align-items: center;
}

.inline-color-select {
  width: 100%;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  padding: 4px 8px;
  font-family: monospace;
  font-size: var(--text-xs);
  font-weight: bold;
  cursor: pointer;
  box-shadow: var(--shadow-sm);
  transition: all var(--transition-fast);
  appearance: none;
  -webkit-appearance: none;
  -moz-appearance: none;
  text-align: center;
}

.inline-color-select:hover {
  transform: translateY(-1px);
  box-shadow: var(--shadow-md);
  border-color: var(--color-accent);
}

.inline-color-select:focus {
  border-color: var(--color-accent);
  box-shadow: 0 0 0 2px var(--color-accent);
}

/* Filtre de couleur spécial */
.filter-color-select {
  cursor: pointer;
  font-weight: 600;
  font-size: var(--text-xs);
  padding: 4px 6px;
}

.inline-switch {
  position: relative;
  display: inline-block;
  width: 36px;
  height: 18px;
}

.inline-switch input {
  opacity: 0;
  width: 0;
  height: 0;
}

.inline-slider {
  position: absolute;
  cursor: pointer;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: var(--color-bg-subtle);
  border: 1px solid var(--color-border);
  transition: .3s;
}

.inline-slider:before {
  position: absolute;
  content: "";
  height: 12px;
  width: 12px;
  left: 2px;
  bottom: 2px;
  background-color: var(--color-text-secondary);
  transition: .3s;
}

input:checked + .inline-slider {
  background-color: var(--color-accent-subtle-hover);
  border-color: var(--color-accent);
}

input:checked + .inline-slider:before {
  transform: translateX(18px);
  background-color: var(--color-accent);
}

.inline-slider.inline-round {
  border-radius: var(--radius-pill);
}

.inline-slider.inline-round:before {
  border-radius: 50%;
}

/* Nouveaux styles IHM optimisés */
.actions-header-wrapper {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
}

.btn-icon-only-flat {
  background: transparent;
  border: none;
  cursor: pointer;
  color: var(--color-text-muted);
  padding: 4px;
  border-radius: var(--radius-control);
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all var(--transition-fast);
}

.btn-icon-only-flat:hover {
  background-color: var(--color-accent-subtle-hover);
  color: var(--color-accent);
}

.pagination-left {
  display: flex;
  align-items: center;
  gap: 16px;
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

/* Disabled and ReadOnly styles */
.disabled-switch {
  cursor: not-allowed !important;
  opacity: 0.6;
  pointer-events: none;
}

/* .readonly-swatch déplacée dans GenericListRow.vue (voir le commentaire plus haut sur .body-tr). */

/* Bulle d'aide (tooltip help) */
.help-tooltip-wrapper {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  margin-left: 4px;
  cursor: help;
}

.help-icon {
  color: var(--color-accent);
  background: var(--color-accent-subtle);
  border-radius: 50%;
  width: 14px;
  height: 14px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-style: normal;
  font-size: var(--text-xs);
  font-weight: bold;
  transition: all var(--transition-fast);
}

.help-icon:hover {
  background: var(--color-accent-subtle-hover);
  transform: scale(1.1);
}

.help-tooltip {
  visibility: hidden;
  opacity: 0;
  width: 250px;
  background-color: var(--color-bg-subtle);
  color: var(--color-text);
  text-align: left;
  border-radius: var(--radius-container);
  padding: 10px 12px;
  position: absolute;
  z-index: 1000;
  bottom: 125%; /* Position the tooltip above the text */
  left: 50%;
  transform: translateX(-50%);
  box-shadow: var(--shadow-lg);
  border: 1px solid var(--color-border);
  font-size: var(--text-xs);
  font-weight: normal;
  line-height: 1.5;
  pointer-events: none;
  transition: opacity 0.2s ease, visibility 0.2s ease;
  white-space: normal;
}

/* Tooltip arrow */
.help-tooltip::after {
  content: "";
  position: absolute;
  top: 100%; /* At the bottom of the tooltip */
  left: 50%;
  margin-left: -5px;
  border-width: 5px;
  border-style: solid;
  border-color: var(--color-bg-subtle) transparent transparent transparent;
}

.help-tooltip-wrapper:hover .help-tooltip {
  visibility: visible;
  opacity: 1;
}

/* Basic styling inside the parsed markdown tooltip */
.help-tooltip strong {
  font-weight: bold;
  color: var(--color-text);
}

.help-tooltip em {
  font-style: italic;
}

.help-tooltip code {
  background-color: var(--color-bg-muted);
  padding: 2px 4px;
  border-radius: var(--radius-control);
  font-family: monospace;
  font-size: var(--text-xs);
}

.help-tooltip ul {
  margin: 6px 0 0 0;
  padding-left: 16px;
  list-style-type: disc;
}

.help-tooltip li {
  margin-bottom: 4px;
}

/* Positionnement vers le bas pour eviter la troncature par le bord superieur du conteneur */
.help-tooltip.tooltip-bottom {
  bottom: auto;
  top: 125%;
}

.help-tooltip.tooltip-bottom::after {
  bottom: 100%;
  top: auto;
  border-color: transparent transparent var(--color-bg-subtle) transparent;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.sort-indicator { --icon-size: 12px; display: inline-flex; color: var(--hue, var(--color-accent)); }
.tree-mode-toggle-btn { --icon-size: 14px; }
.toolbar-compact-only { --icon-size: 12px; display: inline-flex; align-items: center; gap: 2px; }

/* La sélection reste signalée par l'accent (R2) ; les compteurs, eux, sont neutres. */
.toolbar-badge.selection-badge {
  background-color: var(--color-accent-subtle);
  color: var(--color-on-accent-subtle);
  border-color: var(--color-accent-border);
}
</style>
