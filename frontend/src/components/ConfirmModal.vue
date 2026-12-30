<!--
  Confirmation générique (Annuler / Confirmer) sur BaseModal — remplace window.confirm() partout où
  une simple question oui/non suffit (voir composables/useListFormScreen.ts::deleteRecords). Pour détailler un impact (liste
  d'éléments touchés, choix à faire), le serveur répond 409 `confirmation_required` et c'est
  SaveConfirmationDialog.vue qui s'ouvre (voir composables/useSaveConfirmation.ts).
-->
<template>
  <BaseModal
    :modelValue="show"
    :title="title"
    max-width="440px"
    role="alertdialog"
    initial-focus=".modal-footer .btn-secondary"
    :closeOnOutside="true"
    @update:modelValue="!$event && $emit('cancel')"
  >
    <p class="confirm-message">{{ message }}</p>

    <template #footer>
      <BaseButton variant="secondary" @click="$emit('cancel')">{{ cancelLabel }}</BaseButton>
      <BaseButton :variant="variant" @click="$emit('confirm')">{{ confirmLabel }}</BaseButton>
    </template>
  </BaseModal>
</template>

<script setup lang="ts">
import BaseModal from './BaseModal.vue';
import BaseButton from './BaseButton.vue';
import { $gettext } from '../i18n';

withDefaults(defineProps<{
  show: boolean;
  title?: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: 'danger' | 'primary' | 'secondary';
}>(), {
  // Défauts en fabrique : évalués à chaque instance, donc APRÈS le chargement des traductions
  // (une valeur littérale serait figée au chargement du module).
  title: () => $gettext('Confirmation'),
  confirmLabel: () => $gettext('Confirmer'),
  cancelLabel: () => $gettext('Annuler'),
  variant: 'danger',
});

defineEmits<{
  (e: 'confirm'): void;
  (e: 'cancel'): void;
}>();
</script>

<style scoped>
.confirm-message {
  font-size: var(--text-md);
  color: var(--color-text);
  line-height: 1.5;
}
</style>
