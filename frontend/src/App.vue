<template>
  <div class="app-container">
    <!-- Coquille de l'application : barre du haut, menu et écran affiché (NotebooksTree). Chaque
         panneau de l'écran est rendu par ScreenView, qui cherche son composant dans le registre
         UNIQUE des panneaux, où le socle (components/panels/) et les modules s'enregistrent de la
         même façon (audit d'architecture GEN-1, architecture.md § 15.AV). -->
    <NotebooksTree :initial-path="screen.urlPathIds.value" @change-leaf="screen.onLeafChange" @trigger-action="onTriggerAction">
      <template #panel="{ panel }">
        <ScreenView :panel="panel" />
      </template>
    </NotebooksTree>

    <!-- Fenêtres de l'écran (fiche de repli, fiches ouvertes par les relations, confirmation de
         suppression) : contrôleur d'écran, composables/useListFormScreen.ts. -->
    <ScreenDialogs />

    <!-- Couches fournies par les modules (voir modules/registry.ts, `overlays`) — ex. : la
         progression du calcul automatique (module timetable_solver), montée ici pour couvrir tout le
         viewport et rester visible pendant la navigation. -->
    <component v-for="(overlay, name) in moduleOverlays" :key="name" :is="overlay" />

    <!-- Déclenchement direct d'une action de menu (voir NotebooksTree.vue, feuille "action" et
         onTriggerAction ci-dessous) : instance headless de GenericForm, invisible tant que son
         wizard n'est pas ouvert — ne touche à aucun état de la vue affichée derrière. -->
    <GenericForm
      v-if="actionWizardResourceKey"
      :key="actionWizardNonce"
      headless
      title=""
      :fields="[]"
      :modelValue="actionWizardModel"
      :resourceKey="actionWizardResourceKey"
      :formConfig="{ editableForm: false, deletable: false, autoOpenActionId: actionWizardActionId ?? undefined }"
      :rpcOverride="moduleRpcOverride"
      @wizard-success="screen.onWizardJobStarted"
    />

    <!-- Modifications non enregistrées : posée par confirmLeave() avant de quitter une fiche
         modifiée (voir composables/useUnsavedChanges.ts, architecture.md § 15.AI). -->
    <UnsavedChangesDialog />
    <SaveConfirmationDialog />

    <!-- Système de notifications -->
    <!-- Messages de statut (RGAA 7.5) : conteneur vivant toujours présent ; une erreur est une
         alerte (annonce immédiate), un succès ou une info un statut (annonce polie). -->
    <div class="notification-container" aria-live="polite" aria-relevant="additions">
      <div
        v-for="notif in notifications"
        :key="notif.id"
        :role="notif.type === 'error' ? 'alert' : 'status'"
        class="notification"
        :class="{
          'notification-error': notif.type === 'error',
          'notification-success': notif.type === 'success',
          'notification-info': notif.type === 'info'
        }"
      >
        <BaseIcon :name="notif.type === 'error' ? 'alert-triangle' : (notif.type === 'info' ? 'info' : 'check')" class="notification-icon" />
        <div style="flex: 1;">
          <div class="notification-title">
            {{ notif.type === 'error' ? $gettext('Alerte') : (notif.type === 'info' ? $gettext('Info') : $gettext('Succès')) }}
          </div>
          <div class="notification-desc" style="white-space: pre-wrap;">{{ notif.message }}</div>
          <button v-if="notif.action" type="button" class="notification-action" @click="notificationStore.runAction(notif.id)">{{ notif.action.label }}</button>
        </div>
        <button type="button" class="notification-close" @click="notificationStore.removeNotification(notif.id)" :title="$gettext('Fermer')" :aria-label="$gettext('Fermer')"><BaseIcon name="x" /></button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
