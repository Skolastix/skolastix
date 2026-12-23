<template>
  <BaseModal 
    :modelValue="show" 
    :title="$gettext('Impact structurel détecté')" 
    max-width="580px"
    @update:modelValue="!$event && $emit('cancel')"
    :closeOnOutside="true"
  >
    <!-- Corps du modal -->
    <div class="modal-body-content">
      <div class="alert-message">
        <span class="highlight">{{ $ngettext('%{count} séance(s)', '%{count} séance(s)', impactedCount, { count: impactedCount }) }}</span> {{ $ngettext('vont être impactée(s) et passées au statut', 'vont être impactée(s) et passées au statut', impactedCount) }} <span class="unplaced-badge">{{ $gettext('NON PLANIFIÉ') }}</span> {{ $gettext('si vous validez ce changement.') }}
      </div>

      <div class="sessions-list-container">
        <div class="list-header">{{ $gettext('Liste des séances impactées :') }}</div>
        <div class="sessions-scroll">
          <div v-for="sess in impactedSessions" :key="sess.session_id" class="session-item">
            <div class="session-main">
              <span class="session-label">{{ sess.course_label }}</span>
              <span class="session-reason">{{ sess.reason }}</span>
            </div>
            <div class="session-meta">
              <span class="session-ts">{{ sess.timeslot }}</span>
            </div>
          </div>
        </div>
      </div>

      <p class="confirmation-question">{{ $gettext('Voulez-vous vraiment appliquer cette action ? Cette opération est irréversible.') }}</p>
    </div>

    <!-- Pied de page -->
    <template #footer>
      <BaseButton variant="secondary" @click="$emit('cancel')">{{ $gettext('Annuler') }}</BaseButton>
      <BaseButton variant="danger" @click="$emit('confirm')">
        <template #icon>
          <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="2" stroke="currentColor" class="icon-btn">
            <path stroke-linecap="round" stroke-linejoin="round" d="M14.74 9l-.346 9m-4.788 0L9.26 9m9.968-3.21c.342.052.682.107 1.022.166m-1.022-.165L18.16 19.673a2.25 2.25 0 01-2.244 2.077H8.084a2.25 2.25 0 01-2.244-2.077L4.772 5.79m14.456 0a48.108 48.108 0 00-3.478-.397m-12 .562c.34-.059.68-.114 1.022-.165m0 0a48.11 48.11 0 013.478-.397m7.5 0v-.916c0-1.18-.91-2.164-2.09-2.201a51.964 51.964 0 00-3.32 0c-1.18.037-2.09 1.022-2.09 2.201v.916m7.5 0a48.667 48.667 0 00-7.5 0" />
          </svg>
        </template>
        {{ $gettext('Confirmer la suppression') }}
      </BaseButton>
    </template>
  </BaseModal>
</template>

<script setup lang="ts">
import BaseModal from './BaseModal.vue';
import BaseButton from './BaseButton.vue';
import { $gettext, $ngettext } from '../i18n';

interface ImpactedSession {
  session_id: number;
  course_label: string;
  timeslot: string;
  reason: string;
}

defineProps<{
  show: boolean;
  title: string;
  impactedCount: number;
  impactedSessions: ImpactedSession[];
}>();

defineEmits<{
  (e: 'confirm'): void;
  (e: 'cancel'): void;
}>();
</script>

<style scoped>
.modal-body-content {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.alert-message {
  background-color: var(--color-danger-bg);
  border-left: 4px solid var(--color-danger);
  padding: 12px 16px;
  border-radius: 0 8px 8px 0;
  font-size: var(--text-md);
  color: var(--color-text);
  line-height: 1.5;
}

.highlight {
  font-weight: 700;
  color: var(--color-danger);
}

.unplaced-badge {
  background-color: var(--color-danger-bg);
  color: var(--color-danger);
  padding: 2px 6px;
  border-radius: var(--radius-control);
  font-size: var(--text-xs);
  font-weight: 700;
}

.sessions-list-container {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.list-header {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--color-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.sessions-scroll {
  max-height: 220px;
  overflow-y: auto;
  border: 1px solid var(--color-border);
  background-color: var(--color-bg-subtle);
  border-radius: var(--radius-control);
  padding: 6px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.session-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 12px;
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  transition: background-color 0.2s;
}

.session-item:hover {
  background-color: var(--color-hover);
}

.session-main {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.session-label {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--color-text);
}

.session-reason {
  font-size: var(--text-xs);
  color: var(--color-danger);
}

.session-meta {
  display: flex;
  align-items: center;
}

.session-ts {
  background-color: var(--color-accent-subtle);
  color: var(--color-on-accent-subtle);
  padding: 3px 8px;
  border-radius: var(--radius-control);
  font-size: var(--text-xs);
  font-weight: 600;
}

.confirmation-question {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-text-secondary);
}

.icon-btn {
  width: 16px;
  height: 16px;
}
</style>
