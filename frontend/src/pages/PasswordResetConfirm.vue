<template>
  <div class="login-shell">
    <div class="login-card">
      <BaseLogo size="lg" class="page-logo" />

      <h1>{{ $gettext('Nouveau mot de passe') }}</h1>

      <div v-if="!token || !dbSlug" class="state-message error">
        {{ $gettext('Lien invalide — il manque le jeton ou la base.') }}
      </div>
      <template v-else-if="!submitted">
        <form class="local-form" @submit.prevent="submit">
          <label>
            {{ $gettext('Nouveau mot de passe') }}
            <input v-model="newPassword" type="password" autocomplete="new-password" required minlength="8" />
          </label>
          <label>
            {{ $gettext('Confirmer le mot de passe') }}
            <input v-model="confirmPassword" type="password" autocomplete="new-password" required minlength="8" />
          </label>
          <div v-if="error" class="state-message error">{{ error }}</div>
          <BaseButton type="submit" :loading="submitting">{{ $gettext('Valider') }}</BaseButton>
        </form>
      </template>
      <template v-else>
        <p class="hint">{{ $gettext('Mot de passe mis à jour.') }}</p>
        <a class="back-link" :href="`/login?db=${encodeURIComponent(dbSlug)}`">{{ $gettext('Se connecter') }} <BaseIcon name="arrow-right" /></a>
      </template>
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
import { ApiError } from '../services/apiError';

// Titre de l'onglet du navigateur (RGAA 8.6, voir composables/usePageTitle.ts).
setPageScreen($gettext('Nouveau mot de passe'));

const token = ref('');
const dbSlug = ref('');
const newPassword = ref('');
const confirmPassword = ref('');
const submitting = ref(false);
const submitted = ref(false);
const error = ref('');

async function submit() {
  error.value = '';
  if (newPassword.value !== confirmPassword.value) {
    error.value = $gettext('Les deux mots de passe ne correspondent pas.');
    return;
  }
  submitting.value = true;
  try {
    const response = await fetch('/api/auth/password-reset/confirm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Skolastix-Database': dbSlug.value },
      body: JSON.stringify({ token: token.value, new_password: newPassword.value }),
    });
    // Appel direct (pas apiFetch, aucune session encore) : l'erreur est lue de la même façon.
    if (!response.ok) throw await ApiError.fromResponse(response, $gettext('Lien invalide ou expiré.'));
    submitted.value = true;
  } catch (e) {
    error.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    submitting.value = false;
  }
}

onMounted(() => {
  const params = new URLSearchParams(window.location.search);
  token.value = params.get('token') || '';
  dbSlug.value = params.get('db') || '';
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
  margin: 0 0 var(--spacing-lg) 0;
}

.hint {
  font-size: var(--text-md);
  color: var(--color-text-muted);
  margin: 0 0 var(--spacing-md) 0;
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
  font-size: var(--text-md);
  color: var(--color-accent);
  text-decoration: none;
}
.back-link:hover {
  text-decoration: underline;
}
</style>
