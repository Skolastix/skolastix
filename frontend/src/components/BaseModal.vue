<template>
  <!-- Téléporté <body> : sans ça, un ancêtre établissant son propre bloc de confinement pour les
       éléments `position: fixed` (transform, filter, backdrop-filter, contain…) — ex: .generic-
       list-container (backdrop-filter: blur, voir GenericList.vue) — confine ce modal à SES propres
       limites au lieu du plein viewport, malgré le `position: fixed` ci-dessous (bug constaté : la
       popin "Filtre personnalisé" rognée par le panneau qui l'héberge). -->
  <Teleport to="body">
    <div v-if="modelValue" class="modal-overlay" @mousedown.self="closeOnOutside ? close() : null">
      <!-- Vrai dialogue (RGAA 7.1) : rôle, nom (le titre), focus piégé et Échap — voir
           composables/useDialogFocus.ts. -->
      <div
        ref="containerRef"
        class="modal-container glass-morphism"
        :style="{ maxWidth, width }"
        :role="role"
        aria-modal="true"
        :aria-labelledby="title ? titleId : undefined"
        :aria-label="title ? undefined : ariaLabel"
        tabindex="-1"
      >
        <div class="modal-header">
          <h2 :id="titleId" class="modal-title">{{ title }}</h2>
          <button type="button" class="btn-close" :title="$gettext('Fermer')" :aria-label="$gettext('Fermer')" @click="close"><BaseIcon name="x" /></button>
        </div>
        <div class="modal-body" :class="{ 'no-padding': noPadding }">
          <slot></slot>
        </div>
        <div class="modal-footer" v-if="$slots.footer">
          <slot name="footer"></slot>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, toRef, useId } from 'vue';
import BaseIcon from './BaseIcon.vue';
import { $gettext } from '../i18n';
import { useDialogFocus } from '../composables/useDialogFocus';

const props = withDefaults(defineProps<{
  modelValue: boolean;
  title?: string;
  maxWidth?: string;
  width?: string;
  closeOnOutside?: boolean;
  /** Échap ferme la fenêtre (à désactiver pour un assistant dont la saisie serait perdue). */
  closeOnEscape?: boolean;
  noPadding?: boolean;
  /** `alertdialog` pour une confirmation (ConfirmModal) : annoncée comme une alerte. */
  role?: 'dialog' | 'alertdialog';
  /** Sélecteur CSS de l'élément qui reçoit le focus à l'ouverture. */
  initialFocus?: string;
  /** Nom accessible quand la fenêtre n'a pas de titre visible. */
  ariaLabel?: string;
}>(), {
  title: '',
  maxWidth: '800px',
  width: '100%',
  closeOnOutside: true,
  closeOnEscape: true,
  noPadding: false,
  role: 'dialog',
});

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void;
}>();

const titleId = useId();
const containerRef = ref<HTMLElement | null>(null);

function close() {
  emit('update:modelValue', false);
}

useDialogFocus(containerRef, toRef(props, 'modelValue'), {
  onEscape: close,
  closeOnEscape: () => props.closeOnEscape,
  initialFocus: () => props.initialFocus,
});
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: var(--color-overlay);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
  animation: fadeIn var(--transition-normal);
}
.modal-container:focus {
  outline: none; /* la fenêtre elle-même ne reçoit le focus qu'en dernier recours, sans anneau */
}
.modal-container {
  background-color: var(--color-surface-raised);
  border-radius: var(--radius-container);
  box-shadow: var(--shadow-lg);
  display: flex;
  flex-direction: column;
  max-height: 90vh;
  overflow: hidden;
  animation: slideUp var(--transition-normal);
  border: 1px solid var(--color-border);
}
/* Téléphone (< 640 px, specs/archive/plan_pwa_mobile.md lot 1) : toute fenêtre passe en plein écran. La largeur
   reçue en prop est posée en style en ligne, d'où !important. */
@media (max-width: 639px) {
  .modal-container {
    width: 100vw !important;
    max-width: none !important;
    height: var(--app-height, 100dvh);
    max-height: none;
    border-radius: 0;
    border: 0;
  }
  .modal-body { padding: 16px; }
}
.modal-header {
  padding: 14px 16px 14px 24px;
  border-bottom: 1px solid var(--color-border);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}
.modal-title {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 600;
  color: var(--color-text);
}
.btn-close {
  background: none;
  border: none;
  width: 32px;
  height: 32px;
  display: inline-grid;
  place-items: center;
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  cursor: pointer;
  --icon-size: 18px;
  transition: color var(--transition-fast), background-color var(--transition-fast);
}
.btn-close:hover {
  color: var(--color-text);
  background-color: var(--color-hover);
}
.modal-body {
  padding: 24px;
  overflow-y: auto;
  flex: 1;
}

.modal-body.no-padding {
  padding: 0;
}
.modal-footer {
  padding: 16px 24px;
  border-top: 1px solid var(--color-border);
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  background-color: var(--color-bg-subtle);
}
@keyframes slideUp {
  from { opacity: 0; transform: translateY(20px); }
  to { opacity: 1; transform: translateY(0); }
}
@keyframes fadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}
</style>
