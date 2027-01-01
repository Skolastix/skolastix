<template>
  <!-- Fiche d'un enregistrement unique, sans liste (ex. la page de réglages). -->
  <div class="panel-content-wrapper">
    <SingleRecordForm
      :panel="panel"
      :fields="getFormFieldsConfig(panel.resourceKey, panel)"
      :formConfig="accessAwareFormConfig(panel)"
    />
  </div>
</template>

<script setup lang="ts">
// Panneau « SingleRecordForm » du socle (audit d'architecture GEN-1).
import SingleRecordForm from '../SingleRecordForm.vue';
import { useScreen } from '../../composables/useListFormScreen';
import { accessAwareFormConfig, type ScreenPanelConfig } from '../../composables/screenFields';

defineProps<{ panel: ScreenPanelConfig }>();

const { getFormFieldsConfig } = useScreen();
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
