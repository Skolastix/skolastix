<template>
  <!-- Instance de démonstration publique (voir useDemoInstance.ts) : non masquable, sur toutes les
       pages. Sa hauteur est retirée de celle de l'application (--demo-banner-height, main.css). -->
  <div v-if="demoInstance" class="demo-banner" role="status">
    {{ $gettext('Instance de démonstration publique. N\'intégrer aucune donnée personnelle réelle ! Cette base est réinitialisée régulièrement.') }}
  </div>
</template>

<script setup lang="ts">
import { watchEffect } from 'vue';
import { useDemoInstance } from '../composables/useDemoInstance';
import { $gettext } from '../i18n';

const demoInstance = useDemoInstance();

watchEffect(() => {
  document.documentElement.classList.toggle('demo-instance', demoInstance.value);
});
</script>

<style scoped>
.demo-banner {
  height: var(--demo-banner-height);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0 12px;
  background: var(--color-warning-bg);
  border-bottom: 1px solid var(--color-warning-border);
  color: var(--color-warning);
  font-size: var(--text-sm);
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
