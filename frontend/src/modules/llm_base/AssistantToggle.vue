<template>
  <!-- Bouton de la barre du haut qui ouvre l'assistant (raccourci : Ctrl + . ou ⌘ + .), caché si le
       compte n'a pas accès au chat (groupe « Assistant », spec §6.B). -->
  <button
    v-if="visible"
    type="button"
    class="topbar-icon-btn assistant-toggle"
    :class="{ active: assistant.open }"
    :title="$gettext('Assistant IA (Ctrl + .)')"
    :aria-pressed="assistant.open"
    @click="toggle"
  ><BaseIcon name="sparkles" /><span class="assistant-toggle-label">{{ $gettext('Assistant IA') }}</span></button>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from 'vue';
import { assistant } from './state';
import BaseIcon from '../../components/BaseIcon.vue';

// Bouton visible tant que l'état n'est pas connu, et quand le compte a accès (même si l'assistant
// n'est pas encore configuré : le panneau explique alors quoi faire).
const visible = computed(() => !assistant.status || assistant.status.allowed);

function toggle() {
  assistant.open = !assistant.open;
}

function onKeydown(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key === '.') {
    event.preventDefault();
    if (visible.value) toggle();
  }
}

onMounted(() => window.addEventListener('keydown', onKeydown));
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown));
</script>

<style scoped>
.topbar-icon-btn.assistant-toggle { color: var(--color-text-secondary); --icon-size: 17px; display: inline-flex; align-items: center; gap: 6px; width: auto; padding: 0 8px; }
.assistant-toggle-label { font-size: var(--text-sm); font-weight: 500; }
.assistant-toggle.active { background: var(--color-accent-subtle); color: var(--color-on-accent-subtle); }
</style>
