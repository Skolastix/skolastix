<template>
  <!-- Téléporté <body> : sans ça, un ancêtre établissant son propre bloc de confinement pour les
       éléments `position: fixed` (transform, filter, backdrop-filter, contain…) — ex: .generic-
       list-container (backdrop-filter: blur, voir GenericList.vue) — confine ce modal à SES propres
       limites au lieu du plein viewport, malgré le `position: fixed` ci-dessous (bug constaté : la
       popin "Filtre personnalisé" rognée par le panneau qui l'héberge). -->
  <Teleport to="body">
    <div v-if="modelValue" class="modal-overlay" @mousedown.self="closeOnOutside ? $emit('update:modelValue', false) : null">
      <div class="modal-container glass-morphism" :style="{ maxWidth, width }">
        <div class="modal-header">
          <h3 class="modal-title">{{ title }}</h3>
          <button type="button" class="btn-close" :title="$gettext('Fermer')" :aria-label="$gettext('Fermer')" @click="$emit('update:modelValue', false)"><BaseIcon name="x" /></button>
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
import BaseIcon from './BaseIcon.vue';
import { $gettext } from '../i18n';
withDefaults(defineProps<{
  modelValue: boolean;
  title?: string;
  maxWidth?: string;
  width?: string;
  closeOnOutside?: boolean;
  noPadding?: boolean;
}>(), {
  title: '',
  maxWidth: '800px',
  width: '100%',
  closeOnOutside: true,
  noPadding: false
});

defineEmits<{
  (e: 'update:modelValue', value: boolean): void;
}>();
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
