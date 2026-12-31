<!--
  Bandeau « nouvelle version » (audit d'architecture SEP-3, avancé avec SEP-1 ; maquette
  specs/archive/audit_architecture/fig-version.png) : le serveur sert une autre compilation de l'interface
  que celle de cet onglet, ou a refusé son moteur de calcul. Recharger suffit : le service worker
  purge ses caches à chaque version, et les modifications déjà enregistrées sont en base. Voir
  services/appVersion.ts.
-->
<template>
  <div v-if="newVersionAvailable" class="new-version-banner" role="status">
    <BaseIcon name="refresh-cw" />
    <span class="new-version-text">
      <strong>{{ $gettext('Une nouvelle version de Skolastix est disponible.') }}</strong>
      {{ $gettext('Rechargez la page pour en profiter ; vos modifications enregistrées sont conservées.') }}
    </span>
    <BaseButton variant="primary" size="sm" @click="reloadApplication">{{ $gettext('Recharger') }}</BaseButton>
  </div>
</template>

<script setup lang="ts">
import BaseIcon from './BaseIcon.vue';
import BaseButton from './BaseButton.vue';
import { newVersionAvailable, reloadApplication } from '../services/appVersion';
import { $gettext } from '../i18n';
</script>

<style scoped>
.new-version-banner {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 14px;
  background: var(--color-info-bg);
  border-bottom: 1px solid var(--color-info-border);
  color: var(--color-text);
  font-size: var(--text-sm);
  --icon-size: 16px;
}
.new-version-banner > .base-icon { color: var(--color-info); flex-shrink: 0; }
.new-version-text { flex: 1; min-width: 0; }
@media (max-width: 639px) {
  .new-version-banner { flex-wrap: wrap; }
}
</style>