// Coquille de l'application (audit d'architecture GEN-1) : chargement du schéma, activation des
// modules et hôte qui leur est prêté (AppHost), évènements globaux (jeton d'écriture périmé,
// ressource modifiée, retour navigateur), assistants lancés depuis le menu, notifications. Les écrans
// génériques (listes, fiches, maître/détail, suppression, duplication, état d'URL) sont tenus par le
// contrôleur d'écran (composables/useListFormScreen.ts) ; leurs panneaux, comme ceux des modules,
// viennent du registre unique des panneaux (modules/registry.ts, components/panels/).
import BaseIcon from './components/BaseIcon.vue';
import { ref, shallowRef, onMounted, computed, defineAsyncComponent } from 'vue';
import NotebooksTree from './components/NotebooksTree.vue';
import ScreenView from './components/ScreenView.vue';
import ScreenDialogs from './components/ScreenDialogs.vue';
import UnsavedChangesDialog from './components/UnsavedChangesDialog.vue';
import SaveConfirmationDialog from './components/SaveConfirmationDialog.vue';
import { registerCorePanels } from './components/panels';
import { activateModules, getModuleHooks, getModuleOverlays, missingFrontendModules, setAppHost } from './modules/registry';
import type { ModuleReloadOptions, TriggerActionRequest } from './modules/registry';
import * as api from './services/api';
import { loadUiSchema } from './services/uiSchema';
import { provideResourceSchema, type OpenApiSpec } from './services/resourceSchema';
import { useNotificationStore } from './stores/notifications';
import { registerErrorBehavior } from './services/errorBehaviors';
import { getSelectedDatabase } from './services/dbSession';
import { useQueryClient } from '@tanstack/vue-query';
import { $gettext } from './i18n';
import { installBeforeUnloadGuard } from './composables/useUnsavedChanges';
import { useListFormScreen } from './composables/useListFormScreen';
import { createAppDataLoading } from './composables/appDataLoading';

const notificationStore = useNotificationStore();
const queryClient = useQueryClient();
const notifications = computed(() => notificationStore.notifications);

const GenericForm = defineAsyncComponent(() => import('./components/GenericForm.vue'));

// Panneaux du socle, dans le même registre que ceux des modules (enregistrés avant eux).
registerCorePanels();

// Indicateur de chargement prêté aux modules (calcul, réinitialisation de la grille…).
const loading = ref<boolean>(false);

// Couches fournies par les modules activés (voir modules/registry.ts).
const moduleOverlays = getModuleOverlays();

// Remplace l'appel au serveur d'un RPC d'assistant si un module le prend en charge (ex. : calcul
// dans le navigateur) — sinon `null`, et GenericWizard.vue appelle le vrai RPC.
async function moduleRpcOverride(rpc: string, kwargs: Record<string, unknown>): Promise<unknown> {
  for (const override of getModuleHooks('rpcOverride')) {
    const result = await override(rpc, kwargs);
    if (result != null) return result;
  }
  return null;
}

function notifyDataChanged() {
  for (const hook of getModuleHooks('dataChanged')) hook();
}

// Rechargement des données des modules (ex. : la grille d'emploi du temps) — au démarrage (`initial`),
// au retour sur une page de module, quand le jeton d'écriture est périmé ou qu'un calcul se termine.
async function reloadModuleData(options?: ModuleReloadOptions) {
  await Promise.all(getModuleHooks('reloadData').map((reload) => reload(options)));
}

// Schéma de l'interface : un gros objet (2,2 Mo de JSON) jamais modifié, remplacé en entier ; en
// `shallowRef` (audit FRONT-2), aucun proxy n'est posé sur ses milliers de nœuds. Service de lecture
// (audit GEN-2, services/resourceSchema.ts) posé une fois ici, lu par `useResourceSchema()`.
const openApiSpec = shallowRef<OpenApiSpec | null>(null);
const resourceSchema = provideResourceSchema(openApiSpec);

async function loadOpenApiSpec() {
  try {
    // Schéma traduit dans la langue de l'utilisateur, chargé une fois par page, partagé avec les
    // modules et mis en cache par le navigateur sous une adresse versionnée (audit FRONT-6 point 2).
    openApiSpec.value = await loadUiSchema(queryClient);
  } catch (err) {
    console.error('Échec du chargement de la spécification OpenAPI', err);
  }
}

// Les modules frontend sont activés (voir activateServerModules) : avant, on ne sait pas encore si un
// panneau inconnu du socle est une page de module.
const modulesActivated = ref(false);

// Contrôleur des écrans génériques, posé pour les panneaux du socle (components/panels/).
const screen = useListFormScreen({ resourceSchema, modulesActivated, reloadModuleData });

