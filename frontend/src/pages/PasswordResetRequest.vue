<template>
  <div class="login-shell">
    <div class="login-card">
      <BaseLogo size="lg" class="page-logo" />

      <h1>{{ $gettext('Mot de passe oublié') }}</h1>

      <template v-if="!submitted">
        <p class="hint">{{ $gettext('Provider "local" uniquement — voir architecture.md §17.G.') }}</p>
        <form class="local-form" @submit.prevent="submit">
          <label>
            {{ $gettext('Base de données') }}
            <input v-model="dbSlug" type="text" :placeholder="$gettext('ex: timetable')" required />
          </label>
          <label>
            {{ $gettext('Identifiant') }}
            <input v-model="identifier" type="text" autocomplete="username" required />
          </label>
          <BaseButton type="submit" :loading="submitting">{{ $gettext('Envoyer le lien') }}</BaseButton>
        </form>
      </template>
      <p v-else class="hint">
        {{ $gettext('Si un compte local correspond à cet identifiant, un email vient de lui être envoyé avec un lien de réinitialisation.') }}
      </p>

      <a class="back-link" href="/login"><BaseIcon name="arrow-left" /> {{ $gettext('Retour à la connexion') }}</a>
    </div>
  </div>
</template>

<script setup lang="ts">
import { setPageScreen } from '../composables/usePageTitle';
import BaseIcon from '../components/BaseIcon.vue';
import { ref, onMounted } from 'vue';
import BaseButton from '../components/BaseButton.vue';
import BaseLogo from '../components/BaseLogo.vue';
import { $gettext } from '../i18n';

// Titre de l'onglet du navigateur (RGAA 8.6, voir composables/usePageTitle.ts).
setPageScreen($gettext('Mot de passe oublié'));

const dbSlug = ref('');
const identifier = ref('');
const submitting = ref(false);
const submitted = ref(false);

async function submit() {
  submitting.value = true;
  try {
    // Toujours la même issue (voir auth_endpoints.py::password_reset_request, énumération) —
    // aucun état d'erreur distinct à afficher, que l'identifiant existe ou non.
    await fetch('/api/auth/password-reset/request', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Skolastix-Database': dbSlug.value },
      body: JSON.stringify({ identifier: identifier.value }),
    });
  } finally {
    submitting.value = false;
    submitted.value = true;
  }
}

onMounted(() => {
  const dbParam = new URLSearchParams(window.location.search).get('db');
  if (dbParam) dbSlug.value = dbParam;
});
</script>

<style scoped>
.login-shell {
  min-height: var(--app-height);
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-bg-subtle);
  font-family: var(--font-sans);
}

.login-card {
  width: 420px;
  max-width: calc(100vw - 2 * var(--spacing-xl));
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  box-shadow: var(--shadow-lg);
  padding: var(--spacing-xl);
}

.page-logo {
  margin-bottom: var(--spacing-lg);
}

h1 {
  font-size: var(--text-lg);
  font-weight: 500;
  color: var(--color-text-secondary);
  margin: 0 0 var(--spacing-sm) 0;
}

.hint {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
  margin: 0 0 var(--spacing-lg) 0;
}

.local-form {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-md);
}
.local-form label {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-xs);
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}
.local-form input {
  padding: var(--spacing-sm) var(--spacing-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-bg-canvas);
  color: var(--color-text);
  font-family: inherit;
  font-size: var(--text-md);
}
.local-form input:focus {
  border-color: var(--color-accent);
}

.back-link {
  display: block;
  margin-top: var(--spacing-lg);
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  text-decoration: none;
}
.back-link:hover {
  color: var(--color-accent);
}
</style>
