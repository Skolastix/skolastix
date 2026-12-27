<!--
  Bandeau « un autre onglet a ouvert une autre base » (specs/spec.md, « Choisir sa base ») : la base
  choisie est un cookie commun aux onglets ; chaque onglet garde la sienne (services/dbSession.ts).
  Quand le cookie ne la désigne plus, cet onglet n'enregistre plus rien (apiFetch refuse les
  écritures) et le bandeau propose d'y revenir. Vérifié au retour sur l'onglet et à chaque écriture
  refusée.
-->
<template>
  <div v-if="visible" class="database-changed-banner" role="alert">
    <BaseIcon name="alert-triangle" />
    <span class="database-changed-text">
      {{ databaseName
        ? $gettext('Cet onglet affiche « %{name} » ; un autre onglet a ouvert une autre base. Les enregistrements sont bloqués ici.', { name: databaseName })
        : $gettext('Un autre onglet a ouvert une autre base. Les enregistrements sont bloqués ici.') }}
    </span>
    <BaseButton variant="primary" size="sm" @click="restore">
      <template #icon><BaseIcon name="refresh-cw" /></template>
      {{ $gettext('Revenir à cette base') }}
    </BaseButton>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue';
import BaseIcon from './BaseIcon.vue';
import BaseButton from './BaseButton.vue';
import { databaseChangedElsewhere, restoreTabDatabase } from '../services/dbSession';
import { DATABASE_CHANGED_ELSEWHERE_EVENT } from '../services/api';
import { $gettext } from '../i18n';

defineProps<{ databaseName?: string }>();

const visible = ref(false);

function check() {
  visible.value = databaseChangedElsewhere();
}

function onVisibilityChange() {
  if (document.visibilityState === 'visible') check();
}

function restore() {
  restoreTabDatabase();
  check();
}

onMounted(() => {
  check();
  window.addEventListener('focus', check);
  document.addEventListener('visibilitychange', onVisibilityChange);
  window.addEventListener(DATABASE_CHANGED_ELSEWHERE_EVENT, check);
});
onUnmounted(() => {
  window.removeEventListener('focus', check);
  document.removeEventListener('visibilitychange', onVisibilityChange);
  window.removeEventListener(DATABASE_CHANGED_ELSEWHERE_EVENT, check);
});
</script>

<style scoped>
.database-changed-banner {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 14px;
  background: var(--color-warning-bg);
  border-bottom: 1px solid var(--color-warning-border);
  color: var(--color-text);
  font-size: var(--text-sm);
  --icon-size: 16px;
}
.database-changed-banner > .base-icon { color: var(--color-warning); flex-shrink: 0; }
.database-changed-text { flex: 1; min-width: 0; }
@media (max-width: 639px) {
  .database-changed-banner { flex-wrap: wrap; }
}
</style>
