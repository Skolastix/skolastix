<template>
  <div class="select-db-shell">
    <div class="select-db-card">
      <BaseLogo size="lg" class="page-logo" />

      <h1>{{ $gettext('Sélection de la base de données') }}</h1>

      <div v-if="loading" class="state-message">{{ $gettext('Chargement des bases disponibles…') }}</div>
      <div v-else-if="error" class="state-message error">{{ error }}</div>
      <!-- Liste vide = « aucune base où VOUS ayez un compte », jamais « aucune base sur
           l'instance » : la réponse est filtrée sur l'identité connectée (voir
           instance_admin.py::databases_for_identity), le message ne doit pas laisser croire
           à une instance vide. -->
      <div v-else-if="databases.length === 0" class="state-message error">
        {{ $gettext('Aucune base de données n\'est associée à votre compte sur cette instance. Rapprochez-vous de l\'administrateur de votre établissement.') }}
      </div>
      <ul v-else class="database-list">
        <li v-for="database in databases" :key="database.slug">
          <button class="database-item" @click="select(database.slug)">
            <span class="database-text">
              <span class="database-name">{{ schoolsLabel(database) }}</span>
              <span v-if="databaseDetail(database)" class="database-detail">{{ databaseDetail(database) }}</span>
            </span>
            <svg viewBox="0 0 24 24" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>
          </button>
        </li>
      </ul>
    </div>
  </div>
</template>

<script setup lang="ts">
import { setPageScreen } from '../composables/usePageTitle';
import { ref, onMounted } from 'vue';
import { setSelectedDatabase } from '../services/dbSession';
import { databaseDetail, fetchMyDatabases, NotAuthenticatedError, schoolsLabel, type DatabaseSummary } from '../services/databases';
import BaseLogo from '../components/BaseLogo.vue';
import { $gettext } from '../i18n';

// Titre de l'onglet du navigateur (RGAA 8.6, voir composables/usePageTitle.ts).
setPageScreen($gettext('Sélection de la base de données'));

const databases = ref<DatabaseSummary[]>([]);
const loading = ref(true);
const error = ref('');

function nextUrl(): string {
  const params = new URLSearchParams(window.location.search);
  return params.get('next') || '/';
}

function select(slug: string) {
  setSelectedDatabase(slug);
  window.location.href = nextUrl();
}

onMounted(async () => {
  try {
    // Appel direct (pas apiFetch()) : cette page est justement celle où aucune base n'est encore
    // sélectionnée, et /api/instance/my-databases est de portée instance — il n'attend donc aucun
    // en-tête X-Skolastix-Database. Il exige en revanche une SESSION, et ne renvoie que les bases
    // où l'identité connectée a réellement un compte (voir instance_admin.py::
    // databases_for_identity) : plus aucune ressource anonyme ne divulgue la liste des
    // établissements hébergés.
    let result;
    try {
      result = await fetchMyDatabases();
    } catch (e) {
      if (!(e instanceof NotAuthenticatedError)) throw new Error($gettext('Erreur lors de la récupération de la liste des bases.'));
      // Pas encore connecté : c'est le formulaire de connexion qui porte le champ « base », saisi
      // par l'utilisateur (voir architecture.md §17.F). On y renvoie en conservant la destination.
      const next = new URLSearchParams(window.location.search).get('next') || '/';
      window.location.href = `/login?next=${encodeURIComponent(next)}`;
      return;
    }
    databases.value = result.databases;
    // Une seule base disponible : sélection automatique, l'utilisateur ne voit jamais cet écran —
    // sauf s'il vient de demander la liste (« Toutes mes bases… » du sélecteur, `?all=1`).
    if (databases.value.length === 1 && !new URLSearchParams(window.location.search).has('all')) {
      select(databases.value[0].slug);
      return;
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    loading.value = false;
  }
});
</script>

<style scoped>
.select-db-shell {
  min-height: var(--app-height);
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-bg-subtle);
  font-family: var(--font-sans);
}

.select-db-card {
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

.database-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--spacing-sm);
}

.database-item {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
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
.database-item:hover {
  border-color: var(--color-accent);
  background: var(--color-surface);
}
.database-item svg {
  width: 18px;
  height: 18px;
  color: var(--color-text-muted);
}
.database-text {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  min-width: 0;
  text-align: left;
}
.database-name {
  font-weight: 500;
}
.database-detail {
  color: var(--color-text-muted);
  font-size: var(--text-sm);
}
</style>
