<template>
  <!-- Fiche en panneau, à côté de la liste de l'écran. -->
  <div class="panel-content-wrapper">
    <PanelPlaceholder v-if="selectedParentIds.length === 0 && !isAddingInline" :text="panel.placeholderText" />
    <GenericForm
      v-else
      :title="inlineFormTitle"
      :fields="getFormFieldsConfig(panel.resourceKey, panel)"
      :model-value="formModel"
      :inline="true"
      :formConfig="accessAwareFormConfig(panel)"
      :selectedRecords="selectedRelatedRecords"
      :resourceKey="panel.resourceKey || activeAdminModel"
      :saveHandler="onSubmitGeneric"
      :duplicable="isFormPanelDuplicable(panel)"
      @update:model-value="onFormModelUpdate"
      @delete="onDeleteGeneric"
      @delete-many="onDeleteManyGeneric"
      @duplicate="duplicateRecords"
      @cancel="onCancel"
    />
  </div>
</template>

<script setup lang="ts">
// Panneau « GenericForm » du socle (audit d'architecture GEN-1) : la fiche de l'enregistrement choisi
// dans la liste de l'écran (ou en création). État et actions : contrôleur d'écran.
import GenericForm from '../GenericForm.vue';
import PanelPlaceholder from './PanelPlaceholder.vue';
import { useScreen } from '../../composables/useListFormScreen';
import { accessAwareFormConfig, type ScreenPanelConfig, type ScreenRecord } from '../../composables/screenFields';

defineProps<{ panel: ScreenPanelConfig }>();

const {
  activeAdminModel, formModel, inlineFormTitle, selectedParentIds, selectedRelatedRecords, isAddingInline,
  getFormFieldsConfig, onSubmitGeneric, isFormPanelDuplicable, onDeleteGeneric, onDeleteManyGeneric, duplicateRecords,
} = useScreen();

function onFormModelUpdate(value: ScreenRecord) {
  formModel.value = value;
}
function onCancel() {
  isAddingInline.value = false;
}
</script>

<style scoped>
.panel-content-wrapper {
  height: 100%;
  display: flex;
  flex-direction: column;
  flex: 1;
  overflow: hidden;
}
</style>
