<template>
  <div class="login-shell">
    <div class="login-card">
      <BaseLogo size="lg" class="page-logo" />

      <h1>{{ $gettext('Connexion') }}</h1>

      <div v-if="reasonMessage" class="state-message error">{{ reasonMessage }}</div>
      <div v-if="loading" class="state-message">{{ $gettext('Chargement des fournisseurs d\'identité…') }}</div>
      <div v-else-if="loadError" class="state-message error">{{ loadError }}</div>
      <div v-else-if="providers.length === 0" class="state-message error">
        {{ $gettext('Aucun fournisseur d\'identité n\'est actif sur cette instance.') }}
      </div>
      <template v-else>
        <ul class="provider-list">
          <li v-for="p in providers" :key="p.key">
            <button
              v-if="p.protocol !== 'local_password'"
              class="provider-item"
              @click="loginOidc(p.key)"
            >
              <img v-if="p.logo" :src="p.logo" class="provider-logo" :alt="p.label" />
              <span class="provider-name">{{ p.label }}</span>
              <svg viewBox="0 0 24 24" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>
            </button>
            <button
              v-else
              class="provider-item"
              :class="{ active: showLocalForm }"
              @click="showLocalForm = !showLocalForm"
            >
              <span class="provider-name">{{ p.label }}</span>
              <svg viewBox="0 0 24 24" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>
            </button>
          </li>
        </ul>

        <form v-if="showLocalForm" class="local-form" @submit.prevent="loginLocal">
          <label>
            {{ $gettext('Base de données') }}
            <input v-model="dbSlug" type="text" :placeholder="$gettext('ex: timetable')" required />
          </label>
          <label>
            {{ $gettext('Identifiant') }}
            <input v-model="identifier" type="text" autocomplete="username" required />
          </label>
          <label>
            {{ $gettext('Mot de passe') }}
            <input v-model="password" type="password" autocomplete="current-password" required />
          </label>
          <div v-if="localError" class="state-message error">{{ localError }}</div>
          <BaseButton type="submit" :loading="submitting">{{ $gettext('Se connecter') }}</BaseButton>
          <a v-if="!demoInstance" class="forgot-link" :href="`/password-reset/request${dbSlug ? `?db=${encodeURIComponent(dbSlug)}` : ''}`">{{ $gettext('Mot de passe oublié ?') }}</a>
        </form>
      </template>

      <a class="master-link" href="/login/master">{{ $gettext('Mot de passe maître (administrateur d\'instance)') }}</a>
    </div>
  </div>
</template>

<script setup lang="ts">
import { setPageScreen } from '../composables/usePageTitle';
import { ref, onMounted } from 'vue';
import BaseButton from '../components/BaseButton.vue';
import BaseLogo from '../components/BaseLogo.vue';
import { $gettext } from '../i18n';
import { ApiError } from '../services/apiError';
import { nextFromLocation } from '../utils/safeNext';
import { useDemoInstance } from '../composables/useDemoInstance';

// Titre de l'onglet du navigateur (RGAA 8.6, voir composables/usePageTitle.ts).
setPageScreen($gettext('Connexion'));

interface Provider {
  key: string;
  label: string;
  logo: string | null;
  protocol: string;
}

const providers = ref<Provider[]>([]);
// Instance de démonstration : pas de réinitialisation de mot de passe (le compte est partagé).
const demoInstance = useDemoInstance();
const loading = ref(true);
const loadError = ref('');
const showLocalForm = ref(false);
const dbSlug = ref('');
const identifier = ref('');
const password = ref('');
const localError = ref('');
const submitting = ref(false);
// Motif du renvoi vers cette page (?reason=, posé par services/api.ts) — un message par cause,
// jamais un message générique : chacune appelle une action différente de l'utilisateur.
const REASON_MESSAGES: Record<string, string> = {
  inactive: $gettext('Ce compte a été désactivé.'),
  'wrong-database': $gettext(
    "Votre compte local est rattaché à une autre base de données. Connectez-vous à nouveau en indiquant la base souhaitée.",
  ),
};
const reasonMessage = ref('');

// Destination contrôlée (utils/safeNext.ts, audit d'architecture SEC-4) : jamais un autre site.
function nextUrl(): string {
  return nextFromLocation('/');
}

function loginOidc(providerKey: string) {
  const next = encodeURIComponent(nextUrl());
  window.location.href = `/api/auth/oidc/login/${providerKey}?next=${next}`;
}

async function loginLocal() {
  submitting.value = true;
  localError.value = '';
  try {
    const response = await fetch('/api/auth/login/local', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Skolastix-Database': dbSlug.value,
      },
      body: JSON.stringify({ identifier: identifier.value, password: password.value }),
    });
    // Appel direct (pas apiFetch, aucune session encore) : l'erreur est lue de la même façon.
    if (!response.ok) throw await ApiError.fromResponse(response, $gettext('Connexion impossible.'));
    window.location.href = nextUrl();
  } catch (e) {
    localError.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    submitting.value = false;
  }
}

onMounted(async () => {
  const params = new URLSearchParams(window.location.search);
  const dbParam = params.get('db');
  if (dbParam) dbSlug.value = dbParam;
  const reason = params.get('reason') || '';
  reasonMessage.value = REASON_MESSAGES[reason] || '';
  // Renvoi pour cause d'identité locale sur la mauvaise base : c'est forcément le formulaire local
  // qu'il faut, inutile de faire redéplier le panneau à l'utilisateur.
  if (reason === 'wrong-database') showLocalForm.value = true;

  try {
    const response = await fetch('/api/auth/providers');
    if (!response.ok) throw new Error($gettext('Erreur lors de la récupération des fournisseurs d\'identité.'));
    providers.value = await response.json();

    // Un seul fournisseur fédéré (OIDC) actif : redirection directe, l'utilisateur ne voit jamais
    // cette page. Le provider local, lui, a toujours besoin d'un formulaire (base + identifiant +
    // mot de passe) — jamais de redirection automatique pour lui.
    if (providers.value.length === 1 && providers.value[0].protocol !== 'local_password') {
      loginOidc(providers.value[0].key);
      return;
    }
    if (providers.value.length === 1 && providers.value[0].protocol === 'local_password') {
      showLocalForm.value = true;
    }
  } catch (e) {
    loadError.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    loading.value = false;
  }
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

.state-message {
  color: var(--color-text-muted);
  font-size: var(--text-md);
}
.state-message.error {
  color: var(--color-danger);
}

.provider-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--spacing-sm);
}

.provider-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: var(--spacing-sm);
  padding: var(--spacing-md) var(--spacing-lg);
  background: var(--color-bg-muted);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  color: var(--color-text);
  font-family: inherit;
  font-size: var(--text-md);
  cursor: pointer;
  transition: border-color var(--transition-fast), background var(--transition-fast);
}
.provider-item:hover,
.provider-item.active {
  border-color: var(--color-accent);
  background: var(--color-surface);
}
.provider-item svg {
  width: 18px;
  height: 18px;
  color: var(--color-text-muted);
  margin-left: auto;
}
.provider-logo {
  width: 20px;
  height: 20px;
  object-fit: contain;
}
.provider-name {
  font-weight: 500;
}

.local-form {
  margin-top: var(--spacing-lg);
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

.master-link {
  display: block;
  margin-top: var(--spacing-lg);
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  text-decoration: none;
  text-align: center;
}
.master-link:hover {
  color: var(--color-accent);
}

.forgot-link {
  align-self: center;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  text-decoration: none;
}
.forgot-link:hover {
  color: var(--color-accent);
}
</style>
