<template>
  <div class="login-shell">
    <div class="login-card">
      <BaseLogo size="lg" class="page-logo" />

      <h1>{{ forced ? $gettext('Changement de mot de passe requis') : $gettext('Changer mon mot de passe') }}</h1>
      <p v-if="forced" class="hint">
        {{ $gettext('Un administrateur a demandé que vous choisissiez un nouveau mot de passe avant de continuer.') }}
      </p>

      <template v-if="!submitted">
        <form class="local-form" @submit.prevent="submit">
          <label>
            {{ $gettext('Mot de passe actuel') }}
            <input v-model="currentPassword" type="password" autocomplete="current-password" required />
          </label>
          <label>
            {{ $gettext('Nouveau mot de passe') }}
            <input v-model="newPassword" type="password" autocomplete="new-password" required minlength="8" />
          </label>
          <label>
            {{ $gettext('Confirmer le nouveau mot de passe') }}
            <input v-model="confirmPassword" type="password" autocomplete="new-password" required minlength="8" />
          </label>
          <p class="hint">
            {{ $gettext('8 caractères minimum, combinant au moins 3 des 4 catégories suivantes : majuscules, minuscules, chiffres, caractères spéciaux.') }}
          </p>
          <div v-if="error" class="state-message error">{{ error }}</div>
          <BaseButton type="submit" :loading="submitting">{{ $gettext('Valider') }}</BaseButton>
        </form>
        <a v-if="!forced" class="back-link" href="/"><BaseIcon name="arrow-left" /> {{ $gettext('Retour à l\'application') }}</a>
      </template>
      <template v-else>
        <p class="hint">{{ $gettext('Mot de passe mis à jour.') }}</p>
        <a class="back-link" :href="next">{{ forced ? $gettext("Accéder à l'application") : $gettext("Retour à l'application") }} <BaseIcon name="arrow-right" /></a>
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
import { apiFetch } from '../services/api';
import { nextFromLocation } from '../utils/safeNext';

// Titre de l'onglet du navigateur (RGAA 8.6, voir composables/usePageTitle.ts).
setPageScreen($gettext('Changer mon mot de passe'));

const forced = ref(false);
const next = ref('/');
const currentPassword = ref('');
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
    // apiFetch (pas un fetch() brut, contrairement aux autres pages /login*/password-reset/*) :
    // cette route est la SEULE de /api/auth/* qui exige une session applicative déjà ouverte (voir
    // auth_endpoints.py::password_change, Depends(current_db_user)) — elle a donc besoin de
    // l'en-tête X-Skolastix-Database qu'apiFetch attache automatiquement depuis le cookie de base.
    const response = await apiFetch('/api/auth/password/change', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ current_password: currentPassword.value, new_password: newPassword.value }),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : $gettext('Impossible de changer le mot de passe.'));
    }
    submitted.value = true;
  } catch (e) {
    error.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    submitting.value = false;
  }
}

onMounted(() => {
  const params = new URLSearchParams(window.location.search);
  forced.value = params.get('forced') === '1';
  // Contrôlée : `next` finit dans un lien (`javascript:` y exécuterait du code), voir utils/safeNext.ts.
  next.value = nextFromLocation('/');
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
