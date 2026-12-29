<template>
  <div class="admin-shell">
    <header class="admin-header">
      <BaseLogo size="lg" :label="$gettext('Skolastix — Console d\'administration')" />
      <button class="link-button" @click="logout">{{ $gettext('Se déconnecter') }}</button>
    </header>

    <main class="admin-main">
      <div v-if="loading" class="state-message">{{ $gettext('Chargement…') }}</div>
      <div v-else-if="loadError" class="state-message error">{{ loadError }}</div>
      <template v-else>
        <div class="toolbar">
          <span class="scope-badge" :class="{ super: isSuperAdmin }">
            {{ isSuperAdmin ? $gettext('Super-administrateur — accès à toutes les bases') : $gettext('Administrateur de vos bases uniquement') }}
          </span>
          <BaseButton v-if="isSuperAdmin" @click="showCreateModal = true">{{ $gettext('Créer une base') }}</BaseButton>
        </div>

        <div v-if="actionError" class="state-message error">{{ actionError }}</div>
        <div v-if="actionSuccess" class="state-message success">{{ actionSuccess }}</div>

        <div v-if="databases.length === 0" class="state-message">
          {{ $gettext('Aucune base administrable pour cette identité.') }}
        </div>
        <table v-else class="db-table">
          <thead>
            <tr>
              <th>{{ $gettext('Base') }}</th>
              <th>{{ $gettext('Nom') }}</th>
              <th>{{ $gettext('Actions') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="slug in databases" :key="slug">
              <td class="db-name">{{ slug }}</td>
              <td class="db-label">{{ labels[slug] || '—' }}</td>
              <td class="db-actions">
                <button v-if="isSuperAdmin" class="link-button" @click="openRename(slug)">{{ $gettext('Renommer') }}</button>
                <button class="link-button" @click="openModules(slug)">{{ $gettext('Modules') }}</button>
                <button class="link-button" @click="downloadBackup(slug)">{{ $gettext('Sauvegarder') }}</button>
                <button v-if="isSuperAdmin" class="link-button" @click="openDuplicate(slug)">{{ $gettext('Dupliquer') }}</button>
                <button class="link-button" @click="openRestore(slug)">{{ $gettext('Restaurer') }}</button>
                <button class="link-button danger" @click="openDelete(slug)">{{ $gettext('Supprimer') }}</button>
              </td>
            </tr>
          </tbody>
        </table>
      </template>
    </main>

    <!-- Créer une base (super-admin) -->
    <BaseModal v-model="showCreateModal" :title="$gettext('Créer une base')" width="420px">
      <form class="modal-form" @submit.prevent="submitCreate">
        <BaseInput v-model="createSlug" :label="$gettext('Nom technique de la base')" :placeholder="$gettext('ex: college-jean-jaures')" required />
        <BaseInput v-model="createLabel" :label="$gettext('Nom affiché')" :placeholder="$gettext('ex: Emploi du temps')" />
        <p class="hint">{{ $gettext('Nom affiché dans le sélecteur de base, avec l\'établissement et l\'année scolaire (ex. « Emploi du temps », « Essai demi-groupes »).') }}</p>
        <BaseInput v-model="createAdminEmail" type="email" :label="$gettext('Email de l\'administrateur désigné')" :placeholder="$gettext('ex: proviseur@ac-exemple.fr')" required />
        <p class="hint">
          {{ $gettext('L\'administrateur désigné n\'a pas besoin d\'avoir déjà un compte : sa ligne d\'identité sera rapprochée automatiquement lors de sa première connexion (email correspondant).') }}
        </p>
        <BaseToggle v-if="isLocalProviderActive" v-model="createSendPasswordReset">
          <template #right>{{ $gettext('Envoyer un lien de réinitialisation de mot de passe') }}</template>
        </BaseToggle>
        <p v-if="isLocalProviderActive && createSendPasswordReset" class="hint">
          {{ $gettext('Un compte local sera créé pour cet email, sans mot de passe, et un lien de réinitialisation lui sera envoyé pour qu\'il en définisse un.') }}
        </p>
        <div v-if="createError" class="state-message error">{{ createError }}</div>
        <div class="modal-actions">
          <BaseButton type="submit" :loading="submitting">{{ $gettext('Créer') }}</BaseButton>
        </div>
      </form>
    </BaseModal>

    <!-- Renommer une base (super-admin : même droit que la création) -->
    <BaseModal v-model="showRenameModal" :title="$gettext('Renommer une base')" width="420px">
      <form class="modal-form" @submit.prevent="submitRename">
        <p class="hint">{{ $gettext('Base :') }} <strong>{{ targetSlug }}</strong></p>
        <BaseInput v-model="renameLabel" :label="$gettext('Nom affiché')" :placeholder="$gettext('ex: Emploi du temps')" />
        <p class="hint">{{ $gettext('Vide : le sélecteur de base affiche le nom technique.') }}</p>
        <div v-if="renameError" class="state-message error">{{ renameError }}</div>
        <div class="modal-actions">
          <BaseButton type="submit" :loading="submitting">{{ $gettext('Enregistrer') }}</BaseButton>
        </div>
      </form>
    </BaseModal>

    <!-- Dupliquer une base (super-admin) -->
    <BaseModal v-model="showDuplicateModal" :title="$gettext('Dupliquer une base')" width="420px">
      <form class="modal-form" @submit.prevent="submitDuplicate">
        <p class="hint">{{ $gettext('Source :') }} <strong>{{ targetSlug }}</strong></p>
        <BaseInput v-model="duplicateNewSlug" :label="$gettext('Nom technique de la nouvelle base')" :placeholder="$gettext('ex: college-jean-jaures-test')" required />
        <BaseInput v-model="duplicateLabel" :label="$gettext('Nom affiché')" :placeholder="labels[targetSlug] || $gettext('ex: Essai demi-groupes')" />
        <p class="hint">{{ $gettext('Laissé vide, la nouvelle base garde le nom affiché de la base copiée.') }}</p>
        <div v-if="duplicateError" class="state-message error">{{ duplicateError }}</div>
        <div class="modal-actions">
          <BaseButton type="submit" :loading="submitting">{{ $gettext('Dupliquer') }}</BaseButton>
        </div>
      </form>
    </BaseModal>

    <!-- Restaurer une base (destructif) -->
    <BaseModal v-model="showRestoreModal" :title="$gettext('Restaurer une base')" width="440px">
      <form class="modal-form" @submit.prevent="submitRestore">
        <p class="hint warning">
          <BaseIcon name="alert-triangle" /> {{ $gettext('« Annule et remplace » — le contenu actuel de') }} <strong>{{ targetSlug }}</strong> {{ $gettext('sera intégralement perdu et remplacé par le fichier importé.') }}
        </p>
        <label class="file-label">
          {{ $gettext('Fichier de sauvegarde') }}
          <input type="file" required @change="onRestoreFileChange" />
        </label>
        <BaseInput
          v-model="restoreConfirm"
          :label="$gettext('Tapez « %{name} » pour confirmer', { name: targetSlug })"
          :placeholder="targetSlug || ''"
          required
        />
        <div v-if="restoreError" class="state-message error">{{ restoreError }}</div>
        <div class="modal-actions">
          <BaseButton type="submit" :loading="submitting" :disabled="restoreConfirm !== targetSlug">{{ $gettext('Restaurer') }}</BaseButton>
        </div>
      </form>
    </BaseModal>

    <!-- Modules activés dans une base (lot 10, voir core/modules/activation.py) -->
    <BaseModal v-model="showModulesModal" :title="$gettext('Modules de la base « %{name} »', { name: targetSlug })" width="560px">
      <div class="modal-form">
        <p class="hint">
          {{ $gettext('Un module désactivé disparaît de cette base seulement : menus, écrans, droits, rapports. Ses données sont conservées et reviennent s\'il est réactivé.') }}
        </p>
        <div v-if="modulesLoading" class="state-message">{{ $gettext('Chargement…') }}</div>
        <ul v-else class="module-list">
          <!-- Clé renouvelée à chaque réponse : un changement refusé remet l'interrupteur à sa place. -->
          <li v-for="module in modules" :key="`${module.name}-${modulesVersion}`" class="module-item">
            <BaseToggle
              :model-value="module.active"
              :disabled="modulesSaving !== ''"
              @update:model-value="(value: boolean) => toggleModule(module, value)"
            >
              <template #right>
                <span class="module-label">{{ module.label }}</span>
                <span class="module-meta">{{ module.name }} · {{ module.version }}</span>
              </template>
            </BaseToggle>
            <p v-if="module.description" class="module-description">{{ module.description }}</p>
            <p v-if="module.depends.length" class="module-description">
              {{ $gettext('Dépend de : %{names}', { names: module.depends.join(', ') }) }}
            </p>
          </li>
        </ul>
        <div v-if="modulesError" class="state-message error">{{ modulesError }}</div>
      </div>
    </BaseModal>

    <!-- Supprimer une base (destructif) -->
    <BaseModal v-model="showDeleteModal" :title="$gettext('Supprimer une base')" width="420px">
      <form class="modal-form" @submit.prevent="submitDelete">
        <p class="hint warning">
          <BaseIcon name="alert-triangle" /> {{ $gettext('Suppression définitive de') }} <strong>{{ targetSlug }}</strong> {{ $gettext('et de toutes ses données.') }}
        </p>
        <BaseInput
          v-model="deleteConfirm"
          :label="$gettext('Tapez « %{name} » pour confirmer', { name: targetSlug })"
          :placeholder="targetSlug || ''"
          required
        />
        <div v-if="deleteError" class="state-message error">{{ deleteError }}</div>
        <div class="modal-actions">
          <BaseButton type="submit" :loading="submitting" :disabled="deleteConfirm !== targetSlug">{{ $gettext('Supprimer') }}</BaseButton>
        </div>
      </form>
    </BaseModal>
  </div>
</template>

<script setup lang="ts">
import { setPageScreen } from '../composables/usePageTitle';
import BaseIcon from '../components/BaseIcon.vue';
import { ref, onMounted } from 'vue';
import { apiFetch } from '../services/api';
import BaseButton from '../components/BaseButton.vue';
import BaseModal from '../components/BaseModal.vue';
import BaseInput from '../components/BaseInput.vue';
import BaseToggle from '../components/BaseToggle.vue';
import BaseLogo from '../components/BaseLogo.vue';
import { $gettext } from '../i18n';

// Titre de l'onglet du navigateur (RGAA 8.6, voir composables/usePageTitle.ts).
setPageScreen($gettext('Console d\'administration'));

const databases = ref<string[]>([]);
// Nom affiché de chaque base (paramètre DATABASE_LABEL, voir core/database_summary.py).
const labels = ref<Record<string, string | null>>({});
const isSuperAdmin = ref(false);
const loading = ref(true);
const loadError = ref('');
const actionError = ref('');
const actionSuccess = ref('');
const submitting = ref(false);

// Voir architecture.md §17.G — la case "envoyer un lien de réinitialisation" n'a de sens que si le
// provider "local" est actif sur l'instance (sinon aucun compte local n'existera jamais pour
// l'admin désigné). Chargé une seule fois, indépendamment de loadDatabases().
const isLocalProviderActive = ref(false);
async function loadLocalProviderStatus() {
  try {
    const response = await fetch('/api/auth/providers');
    const providers = response.ok ? await response.json() : [];
    isLocalProviderActive.value = providers.some((p: any) => p.protocol === 'local_password');
  } catch {
    isLocalProviderActive.value = false;
  }
}

const showCreateModal = ref(false);
const createSlug = ref('');
const createAdminEmail = ref('');
const createSendPasswordReset = ref(false);
const createLabel = ref('');
const createError = ref('');

const showDuplicateModal = ref(false);
const duplicateNewSlug = ref('');
const duplicateLabel = ref('');

const showRenameModal = ref(false);
const renameLabel = ref('');
const renameError = ref('');
const duplicateError = ref('');

const showRestoreModal = ref(false);
const restoreFile = ref<File | null>(null);
const restoreConfirm = ref('');
const restoreError = ref('');

const showDeleteModal = ref(false);
const deleteConfirm = ref('');
const deleteError = ref('');

const targetSlug = ref('');

interface DatabaseModule {
  name: string;
  label: string;
  description: string;
  version: string;
  active: boolean;
  depends: string[];
  dependents: string[];
}
const showModulesModal = ref(false);
const modules = ref<DatabaseModule[]>([]);
const modulesLoading = ref(false);
const modulesSaving = ref('');
const modulesError = ref('');
const modulesVersion = ref(0);

async function loadDatabases() {
  loading.value = true;
  loadError.value = '';
  try {
    const response = await apiFetch('/api/instance/admin/databases');
    if (!response.ok) {
      throw new Error(response.status === 403 ? $gettext("Vous n'avez accès à la console d'administration d'aucune base.") : $gettext('Erreur lors du chargement des bases.'));
    }
    const data = await response.json();
    databases.value = data.databases || [];
    labels.value = data.labels || {};
    isSuperAdmin.value = !!data.is_super_admin;
  } catch (e) {
    loadError.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    loading.value = false;
  }
}

function flashSuccess(message: string) {
  actionError.value = '';
  actionSuccess.value = message;
  setTimeout(() => { actionSuccess.value = ''; }, 4000);
}

async function submitCreate() {
  submitting.value = true;
  createError.value = '';
  try {
    const response = await apiFetch('/api/instance/admin/databases', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        slug: createSlug.value,
        admin_email: createAdminEmail.value,
        send_password_reset: createSendPasswordReset.value,
        label: createLabel.value.trim() || null,
      }),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : $gettext('Erreur lors de la création.'));
    }
    const data = await response.json();
    showCreateModal.value = false;
    createSlug.value = '';
    createAdminEmail.value = '';
    createLabel.value = '';
    const requestedReset = createSendPasswordReset.value;
    createSendPasswordReset.value = false;
    flashSuccess(
      requestedReset && !data.password_reset_email_sent
        ? $gettext("Base créée, mais l'envoi de l'email de réinitialisation a échoué (voir les journaux du serveur).")
        : $gettext('Base créée avec succès.'),
    );
    await loadDatabases();
  } catch (e) {
    createError.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    submitting.value = false;
  }
}

