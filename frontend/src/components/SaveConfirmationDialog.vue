<!--
  Boîte « Confirmer l'enregistrement » (voir composables/useSaveConfirmation.ts, architecture.md
  « Confirmation à l'enregistrement ») : montée une seule fois dans App.vue, ouverte par
  services/api.ts quand l'appel générique de modification ou de suppression demande une
  confirmation (409 `confirmation_required`). Une ligne par effet, ses choix en boutons radio, le
  choix proposé pré-sélectionné ; un effet sans choix est seulement annoncé, dans une liste.
-->
<template>
  <BaseModal
    :modelValue="state.open"
    :title="state.spec?.title || $gettext('Confirmer l\'enregistrement')"
    max-width="680px"
    :closeOnOutside="false"
    @update:modelValue="!$event && answerSaveConfirmation(false)"
  >
    <p v-if="state.spec?.message" class="save-confirmation-message">{{ state.spec.message }}</p>
    <ul v-if="announcedItems.length" class="save-confirmation-list">
      <li v-for="item in announcedItems" :key="item.key">
        <span class="save-confirmation-label">{{ item.label }}</span>
        <span v-if="item.detail" class="save-confirmation-detail">{{ item.detail }}</span>
      </li>
    </ul>
    <fieldset v-for="item in itemsWithChoices" :key="item.key" class="save-confirmation-item">
      <legend>
        <span class="save-confirmation-label">{{ item.label }}</span>
        <span v-if="item.detail" class="save-confirmation-detail">{{ item.detail }}</span>
      </legend>
      <label v-for="choice in item.choices" :key="choice.value" class="save-confirmation-choice">
        <input v-model="state.answers[item.key]" type="radio" :name="`save-confirmation-${item.key}`" :value="choice.value" />
        {{ choice.label }}
      </label>
    </fieldset>

    <template #footer>
      <BaseButton variant="secondary" @click="answerSaveConfirmation(false)">{{ $gettext('Annuler') }}</BaseButton>
      <BaseButton :variant="state.spec?.danger ? 'danger' : 'primary'" @click="answerSaveConfirmation(true)">{{ state.spec?.confirmLabel || $gettext('Enregistrer') }}</BaseButton>
    </template>
  </BaseModal>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import BaseModal from './BaseModal.vue';
import BaseButton from './BaseButton.vue';
import { saveConfirmationState as state, answerSaveConfirmation } from '../composables/useSaveConfirmation';
import { $gettext } from '../i18n';

// Effets à choisir (boutons radio) et effets seulement annoncés (liste), par exemple les cours
// retirés de la grille par une suppression.
const itemsWithChoices = computed(() => (state.spec?.items || []).filter(item => item.choices?.length));
const announcedItems = computed(() => (state.spec?.items || []).filter(item => !item.choices?.length));
</script>

<style scoped>
.save-confirmation-message {
  margin: 0 0 var(--spacing-md);
}

.save-confirmation-list {
  margin: 0 0 var(--spacing-md);
  padding: var(--spacing-sm) var(--spacing-md) var(--spacing-sm) calc(var(--spacing-md) + 16px);
  max-height: 40vh;
  overflow-y: auto;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
}

.save-confirmation-list li {
  display: flex;
  flex-wrap: wrap;
  gap: 0 8px;
}

.save-confirmation-item {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  margin: 0 0 var(--spacing-sm);
  padding: var(--spacing-sm) var(--spacing-md);
}

.save-confirmation-item legend {
  display: flex;
  flex-wrap: wrap;
  gap: 0 8px;
  padding: 0 4px;
}

.save-confirmation-label {
  font-weight: 600;
}

.save-confirmation-detail {
  color: var(--color-text-secondary);
}

.save-confirmation-choice {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-right: var(--spacing-md);
  cursor: pointer;
}
</style>