// Déclenchement d'une feuille "action" (voir NotebooksTree.vue) : charge l'enregistrement singleton de
// la ressource visée et le confie à une instance headless de GenericForm (voir gabarit), qui ouvre
// aussitôt son wizard — sans toucher à l'écran affiché derrière la popin. `context` (action
// `bulk_wizard` d'une liste, architecture.md § 15.AK) : versé par-dessus l'enregistrement de
// l'assistant, donc dans son brouillon (`active_ids`).
const actionWizardResourceKey = ref<string | null>(null);
const actionWizardActionId = ref<string | null>(null);
const actionWizardModel = ref<Record<string, unknown>>({});
const actionWizardNonce = ref(0);

async function onTriggerAction(action: TriggerActionRequest) {
  try {
    // Les champs de relation de l'assistant cherchent leurs choix au serveur (`name_search`, audit
    // FRONT-1) : rien à précharger, seul l'enregistrement singleton est lu.
    const record = action.recordId != null
      ? await api.fetchGenericItem(action.resourceKey, action.recordId)
      : (await api.fetchAllGenericItems(action.resourceKey)).items?.[0];
    if (!record) {
      console.error(`Aucun enregistrement pour la ressource singleton ${action.resourceKey}`);
      return;
    }
    actionWizardModel.value = { ...record, ...(action.context || {}) };
    actionWizardResourceKey.value = action.resourceKey;
    actionWizardActionId.value = action.actionId;
    // Force le remontage de l'instance headless à chaque déclenchement (même ressource et même
    // action possibles sur deux clics successifs) : l'auto-ouverture du wizard ne se déclenche qu'une
    // fois par enregistrement chargé.
    actionWizardNonce.value++;
  } catch (e) {
    console.error('Échec du déclenchement de l\'action de menu', e);
  }
}

// Premier chargement (démarrage) et rechargement global (jeton d'écriture périmé) :
// composables/appDataLoading.ts. Le démarrage ne lit que les données des modules — l'écran affiché
// charge les siennes — ; le rechargement relit aussi le panneau générique affiché.
// schools/period_types/… ne sont pas rechargés : un calcul ne touche jamais ces ressources, et une
// modification les rafraîchit déjà par `resource:mutated`.
const dataLoading = createAppDataLoading({ reloadModuleData, refreshActiveGenericPanel: screen.refreshActiveGenericPanel });

// Modules frontend (voir modules/registry.ts) : l'application leur prête son indicateur de
// chargement, ses notifications, son cache de requêtes et la sélection en cours dans les écrans
// génériques ; ils lui fournissent des panneaux, des couches et des branchements (grille d'emploi du
// temps, calcul automatique, score…). Sans module qui les fournit, l'application fait sans.
setAppHost({
  loading,
  reloadData: () => { void reloadModuleData(); },
  notify: (type, message, options) => notificationStore.showNotification(type, message, options),
  notifyError: (error, fallback) => { notificationStore.showError(error, fallback); },
  dismissNotification: (id) => notificationStore.removeNotification(id),
  queryClient,
  invalidateResource: (resourceName) => screen.invalidateResourceCache(resourceName),
  loadUiSchema: () => loadUiSchema(queryClient),
  selection: {
    resourceKey: screen.activeAdminModel,
    selectedIds: screen.selectedParentIds,
    record: screen.formModel,
    leafId: computed(() => screen.activeLeaf.value?.id),
  },
  // Même chemin qu'un retour navigateur : l'URL est écrite, puis l'état est restauré depuis elle.
  navigate: (url) => { void screen.navigate(url); },
  // Panneau latéral d'un module (assistant) : l'écran se resserre au lieu de passer dessous
  // (variable lue par NotebooksTree.vue, .shell).
  setSidePanelWidth: (px) => {
    document.documentElement.style.setProperty('--module-side-panel-width', `${Math.max(0, Math.round(px))}px`);
  },
  openRecordForm: screen.openRecordForm,
  triggerAction: onTriggerAction,
  // Même parcours que la corbeille d'une liste, sur une liste à part : ni la liste ni la fiche
  // affichées ne sont touchées. Une demande encore ouverte est abandonnée.
  deleteRecords: screen.deleteRecordsFor,
});

