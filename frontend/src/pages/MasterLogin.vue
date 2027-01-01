<template>
  <div class="login-shell">
    <div class="login-card">
      <BaseLogo size="lg" class="page-logo" />

      <h1>{{ $gettext('Mot de passe maître — console d\'administration') }}</h1>
      <p class="hint">
        {{ $gettext('Sans rapport avec un compte utilisateur normal — voir architecture.md §19.A.') }}
      </p>

      <form class="local-form" @submit.prevent="submit">
        <label>
          {{ $gettext('Mot de passe maître') }}
          <input v-model="password" type="password" autocomplete="off" required />
        </label>
        <div v-if="error" class="state-message error">{{ error }}</div>
        <BaseButton type="submit" :loading="submitting">{{ $gettext('Entrer') }}</BaseButton>
      </form>

      <a class="back-link" href="/login"><BaseIcon name="arrow-left" /> {{ $gettext('Retour à la connexion normale') }}</a>
    </div>
  </div>
</template>

<script setup lang="ts">
import { setPageScreen } from '../composables/usePageTitle';
import BaseIcon from '../components/BaseIcon.vue';
import { ref } from 'vue';
import BaseButton from '../components/BaseButton.vue';
import BaseLogo from '../components/BaseLogo.vue';
import { $gettext } from '../i18n';
import { nextFromLocation } from '../utils/safeNext';

// Titre de l'onglet du navigateur (RGAA 8.6, voir composables/usePageTitle.ts).
setPageScreen($gettext('Mot de passe maître — console d\'administration'));

const password = ref('');
const error = ref('');
const submitting = ref(false);

function nextUrl(): string {
  return nextFromLocation('/admin');
}

async function submit() {
  submitting.value = true;
  error.value = '';
  try {
    const response = await fetch('/api/auth/login/master', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password: password.value }),
    });
    if (!response.ok) {
      const message = response.status === 404
        ? $gettext("L'authentification par mot de passe maître n'est pas activée sur cette instance.")
        : response.status === 403
          ? $gettext('Accès refusé (adresse non autorisée ou trop de tentatives).')
          : $gettext('Mot de passe incorrect.');
      throw new Error(message);
    }
    window.location.href = nextUrl();
  } catch (e) {
    error.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    submitting.value = false;
  }
}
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
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  margin: 0 0 var(--spacing-lg) 0;
}

.state-message.error {
  color: var(--color-danger);
  font-size: var(--text-md);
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