function openDuplicate(slug: string) {
  targetSlug.value = slug;
  duplicateNewSlug.value = '';
  duplicateLabel.value = '';
  duplicateError.value = '';
  showDuplicateModal.value = true;
}

async function submitDuplicate() {
  submitting.value = true;
  duplicateError.value = '';
  try {
    const response = await apiFetch(`/api/instance/admin/databases/${encodeURIComponent(targetSlug.value)}/duplicate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ new_slug: duplicateNewSlug.value, label: duplicateLabel.value.trim() || null }),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : $gettext('Erreur lors de la duplication.'));
    }
    showDuplicateModal.value = false;
    flashSuccess($gettext('Base « %{name} » dupliquée avec succès.', { name: targetSlug.value }));
    await loadDatabases();
  } catch (e) {
    duplicateError.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    submitting.value = false;
  }
}

function openRename(slug: string) {
  targetSlug.value = slug;
  renameLabel.value = labels.value[slug] || '';
  renameError.value = '';
  showRenameModal.value = true;
}

async function submitRename() {
  submitting.value = true;
  renameError.value = '';
  try {
    const response = await apiFetch(`/api/instance/admin/databases/${encodeURIComponent(targetSlug.value)}/label`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ label: renameLabel.value.trim() || null }),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : $gettext('Erreur lors du changement de nom.'));
    }
    const data = await response.json();
    labels.value = { ...labels.value, [targetSlug.value]: data.label };
    showRenameModal.value = false;
    flashSuccess($gettext('Base « %{name} » renommée.', { name: targetSlug.value }));
  } catch (e) {
    renameError.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    submitting.value = false;
  }
}

async function openModules(slug: string) {
  targetSlug.value = slug;
  modules.value = [];
  modulesError.value = '';
  showModulesModal.value = true;
  modulesLoading.value = true;
  try {
    const response = await apiFetch(`/api/instance/admin/databases/${encodeURIComponent(slug)}/modules`);
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : $gettext('Erreur lors du chargement des modules.'));
    }
    modules.value = (await response.json()).modules || [];
  } catch (e) {
    modulesError.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    modulesLoading.value = false;
  }
}

// Un module se (dés)active aussitôt, sans bouton d'enregistrement : le serveur refuse un changement
// qui laisserait un module actif sans l'un de ceux dont il dépend, et renvoie l'état de tous.
async function toggleModule(module: DatabaseModule, active: boolean) {
  modulesSaving.value = module.name;
  modulesError.value = '';
  try {
    const response = await apiFetch(
      `/api/instance/admin/databases/${encodeURIComponent(targetSlug.value)}/modules/${encodeURIComponent(module.name)}`,
      {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ active }),
      },
    );
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(typeof data.detail === 'string' ? data.detail : $gettext('Erreur lors de la modification du module.'));
    }
    modules.value = data.modules || [];
  } catch (e) {
    modulesError.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    modulesSaving.value = '';
    modulesVersion.value += 1;
  }
}

function downloadBackup(slug: string) {
  // Téléchargement via le flux HTTP standard du navigateur (Content-Disposition: attachment
  // posé par le backend, voir instance_endpoints.py) — le cookie de session httpOnly est envoyé
  // automatiquement par le navigateur pour cette navigation same-origin, pas besoin de fetch/blob.
  window.open(`/api/instance/admin/databases/${encodeURIComponent(slug)}/backup`, '_blank');
}

function openRestore(slug: string) {
  targetSlug.value = slug;
  restoreFile.value = null;
  restoreConfirm.value = '';
  restoreError.value = '';
  showRestoreModal.value = true;
}

function onRestoreFileChange(event: Event) {
  const input = event.target as HTMLInputElement;
  restoreFile.value = input.files?.[0] || null;
}

// Même lecture que BinaryFileField.vue (readAsDataURL puis découpe du préfixe « data:…;base64, »)
// — un seul et même format d'échange pour tous les fichiers envoyés à l'API.
function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve((reader.result as string).split(',')[1] || '');
    reader.onerror = () => reject(new Error($gettext('Lecture du fichier impossible.')));
    reader.readAsDataURL(file);
  });
}

async function submitRestore() {
  if (!restoreFile.value) {
    restoreError.value = $gettext('Sélectionnez un fichier.');
    return;
  }
  submitting.value = true;
  restoreError.value = '';
  try {
    // Corps JSON avec le fichier en base64 (convention des champs binaires du produit, voir
    // widgets/BinaryFileField.vue) plutôt qu'un FormData : un envoi multipart est un type de
    // contenu "simple" au sens CORS, donc déclenchable par un formulaire d'un site tiers avec le
    // cookie de session de la victime — voir instance_endpoints.py::restore_database.
    const file = {
      filename: restoreFile.value.name,
      mime_type: restoreFile.value.type || 'application/octet-stream',
      data_base64: await toBase64(restoreFile.value),
    };
    const response = await apiFetch(`/api/instance/admin/databases/${encodeURIComponent(targetSlug.value)}/restore`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ confirm: restoreConfirm.value, file }),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : $gettext('Erreur lors de la restauration.'));
    }
    showRestoreModal.value = false;
    flashSuccess($gettext('Base « %{name} » restaurée avec succès.', { name: targetSlug.value }));
  } catch (e) {
    restoreError.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    submitting.value = false;
  }
}

function openDelete(slug: string) {
  targetSlug.value = slug;
  deleteConfirm.value = '';
  deleteError.value = '';
  showDeleteModal.value = true;
}

async function submitDelete() {
  submitting.value = true;
  deleteError.value = '';
  try {
    const params = new URLSearchParams({ confirm: deleteConfirm.value });
    const response = await apiFetch(`/api/instance/admin/databases/${encodeURIComponent(targetSlug.value)}?${params}`, {
      method: 'DELETE',
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : $gettext('Erreur lors de la suppression.'));
    }
    showDeleteModal.value = false;
    flashSuccess($gettext('Base « %{name} » supprimée.', { name: targetSlug.value }));
    await loadDatabases();
  } catch (e) {
    deleteError.value = e instanceof Error ? e.message : $gettext('Erreur inconnue.');
  } finally {
    submitting.value = false;
  }
}

async function logout() {
  await fetch('/api/auth/logout', { method: 'POST' });
  window.location.href = '/login';
}

onMounted(() => {
  loadDatabases();
  loadLocalProviderStatus();
});
</script>

<style scoped>
.admin-shell {
  min-height: var(--app-height);
  background: var(--color-bg-subtle);
  font-family: var(--font-sans);
}

.admin-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--spacing-md) var(--spacing-xl);
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border);
}

.link-button {
  background: none;
  border: none;
  color: var(--color-text-secondary);
  font-family: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
  padding: 0;
}
.link-button:hover {
  color: var(--color-accent);
}
.link-button.danger:hover {
  color: var(--color-danger);
}

.admin-main {
  max-width: 900px;
  margin: 0 auto;
  padding: var(--spacing-xl);
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--spacing-lg);
}

.scope-badge {
  font-size: var(--text-sm);
  padding: var(--spacing-xs) var(--spacing-sm);
  border-radius: var(--radius-control);
  background: var(--color-bg-muted);
  color: var(--color-text-secondary);
  border: 1px solid var(--color-border);
}
.scope-badge.super {
  color: var(--color-accent);
  border-color: var(--color-accent);
}

.state-message {
  color: var(--color-text-muted);
  font-size: var(--text-md);
  margin-bottom: var(--spacing-md);
}
.state-message.error {
  color: var(--color-danger);
}
.state-message.success {
  color: var(--color-success);
}

.db-table {
  width: 100%;
  border-collapse: collapse;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  overflow: hidden;
}
.db-table th,
.db-table td {
  padding: var(--spacing-md);
  text-align: left;
  border-bottom: 1px solid var(--color-border);
}
.db-table th {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  font-weight: 500;
}
.db-table tr:last-child td {
  border-bottom: none;
}
.db-name {
  font-weight: 500;
  color: var(--color-text);
}
.db-label {
  color: var(--color-text-secondary);
}
.db-actions {
  display: flex;
  gap: var(--spacing-md);
}

.modal-form {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-md);
}
.module-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 60vh;
  overflow-y: auto;
}

.module-item {
  border-bottom: 1px solid var(--color-border);
  padding-bottom: 8px;
}

.module-label {
  font-weight: 600;
}

.module-meta {
  margin-left: 8px;
  color: var(--color-text-secondary);
  font-size: 0.85em;
}

.module-description {
  margin: 4px 0 0 0;
  color: var(--color-text-secondary);
  font-size: 0.85em;
}

.hint {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
  margin: 0;
}
.hint.warning {
  color: var(--color-danger);
}
.file-label {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-xs);
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}
.modal-actions {
  display: flex;
  justify-content: flex-end;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.hint.warning { --icon-size: 15px; }
</style>