// Modules chargés par le serveur (/api/ui/modules, voir core/modules/) : leurs composants graphiques
// sont activés, et un module dont l'interface n'a pas été compilée avec ses dossiers frontend
// (`frontend_depends`) est signalé — ses écrans ne pourraient pas s'afficher.
async function activateServerModules() {
  try {
    const modules = await api.fetchServerModules();
    await activateModules(modules.map((m) => m.name));
    for (const entry of missingFrontendModules(modules)) {
      notificationStore.showNotification('error', $gettext('Le module « %{module} » attend des composants absents de cette interface (%{missing}). Recompiler l\'interface avec ces dossiers frontend.', { module: entry.module, missing: entry.missing.join(', ') }));
    }
  } catch {
    // whoami indisponible : aucun module frontend activé, l'interface de base fonctionne.
  }
  // La feuille déjà affichée est maintenant classée (page de module ou écran générique).
  modulesActivated.value = true;
  screen.classifyActiveLeaf();
}

onMounted(async () => {
  // Aucune base sélectionnée (premier accès, cookie expiré/effacé) : redirection vers le sélecteur
  // avant toute autre chose — sans ça, tous les appels API qui suivent échoueraient en boucle (428).
  if (!getSelectedDatabase()) {
    const next = window.location.pathname + window.location.search;
    window.location.href = `/select-database?next=${encodeURIComponent(next)}`;
    return;
  }

  await loadOpenApiSpec();
  // Modules activés AVANT le premier chargement : le score et le suivi d'un calcul en cours en
  // dépendent (branchements des modules, voir modules/registry.ts).
  await activateServerModules();
  dataLoading.loadAtStartup();
  for (const start of getModuleHooks('start')) start();

  // Jeton d'écriture périmé (voir services/api.ts::apiFetch, architecture.md "mode exclusif") : une
  // simple lecture devenue périmée recharge en silence ; une ÉCRITURE rejetée (409
  // `WRITE_TOKEN_STALE`) recharge aussi, l'explication étant le comportement du code (ci-dessous),
  // donné par l'écran qui affiche l'erreur (`showError`, audit SEP-6 point 4).
  registerErrorBehavior('WRITE_TOKEN_STALE', () => {
    notificationStore.showNotification('error', $gettext('Les données ont été modifiées entre-temps (ex: une résolution automatique vient de se terminer). Votre action n\'a pas été appliquée — les données à jour ont été rechargées, merci de réessayer.'));
  });
  window.addEventListener('write-token:stale', (e: Event) => {
    // Les caches des modules (ex. : heatmap locale du calcul automatique) sont potentiellement périmés.
    notifyDataChanged();
    if (!(e as CustomEvent<{ wasWriteAttempt?: boolean }>).detail?.wasWriteAttempt) {
      notificationStore.showNotification('info', $gettext('Les données ont été mises à jour en arrière-plan (ex: une résolution automatique vient de se terminer) et ont été rechargées.'));
    }
    dataLoading.reloadAll();
  });

  // Ressource modifiée n'importe où : les modules sont prévenus, ses listes en cache marquées périmées
  // (seules celles qu'un écran affiche se rechargent, audit FRONT-1), l'écran générique se rafraîchit
  // s'il l'affiche.
  window.addEventListener('resource:mutated', (e: Event) => {
    const resource = (e as CustomEvent<{ resource_name?: string }>).detail?.resource_name;
    if (!resource) return;
    notifyDataChanged();
    void screen.invalidateResourceCache(resource);
    for (const hook of getModuleHooks('resourceMutated')) hook(resource);
    void screen.refreshActiveGenericPanelIfMatches(resource);
  });

  // Retour/avancée navigateur (architecture.md, "URLs profondes") : l'écran est restauré depuis l'URL.
  window.addEventListener('popstate', () => { void screen.onPopState(); });
  // Rafraîchissement, fermeture de l'onglet, autre adresse : boîte du navigateur (§ 15.AI).
  installBeforeUnloadGuard();
});
</script>

<style scoped>
.notification-icon { --icon-size: 18px; margin-top: 1px; }
.notification-error .notification-icon { color: var(--color-danger); }
.notification-success .notification-icon { color: var(--color-success); }
.notification-info .notification-icon { color: var(--color-info); }
</style>
