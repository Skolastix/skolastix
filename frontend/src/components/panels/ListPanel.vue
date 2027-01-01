<template>
  <!-- Liste « détail » : filtrée par la sélection du panneau maître (ou liste annexe, sans filtre). -->
  <section v-if="panel.role === 'detail'" class="admin-main-content">
    <div v-if="detailListLoading" class="loader-container">
      <div class="spinner"></div>
      <span>{{ $gettext('Chargement en cours...') }}</span>
    </div>
    <PanelPlaceholder v-else-if="!isUnfilteredDetail(panel) && selectedParentIds.length !== 1" :text="panel.placeholderText" />
    <GenericList
      v-else
      :title="panel.resourceKey || ''"
      :columns="detailColumnsConfig"
      :fields="getFormFieldsConfig(panel.resourceKey, panel)"
      :items="detailListItems"
      :source="detailListSource"
      :draft-rows="detailDraftRows"
      :listConfig="accessAwareListConfig(panel)"
      @rows-change="onDetailRowsChange"
      @add="onAddDetailGeneric"
      @update-item="onUpdateDetailGenericInline"
      @delete="onDeleteDetailGeneric"
    />
  </section>

  <!-- Liste maître : la ressource de l'écran. -->
  <section v-else class="admin-main-content">
    <div v-if="genericLoading" class="loader-container">
      <div class="spinner"></div>
      <span>{{ $gettext('Chargement en cours...') }}</span>
    </div>
    <GenericList
      v-else
      :title="activeAdminModel"
      :columns="columnsConfig"
      :fields="formFieldsConfig"
      :items="genericItems"
      :source="masterListSource"
      :draft-rows="mainDraftRows"
      :listConfig="accessAwareListConfig(panel)"
      :initial-selected-ids="urlSelectedIds"
      :initial-list-state="urlListState"
      :auto-select-single="masterAutoSelectSingle"
      :before-selection-change="confirmLeave"
      bulk-delete
      :duplicable="isDuplicable(activeAdminModel, panel)"
      @delete-many="onDeleteManyGeneric"
      @duplicate="duplicateRecords"
      @add="onAddGeneric"
      @edit="onEditGeneric"
      @delete="onDeleteGeneric"
      @update-item="onUpdateGenericInline"
      @row-click="onRowClickGeneric"
      @needed-fields="onListNeededFields"
      @rows-change="onMasterRowsChange"
      @selection-change="onSelectionChangeGeneric"
      @initial-selection-applied="onInitialSelectionApplied"
      @initial-list-state-applied="onInitialListStateApplied"
      @list-state-change="onListStateChange"
    />
  </section>
</template>

<script setup lang="ts">
// Panneau « GenericList » du socle (audit d'architecture GEN-1) : la liste maître de l'écran, ou sa
// liste détail (`role: "detail"`). Tout l'état vient du contrôleur d'écran (useListFormScreen.ts).
import GenericList from '../GenericList.vue';
import PanelPlaceholder from './PanelPlaceholder.vue';
import { useScreen } from '../../composables/useListFormScreen';
import { accessAwareListConfig, type ScreenPanelConfig, type ScreenRecord } from '../../composables/screenFields';
import { confirmLeave } from '../../composables/useUnsavedChanges';

defineProps<{ panel: ScreenPanelConfig }>();

const screen = useScreen();
const {
  activeAdminModel, genericItems, genericLoading, masterListSource, mainDraftRows, columnsConfig, formFieldsConfig,
  urlSelectedIds, urlListState, selectedParentIds, getFormFieldsConfig, isDuplicable, masterAutoSelectSingle,
  detailListItems, detailListLoading, detailListSource, detailDraftRows, detailColumnsConfig, isUnfilteredDetail,
  onDeleteManyGeneric, duplicateRecords, onAddGeneric, onEditGeneric, onDeleteGeneric, onUpdateGenericInline,
  onRowClickGeneric, onListNeededFields, onSelectionChangeGeneric, onInitialSelectionApplied, onInitialListStateApplied,
  onListStateChange, onAddDetailGeneric, onUpdateDetailGenericInline, onDeleteDetailGeneric,
} = screen;

// Lignes de la page affichée, remontées par la liste : celles du maître servent à la fiche et au
// filtre de la liste détail.
function onMasterRowsChange(rows: ScreenRecord[]) {
  genericItems.value = rows;
}
function onDetailRowsChange(rows: ScreenRecord[]) {
  detailListItems.value = rows;
}
</script>

<style scoped>
.admin-main-content {
  flex: 1;
  padding: 0;
  overflow: hidden;
  position: relative;
}

.loader-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: var(--color-text-secondary);
  gap: 16px;
}
</style>
