<template>
  <!-- Fenêtres du contrôleur d'écran (composables/useListFormScreen.ts), montées à la racine par
       App.vue : la fiche en fenêtre de repli, les fiches ouvertes par les widgets de relation, la
       confirmation de suppression. -->

  <!-- Fiche en fenêtre (écran sans fiche en panneau). -->
  <GenericForm
    v-if="showFormModal"
    :title="formTitle"
    :fields="formFieldsConfig"
    :model-value="formModel"
    :selectedRecords="selectedRelatedRecords"
    :resourceKey="activeAdminModel"
    :saveHandler="onSubmitGeneric"
    :duplicable="isDuplicable(activeAdminModel, activeListPanel)"
    @update:model-value="onFormModelUpdate"
    @cancel="onCancelFormModal"
    @delete="onDeleteGeneric"
    @delete-many="onDeleteManyGeneric"
    @duplicate="duplicateRecords"
    @wizard-success="onWizardJobStarted"
  />

  <!-- Fiches ouvertes en fenêtre depuis un widget de relation (ouvrir la fiche liée, « Créer et
       modifier… ») : AppHost.openRecordForm, architecture.md § 31.E. Empilées : la dernière ouverte
       est au-dessus. -->
  <GenericForm
    v-for="dialog in recordDialogs"
    :key="dialog.key"
    :title="dialog.title"
    :fields="getFormFieldsConfig(dialog.resource, dialog.panels)"
    v-model="dialog.model"
    :resourceKey="dialog.resource"
    :formConfig="dialog.formConfig"
    :wide="dialog.wide"
    :saveHandler="(value: ScreenRecord) => saveRecordDialog(dialog, value)"
    @cancel="closeRecordDialog(dialog, null)"
  />

  <!-- Confirmation de suppression générique (deleteRecords) — remplace window.confirm(). L'impact
       d'une suppression sur d'autres données (cours retirés de la grille…) est annoncé ensuite par le
       serveur (409 `CONFIRMATION_REQUIRED`), dans SaveConfirmationDialog. -->
  <ConfirmModal
    :show="showDeleteConfirmModal"
    :title="$gettext('Confirmer la suppression')"
    :message="deleteConfirmMessage"
    :confirm-label="$gettext('Supprimer')"
    variant="danger"
    @confirm="onConfirmPendingDelete"
    @cancel="onCancelPendingDelete"
  />
</template>

<script setup lang="ts">
// Fenêtres de l'écran (audit d'architecture GEN-1) : sorties d'App.vue avec le contrôleur d'écran.
import { defineAsyncComponent } from 'vue';
import { useScreen } from '../composables/useListFormScreen';
import type { ScreenRecord } from '../composables/screenFields';

// Chargés à la demande : rien n'est téléchargé tant qu'aucune fenêtre n'est ouverte.
const GenericForm = defineAsyncComponent(() => import('./GenericForm.vue'));
const ConfirmModal = defineAsyncComponent(() => import('./ConfirmModal.vue'));

const {
  showFormModal, formTitle, formFieldsConfig, formModel, selectedRelatedRecords, activeAdminModel, activeListPanel,
  onSubmitGeneric, isDuplicable, onDeleteGeneric, onDeleteManyGeneric, duplicateRecords, onWizardJobStarted,
  recordDialogs, getFormFieldsConfig, saveRecordDialog, closeRecordDialog,
  showDeleteConfirmModal, deleteConfirmMessage, onConfirmPendingDelete, onCancelPendingDelete,
} = useScreen();

function onFormModelUpdate(value: ScreenRecord) {
  formModel.value = value;
}
function onCancelFormModal() {
  showFormModal.value = false;
}
</script>
