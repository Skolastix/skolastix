<template>
  <!-- Invitation à choisir un élément dans la liste voisine (fiche ou liste détail sans maître). -->
  <div class="pref-placeholder">
    <BaseIcon name="arrow-left" class="placeholder-icon" />
    <div class="placeholder-title">{{ $gettext('Sélectionnez un élément') }}</div>
    <div class="placeholder-subtitle">
      {{ text || $gettext('Veuillez choisir un élément dans la liste de gauche.') }}
    </div>
  </div>
</template>

<script setup lang="ts">
import BaseIcon from '../BaseIcon.vue';

defineProps<{ text?: string }>();
</script>

<style scoped>
.pref-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  padding: 40px;
  text-align: center;
  color: var(--color-text-secondary);
  background-color: var(--color-surface);
}

.placeholder-icon {
  --icon-size: 40px;
  stroke-width: 1.5;
  color: var(--color-text-disabled);
  margin-bottom: 16px;
}

.placeholder-title {
  font-size: var(--text-lg);
  font-weight: 600;
  color: var(--color-text);
  margin-bottom: 8px;
}

.placeholder-subtitle {
  font-size: var(--text-sm);
  max-width: 320px;
}
</style>
