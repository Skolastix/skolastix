<!--
  Boîte « Modifications non enregistrées » (voir composables/useUnsavedChanges.ts, architecture.md
  § 15.AI) : montée une seule fois dans App.vue, ouverte par confirmLeave() quand on quitte un
  écran dont le formulaire porte une saisie non enregistrée. Trois réponses, au lieu des deux de
  ConfirmModal.vue : Enregistrer, Abandonner les modifications, Rester sur la page.
-->
<template>
  <BaseModal
    :modelValue="state.open"
    :title="$gettext('Modifications non enregistrées')"
    max-width="600px"
    :closeOnOutside="!state.saving"
    @update:modelValue="!$event && !state.saving && answerLeave('stay')"
  >
    <p class="unsaved-message">
      {{ $gettext('Vous avez modifié cette fiche sans l\'enregistrer. Que voulez-vous faire avant de quitter cette page ?') }}
    </p>

    <template #footer>
      <BaseButton variant="secondary" :disabled="state.saving" @click="answerLeave('stay')">
        {{ $gettext('Rester sur la page') }}
      </BaseButton>
      <BaseButton variant="danger" :disabled="state.saving" @click="answerLeave('discard')">
        {{ $gettext('Abandonner les modifications') }}
      </BaseButton>
      <BaseButton variant="primary" :loading="state.saving" @click="answerLeave('save')">
        {{ $gettext('Enregistrer') }}
      </BaseButton>
    </template>
  </BaseModal>
</template>

<script setup lang="ts">
import BaseModal from './BaseModal.vue';
import BaseButton from './BaseButton.vue';
import { unsavedDialogState as state, answerLeave } from '../composables/useUnsavedChanges';
</script>

<style scoped>
/* Trois boutons sur une ligne, libellés jamais coupés (la racine de BaseButton porte l'attribut
   de portée de ce composant : un sélecteur scopé simple l'atteint). */
.btn {
  white-space: nowrap;
}

.unsaved-message {
  font-size: var(--text-md);
  color: var(--color-text);
  line-height: 1.5;
}
</style>
