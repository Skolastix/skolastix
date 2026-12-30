<template>
  <div class="app-container">
    <!-- Vue interactive principale orchestrée par NotebooksTree (T032) -->
    <NotebooksTree :initial-path="urlPathIds" @change-leaf="onLeafChange" @trigger-action="onTriggerAction">
      <template #panel="{ panel }">
        <!-- 3bis. Composant Liste Générique "détail" : filtrée par la sélection du panneau maître -->
        <!-- Les panneaux d'un module (ex. : la grille d'emploi du temps, la saisie des vœux — module
             timetable_base) passent par ModulePanel, en fin de liste. -->
        <section v-if="panel.component === 'GenericList' && panel.role === 'detail'" class="admin-main-content">
          <div v-if="detailListLoading" class="loader-container">
            <div class="spinner"></div>
            <span>{{ $gettext('Chargement en cours...') }}</span>
          </div>
          <div v-else-if="!isUnfilteredDetail(panel) && selectedParentIds.length !== 1" class="pref-placeholder">
            <BaseIcon name="arrow-left" class="placeholder-icon" />
            <div class="placeholder-title">{{ $gettext('Sélectionnez un élément') }}</div>
            <div class="placeholder-subtitle">
              {{ panel.placeholderText || $gettext('Veuillez choisir un élément dans la liste de gauche.') }}
            </div>
          </div>
          <GenericList
            v-else
            :title="panel.resourceKey || ''"
            :columns="detailColumnsConfig"
            :fields="getFormFieldsConfig(panel.resourceKey, panel)"
            :items="detailListItems"
            :source="detailListSource"
            :draft-rows="detailDraftRows"
            :listConfig="accessAwareListConfig(panel)"
            @rows-change="detailListItems = $event"
            @add="onAddDetailGeneric"
            @update-item="onUpdateDetailGenericInline"
            @delete="onDeleteDetailGeneric"
          />
        </section>

        <!-- 3. Composant Liste Générique introspectif -->
        <section v-else-if="panel.component === 'GenericList'" class="admin-main-content">
          <div v-if="genericLoading" class="loader-container">
            <div class="spinner"></div>
            <span>{{ $gettext('Chargement en cours...') }}</span>
          </div>
          <GenericList
            v-else
            :title="activeAdminModel"
            :columns="columnsConfig"
            :fields="formFieldsConfig"
            :items="genericItems"
            :source="masterListSource"
            :draft-rows="mainDraftRows"
            :listConfig="accessAwareListConfig(panel)"
            :initial-selected-ids="urlSelectedIds"
            :initial-list-state="urlListState"
            :before-selection-change="confirmLeave"
            bulk-delete
            :duplicable="isDuplicable(activeAdminModel, panel)"
            @delete-many="onDeleteManyGeneric"
            @duplicate="duplicateRecords"
            @add="onAddGeneric"
            @edit="onEditGeneric"
            @delete="onDeleteGeneric"
            @update-item="onUpdateGenericInline"
            @row-click="onRowClickGeneric"
            @needed-fields="onListNeededFields"
            @rows-change="genericItems = $event"
            @selection-change="onSelectionChangeGeneric"
            @initial-selection-applied="urlSelectedIds = []"
            @initial-list-state-applied="onInitialListStateApplied"
            @list-state-change="onListStateChange"
          />
        </section>

        <!-- 4bis. Composant de gestion des transitions de periodes -->
        <div v-else-if="panel.component === 'PeriodTransitionManager'" class="panel-content-wrapper inline-form-panel">
          <PeriodTransitionManager
            :periodTypeId="selectedParentIds && selectedParentIds.length === 1 ? selectedParentIds[0] : null"
            :schools="schoolsList"
            @change="loadGenericItems"
          />
        </div>

        <!-- 3ter. Vue Pivot Générique (architecture.md section 15.L) : entièrement pilotée par
             resourceKey + pivotConfig, ne dépend d'aucun état global d'App.vue (mêmes principes
             d'autonomie que GenericListModal). -->
        <section v-else-if="panel.component === 'GenericPivot'" class="admin-main-content">
          <GenericPivot :resourceKey="panel.resourceKey || ''" :pivotConfig="panel.pivotConfig" />
        </section>

        <!-- 3quater. Tableau de bord générique (architecture.md § 28.Q) : des tuiles déclarées dans
             ui.json (`tiles`), autonome comme GenericPivot. -->
        <section v-else-if="panel.component === 'GenericDashboard'" class="admin-main-content">
          <GenericDashboard :tiles="panel.tiles || []" />
        </section>

        <!-- 4. Composant Formulaire Générique Inline -->
        <div v-else-if="panel.component === 'GenericForm'" class="panel-content-wrapper inline-form-panel">
          <div v-if="selectedParentIds.length === 0 && !isAddingInline" class="pref-placeholder">
            <BaseIcon name="arrow-left" class="placeholder-icon" />
            <div class="placeholder-title">{{ $gettext('Sélectionnez un élément') }}</div>
            <div class="placeholder-subtitle">
              {{ panel.placeholderText || $gettext('Veuillez choisir un élément dans la liste de gauche.') }}
            </div>
          </div>
          <GenericForm
            v-else
            :title="inlineFormTitle"
            :fields="getFormFieldsConfig(panel.resourceKey, panel)"
            v-model="formModel"
            :inline="true"
            :formConfig="accessAwareFormConfig(panel)"
            :selectedRecords="selectedRelatedRecords"
            :resourceKey="panel.resourceKey || activeAdminModel"
            :saveHandler="onSubmitGeneric"
            :duplicable="isFormPanelDuplicable(panel)"
            @delete="onDeleteGeneric"
            @delete-many="onDeleteManyGeneric"
            @duplicate="duplicateRecords"
            @cancel="isAddingInline = false"
          />
        </div>

        <!-- 4 bis. Fiche d'un enregistrement unique, sans liste (ex. la page de réglages). -->
        <div v-else-if="panel.component === 'SingleRecordForm'" class="panel-content-wrapper inline-form-panel">
          <SingleRecordForm
            :panel="panel"
            :fields="getFormFieldsConfig(panel.resourceKey, panel)"
            :formConfig="accessAwareFormConfig(panel)"
          />
        </div>

        <!-- 5. Panneau fourni par un module frontend (voir modules/registry.ts) : tout composant
             que ce fichier ne connaît pas est cherché dans le registre des modules. -->
        <ModulePanel v-else :panel="panel" />
      </template>
    </NotebooksTree>

    <!-- Couches fournies par les modules (voir modules/registry.ts, `overlays`) — ex. : la
         progression du calcul automatique (module timetable_solver), montée ici plutôt que dans
         TimetableGrid.vue pour couvrir tout le viewport et rester visible même si l'utilisateur
         navigue vers un autre onglet pendant un calcul déclenché depuis un assistant. -->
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
      @wizard-success="onWizardJobStarted"
    />

    <!-- Modal Formulaire Générique Fallback -->
    <GenericForm
      v-if="showFormModal"
      :title="formTitle"
      :fields="formFieldsConfig"
      v-model="formModel"
      :selectedRecords="selectedRelatedRecords"
      :resourceKey="activeAdminModel"
      :saveHandler="onSubmitGeneric"
      :duplicable="isDuplicable(activeAdminModel, activeListPanel)"
      @cancel="showFormModal = false"
      @delete="onDeleteGeneric"
      @delete-many="onDeleteManyGeneric"
      @duplicate="duplicateRecords"
      @wizard-success="onWizardJobStarted"
    />

    <!-- Fiches ouvertes en fenêtre depuis un widget de relation (ouvrir la fiche liée, « Créer et
         modifier… ») : AppHost.openRecordForm, architecture.md § 31.E. Empilées : la dernière
         ouverte est au-dessus. -->
    <GenericForm
      v-for="dialog in recordDialogs"
      :key="dialog.key"
      :title="dialog.title"
      :fields="getFormFieldsConfig(dialog.resource, dialog.panels)"
      v-model="dialog.model"
      :resourceKey="dialog.resource"
      :formConfig="dialog.formConfig"
      :saveHandler="(value: Record<string, any>) => saveRecordDialog(dialog, value)"
      @cancel="closeRecordDialog(dialog, null)"
    />

    <!-- Modifications non enregistrées : posée par confirmLeave() avant de quitter une fiche
         modifiée (voir composables/useUnsavedChanges.ts, architecture.md § 15.AI). -->
    <UnsavedChangesDialog />
    <SaveConfirmationDialog />

    <!-- Confirmation de suppression générique (voir deleteRecords) — remplace window.confirm().
         L'impact d'une suppression sur d'autres données (cours retirés de la grille…) est annoncé
         ensuite par le serveur (409 `confirmation_required`), dans SaveConfirmationDialog. -->
    <ConfirmModal
      :show="showDeleteConfirmModal"
      :title="$gettext('Confirmer la suppression')"
      :message="deleteConfirmMessage"
      :confirm-label="$gettext('Supprimer')"
      variant="danger"
      @confirm="onConfirmPendingDelete"
      @cancel="onCancelPendingDelete"
    />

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
        <button type="button" class="notification-close" @click="removeNotification(notif.id)" :title="$gettext('Fermer')" :aria-label="$gettext('Fermer')"><BaseIcon name="x" /></button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import BaseIcon from './components/BaseIcon.vue';
import { ref, shallowRef, onMounted, watch, computed, provide, defineAsyncComponent } from 'vue';
import type { Component, Ref } from 'vue';
import NotebooksTree from './components/NotebooksTree.vue';
import ModulePanel from './components/ModulePanel.vue';
import { activateModules, getModuleHooks, getModuleOverlays, isModulePage, missingFrontendModules, setAppHost } from './modules/registry';
import type { TriggerActionRequest } from './modules/registry';
import * as api from './services/api';
import { isDraftRecord } from './utils/draftRecords';
import { loadScreens, screenForResource } from './services/screens';
import { genericCacheKey } from './composables/useGenericCache';
import { loadUiSchema } from './services/uiSchema';
import { interfaceTypeOf, jsonTypeOf, provideResourceSchema, relationTarget, type ObjectSchema, type OpenApiSpec } from './services/resourceSchema';
import { relationNameOf } from './utils/relationNames';
import { initialListProjection } from './utils/listFields';
import { patchCachedRows } from './services/listCache';
import type { ServerListSource } from './composables/useServerListData';
import type { ListRow } from './composables/listData';
import { useNotificationStore } from './stores/notifications';
import { registerErrorBehavior } from './services/errorBehaviors';
import { getSelectedDatabase } from './services/dbSession';
import { useQueryClient, useQuery } from '@tanstack/vue-query';

const notificationStore = useNotificationStore();
const queryClient = useQueryClient();

// Chargement asynchrone (Lazy Loading) des gros composants métiers
const GenericList = defineAsyncComponent(() => import('./components/GenericList.vue'));
const GenericForm = defineAsyncComponent(() => import('./components/GenericForm.vue'));
const PeriodTransitionManager = defineAsyncComponent(() => import('./components/PeriodTransitionManager.vue'));
const GenericPivot = defineAsyncComponent(() => import('./components/GenericPivot.vue'));
const GenericDashboard = defineAsyncComponent(() => import('./components/GenericDashboard.vue'));
const SingleRecordForm = defineAsyncComponent(() => import('./components/SingleRecordForm.vue'));
const ConfirmModal = defineAsyncComponent(() => import('./components/ConfirmModal.vue'));

// Indicateur de chargement prêté aux modules (calcul, réinitialisation de la grille…).
const loading = ref<boolean>(false);

// Modules frontend (voir modules/registry.ts) : l'application leur prête son indicateur de
// chargement, le rechargement des données et les notifications ; ils lui fournissent des couches
// d'affichage et des branchements (calcul automatique, score, aide au placement…). Sans module qui
// les fournit, l'application fait sans.
const moduleOverlays = getModuleOverlays();

// Remplace l'appel au serveur d'un RPC d'assistant si un module le prend en charge (ex. : calcul
// dans le navigateur) — sinon `null`, et GenericWizard.vue appelle le vrai RPC.
async function moduleRpcOverride(rpc: string, kwargs: Record<string, any>): Promise<any> {
  for (const override of getModuleHooks('rpcOverride')) {
    const result = await override(rpc, kwargs);
    if (result != null) return result;
  }
  return null;
}

function notifyDataChanged() {
  for (const hook of getModuleHooks('dataChanged')) hook();
}

// Rechargement des données des modules (ex. : la grille d'emploi du temps) — au démarrage, au retour
// sur une page de module, quand le jeton d'écriture est périmé ou qu'un calcul se termine.
async function reloadModuleData() {
  await Promise.all(getModuleHooks('reloadData').map((reload) => reload()));
}

import { parseLocationPath, parseLocationListState, syncUrl, buildUrl, type UrlListState } from './services/urlState';
import { $gettext } from './i18n';
import UnsavedChangesDialog from './components/UnsavedChangesDialog.vue';
import SaveConfirmationDialog from './components/SaveConfirmationDialog.vue';
import { confirmLeave, discardUnsavedChanges, installBeforeUnloadGuard } from './composables/useUnsavedChanges';
import { measureTextWidth } from './utils/measureText';

// Onglet actif et configuration des Notebooks (T032) : 'admin' pour un écran générique (listes,
// formulaires), 'page' pour une page de module (ex. : la grille d'emploi du temps, voir
// modules/registry.ts::isModulePage), 'unknown' tant que la première feuille n'est pas connue. Les
// query() dont le `enabled` dépend de activeTab (voir bindGenericListQuery plus bas) n'attendent
// ainsi rien de faux : avant le lot 8, la valeur initiale était devinée depuis l'URL.
const activeTab = ref<'unknown' | 'admin' | 'page'>('unknown');
// Les modules frontend sont activés (voir activateServerModules) : avant, on ne sait pas encore si
// un panneau inconnu d'App.vue est une page de module.
const modulesActivated = ref(false);

function tabOf(leaf: any): 'unknown' | 'admin' | 'page' {
  if (!leaf || !modulesActivated.value) return 'unknown';
  return leaf.panels?.some((p: any) => isModulePage(p.component)) ? 'page' : 'admin';
}
const activeLeaf = ref<any>(null);

// URLs profondes (voir architecture.md, "URLs profondes") : `urlPathIds`/`urlSelectedIds` sont lus
// une fois au chargement (état initial de l'URL), puis remis à jour uniquement sur un retour
// navigateur (popstate, voir onMounted) — NotebooksTree/GenericList les surveillent en continu et
// se resynchronisent dessus. `currentPathIds` reflète au contraire le chemin RÉELLEMENT actif à
// tout instant (mis à jour à chaque changement de feuille, voir onLeafChange) : c'est lui, avec
// `selectedParentIds`, qui pilote l'écriture de l'URL (voir le watch plus bas).
function readInitialUrlListState(): UrlListState {
  return parseLocationListState();
}
let initialUrlListState = readInitialUrlListState();
const urlPathIds = ref<string[]>(parseLocationPath());
const urlSelectedIds = ref<Array<string | number>>(initialUrlListState.ids);
// Reste de l'état d'URL (domaine de filtre, regroupement, tri, pagination) restauré au premier
// chargement d'une generic list view — voir GenericList.vue::initialListState. Vidé (undefined)
// quand on quitte l'écran où il a été appliqué (voir onInitialListStateApplied), pour qu'un
// changement de ressource suivant dans le même panneau reparte sur un état par défaut plutôt que de
// réappliquer à tort un état périmé.
const urlListState = ref<Omit<UrlListState, 'ids'> | undefined>({
  domain: initialUrlListState.domain,
  groupBy: initialUrlListState.groupBy,
  sort: initialUrlListState.sort,
  perPage: initialUrlListState.perPage,
  page: initialUrlListState.page,
});
// État LIVE de la generic list view affichée (voir @list-state-change) — reflété en continu dans
// l'URL par le watch plus bas, initialisé sur le MÊME état que urlListState ci-dessus pour que le
// tout premier déclenchement du watch d'écriture d'URL (avant même la première émission réelle de
// GenericList) ne réécrive pas l'URL avec des valeurs par défaut divergentes de ce qui vient d'être
// restauré.
const liveListState = ref<Omit<UrlListState, 'ids'>>({
  domain: initialUrlListState.domain,
  groupBy: initialUrlListState.groupBy,
  sort: initialUrlListState.sort,
  perPage: initialUrlListState.perPage ?? 30,
  page: initialUrlListState.page ?? 1,
});
const currentPathIds = ref<string[]>([]);
let lastSyncedPathKey: string | null = null;
// Arme une garde d'un tick dans le watcher de synchronisation (voir plus bas) chaque fois qu'une
// restauration de sélection depuis l'URL vient d'être déclenchée (montage initial, ou retour
// navigateur) — évite d'écraser l'URL avec l'état transitoire "sélection vidée" que produit
// systématiquement onLeafChange avant que la restauration asynchrone n'ait eu le temps d'arriver.
let awaitingSelectionRestore = urlSelectedIds.value.length > 0;

const isInlineMode = computed(() => {
  if (!activeLeaf.value || !activeLeaf.value.panels) return false;
  return activeLeaf.value.panels.some((p: any) => p.component === 'GenericForm');
});

const isListEditableInline = computed(() => {
  if (!activeLeaf.value || !activeLeaf.value.panels) return false;
  const listPanel = activeLeaf.value.panels.find((p: any) => p.component === 'GenericList');
  if (!listPanel) return false;
  return listPanel.listConfig?.editableInline !== false;
});

const isEditModalDisabled = computed(() => {
  if (!activeLeaf.value || !activeLeaf.value.panels) return false;
  const listPanel = activeLeaf.value.panels.find((p: any) => p.component === 'GenericList');
  if (!listPanel) return false;
  return listPanel.listConfig?.disableEditModal === true;
});

const inlineFormTitle = computed(() => {
  return isEditing.value ? $gettext("Modifier l'élément") : $gettext('Ajouter un élément');
});

async function onLeafChange(leaf: any, pathIds: string[] = []) {
  // Les modules réagissent au changement de feuille (ex. : la Fiche T du module timetable_base
  // se ferme quand on quitte la grille).
  for (const hook of getModuleHooks('leafChanged')) hook();
  activeLeaf.value = leaf;
  currentPathIds.value = pathIds;
  // L'état de liste reflété dans l'URL est celui du nouvel écran, jamais celui du précédent : seule
  // une GenericList le réémet (@list-state-change), et un écran sans liste (tableau de bord, grille)
  // gardait sinon le filtre de la liste quittée (`/dashboard?domain=…`). État à restaurer depuis
  // l'URL pas encore appliqué (lien profond, retour navigateur) : on part de lui ; sinon des défauts.
  const pending = urlListStateScreen === null ? urlListState.value : undefined;
  liveListState.value = {
    domain: pending?.domain ?? [],
    groupBy: pending?.groupBy ?? [],
    sort: pending?.sort ?? null,
    perPage: pending?.perPage ?? 30,
    page: pending?.page ?? 1,
  };

  // Feuille d'une page de module (ex. : la grille d'emploi du temps) ou écran générique : décidé
  // par le panneau affiché, jamais par l'id de la feuille ou de sa rubrique.
  activeTab.value = tabOf(leaf);

  // Si l'onglet actif est une feuille administrative avec une ressource
  if (leaf.panels) {
    const listPanel = leaf.panels.find((p: any) => p.component === 'GenericList');
    if (listPanel && listPanel.resourceKey) {
      activeAdminModel.value = listPanel.resourceKey;

      // Réinitialiser le formulaire inline et la sélection
      formModel.value = {};
      isEditing.value = false;
      selectedParentIds.value = [];
      return;
    }

    // Feuille "formulaire singleton" : un panel GenericForm SANS GenericList sœur (ex: un
    // wizard TransientModel à enregistrement fixe, voir wizard_course_generations) — charge et
    // sélectionne directement son unique enregistrement, sans passer par une liste préalable.
    const formPanel = leaf.panels.find((p: any) => p.component === 'GenericForm');
    if (formPanel && formPanel.resourceKey) {
      activeAdminModel.value = formPanel.resourceKey;
      isAddingInline.value = false;
      try {
        const res = await api.fetchAllGenericItems(formPanel.resourceKey);
        const record = res.items?.[0];
        formModel.value = record ? { ...record } : {};
        selectedParentIds.value = record ? [record.id] : [];
        isEditing.value = !!record;
      } catch (e) {
        console.error('Échec du chargement de l\'enregistrement singleton', e);
        formModel.value = {};
        selectedParentIds.value = [];
      }
    }
  }
}

// Déclenchement d'une feuille "action" (voir NotebooksTree.vue) : charge l'enregistrement
// singleton de la ressource visée et le confie à une instance headless de GenericForm (voir
// template), qui ouvre aussitôt son wizard — sans toucher à activeLeaf/activeAdminModel/formModel,
// donc sans changer ce qui est déjà affiché derrière la popin.
const actionWizardResourceKey = ref<string | null>(null);
const actionWizardActionId = ref<string | null>(null);
const actionWizardModel = ref<any>(null);
const actionWizardNonce = ref(0);


// `context` (action `bulk_wizard` d'une liste, architecture.md § 15.AK) : versé par-dessus
// l'enregistrement de l'assistant, donc dans son brouillon (`active_ids`, lu par `rpcParams`).
async function onTriggerAction(action: TriggerActionRequest) {
  try {
    // Les champs de relation de l'assistant cherchent leurs choix au serveur (`name_search`, audit
    // FRONT-1) : rien à précharger, seul l'enregistrement singleton est lu.
    const res = await api.fetchAllGenericItems(action.resourceKey);
    const record = res.items?.[0];
    if (!record) {
      console.error(`Aucun enregistrement pour la ressource singleton ${action.resourceKey}`);
      return;
    }
    actionWizardModel.value = { ...record, ...(action.context || {}) };
    actionWizardResourceKey.value = action.resourceKey;
    actionWizardActionId.value = action.actionId;
    // Force le remontage de l'instance headless à chaque déclenchement (même resourceKey/actionId
    // possible sur deux clics successifs) : l'auto-ouverture du wizard dans GenericForm.vue ne se
    // déclenche qu'une fois par enregistrement chargé, un nouvel enregistrement { ...record } ne
    // suffit pas à lui seul à le garantir si Vue réutilise l'instance existante.
    actionWizardNonce.value++;
  } catch (e) {
    console.error('Échec du déclenchement de l\'action de menu', e);
  }
}

const activeAdminModel = ref('schools');
// `shallowRef`, et requête TanStack `shallow` plus bas (audit FRONT-2) : les lignes de la liste ne
// sont jamais modifiées sur place (le tableau est remplacé, voir setGenericItemAt) ; un `ref`
// profond suivait chaque champ de chaque ligne (des milliers de cours) pour rien.
const genericItems = shallowRef<any[]>([]);
const genericLoading = ref(false);

// genericItems.value pointe vers le tableau réactif de la query TanStack (voir genericListQuery
// plus bas) : TanStack Query rend ses résultats LECTURE SEULE (Vue readonly()), donc une mutation
// par INDEX (`genericItems.value[idx] = x`) échoue silencieusement (avertissement "Set operation
// ... failed: target is readonly", sans exception) — l'affichage local ne se met alors à jour
// qu'au prochain refetch complet, jamais immédiatement. Remplacer le tableau ENTIER (nouvelle
// référence) plutôt que muter un de ses éléments contourne le problème : c'est une écriture sur
// le ref lui-même, jamais sur le tableau readonly qu'il pointait avant cet appel.
function setGenericItemAt(idx: number, value: any) {
  if (idx === -1) return;
  const next = [...genericItems.value];
  next[idx] = value;
  genericItems.value = next;
}

// Clé de requête réactive du panneau maître générique : recalculée automatiquement dès que
// activeAdminModel ou les filtres du panel actif changent — une vraie useQuery() (ci-dessous)
// redéclenche son fetch nativement dès que sa clé change, sans watch() explicite à maintenir.
// Segment filters omis quand vide (cas de loin le plus courant) : ['genericList', resource] est
// alors EXACTEMENT la même clé que bindGenericListQuery/fkOptionsCache/useGenericCache pour cette
// ressource — ouvrir le panneau Enseignants et référencer teacher_ids comme FK ailleurs partagent
// désormais une seule requête réseau et une seule entrée de cache, plutôt que deux clés distinctes
// pour la même donnée non filtrée (voir architecture.md §15.T, "unification du cache generic").
// Projection (`?fields=`, audit SEP-5 temps 1, FRONT-1 ; utils/listFields.ts) : les colonnes
// déclarées par l'écran et tout ce que la liste lit d'une ligne ; la liste annonce en plus ce qu'elle
// se met à lire (colonne montrée, filtre, regroupement : `needed-fields`), et les lignes sont
// redemandées avec ces champs. `null` : tous les champs (liste sans colonnes déclarées). Les lignes
// projetées ne nourrissent jamais une fiche telle quelle : elle relit l'enregistrement complet
// (`withFullRecord`). Clé de cache distincte de la ressource entière (`['genericList', r]`) : une
// autre vue de la ressource ne reçoit jamais des lignes partielles.
// Schéma de l'interface : un gros objet (2,2 Mo de JSON) jamais modifié, remplacé en entier ; en
// `shallowRef` (audit FRONT-2), aucun proxy n'est posé sur ses milliers de nœuds.
const openApiSpec = shallowRef<OpenApiSpec | null>(null);
// Service de lecture du schéma (audit GEN-2, services/resourceSchema.ts) : posé une fois ici, lu par
// tous les composants par `useResourceSchema()` — plus d'injection non typée du schéma brut.
const resourceSchema = provideResourceSchema(openApiSpec);
const listExtraFields = ref<string[]>([]);
watch(() => `${activeLeaf.value?.id ?? ''}|${activeAdminModel.value ?? ''}`, () => { listExtraFields.value = []; });
const listProjection = computed<string[] | null>(() => {
  const panel = activeLeaf.value?.panels?.find((p: any) => p.component === 'GenericList' && p.role !== 'detail');
  if (!panel) return null;
  const available = Object.keys(resourceSchema.listProperties(activeAdminModel.value));
  if (!available.length) return null;
  const state = liveListState.value;
  const detailMasterField = activeLeaf.value?.panels?.find((p: any) => p.component === 'GenericList' && p.role === 'detail')
    ?.listConfig?.filterFromMasterField;
  // Conditions et type des champs, lus dans le schéma (les champs de la fiche, getFormFieldsConfig,
  // dépendent de listes chargées plus loin).
  const fields = Object.entries(resourceSchema.properties(activeAdminModel.value)).map(([key, prop]) => ({
    key, type: interfaceTypeOf(prop).type, widget: prop.widget,
    readOnlyExpr: prop.readOnlyExpr, requiredExpr: prop.requiredExpr, invisibleExpr: prop.invisibleExpr,
  }));
  return initialListProjection({
    listConfig: panel.listConfig,
    fields,
    state: { domain: state.domain, groupBy: state.groupBy, order: state.sort ? [{ key: state.sort.key }] : null },
    // Le champ du maître qui filtre une liste détail (loadDetailListItems), et ce que la liste a
    // annoncé lire.
    extra: [...(detailMasterField ? [detailMasterField] : []), ...listExtraFields.value],
    available,
  });
});
function onListNeededFields(names: string[]) {
  const current = new Set(listProjection.value || []);
  const missing = names.filter((name) => !current.has(name) && !listExtraFields.value.includes(name));
  if (missing.length) listExtraFields.value = [...listExtraFields.value, ...missing].sort();
}
// Les lignes affichées sont-elles partielles (projection) ?
const isListProjected = computed(() => listProjection.value !== null);

// Liste principale servie par le serveur (audit SEP-5 temps 2, architecture.md § 15.AT) : toute
// ressource que le serveur sait chercher — domaine, ordre, page, groupes calculés par lui, GenericList
// ne charge que la page affichée. Une ressource virtuelle (TRMD, lignes de qualité…), qui calcule ses
// lignes elle-même, est lue en entière (genericListQuery, source « mémoire »). Rien tant que le
// schéma n'est pas chargé : c'est lui qui le dit.
const masterListMode = computed<'pending' | 'server' | 'memory'>(() => {
  if (!resourceSchema.loaded.value) return 'pending';
  return resourceSchema.isSearchable(activeAdminModel.value) ? 'server' : 'memory';
});
const masterListSource = computed<ServerListSource | null>(() => {
  if (masterListMode.value !== 'server') return null;
  const filters = activeLeaf.value?.panels?.find((p: { component?: string; role?: string }) => p.component === 'GenericList' && p.role !== 'detail')?.listConfig?.filters;
  return { resource: activeAdminModel.value, filters: filters || null, fields: listProjection.value };
});
// Lignes ajoutées en saisie directe, pas encore enregistrées (id « new_… ») : en tête de la page.
const mainDraftRows = shallowRef<ListRow[]>([]);
watch(() => `${activeLeaf.value?.id ?? ''}|${activeAdminModel.value ?? ''}`, () => { mainDraftRows.value = []; });

// Une ligne de la liste principale remplacée sur place (réponse du serveur à une saisie, valeur
// d'avant après un échec) : le brouillon, la page en cache (liste servie par le serveur), ou le tableau
// en mémoire.
function updateMainRow(id: unknown, patch: (row: ListRow) => ListRow) {
  const draftIdx = mainDraftRows.value.findIndex(x => x.id === id);
  if (draftIdx !== -1) {
    const next = [...mainDraftRows.value];
    next[draftIdx] = patch(next[draftIdx]);
    mainDraftRows.value = next;
    return;
  }
  if (masterListMode.value === 'server') {
    patchCachedRows(queryClient, activeAdminModel.value, id, patch);
    return;
  }
  setGenericItemAt(genericItems.value.findIndex(x => x.id === id), patch(genericItems.value.find(x => x.id === id)));
}

const genericListQueryKey = computed(() => {
  const filters = activeLeaf.value?.panels?.find((p: any) => p.component === 'GenericList')?.listConfig?.filters;
  const projection = listProjection.value;
  return genericCacheKey(activeAdminModel.value, projection ? { ...(filters || {}), fields: projection.join(',') } : filters);
});

// Source de vérité unique du panneau maître (voir architecture.md §15.T) : UNE SEULE copie en
// cache TanStack Query, partagée par tout consommateur présent ou futur de cette clé — plutôt
// qu'un fetch imperatif isolé (queryClient.fetchQuery() + recopie manuelle) qu'il fallait
// explicitement re-déclencher à chaque site de mutation, au risque d'en oublier un (voir la
// discussion sur schoolsList/fkOptionsCache — des copies indépendantes de la même donnée, qu'il
// fallait garder synchronisées "à la main"). `enabled` : inutile de fetcher tant que l'onglet
// admin n'est pas affiché.
const genericListQuery = useQuery({
  queryKey: genericListQueryKey,
  // genericCacheKey renvoie QueryKey (readonly unknown[], voir useGenericCache.ts) pour satisfaire
  // le typage de useQuery — l'indexation ci-dessous s'appuie sur la forme documentée et garantie
  // par cette fonction (['genericList', resource] ou ['genericList', resource, filters]).
  // `signal` (audit FRONT-4) : quitter l'écran ou changer de ressource annule les pages en vol.
  queryFn: ({ signal }) => api.fetchAllGenericItems(
    genericListQueryKey.value[1] as string,
    undefined,
    genericListQueryKey.value[2] as Record<string, any> | undefined,
    { signal },
  ),
  // Ressource virtuelle seulement (source « mémoire ») : une ressource que le serveur sait chercher
  // est servie page par page par GenericList elle-même (masterListSource ci-dessous).
  enabled: computed(() => activeTab.value === 'admin' && masterListMode.value === 'memory'),
  // Résultat non enveloppé dans des proxys profonds (voir genericItems) : TanStack Query le rendait
  // `readonly(reactive(…))`, suivi champ par champ à chaque lecture.
  shallow: true,
  // Même ressource, projection élargie (colonne montrée, filtre sur un autre champ) : les lignes
  // affichées restent en place pendant la relecture — sans quoi la liste repasserait par le
  // chargement et perdrait son état. Jamais d'une ressource à une autre.
  placeholderData: (previous, previousQuery) => (
    previousQuery && previousQuery.queryKey[1] === activeAdminModel.value ? previous : undefined
  ),
});

// genericItems reste une ref "à plat" mutable : des dizaines de sites existants la lisent/mutent
// directement (ex: patchs optimistes après une sauvegarde, ligne "brouillon" ajoutée localement
// avant sa création serveur) — les conserver tels quels était le but explicite de ce refactor
// (ne pas réécrire GenericList.vue/GenericForm.vue). Elle est maintenant synchronisée depuis le
// résultat réactif de la query ci-dessus : à chaque changement (montage, navigation, invalidation
// déclenchée n'importe où dans l'app — resource:mutated, write-token:stale, invalidateFkCache
// puisqu'ils partagent le même préfixe de clé ['genericList', ressource]), pas seulement quand
// CE composant décide explicitement de recharger.
// flush: 'sync' impératif ici : refreshActiveGenericPanel(IfMatches) attend la fin de
// l'invalidation (await queryClient.invalidateQueries(...)) puis lit immédiatement
// genericItems.value juste après (via loadDetailListItems, qui en dérive) — avec le flush 'pre'
// par défaut de Vue (asynchrone, groupé avant le prochain rendu), rien ne garantit que ce watch
// se soit déjà exécuté à ce moment précis, ce qui ferait lire une valeur encore périmée à
// loadDetailListItems. L'ancien code (avant ce refactor) écrivait genericItems.value de façon
// synchrone dans loadGenericItems() lui-même ; ce watch() doit reproduire exactement cette
// garantie de synchronicité, pas seulement "à peu près en même temps".
watch(() => genericListQuery.data.value, (val) => {
  genericItems.value = val?.items || [];
}, { flush: 'sync' });
// Spinner tant qu'aucune donnée n'est en cache pour cette clé (`isPending`, pas `isFetching`) : un
// rafraîchissement en arrière-plan (données déjà affichées) ne doit pas faire disparaître la liste,
// seulement le tout premier chargement d'une ressource jamais visitée.
// Pas `isLoading` (= isPending ET isFetching) : la requête n'est activée qu'avec l'onglet admin et
// ne démarre qu'au tick suivant. Entre les deux, isLoading valait faux, si bien que GenericList était
// montée une première fois, vide, puis démontée sous le spinner et remontée à l'arrivée des données :
// deux montages (actions et filtres de la liste chargés deux fois) pour un seul affichage.
watch(() => activeTab.value === 'admin' && (
  masterListMode.value === 'pending' || (masterListMode.value === 'memory' && genericListQuery.isPending.value)
), (val) => {
  genericLoading.value = val;
}, { immediate: true });

const schoolsList = ref<any[]>([]);
const periodTypesList = ref<any[]>([]);

// Callback exécuté par onConfirmPendingDelete, posé par deleteRecords avant d'ouvrir ConfirmModal.
const pendingDeleteCallback = ref<(() => Promise<void>) | null>(null);
const showDeleteConfirmModal = ref(false);
// Suppression demandée par un module (AppHost.deleteRecords) : la promesse rendue au module se
// résout à la fin du parcours de confirmation — vrai si la suppression a eu lieu.
let pendingDeleteResolve: ((deleted: boolean) => void) | null = null;
function settlePendingDelete(deleted: boolean) {
  const resolve = pendingDeleteResolve;
  pendingDeleteResolve = null;
  resolve?.(deleted);
}
const deleteConfirmMessage = ref('');

// Notifications — état déplacé dans stores/notifications.ts (voir plus haut) pour qu'un composant
// hors de l'arbre direct d'App.vue (ex: GenericListModal.vue) puisse aussi déclencher la boîte
// rouge/verte ; ces deux fonctions ne font que déléguer, pour ne pas toucher aux ~30 appels
// showNotification(...)/removeNotification(...) existants plus bas dans ce fichier.
const notifications = computed(() => notificationStore.notifications);
function removeNotification(id: number) {
  notificationStore.removeNotification(id);
}
function showNotification(type: 'success' | 'error' | 'info', message: string) {
  notificationStore.showNotification(type, message);
}

async function loadOpenApiSpec() {
  try {
    // Schéma traduit dans la langue de l'utilisateur (le schéma public, /api/openapi.json, est en
    // français), chargé une fois par page, partagé avec les modules et mis en cache par le
    // navigateur sous une adresse versionnée (services/uiSchema.ts, audit FRONT-6 point 2).
    openApiSpec.value = await loadUiSchema(queryClient);
  } catch (err: any) {
    console.error("Échec du chargement de la spécification OpenAPI", err);
  }
}

// Même traitement que genericItems (voir plus haut) pour les caches "globaux" à clé statique
// (pas de filtre, pas de dépendance à la navigation) — schools, period_types, periods, groups,
// class_parts, materials, subjects. Ces refs partageaient déjà la même clé de cache TanStack
// Query que fkOptionsCache (['genericList', resourceName]) sans pour autant en profiter : chaque
// mutation devait explicitement rappeler loadSchools()/loadPeriodTypes()/etc pour rester à jour
// (voir la discussion sur les copies indépendantes d'une même table en mémoire navigateur,
// architecture.md §15.T). Devenues de vrais abonnés réactifs : invalider cette clé n'importe où
// (ex: invalidateFkCache) les rafraîchit désormais automatiquement.
//
// `enabled` (optionnel) : ces 7 caches n'existent que pour alimenter la grille EDT et ses
// dépendances (TimetableGrid, CoursePopin) — sauf schools, dont PreferenceGrid et
// PeriodTransitionManager ont AUSSI besoin (des panneaux de l'onglet admin, pas seulement
// timetable). Les charger inconditionnellement au montage de l'appli couplait leur déclenchement
// à la page d'accueil ACTUELLE (qui affiche la grille EDT par défaut) plutôt qu'au véritable
// besoin — un couplage accidentel, pas voulu : si la page d'accueil change un jour, ces 6-là se
// chargeraient quand même, pour rien, avant même que la grille EDT soit affichée une seule fois.
function bindGenericListQuery(resourceName: string, target: Ref<any[]>, enabled?: Ref<boolean> | (() => boolean)) {
  const query = useQuery({
    queryKey: genericCacheKey(resourceName),
    queryFn: ({ signal }) => api.fetchAllGenericItems(resourceName, undefined, undefined, { signal }),
    ...(enabled !== undefined ? { enabled } : {}),
  });
  watch(() => query.data.value, (val) => {
    target.value = val?.items || [];
  });
  return query;
}

// Pas de wrapper loadX()/appel explicite au montage pour ces 7 : useQuery ci-dessus fait déjà son
// propre fetch automatique dès sa création (pas de enabled:false), donc au chargement initial.
// Un appel explicite supplémentaire ici (refetch() ou même invalidateQueries()) entrait en course
// avec ce fetch automatique ET avec loadFkOptionsForModel() (watch immediate sur activeAdminModel,
// qui interroge potentiellement la même clé de cache au même instant) : TanStack Query annule
// purement et simplement tout fetch déjà en vol dès qu'un second est déclenché pour la MÊME clé,
// quel que soit le mécanisme utilisé pour le déclencher — observé en conditions réelles
// (CancelledError répétées au montage). Pas de perte fonctionnelle : une mutation externe de l'une
// de ces 7 ressources reste rafraîchie normalement via resource:mutated -> invalidateFkCache (même
// clé exacte, voir plus bas) ; et un jeton d'écriture périmé (fin de résolution) ne les concerne de
// toute façon jamais — un solve ne touche jamais schools/period_types/periods/groups/class_parts/
// materials/subjects, seulement courses/timeslots.
// Les listes propres à la grille (périodes, groupes, parties de classe, matériels, matières) sont
// chargées par son module, pendant qu'elle est affichée (modules/timetable_base/useTimetableLists.ts).
const modulePageActive = computed(() => activeTab.value === 'page');
bindGenericListQuery('schools', schoolsList); // pas de enabled : aussi requis par PreferenceGrid/PeriodTransitionManager (onglet admin)
bindGenericListQuery('period_types', periodTypesList, modulePageActive);

// Conservée telle quelle (même nom, même contrat "appelable sans argument") pour tous les sites
// d'appel existants (navigation, après création, après suppression...) — ne fait plus qu'un
// refetch forcé de la query réactive ci-dessus ; genericItems/genericLoading se resynchronisent
// automatiquement via les watch() qui l'accompagnent, plus besoin de le faire ici à la main.
async function loadGenericItems() {
  try {
    // Liste servie par le serveur : ses pages en cache sont périmées, celle affichée se recharge.
    if (masterListMode.value === 'server') {
      await invalidateResourceCache(activeAdminModel.value);
      return;
    }
    await genericListQuery.refetch();
  } catch (err: any) {
    notificationStore.showError(err, $gettext('Erreur lors du chargement des ressources'));
  }
}

// Plus de miroir des ressources liées (`fkOptionsCache`, audit FRONT-1, architecture.md § 15.AS) :
// les choix d'une relation sont cherchés au serveur (`name_search`) par le widget, à l'ouverture et
// à la frappe ; le nom d'une valeur vient de la ligne (`relation_names`) ; ce que le nom ne dit pas
// (couleur d'une étiquette, vignette) se lit par identifiants, pour les seules valeurs affichées
// (services/relatedRecords.ts).

// Filtre d'une liste multiple (architecture.md § 15.AO) : champs d'une autre ressource, pour le
// sous-filtre « correspond à » (`any`). Fonction hissée, définie plus bas.
provide('resolveResourceFields', (resource: string) => getFormFieldsConfig(resource));
// Une ressource modifiée : ses listes en cache sont marquées périmées, et seules celles qu'un écran
// affiche se rechargent (TanStack Query, invalidation par préfixe `['genericList', ressource]`).
// Plus de rechargement forcé d'une ressource que personne n'affiche (audit FRONT-1) : elle se relira
// quand un écran en aura besoin.
async function invalidateResourceCache(resourceName: string) {
  await queryClient.invalidateQueries({ queryKey: ['genericList', resourceName] });
}

// ==========================================
// CHAMPS TECHNIQUES (voir backend/app/core/models/base.py — AUDIT_COLUMNS)
// ==========================================
// `id` et les quatre champs d'audit existent sur toutes les ressources, mais n'ont d'intérêt que
// ponctuellement (audit, support, débogage) : les afficher d'office ajouterait cinq colonnes de
// bruit à chaque liste et cinq champs à chaque formulaire. Ils sont donc écartés de la génération
// automatique — et RÉINTRODUITS dès qu'une vue les nomme explicitement dans `listConfig.columns`
// ou `formConfig.fields` (ui.json). Auparavant `id` était écarté sans recours : l'écrire dans la
// configuration d'une vue ne produisait rien, en silence.
// `external_id` : identifiant externe (import et export génériques, architecture.md § 29.H).
const TECHNICAL_FIELD_KEYS = new Set(['id', 'create_user_id', 'write_user_id', 'create_date', 'write_date', 'external_id']);
// Champs d'audit (models/base.py::AUDIT_COLUMNS) : toujours dans les champs du modèle — triables,
// filtrables, regroupables —, jamais affichés d'office (voir getFormFieldsConfig).
const AUDIT_FIELD_KEYS = ['create_date', 'write_date', 'create_user_id', 'write_user_id'];

// Clés réellement demandées par la configuration d'une vue. Les colonnes sont un objet
// {clé: config} ; les champs de formulaire, un arbre (groupes, onglets, pages) dont les feuilles
// sont soit une chaîne, soit un objet à `key` — d'où le parcours récursif.
function collectConfiguredKeys(node: any, into = new Set<string>()): Set<string> {
  if (!node) return into;
  if (typeof node === 'string') {
    into.add(node);
    return into;
  }
  if (Array.isArray(node)) {
    node.forEach(child => collectConfiguredKeys(child, into));
    return into;
  }
  if (typeof node === 'object') {
    if (typeof node.key === 'string') into.add(node.key);
    ['children', 'pages', 'fields', 'elements'].forEach(prop => {
      if (node[prop]) collectConfiguredKeys(node[prop], into);
    });
  }
  return into;
}

// `panels` : un panneau, ou l'ensemble des panneaux d'un onglet — les métadonnées de champ sont
// portées par la RESSOURCE, pas par le panneau : un champ technique réclamé par la liste doit être
// résolu même quand c'est le formulaire voisin qui consomme cette configuration (sans quoi la
// colonne s'afficherait sans son libellé ni son caractère non modifiable).
function configuredColumnKeys(panels: any): Set<string> {
  const list = Array.isArray(panels) ? panels : [panels];
  return new Set(list.flatMap((p: any) => Object.keys(p?.listConfig?.columns || {})));
}

function configuredFieldKeys(panels: any): Set<string> {
  const list = Array.isArray(panels) ? panels : [panels];
  const keys = new Set<string>();
  list.forEach((p: any) => collectConfiguredKeys(p?.formConfig?.fields, keys));
  return keys;
}

// Watchers
// Removed viewMode watch

// Le rechargement du panneau maître sur navigation (changement d'onglet admin ou de ressource)
// est désormais géré nativement par genericListQuery (clé réactive + `enabled` sur activeTab,
// voir sa déclaration plus haut) — plus besoin de le redéclencher ici à la main. Seul le
// rechargement des données des modules au retour sur une de leurs pages reste explicite (pas à la
// première feuille : le démarrage les charge déjà).
watch([activeTab, activeAdminModel], ([newTab], [oldTab]) => {
  if (newTab === 'page' && newTab !== oldTab && oldTab !== 'unknown') {
    reloadModuleData();
  }
});

// Modal CRUD générique
const showFormModal = ref(false);
const formTitle = ref('');
const formModel = ref<Record<string, any>>({});
const isEditing = ref(false);
const selectedParentIds = ref<any[]>([]);
const selectedRelatedRecords = ref<any[]>([]);
const isAddingInline = ref(false);

// Point unique de synchronisation de l'URL (voir architecture.md, "URLs profondes") — centralise
// toute la logique push/replace pour éviter toute incohérence entre plusieurs endroits qui
// écriraient l'URL indépendamment. `push` (nouvelle entrée d'historique) uniquement quand le
// CHEMIN change (vraie navigation "page") ; `replace` (pas de nouvelle entrée) quand seule la
// sélection change (coche une ligne) — le bouton Précédent du navigateur navigue ainsi entre
// feuilles visitées, pas entre chaque clic de ligne individuel.
//
// awaitingSelectionRestore gère un piège d'ordonnancement : la restauration d'une sélection
// depuis l'URL est asynchrone (GenericList l'applique une fois `items` chargé, voir son watch
// dédié), alors que onLeafChange remet toujours selectedParentIds à [] de façon synchrone en
// premier — sans garde, le déclenchement immédiat de ce watcher écrirait une URL sans ids et
// effacerait ceux collés par l'utilisateur (ou restaurés au clic Précédent) avant même qu'ils
// aient eu la chance d'être appliqués. On ignore donc UN SEUL déclenchement par restauration
// armée (au montage, ou après un popstate, voir onMounted) ; s'il ne s'agit que d'un état
// transitoire, le déclenchement suivant (sélection réellement restaurée) écrit l'URL définitive
// avec push:false (le chemin, lui, n'a pas changé entre les deux) ; si la restauration échoue
// (ids invalides), l'URL est nettoyée au déclenchement suivant plutôt que de rester bloquée.
watch([currentPathIds, selectedParentIds, liveListState], ([pathIds, ids, listState]) => {
  if (!pathIds || pathIds.length === 0) return;
  const pathKey = pathIds.join('/');
  if (awaitingSelectionRestore) {
    awaitingSelectionRestore = false;
    lastSyncedPathKey = pathKey;
    if (ids.length === 0) return;
  }
  const push = pathKey !== lastSyncedPathKey;
  lastSyncedPathKey = pathKey;
  syncUrl(pathIds, { ids, ...listState }, { push });
}, { deep: true });

// Reçoit l'état complet (domaine/regroupement/tri/pagination) de la generic list view affichée à
// chaque changement — voir GenericList.vue::list-state-change. Alimente uniquement liveListState
// (reflété dans l'URL par le watch ci-dessus) : urlListState, lui, ne sert qu'à la restauration
// initiale et ne doit jamais être réécrit ici (voir @initial-list-state-applied côté template).
function onListStateChange(state: Omit<UrlListState, 'ids'>) {
  liveListState.value = state;
  // Restauration déjà appliquée sur cet écran : l'état à restaurer suit la saisie, pour qu'une liste
  // remontée (voir onInitialListStateApplied) reprenne l'état courant, pas celui de l'URL d'origine.
  if (urlListStateScreen !== null && urlListState.value) urlListState.value = state;
}

// Écran (feuille + ressource) sur lequel urlListState a été appliqué ; null tant qu'il ne l'a pas
// été. L'état n'est PAS vidé dès son application : toute liste remontée sur le même écran (sous le
// spinner de genericLoading, par exemple) doit le retrouver. Vidé à l'application, il était consommé
// par une première instance aussitôt démontée, et un lien profond `?domain=…` (ex. « Voir les
// cours » d'un assistant) n'était pas appliqué — voir aussi genericLoading, qui évite désormais ce
// double montage au premier chargement. Il est vidé quand on change d'écran : une autre ressource
// du même panneau repart bien sur un état par défaut.
let urlListStateScreen: string | null = null;
function currentScreenKey(): string {
  return `${activeLeaf.value?.id ?? ''}|${activeAdminModel.value ?? ''}`;
}
function onInitialListStateApplied() {
  urlListStateScreen = currentScreenKey();
}
watch([() => activeLeaf.value?.id, () => activeAdminModel.value], () => {
  if (urlListStateScreen !== null && currentScreenKey() !== urlListStateScreen) {
    urlListState.value = undefined;
    urlListStateScreen = null;
  }
});

async function onAddGeneric() {
  // Une fiche modifiée est affichée : la quitter pour une création se confirme (§ 15.AI).
  if (!(await confirmLeave())) return;
  formTitle.value = $gettext('Ajouter un élément');

  // Valeurs par défaut : OpenAPI (statiques) puis serveur (dynamiques, voir CRUDMixin.default_get,
  // pendant Odoo default_get()) puis champs fixes ui.json (prioritaires, override explicite).
  const defaults: Record<string, any> = {};
  formFieldsConfig.value.forEach((field: any) => {
    if (field.default !== undefined) {
      defaults[field.key] = field.default;
    }
  });
  const serverDefaults = await api.fetchDefaults(activeAdminModel.value, {});
  Object.assign(defaults, serverDefaults);
  const formPanel = activeLeaf.value?.panels?.find((p: any) => p.component === 'GenericForm');
  if (formPanel?.formConfig?.fixedFields) {
    Object.assign(defaults, formPanel.formConfig.fixedFields);
  }
  formModel.value = defaults;
  selectedRelatedRecords.value = [];
  selectedParentIds.value = [];
  isEditing.value = false;

  if (isListEditableInline.value) {
    const draft = { ...defaults, id: 'new_' + Date.now() };
    if (masterListMode.value === 'server') mainDraftRows.value = [draft, ...mainDraftRows.value];
    else genericItems.value = [draft, ...genericItems.value];
    return;
  }

  if (!isInlineMode.value) {
    showFormModal.value = true;
  } else {
    isAddingInline.value = true;
  }
}

// Fiche ouverte depuis une ligne : une ligne projetée (`?fields=`, listProjection) n'a pas tous les
// champs de la fiche — l'enregistrement complet est relu (une requête), comme le fait déjà la fiche
// pour les champs binaires (§ 15.AR). Une ligne complète sert telle quelle, sans requête.
// Une même relecture demandée deux fois en même temps (clic sur une ligne : `row-click` puis
// `selection-change`) ne part qu'une fois.
// Liste servie par le serveur : la ligne cliquée peut n'être qu'un identifiant (sélection « les N
// lignes correspondantes ») — l'enregistrement est toujours relu. Par paquets de 200 identifiants
// (longueur de l'adresse).
const fullRecordReads = new Map<string, Promise<any[]>>();
const FULL_READ_CHUNK = 200;
async function readFullRecords(items: any[]): Promise<any[]> {
  const ids = items.map((item) => item?.id).filter((id) => typeof id === 'number');
  if ((!isListProjected.value && masterListMode.value !== 'server') || !ids.length) return items.map((item) => ({ ...item }));
  const resource = activeAdminModel.value;
  const key = `${resource}|${ids.join(',')}`;
  let read = fullRecordReads.get(key);
  if (!read) {
    const chunks: number[][] = [];
    for (let i = 0; i < ids.length; i += FULL_READ_CHUNK) chunks.push(ids.slice(i, i + FULL_READ_CHUNK));
    read = Promise.all(chunks.map((chunk) => api.searchGenericList(resource, { offset: 0, limit: chunk.length, filters: { ids: chunk.join(',') } })))
      .then((pages) => pages.flatMap((res) => res.items || []))
      .finally(() => fullRecordReads.delete(key));
    fullRecordReads.set(key, read);
  }
  try {
    const records = await read;
    const byId = new Map(records.map((record: any) => [record.id, record]));
    return items.map((item) => ({ ...item, ...(byId.get(item?.id) || {}) }));
  } catch (e) {
    console.error('Relecture des enregistrements complets impossible', e);
    return items.map((item) => ({ ...item }));
  }
}

// La dernière demande gagne : une relecture plus lente d'une ligne quittée entre-temps est ignorée.
let editRequestSeq = 0;
function onEditGeneric(item: any) {
  const seq = ++editRequestSeq;
  const open = (record: any) => {
    if (seq !== editRequestSeq) return;
    formTitle.value = $gettext("Modifier l'élément");
    formModel.value = record;
    selectedRelatedRecords.value = [];
    isEditing.value = true;
    isAddingInline.value = false;
    if (!isInlineMode.value && !isListEditableInline.value) {
      showFormModal.value = true;
    }
  };
  if ((isListProjected.value || masterListMode.value === 'server') && typeof item?.id === 'number') {
    void readFullRecords([item]).then(([record]) => open(record));
    return;
  }
  open({ ...item });
}

async function onRowClickGeneric(item: any) {
  if (!isInlineMode.value) return;
  // Clic sur la ligne déjà ouverte : rien à recharger — et surtout pas la ligne de la liste par-
  // dessus la saisie en cours, qui serait perdue sans rien demander.
  if (isEditing.value && !isAddingInline.value && formModel.value?.id === item.id) return;
  if (!(await confirmLeave())) return;
  onEditGeneric(item);
}

async function onSelectionChangeGeneric(ids: any[]) {
  selectedParentIds.value = ids;
  isAddingInline.value = false;
  const formPanel = activeLeaf.value?.panels?.find((p: any) => p.component === 'GenericForm');

  if (ids.length > 1) {
    isEditing.value = true; // Activer le mode édition pour modification groupée
    if (formPanel && formPanel.relationName) {
      try {
        const resList = await Promise.all(
          ids.map(id => api.callInstanceMethod(activeAdminModel.value, id, 'ensure_related_record', {
            args: [formPanel.relationName]
          }))
        );
        selectedRelatedRecords.value = resList.filter(Boolean);
      } catch (e) {
        console.error("Échec de la récupération des relations liées", e);
        selectedRelatedRecords.value = [];
      }
    } else {
      // Lignes projetées : les enregistrements complets (valeurs communes de la fiche groupée).
      // Une ligne d'une autre page (sélection « les N lignes correspondantes ») n'est qu'un
      // identifiant : relue comme les autres.
      const rows = ids.map(id => genericItems.value.find(x => x.id === id) ?? (typeof id === 'number' ? { id } : null)).filter(Boolean);
      const seq = ++editRequestSeq;
      // Au-delà de 200 lignes (sélection « les N lignes correspondantes »), les enregistrements ne
      // sont pas relus : la fiche groupée montre les champs vides (pas de valeur commune affichée) et
      // écrit la valeur saisie sur toute la sélection — relire des centaines de fiches complètes
      // coûterait plusieurs mégaoctets.
      const records = rows.length > FULL_READ_CHUNK ? rows.map((row) => ({ ...row })) : await readFullRecords(rows);
      if (seq !== editRequestSeq) return;
      selectedRelatedRecords.value = records;
    }
    formModel.value = {};
  } else if (ids.length === 1) {
    selectedRelatedRecords.value = [];
    const item = genericItems.value.find(x => x.id === ids[0])
      ?? (masterListMode.value === 'server' && typeof ids[0] === 'number' ? { id: ids[0] } : undefined);
    if (item) {
      if (formPanel && formPanel.relationName) {
        try {
          const res = await api.callInstanceMethod(activeAdminModel.value, item.id, 'ensure_related_record', {
            args: [formPanel.relationName]
          });
          if (res) {
            formModel.value = { ...res };
            isEditing.value = true;
          } else {
            formModel.value = {};
            isEditing.value = false;
          }
        } catch (e) {
          console.error("Échec de la récupération de la relation liée", e);
          formModel.value = {};
          isEditing.value = false;
        }
      } else if (isInlineMode.value || !isEditModalDisabled.value) {
        // `isInlineMode.value ||` : `disableEditModal` (ui.json) veut dire « ne pas OUVRIR LA POPIN
        // d'édition au clic sur une ligne » — pas « ne pas charger l'enregistrement ». Sur une
        // feuille liste + formulaire (le cas de la plupart des fiches : enseignants, classes…), la
        // sélection restait sans effet sur le formulaire, qui demeurait vierge : « Enregistrer »
        // CRÉAIT alors un nouvel enregistrement au lieu de mettre à jour celui qu'on croyait
        // modifier. Aucun risque de popin intempestive ici, `onEditGeneric` ne l'ouvre lui-même que
        // hors mode inline (voir sa dernière ligne).
        //
        // Le défaut était intermittent, donc particulièrement trompeur : tant que `activeLeaf`
        // n'était pas encore résolu au moment où la sélection remontait (course entre le chargement
        // des menus et celui de la liste), le `computed` retombait sur `false` et le formulaire se
        // remplissait — le comportement correct arrivait par accident.
        onEditGeneric(item);
      }
    }
  } else {
    selectedRelatedRecords.value = [];
    formModel.value = {};
    isEditing.value = false;
  }
}

// `true` si l'enregistrement a abouti : GenericForm.vue (saveHandler) en a besoin pour savoir que sa
// saisie est enregistrée, et la garde des modifications non enregistrées pour savoir si l'on peut
// quitter la page (voir useUnsavedChanges.ts).
async function onSubmitGeneric(value: Record<string, any>): Promise<boolean> {
  // Déterminer la ressource réelle en fonction de l'inline form panel, sinon fallback sur activeAdminModel
  const formPanel = activeLeaf.value?.panels?.find((p: any) => p.component === 'GenericForm');
  const targetResource = (isInlineMode.value && formPanel?.resourceKey) || activeAdminModel.value;

  try {
    if (selectedParentIds.value.length > 1) {
      if (Object.keys(value).length === 0) {
        showNotification('info', $gettext('Aucun champ modifié n\'a été détecté.'));
        return true;
      }
      // Capture les réponses serveur (pas le payload envoyé) pour chaque ligne : même raison que
      // pour l'édition simple plus bas dans cette fonction — un champ peut être recalculé côté
      // backend en effet de bord (ex: Service.weekly_duration_split_minutes régénère ses
      // ServiceRepartition liées), et s'y fier laissait l'affichage local périmé jusqu'à un F5.
      // Reste vide pour la branche relationName ci-dessous : elle édite une ressource différente
      // de activeAdminModel.value, donc le merge local qui suit est de toute façon ignoré.
      let updatedItems: any[] = [];
      if (formPanel && formPanel.relationName) {
        await Promise.all(
          selectedParentIds.value.map(async (parentId) => {
            const res = await api.callInstanceMethod(activeAdminModel.value, parentId, 'ensure_related_record', {
              args: [formPanel.relationName]
            });
            if (res && res.id) {
              await api.updateGenericItem(targetResource, res.id, value);
            }
          })
        );
      } else {
        updatedItems = await Promise.all(
          selectedParentIds.value.map(id => api.updateGenericItem(targetResource, id, value))
        );
      }
      showNotification('success', $gettext('Ressources modifiées en masse avec succès !'));

      // Update local state directly instead of full reload if we modified the main resource
      if (targetResource === activeAdminModel.value) {
        selectedParentIds.value.forEach((id, index) => {
          updateMainRow(id, (row) => ({ ...row, ...(updatedItems[index] || value) }));
        });
      }

      await onSelectionChangeGeneric([...selectedParentIds.value]);
    } else if (isEditing.value) {
      // Capture et réutilise la réponse serveur (pas le payload envoyé) : une mise à jour peut
      // déclencher des effets de bord côté backend sur d'AUTRES champs que ceux soumis (ex:
      // Service.weekly_duration_split_minutes régénère ses ServiceRepartition liées) — se fier au
      // payload soumis pour rafraîchir l'affichage local laissait ces champs dérivés périmés à
      // l'écran jusqu'à un F5.
      const updated = await api.updateGenericItem(targetResource, value.id, value);
      showNotification('success', $gettext('Ressource modifiée avec succès !'));
      // Pas d'invalidation directe de targetResource ici : le dispatch resource:mutated
      // juste en dessous s'en charge déjà (son handler l'appelle inconditionnellement pour la
      // ressource mutée) — l'appeler aussi ici doublait le nombre de requêtes réseau déclenchées
      // par cette sauvegarde sans le moindre bénéfice (voir architecture.md §15.T). Le nom des
      // lignes liées régénérées par le serveur (ex: repartition_ids -> service_repartitions) arrive
      // avec l'enregistrement renvoyé (`relation_names`) : rien à recharger pour les nommer.

      // Update local state directly instead of full reload if we modified the main resource
      if (targetResource === activeAdminModel.value) {
        updateMainRow(value.id, (row) => ({ ...row, ...updated }));
      }

      if (isInlineMode.value) {
        // En mode inline, on conserve l'élément sélectionné actif
        if (formPanel?.relationName && selectedParentIds.value.length === 1) {
          // Recharger le record lié au parent actuellement sélectionné
          const res = await api.callInstanceMethod(activeAdminModel.value, selectedParentIds.value[0], 'ensure_related_record', {
            args: [formPanel.relationName]
          });
          if (res) {
            formModel.value = { ...res };
            isEditing.value = true;
          }
        } else {
          formModel.value = { ...updated };
          isEditing.value = true;
        }
      } else {
        showFormModal.value = false;
        formModel.value = {};
        isEditing.value = false;
      }
    } else {
      const created = await api.createGenericItem(targetResource, value);
      showNotification('success', $gettext('Ressource créée avec succès !'));
      // Pas d'invalidation directe de targetResource ici : le dispatch resource:mutated
      // juste en dessous s'en charge déjà (voir la même remarque plus haut dans cette fonction).

      // Full reload on creation since there might be server-generated fields or ordering changes
      // (liste servie par le serveur : `resource:mutated`, en fin de fonction, la recharge).
      if (masterListMode.value !== 'server') await loadGenericItems();

      showFormModal.value = false;
      if (isInlineMode.value) {
        // La fiche reste sur l'enregistrement qu'on vient de créer, et passe en modification —
        // symétrique de la branche « mise à jour » ci-dessus. Auparavant le formulaire était vidé :
        // l'utilisateur voyait une notification de succès ET tous ses champs disparaître, ce qui se
        // lit comme un échec (« rien n'a été enregistré »), et le clic suivant sur « Enregistrer »
        // aurait créé un SECOND enregistrement. On repart de la réponse du serveur, jamais du
        // payload soumis : la création calcule des valeurs par défaut et des champs dérivés que
        // seule cette réponse porte.
        formModel.value = { ...created };
        selectedParentIds.value = created?.id ? [created.id] : [];
        isEditing.value = true;
      } else {
        // Hors mode inline, la création se fait dans une popin : la refermer suffit, la liste
        // rechargée juste au-dessus montre déjà le nouvel enregistrement.
        formModel.value = {};
        isEditing.value = false;
      }
    }
    window.dispatchEvent(new CustomEvent('resource:mutated', { 
      detail: { resource_name: targetResource || activeAdminModel.value } 
    }));
    return true;
  } catch (err: any) {
    notificationStore.showError(err, $gettext('Impossible d\'enregistrer la ressource.'));
    return false;
  }
}

async function onUpdateGenericInline(item: any) {
  // Optimistic UI update: on applique la modif localement tout de suite
  const current = mainDraftRows.value.find(x => x.id === item.id) ?? genericItems.value.find(x => x.id === item.id);
  const oldItem = current ? { ...current } : null;
  if (current) updateMainRow(item.id, () => item);

  try {
    if (String(item.id).startsWith('new_')) {
      const payload = { ...item };
      delete payload.id;
      const created = await api.createGenericItem(activeAdminModel.value, payload);
      if (mainDraftRows.value.some(x => x.id === item.id)) {
        // Liste servie par le serveur : le brouillon disparaît, la ligne créée arrive avec la page
        // rechargée (resource:mutated), à sa place dans l'ordre de la liste — comme Odoo.
        mainDraftRows.value = mainDraftRows.value.filter(x => x.id !== item.id);
      } else if (current) {
        updateMainRow(item.id, () => created);
      }
      // Pas d'invalidation directe ici : le dispatch resource:mutated en fin de fonction
      // s'en charge déjà (voir la même remarque dans onSubmitGeneric plus haut).
      showNotification('success', $gettext('Élément créé directement !'));
    } else {
      // Capture et réutilise la réponse serveur (pas le payload envoyé) : une mise à jour peut
      // déclencher des effets de bord côté backend sur d'AUTRES champs que ceux soumis (ex:
      // Service.weekly_duration_split_minutes régénère ses ServiceRepartition liées, dont les IDs
      // changent) — s'en tenir au payload soumis laissait genericItems[idx] à jamais périmé.
      const updated = await api.updateGenericItem(activeAdminModel.value, item.id, item);
      if (current) updateMainRow(item.id, () => updated);
      // Pas d'invalidation directe ici non plus (voir juste au-dessus dans cette même fonction) :
      // le dispatch resource:mutated en fin de fonction s'en charge déjà. Le nom des lignes liées
      // régénérées arrive avec l'enregistrement renvoyé (`relation_names`).
      showNotification('success', $gettext('Élément mis à jour directement !'));
    }

    window.dispatchEvent(new CustomEvent('resource:mutated', {
      detail: { resource_name: activeAdminModel.value }
    }));
  } catch (err: any) {
    notificationStore.showError(err, $gettext('Échec de l\'enregistrement en ligne.'));
    // En cas d'erreur, on restaure l'ancienne valeur, sauf si c'est une nouvelle ligne (pour ne pas perdre la saisie)
    if (oldItem && !String(item.id).startsWith('new_')) {
      updateMainRow(item.id, () => oldItem);
    }
  }
}

// Panneau détail : même chemin que la liste principale (annulation d'une ligne provisoire,
// confirmation, impact annoncé par le serveur), sur la ressource du panneau détail.
async function onDeleteDetailGeneric(item: any) {
  const detailPanel = getDetailPanel();
  if (!detailPanel?.resourceKey) return;
  const server = isDetailServerList(detailPanel);
  await deleteRecords([item], { resource: detailPanel.resourceKey, list: server ? detailDraftRows : detailListItems, isMain: false, server });
}

async function onDeleteGeneric(item: any) {
  await deleteRecords([item]);
}

// Supprimer la sélection (voir architecture.md § 15.AJ) : depuis la barre d'actions de la liste
// (`delete-many` de GenericList) ou le menu « Actions » d'une fiche en édition groupée.
async function onDeleteManyGeneric(items: any[]) {
  await deleteRecords(items);
}

function recordLabel(item: any): string {
  return item.display_name || item.name || item.code || $gettext('cet élément');
}

// Un seul chemin pour supprimer un ou plusieurs enregistrements de la ressource affichée :
// confirmation, puis suppression — DELETE /{id} pour un seul, une requête unique tout-ou-rien pour
// plusieurs ; l'impact éventuel est annoncé et appliqué par le serveur (voir performDelete).
// Liste visée par une suppression : la liste principale (ressource affichée, fiche associée), ou
// celle du panneau détail (`isMain` faux : ni la fiche ni la liste principale ne sont touchées).
// `server` : liste servie par le serveur — `list` n'en porte que les brouillons, ses pages se
// rechargent par l'invalidation de la ressource.
interface DeleteTarget { resource: string; list: Ref<any[]>; isMain: boolean; server?: boolean }

// Liste principale : ses brouillons (liste servie par le serveur) ou ses lignes en mémoire.
function mainDeleteTarget(): DeleteTarget {
  const server = masterListMode.value === 'server';
  return { resource: activeAdminModel.value, list: server ? mainDraftRows : genericItems, isMain: true, server };
}

async function deleteRecords(items: any[], target: DeleteTarget = mainDeleteTarget()) {
  // Lignes pas encore enregistrées (id provisoire « new_… », saisie directe) : leur ajout est
  // annulé — retirées de la page, sans confirmation ni appel au serveur. Sans ce tri, la corbeille
  // (devenue « Annuler l'ajout », GenericListRow.vue) d'une telle ligne ne faisait rien.
  const drafts = new Set(items.filter(isDraftRecord).map(item => item.id));
  if (drafts.size) target.list.value = target.list.value.filter(item => !drafts.has(item.id));
  const resource = target.resource;
  const ids: number[] = items.map(item => item.id).filter((id: any) => typeof id === 'number');
  if (!ids.length) return;
  const many = ids.length > 1;

  // La suppression est une seule requête, une seule transaction : si elle a des effets ailleurs
  // (cours retirés de la grille par la suppression d'un professeur, d'une salle…), le serveur les
  // applique dans la même transaction, après les avoir fait confirmer (409 `confirmation_required`,
  // boîte SaveConfirmationDialog ouverte par services/api.ts) — audit d'architecture, SEP-4.
  const performDelete = async (): Promise<boolean> => {
    const result = many ? await api.deleteGenericItems(resource, ids) : await api.deleteGenericItem(resource, ids[0]);
    // La saisie en cours portait sur un enregistrement supprimé : plus rien à enregistrer (sans
    // quoi la sélection qui change ensuite dans la liste demanderait confirmation). Pas pour le
    // panneau détail : la fiche ouverte est celle de la liste principale.
    if (target.isMain) discardUnsavedChanges();
    return Boolean(result?.confirmed);
  };
  // Après la suppression : la liste principale et sa fiche se rechargent ; le panneau détail retire
  // simplement les lignes supprimées (le maître et sa sélection restent tels quels).
  const refreshAfterDelete = async () => {
    if (target.isMain) {
      showFormModal.value = false;
      formModel.value = {};
      // Liste servie par le serveur : `resource:mutated` (juste après) la recharge.
      if (!target.server) await loadGenericItems();
    } else if (!target.server) {
      // Liste détail en mémoire : les lignes supprimées en sont retirées ; servie par le serveur,
      // sa page se recharge par l'invalidation de la ressource.
      const deleted = new Set<any>(ids);
      target.list.value = target.list.value.filter(item => !deleted.has(item.id));
    }
  };

  // Confirmation générique (ConfirmModal.vue) plutôt que window.confirm() — voir
  // onConfirmPendingDelete pour l'exécution réelle.
  deleteConfirmMessage.value = many
    ? $gettext('Voulez-vous vraiment supprimer ces %{count} éléments ? Cette action est irréversible.', { count: ids.length })
    : $gettext('Voulez-vous vraiment supprimer « %{name} » ? Cette action est irréversible.', { name: recordLabel(items[0]) });
  pendingDeleteCallback.value = async () => {
    const withImpact = await performDelete();
    showNotification('success', many
      ? $gettext('%{count} éléments supprimés avec succès !', { count: ids.length })
      : $gettext('Ressource supprimée avec succès !'));
    if (withImpact) {
      // Des données d'autres écrans ont changé (cours retirés de la grille). Séquentiel, pas
      // fire-and-forget : invalidateResourceCache(resource) et le rechargement des modules peuvent cibler
      // la MÊME clé de cache (ex: resource === 'teachers', aussi rechargée par la grille) — lancés
      // en parallèle, TanStack Query annule l'un des deux fetchQuery en vol (voir architecture.md
      // §15.T sur cette même classe de course au montage).
      await invalidateResourceCache(resource);
      await refreshAfterDelete();
      await reloadModuleData();
      return;
    }
    // Pas d'invalidation directe ici : le dispatch resource:mutated juste en dessous s'en
    // charge déjà (voir la même remarque dans onSubmitGeneric plus haut).
    refreshAfterDelete();
    window.dispatchEvent(new CustomEvent('resource:mutated', {
      detail: { resource_name: resource }
    }));
  };
  showDeleteConfirmModal.value = true;
}

// Duplication (voir architecture.md § 15.AM). « Dupliquer » n'est proposé que si le modèle le
// permet (schéma : `copyable: false` pour un modèle non duplicable) et que l'utilisateur a le droit
// de création sur la ressource (`panel.access.create`, posé par /api/ui/tree). Simple affichage :
// le serveur revérifie tout à l'appel.
function isDuplicable(resource: string | undefined, panel?: any): boolean {
  if (!resource) return false;
  if (panel?.access && panel.access.create === false) return false;
  return resourceSchema.isCopyable(resource);
}

// Fiche en panneau : seulement quand elle montre un enregistrement de la ressource affichée — pas
// une fiche liée (`relationName`, ex. les vœux d'un enseignant), que duplicateRecords ne vise pas.
function isFormPanelDuplicable(panel: any): boolean {
  if (panel?.relationName) return false;
  if (panel?.resourceKey && panel.resourceKey !== activeAdminModel.value) return false;
  return isDuplicable(activeAdminModel.value, panel);
}

// Panneau liste de la feuille affichée : ses droits valent pour la popin de repli de la même ressource.
const activeListPanel = computed(() => activeLeaf.value?.panels?.find((p: any) => p.component === 'GenericList'));

// Un seul chemin pour dupliquer un ou plusieurs enregistrements de la ressource affichée (menu
// « Actions » de la liste ou de la fiche) : une seule requête, tout ou rien, puis sélection des
// copies — une copie s'ouvre dans la fiche, plusieurs passent en édition groupée.
async function duplicateRecords(items: any[]) {
  const resource = activeAdminModel.value;
  const ids: number[] = items.map(item => item.id).filter((id: any) => typeof id === 'number');
  if (!ids.length) return;
  // On duplique ce qui est enregistré : une saisie en cours se décide d'abord (§ 15.AI).
  if (!(await confirmLeave())) return;
  try {
    const copies = await api.copyGenericItems(resource, ids);
    showNotification('success', copies.length > 1
      ? $gettext('%{count} éléments dupliqués.', { count: copies.length })
      : $gettext('Élément dupliqué.'));
    showFormModal.value = false;
    // Liste servie par le serveur : `resource:mutated` (juste après) la recharge.
    if (masterListMode.value !== 'server') await loadGenericItems();
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: resource } }));
    if (isInlineMode.value) {
      // GenericList applique cette sélection (voir son watch sur initialSelectedIds), puis
      // `selection-change` charge la fiche par le chemin ordinaire.
      urlSelectedIds.value = copies.map(copy => copy.id);
    } else if (copies.length === 1) {
      onEditGeneric(copies[0]);
    }
  } catch (err: any) {
    notificationStore.showError(err, $gettext('Impossible de dupliquer.'));
  }
}

// Confirmation de ConfirmModal (voir deleteRecords) : exécute pendingDeleteCallback. Une
// confirmation d'impact refusée ensuite (api.ConfirmationCancelledError) n'est pas une erreur.
async function onConfirmPendingDelete() {
  showDeleteConfirmModal.value = false;
  let deleted = false;
  if (pendingDeleteCallback.value) {
    try {
      await pendingDeleteCallback.value();
      deleted = true;
    } catch (err: any) {
      if (!(err instanceof api.ConfirmationCancelledError)) {
        notificationStore.showError(err, $gettext('Échec de l\'opération de suppression.'));
      }
    } finally {
      pendingDeleteCallback.value = null;
    }
  }
  settlePendingDelete(deleted);
}

function onCancelPendingDelete() {
  showDeleteConfirmModal.value = false;
  pendingDeleteCallback.value = null;
  settlePendingDelete(false);
}

// Largeur des colonnes : mesure réelle (canvas) dans la police de l'interface (`--font-sans`, voir
// utils/measureText.ts), la même que le texte affiché en cellule (.body-td, 13px).

// Configurations dynamiques de colonnes pour GenericList
// `requestedKeys` : clés explicitement nommées par le panneau (voir TECHNICAL_FIELD_KEYS) — seules
// celles-là ramènent un champ technique dans la liste des candidats.
function buildColumnsConfig(model: string, items: any[], requestedKeys: Set<string> = new Set()) {
  // --- GÉNÉRATION DYNAMIQUE VIA OPENAPI (LOW-CODE) ---
  {
    const schema = resourceSchema.schema(model, 'ReadPayload');
    if (schema && schema.properties) {
      const dynamicColumns = [];
      for (const [key, prop] of Object.entries(schema.properties)) {
        // display_name et les champs de support (info={"hidden": True}) ne sont jamais des colonnes.
        // Les champs techniques (id, audit) ne le sont que si la vue les demande explicitement.
        if (key === 'display_name' || prop.hidden === true) continue;
        if (TECHNICAL_FIELD_KEYS.has(key) && !requestedKeys.has(key)) continue;

        let colWidth = prop.list_width;
        if (!colWidth && prop.widget === 'relation_browser') {
          // Un bouton résumé « 12 élèves » + loupe (voir RelationBrowserField.vue, audit § 3.5) :
          // jamais de calcul par contenu, qui se baserait sur la liste des libellés liés
          // (potentiellement très longue) alors que la cellule n'affiche que ce résumé.
          colWidth = 120;
        }
        if (!colWidth) {
          const { type: baseType, format: baseFormat } = jsonTypeOf(prop);

          if (baseType === 'boolean') colWidth = 100;
          // prop.ui_type, jamais key === 'color' : un champ nommé "color" sans "type": "color"
          // explicite côté backend doit rester un champ texte brut, pas se voir imposer un widget
          // par magie de nommage (voir architecture.md).
          else if (prop.ui_type === 'color') colWidth = 80;
          else if (prop.ui_type === 'duration') colWidth = 100;
          // prop.ui_type en repli : un TransientModel (ex: TrmdLine) n'a pas de "type" JSON-Schema
          // réel (Optional[Any], voir generic.py::make_pydantic_model) — seul ui_type porte
          // l'information "nombre" pour ces champs, sans quoi ils retombaient dans le calcul par
          // longueur de contenu ci-dessous (beaucoup trop large pour une simple valeur numérique).
          else if (baseType === 'integer' || baseType === 'number' || prop.ui_type === 'number') colWidth = 100;
          else if (baseFormat === 'date-time' || baseFormat === 'date') colWidth = 160;
          else {
            // Calcul dynamique basé sur le contenu réel des données — largeur de texte mesurée
            // (measureTextWidth), pas une estimation par nombre de caractères.
            let maxTextWidth = measureTextWidth(prop.title || key);

            for (const item of (items || []).slice(0, 100)) {
              const val = item[key];
              if (val !== undefined && val !== null) {
                let strVal = '';

                // Clé étrangère : le nom lu dans la ligne (`relation_names`).
                if (relationTarget(prop)) {
                  const nameOf = (v: any) => relationNameOf(item, key, v) ?? String(v);
                  strVal = Array.isArray(val) ? val.map(nameOf).join(', ') : nameOf(val);
                } else {
                  strVal = Array.isArray(val) ? val.join(', ') : String(val);
                }

                const textWidth = measureTextWidth(strVal);
                if (textWidth > maxTextWidth) {
                  maxTextWidth = textWidth;
                }
              }
            }
            // + 60px pour marges/icônes de l'en-tête (padding, indicateur de tri) — voir .header-th
            // (min 150px, max 500px)
            colWidth = Math.min(Math.max(Math.ceil(maxTextWidth) + 60, 150), 500);
          }
        }

        dynamicColumns.push({
          key: key,
          label: prop.title || key,
          width: colWidth || undefined // Si manquant, GenericList fera un width: auto
        });
      }
      return dynamicColumns;
    }
  }
  // ---------------------------------------------------
  return [];
}

const columnsConfig = computed(() => buildColumnsConfig(
  activeAdminModel.value,
  genericItems.value,
  configuredColumnKeys(activeLeaf.value?.panels?.find((p: any) => p.component === 'GenericList' && p.role !== 'detail')),
));

// --- Panneau "détail" : une seconde GenericList indépendante dans le même onglet, filtrée par
// la sélection courante du panneau "maître" (ex: Services par classe -> Divisions | Services).
const detailListItems = ref<any[]>([]);
const detailListLoading = ref(false);
// Liste détail servie par le serveur (ressource qu'il sait chercher, audit SEP-5 temps 2) : son
// domaine — les valeurs du champ du maître (`filterFromMasterField`) dans `filterByField` —, ses
// brouillons de saisie directe. `null` : pas de maître choisi (rien à afficher) ; liste annexe (sans
// filtre) : tout.
const detailFilterValues = shallowRef<unknown[] | null>(null);
const detailDraftRows = shallowRef<ListRow[]>([]);
// Ce que la liste détail lit de son panneau (ui.json).
interface DetailPanelLike {
  resourceKey?: string;
  listConfig?: { filterFromMasterField?: string; filterByField?: string };
}
function isDetailServerList(panel: DetailPanelLike | undefined = getDetailPanel()): boolean {
  return !!panel?.resourceKey && resourceSchema.isSearchable(panel.resourceKey);
}
const detailListSource = computed<ServerListSource | null>(() => {
  const panel = getDetailPanel();
  if (!panel || !isDetailServerList(panel)) return null;
  if (isUnfilteredDetail(panel)) return { resource: panel.resourceKey };
  const field = panel.listConfig?.filterByField;
  return { resource: panel.resourceKey, domain: [[field, 'in', detailFilterValues.value || []]] };
});
watch(() => getDetailPanel()?.resourceKey, () => { detailDraftRows.value = []; });

function getDetailPanel() {
  return activeLeaf.value?.panels?.find((p: any) => p.component === 'GenericList' && p.role === 'detail');
}

// Panneau détail sans champ de filtre (ni `filterFromMasterField` ni `filterByField`) : liste
// annexe qui montre TOUTE sa ressource, quelle que soit la sélection de la liste principale — ex.
// les temps de trajet sous la liste des sites (architecture.md § 15.E, « Liste annexe »).
function isUnfilteredDetail(panel: any): boolean {
  return !!panel && !panel.listConfig?.filterFromMasterField && !panel.listConfig?.filterByField;
}

const detailColumnsConfig = computed(() => {
  const detailPanel = getDetailPanel();
  if (!detailPanel) return [];
  return buildColumnsConfig(detailPanel.resourceKey, detailListItems.value, configuredColumnKeys(detailPanel));
});

async function loadDetailListItems() {
  const detailPanel = getDetailPanel();
  if (!detailPanel) {
    detailListItems.value = [];
    return;
  }
  // Schéma pas encore chargé : on ne sait pas si le serveur cherche dans la ressource (sinon, elle
  // serait lue entière) — relancé à son arrivée (watch plus bas).
  if (!resourceSchema.loaded.value) return;
  // Liste servie par le serveur : GenericList charge ses pages (source detailListSource) ; il ne
  // reste ici qu'à lire les valeurs du maître qui la filtrent.
  // Ses écritures la rechargent par l'invalidation de sa ressource (resource:mutated).
  if (isDetailServerList(detailPanel)) {
    detailFilterValues.value = isUnfilteredDetail(detailPanel) ? null : await masterFilterValues(detailPanel);
    return;
  }
  if (isUnfilteredDetail(detailPanel)) {
    // Spinner au premier chargement seulement : recharger après une modification de la liste
    // principale (suppression en cascade…) ne fait pas clignoter la liste annexe.
    detailListLoading.value = detailListItems.value.length === 0;
    try {
      detailListItems.value = (await api.fetchAllGenericItems(detailPanel.resourceKey)).items;
    } catch (err: any) {
      notificationStore.showError(err, $gettext('Erreur lors du chargement de la liste détaillée'));
      detailListItems.value = [];
    } finally {
      detailListLoading.value = false;
    }
    return;
  }
  if (selectedParentIds.value.length !== 1) {
    detailListItems.value = [];
    return;
  }
  const masterItem = genericItems.value.find(x => x.id === selectedParentIds.value[0]);
  const masterField = detailPanel.listConfig?.filterFromMasterField;
  const filterField = detailPanel.listConfig?.filterByField;
  if (!masterItem || !masterField || !filterField) {
    detailListItems.value = [];
    return;
  }
  const masterVal = masterItem[masterField];
  const filterValues = Array.isArray(masterVal) ? masterVal : (masterVal !== undefined && masterVal !== null ? [masterVal] : []);
  if (filterValues.length === 0) {
    detailListItems.value = [];
    return;
  }

  detailListLoading.value = true;
  try {
    // Filtrage côté client sur l'ensemble des valeurs du champ maître (ex: tous les service_ids
    // d'une classe, pas seulement le premier) : le endpoint générique ne filtre que sur une valeur
    // scalaire, donc on récupère la liste complète puis on garde les lignes dont filterField
    // correspond à l'une des valeurs du maître.
    const res = await api.fetchAllGenericItems(detailPanel.resourceKey);
    const filterSet = new Set(filterValues);
    detailListItems.value = res.items.filter((item: any) => filterSet.has(item[filterField]));
  } catch (err: any) {
    notificationStore.showError(err, $gettext('Erreur lors du chargement de la liste détaillée'));
    detailListItems.value = [];
  } finally {
    detailListLoading.value = false;
  }
}

watch(activeLeaf, () => { detailListItems.value = []; });
watch([genericItems, activeLeaf, () => resourceSchema.loaded.value], loadDetailListItems);
// La sélection ne filtre pas une liste annexe : inutile de la recharger.
watch(selectedParentIds, () => {
  if (!isUnfilteredDetail(getDetailPanel())) loadDetailListItems();
});

// Valeurs du champ du maître qui filtrent la liste détail (ex. tous les service_ids d'une classe) :
// lues sur la ligne du maître affichée, sinon sur l'enregistrement relu par son id (ligne d'une autre
// page). `null` : pas exactement un maître choisi.
async function masterFilterValues(detailPanel: DetailPanelLike): Promise<unknown[] | null> {
  if (selectedParentIds.value.length !== 1) return null;
  const masterField = detailPanel.listConfig?.filterFromMasterField;
  if (!masterField || !detailPanel.listConfig?.filterByField) return null;
  const id = selectedParentIds.value[0];
  let master = genericItems.value.find(x => x.id === id);
  if ((!master || !(masterField in master)) && typeof id === 'number') [master] = await readFullRecords([{ id }]);
  const value = master?.[masterField];
  return Array.isArray(value) ? value : (value !== undefined && value !== null ? [value] : []);
}

// Ajout d'une ligne dans le panneau détail : crée un brouillon local (id "new_...", non
// persisté), pré-rempli avec les valeurs par défaut OpenAPI puis serveur (voir CRUDMixin.default_get,
// backend/app/core/models/base.py — pendant de default_get() côté Odoo). Le contexte transmis (ressource
// + id de la sélection maître) est un contrat libre entre le frontend et default_get() côté modèle,
// pas une config déclarée dans ui.json. La ligne n'est réellement créée côté serveur qu'à la
// première édition inline (voir onUpdateDetailGenericInline).
async function onAddDetailGeneric() {
  const detailPanel = getDetailPanel();
  if (!detailPanel || (!isUnfilteredDetail(detailPanel) && selectedParentIds.value.length !== 1)) return;

  const masterPanel = activeLeaf.value?.panels?.find((p: any) => p.component === 'GenericList' && p.role !== 'detail');
  const masterItem = genericItems.value.find(x => x.id === selectedParentIds.value[0]);

  // Valeurs par défaut : OpenAPI (statiques) puis serveur (dynamiques, voir default_get).
  const newItem: Record<string, any> = {};
  getFormFieldsConfig(detailPanel.resourceKey, detailPanel).forEach((field: any) => {
    if (field.default !== undefined) {
      newItem[field.key] = field.default;
    }
  });
  const masterId = masterItem?.id ?? (selectedParentIds.value.length === 1 ? selectedParentIds.value[0] : undefined);
  const context = masterPanel && masterId !== undefined ? { resource: masterPanel.resourceKey, id: masterId } : {};
  const serverDefaults = await api.fetchDefaults(detailPanel.resourceKey, context);
  Object.assign(newItem, serverDefaults);

  const draft = { ...newItem, id: 'new_' + Date.now() };
  if (isDetailServerList(detailPanel)) detailDraftRows.value = [draft, ...detailDraftRows.value];
  else detailListItems.value.unshift(draft);
}

// Une ligne de la liste détail remplacée sur place : brouillon, page en cache, ou tableau en mémoire.
function updateDetailRow(resource: string, id: unknown, patch: (row: ListRow) => ListRow) {
  const draftIdx = detailDraftRows.value.findIndex(x => x.id === id);
  if (draftIdx !== -1) {
    const next = [...detailDraftRows.value];
    next[draftIdx] = patch(next[draftIdx]);
    detailDraftRows.value = next;
    return;
  }
  if (isDetailServerList()) {
    patchCachedRows(queryClient, resource, id, patch);
    return;
  }
  const idx = detailListItems.value.findIndex(x => x.id === id);
  if (idx !== -1) detailListItems.value[idx] = patch(detailListItems.value[idx]);
}

async function onUpdateDetailGenericInline(item: any) {
  const detailPanel = getDetailPanel();
  if (!detailPanel) return;

  // Optimistic UI update: on applique la modif localement tout de suite
  const resource = detailPanel.resourceKey;
  const current = detailDraftRows.value.find(x => x.id === item.id) ?? detailListItems.value.find(x => x.id === item.id);
  const oldItem = current ? { ...current } : null;
  if (current) updateDetailRow(resource, item.id, () => item);

  try {
    if (String(item.id).startsWith('new_')) {
      const payload = { ...item };
      delete payload.id;
      const created = await api.createGenericItem(resource, payload);
      if (detailDraftRows.value.some(x => x.id === item.id)) {
        detailDraftRows.value = detailDraftRows.value.filter(x => x.id !== item.id);
      } else if (current) {
        updateDetailRow(resource, item.id, () => created);
      }
      showNotification('success', $gettext('Élément créé directement !'));
    } else {
      // Capture et réutilise la réponse serveur (pas le payload envoyé) — voir même correctif dans
      // onUpdateGenericInline juste au-dessus.
      const updated = await api.updateGenericItem(resource, item.id, item);
      if (current) updateDetailRow(resource, item.id, () => updated);
      showNotification('success', $gettext('Élément mis à jour directement !'));
    }
    window.dispatchEvent(new CustomEvent('resource:mutated', {
      detail: { resource_name: detailPanel.resourceKey }
    }));
  } catch (err: any) {
    notificationStore.showError(err, $gettext('Échec de l\'enregistrement en ligne.'));
    if (oldItem && !String(item.id).startsWith('new_')) {
      updateDetailRow(resource, item.id, () => oldItem);
    }
  }
}

// Lecture seule automatique pilotée par les droits (voir architecture.md, moteur de droits) :
// /api/ui/menus calcule panel.access.readOnly par panel (pas de droit d'écriture sur la ressource
// visée) — fusionné ici dans les flags listConfig/formConfig déjà existants (architecture.md
// §15.E/W), jamais un nouveau mécanisme : GenericList.vue/GenericForm.vue n'ont besoin d'aucune
// modification, ils honorent déjà ces flags depuis leur configuration ui.json statique.
function accessAwareListConfig(panel: any) {
  if (!panel?.access?.readOnly) return panel?.listConfig;
  return { ...panel.listConfig, editableInline: false, disableAdd: true, disableDelete: true };
}
function accessAwareFormConfig(panel: any) {
  if (!panel?.access?.readOnly) return panel?.formConfig;
  return { ...panel.formConfig, editableForm: false, deletable: false };
}

// Configurations dynamiques de champs pour GenericForm
// `panel` : le panneau qui consomme ces champs — sert uniquement à savoir quels champs TECHNIQUES
// il réclame explicitement (voir TECHNICAL_FIELD_KEYS). Les clés sont cherchées dans les deux
// configurations possibles, un même panneau pouvant être une liste (colonnes) ou un formulaire.
function getFormFieldsConfig(resourceKey?: string, panel?: any) {
  const model = resourceKey || activeAdminModel.value;
  const requestedKeys = new Set([...configuredFieldKeys(panel), ...configuredColumnKeys(panel)]);
  const schoolOptions = schoolsList.value.map(s => ({ value: s.id, label: s.name }));
  const periodTypeOptions = periodTypesList.value.map(pt => ({ value: pt.id, label: pt.name || pt.label }));

  // Options des champs horaires : heures de la grille, fournies par le module qui la porte
  // (timetable_base).
  const [timeOptionsHook] = getModuleHooks('formTimeOptions');
  const timeOptions = timeOptionsHook ? timeOptionsHook() : [];

  // --- GÉNÉRATION DYNAMIQUE VIA LE SCHÉMA PUBLIÉ (services/resourceSchema.ts, audit GEN-2) ---
  {
    const schema = resourceSchema.schema(model);
    if (schema && schema.properties) {
      const dynamicFields: any[] = [];
      const requiredFields = schema.required || [];
      for (const [key, prop] of Object.entries(schema.properties)) {
        if (key === 'id' || key === 'display_name' || prop.hidden === true) continue; // On masque l'ID, display_name et les champs de support (info={"hidden": True}) dans le formulaire

        // Type d'interface lu par le service de schéma : un champ facultatif (`anyOf`) garde son
        // type, son format (une date reste une date) et sa ressource liée.
        const derived = interfaceTypeOf(prop);
        let fieldType = derived.type;
        const resourceName = derived.resource;
        // Une relation n'a pas d'options : ses choix sont cherchés au serveur par le widget
        // (`name_search`, audit FRONT-1), le nom de sa valeur vient de la ligne (`relation_names`).
        let options = resourceName ? undefined : (prop.options || undefined);
        if (fieldType === 'time') { fieldType = 'select'; options = timeOptions; }

        dynamicFields.push({
          key: key,
          label: prop.title || key,
          // info={"label": None} côté modèle (voir generic.py::_apply_label) : libellé
          // explicitement supprimé, à distinguer d'un libellé simplement non déclaré. Porté par un
          // drapeau séparé plutôt qu'en mettant `label` à null, pour que ce choix ne concerne QUE
          // la fiche (GenericForm) : les colonnes de liste, construites par buildColumnsConfig,
          // continuent de retomber sur le nom du champ, une colonne sans en-tête n'ayant pas de
          // sens.
          labelHidden: prop.label === null,
          type: fieldType,
          // required_field (voir teacher.py::discipline_lines) fusionné directement ici : clé
          // backend dédiée (info={}) distincte du `required` JSON-Schema réservé (présence de la
          // clé dans le payload, schema.required ci-dessus) pour éviter de faire planter la
          // génération OpenAPI — mais côté frontend, un seul et même `required`, générique à
          // n'importe quel type de champ (scalaire, relation, collection...), pas seulement les
          // relations possédées.
          required: requiredFields.includes(key) || prop.required_field === true,
          requiredExpr: prop.requiredExpr,
          readOnly: prop.readOnly,
          readOnlyExpr: prop.readOnlyExpr,
          invisibleExpr: prop.invisibleExpr,
          placeholder: prop.placeholder || '',
          min: prop.min,
          max: prop.max,
          step: prop.step,
          options: options,
          resource: resourceName,
          parentField: prop.parentField,
          // false uniquement si le backend l'affirme explicitement (colonne SQL nullable=False,
          // voir generic.py::make_pydantic_model) — absent pour les champs virtuels/relations,
          // qu'on continue de considérer effaçables comme avant cet ajout.
          nullable: prop.nullable !== false,
          default: prop.default,
          help: prop.help,
          widget: prop.widget,
          widgetParams: prop.widgetParams,
          // Unité d'un nombre (GenericForm, `unitLabel` / `unitFactor`) et groupe de la fiche
          // générée par SingleRecordForm (`formGroup`, ex. rubrique de la page de réglages).
          unitLabel: prop.unitLabel,
          unitFactor: prop.unitFactor,
          formGroup: prop.formGroup,
          // Texte long (colonne `Text`, generic.py) : zone sur plusieurs lignes, en fiche
          // (GenericForm) comme en cellule de liste (InlineTextArea).
          multiline: prop.multiline === true,
          // Capacités publiées par le modèle pour chaque champ, comme `fields_get` d'Odoo
          // (generic.py::_publish_capabilities) : triable, filtrable, regroupable.
          sortable: prop.sortable !== false,
          filterable: prop.filterable !== false,
          groupable: prop.groupable !== false,
          // Pour un champ "type": "duration" dont 0 minute est une valeur valide ("modalité non
          // utilisée", voir Service/MefService.weekly_duration_*_minutes) — insère l'option
          // "Aucune" dans la liste déroulante (voir DurationInput.vue::getDurationOptions).
          durationIncludeZero: prop.durationIncludeZero === true
        });
      }
      // Champs techniques (voir TECHNICAL_FIELD_KEYS) : lus dans le schéma de LECTURE, le seul qui
      // les porte — l'API n'accepte de les recevoir ni en création ni en mise à jour (voir
      // generic.py::make_pydantic_model), et ils sont donc absents du schéma utilisé ci-dessus.
      // Toujours en lecture seule : ce sont des traces, pas des saisies. Les champs d'audit sont
      // des champs du modèle comme les autres (triables, filtrables, regroupables : leurs
      // capacités publiées) ; `technical` les retire seulement de la fiche générée sans mise en
      // page (GenericForm.vue) — les colonnes, elles, ne les montrent que demandés
      // (buildColumnsConfig). `id` et `external_id` n'y entrent que nommés par la vue.
      const readSchema = resourceSchema.schema(model, 'ReadPayload');
      [...AUDIT_FIELD_KEYS, ...requestedKeys].forEach(key => {
        if (!TECHNICAL_FIELD_KEYS.has(key)) return;
        if (dynamicFields.some((f: any) => f.key === key)) return;
        const field = technicalFieldDef(readSchema, key);
        if (field) dynamicFields.push(field);
      });
      return dynamicFields;
    }
  }
  // ---------------------------------------------------

  return [];
}

const formFieldsConfig = computed(() => {
  // Tous les panneaux de l'onglet : la liste et le formulaire partagent ces métadonnées de champ.
  return getFormFieldsConfig(undefined, activeLeaf.value?.panels);
});

// Description d'un champ technique (voir TECHNICAL_FIELD_KEYS), lue dans le schéma de LECTURE.
function technicalFieldDef(readSchema: ObjectSchema | undefined, key: string): any | null {
  const prop = readSchema?.properties?.[key];
  if (!prop) return null;
  const isDate = jsonTypeOf(prop).format === 'date-time';
  const technicalResource = relationTarget(prop);
  return {
    key,
    label: prop.title || key,
    // Une date-heure s'affiche telle quelle (type 'text') : c'est déjà la convention des
    // autres horodatages du produit (ex. last_login_at) — aucun widget « datetime » n'existe,
    // et en inventer un pour un champ en lecture seule serait disproportionné. `dateTime` la
    // signale au regroupement, qui la découpe par jour, semaine, mois… (GenericList.vue).
    // Une clé étrangère est un 'select' comme n'importe quelle autre relation de
    // getFormFieldsConfig : son nom vient de la ligne (`relation_names`), ses choix du serveur.
    type: technicalResource ? 'select' : (isDate ? 'text' : 'number'),
    dateTime: isDate,
    technical: true,
    resource: technicalResource,
    readOnly: true,
    nullable: true,
    sortable: prop.sortable !== false,
    filterable: prop.filterable !== false,
    groupable: prop.groupable !== false,
  };
}


// Déclenché par GenericForm.vue (voir wizard-success) quand l'assistant soumis vient de lancer un
// traitement asynchrone en arrière-plan (voir startsBackgroundJob dans GenericWizard.vue) — générique :
// App.vue n'a pas besoin de connaître la liste des assistants concernés, seulement de prévenir les
// modules (le calcul automatique suit alors la résolution, voir modules/timetable_solver/solver.ts).
function onWizardJobStarted(payload: { startsBackgroundJob: boolean }) {
  if (payload?.startsBackgroundJob) {
    for (const hook of getModuleHooks('backgroundJobStarted')) hook();
  }
}

// Rechargement global des données en cache (mêmes appels qu'au montage) — factorisé pour être
// aussi réutilisable par le mécanisme de jeton d'écriture périmé (voir onMounted ci-dessous et
// architecture.md, "mode exclusif") : nos données locales doivent être rafraîchies exactement de
// la même façon qu'à l'ouverture de l'application, que ce soit au premier chargement ou après
// avoir détecté qu'elles ont divergé (ex: une résolution automatique vient de se terminer).
function reloadAllData() {
  reloadModuleData();
  // schools/period_types/periods/groups/class_parts/materials/subjects : pas rechargés ici
  // (voir bindGenericListQuery plus haut) — un solve ne touche jamais ces ressources, et une
  // mutation externe les rafraîchit déjà via resource:mutated -> invalidateFkCache.
  refreshActiveGenericPanel();
}

// Rafraîchit génériquement le panneau maître (genericItems) et, s'il dépend du même
// enregistrement sélectionné, le panneau détail (detailListItems) — quelle que soit la ressource
// affichée. Remplace le besoin d'étendre au cas par cas une liste codée en dur à chaque nouvelle
// ressource : fonctionne pour les ~60 ressources exposées par l'API générique, pas seulement
// celles qui ont un cache global dédié (schools, period_types... juste au-dessus, qui restent
// nécessaires pour d'autres usages indépendants du panneau actif, ex: le sélecteur
// d'établissement).
//
// invalidateQueries (pas loadGenericItems/refetch) : un refetch forcé déclenche TOUJOURS une
// nouvelle requête réseau, même si une invalidation identique vient déjà d'en déclencher une
// (ex: invalidateFkCache, appelée juste avant dans le handler resource:mutated, invalide déjà
// exactement le même préfixe de clé) — deux requêtes réseau redondantes pour la même donnée.
// invalidateQueries se contente de marquer périmé et laisse l'abonné actif (genericListQuery)
// se recharger une seule fois, quel que soit le nombre d'appels à invalidateQueries pour la même
// clé dans le même tick (voir architecture.md §15.T).
async function refreshActiveGenericPanel() {
  if (activeTab.value !== 'admin') return;
  await queryClient.invalidateQueries({ queryKey: ['genericList', activeAdminModel.value] });
  const detailResource = getDetailPanel()?.resourceKey;
  if (detailResource && detailResource !== activeAdminModel.value) await invalidateResourceCache(detailResource);
  await loadDetailListItems();
}

// Variante ciblée pour resource:mutated (voir plus bas) : on connaît la ressource mutée, donc on
// ne rafraîchit que si elle correspond effectivement à ce qui est affiché (maître ou détail) —
// contrairement à refreshActiveGenericPanel, toujours inconditionnel, adapté au signal plus flou
// "le jeton d'écriture a changé, on ne sait pas précisément quoi a bougé".
async function refreshActiveGenericPanelIfMatches(resource: string) {
  if (activeTab.value !== 'admin') return;
  if (resource === activeAdminModel.value) {
    // Pas de seconde invalidation : le gestionnaire de `resource:mutated` (seul appelant) vient
    // d'invalider la ressource — une seconde relancerait la relecture en cours.
    // Le formulaire ouvert (formModel) est un INSTANTANÉ pris à la sélection (onSelectionChangeGeneric/
    // onEditGeneric), jamais lui-même relié à la query — une mutation hors du cycle submit/update
    // habituel (ex: le wizard "Décomposer le cours", dont chaque étape écrit directement en base via
    // RPC, voir GenericWizard.vue) ne le rafraîchit donc pas tout seul : sans ça, le champ "Cours
    // enfants" et le mapping pré-rempli à la réouverture du wizard resteraient périmés jusqu'au
    // prochain changement de sélection. genericItems.value est déjà à jour à cet instant (watch
    // flush:'sync' sur genericListQuery.data, voir plus haut) : on y relit la copie fraîche plutôt que
    // de refaire un appel réseau dédié.
    if (formModel.value?.id != null) {
      // Liste servie par le serveur : la fiche ouverte peut venir d'une autre page — relue par son id.
      const fresh = genericItems.value.find((x) => x.id === formModel.value.id)
        ?? (masterListMode.value === 'server' && typeof formModel.value.id === 'number' ? { id: formModel.value.id } : undefined);
      if (fresh) {
        const id = fresh.id;
        const [record] = await readFullRecords([fresh]);
        if (formModel.value?.id === id) formModel.value = record;
      }
    }
    await loadDetailListItems();
    return;
  }
  const detailPanel = getDetailPanel();
  if (detailPanel && resource === detailPanel.resourceKey) {
    await loadDetailListItems();
  }
}

// --- Fiches en fenêtre ouvertes par les widgets de relation (AppHost.openRecordForm) ---
// Réutilise GenericForm en mode fenêtre et getFormFieldsConfig, avec les panneaux de l'écran qui
// affiche la ressource (services/screens.ts) : la fiche a la mise en page ui.json de cet écran, et
// reste en lecture seule sans droit d'écriture (accessAwareFormConfig). Voir architecture.md § 31.E.
interface RecordDialog {
  key: number;
  resource: string;
  title: string;
  // Panneaux de l'écran de la ressource : les champs sont recalculés au rendu
  // (getFormFieldsConfig), pour suivre l'arrivée des options de leurs relations.
  panels: any[] | undefined;
  formConfig: any;
  model: Record<string, any>;
  resolve: (record: any | null) => void;
}
const recordDialogs = ref<RecordDialog[]>([]);
let recordDialogSeq = 0;

async function openRecordForm(
  resource: string,
  options: { id?: number | string; defaults?: Record<string, any>; readOnly?: boolean } = {},
): Promise<any | null> {
  let panels: any[] = [];
  let screenTitle = '';
  try {
    const screen = screenForResource(await loadScreens(), resource);
    panels = (screen?.panels || []).filter((panel: any) => panel?.resourceKey === resource);
    screenTitle = screen?.title.split(' › ').pop() || '';
  } catch {
    // Menus indisponibles : fiche construite à partir du seul schéma.
  }
  const panel = panels.find((p: any) => p.formConfig) || panels[0];
  let model: Record<string, any> = { ...(options.defaults || {}) };
  if (options.id !== undefined && options.id !== null) {
    try {
      const res = await api.fetchGenericList(resource, 0, 1, undefined, { ids: String(options.id) });
      if (!res.items[0]) throw new Error($gettext('Élément introuvable.'));
      model = { ...res.items[0] };
    } catch (e: any) {
      notificationStore.showError(e, $gettext('Élément introuvable.'));
      return null;
    }
  }
  const baseConfig = (panel?.access?.readOnly ? accessAwareFormConfig(panel) : panel?.formConfig) || {};
  const formConfig = options.readOnly
    ? { ...baseConfig, editableForm: false, deletable: false }
    : { ...baseConfig, deletable: false };
  const title = model.id
    ? String(model.display_name || model.name || screenTitle || resource)
    : $gettext('Créer : %{screen}', { screen: screenTitle || resource });
  return new Promise((resolve) => {
    recordDialogs.value.push({
      key: ++recordDialogSeq,
      resource,
      title,
      panels: panels.length ? panels : undefined,
      formConfig,
      model,
      resolve,
    });
  });
}

function closeRecordDialog(dialog: RecordDialog, record: any | null) {
  recordDialogs.value = recordDialogs.value.filter((d) => d.key !== dialog.key);
  dialog.resolve(record);
}

async function saveRecordDialog(dialog: RecordDialog, value: Record<string, any>): Promise<boolean> {
  try {
    const saved = dialog.model.id
      ? await api.updateGenericItem(dialog.resource, dialog.model.id, value)
      : await api.createGenericItem(dialog.resource, value);
    showNotification('success', dialog.model.id ? $gettext('Ressource modifiée avec succès !') : $gettext('Ressource créée avec succès !'));
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: dialog.resource } }));
    closeRecordDialog(dialog, saved);
    return true;
  } catch (e: any) {
    notificationStore.showError(e, $gettext("Échec de l'enregistrement."));
    return false;
  }
}

// Modules frontend (voir modules/registry.ts) : l'application leur prête son indicateur de
// chargement, ses notifications, son cache de requêtes, les établissements et types de période, et
// la sélection en cours dans les écrans génériques ; ils lui fournissent des panneaux, des couches
// et des branchements (grille d'emploi du temps, calcul automatique, score…). Sans module qui les
// fournit, l'application fait sans.
setAppHost({
  loading,
  reloadData: () => { reloadModuleData(); },
  notify: (type, message, options) => notificationStore.showNotification(type, message, options),
  notifyError: (error, fallback) => { notificationStore.showError(error, fallback); },
  dismissNotification: (id) => notificationStore.removeNotification(id),
  queryClient,
  invalidateResource: (resourceName) => invalidateResourceCache(resourceName),
  loadUiSchema: () => loadUiSchema(queryClient),
  schools: schoolsList,
  periodTypes: periodTypesList,
  selection: {
    resourceKey: activeAdminModel,
    selectedIds: selectedParentIds,
    record: formModel,
    leafId: computed(() => activeLeaf.value?.id),
  },
  // Même chemin qu'un retour navigateur : l'URL est écrite, puis l'état est restauré depuis elle
  // (voir restoreFromLocation, plus bas).
  navigate: async (url) => {
    if (!(await confirmLeave())) return;
    if (url !== window.location.pathname + window.location.search) window.history.pushState({}, '', url);
    restoreFromLocation();
  },
  // Panneau latéral d'un module (assistant) : l'écran se resserre au lieu de passer dessous
  // (variable lue par NotebooksTree.vue, .shell).
  setSidePanelWidth: (px) => {
    document.documentElement.style.setProperty('--module-side-panel-width', `${Math.max(0, Math.round(px))}px`);
  },
  openRecordForm,
  triggerAction: onTriggerAction,
  // Même parcours que la corbeille d'une liste (deleteRecords), sur une liste à part : ni la liste
  // ni la fiche affichées ne sont touchées. Une demande encore ouverte est abandonnée.
  deleteRecords: (resource, items) => new Promise<boolean>((resolve) => {
    settlePendingDelete(false);
    pendingDeleteResolve = resolve;
    deleteRecords(items, { resource, list: ref<any[]>([...items]), isMain: false })
      .then(() => {
        // Rien à confirmer (aucun identifiant enregistré) : la promesse ne resterait jamais tranchée.
        if (!showDeleteConfirmModal.value) settlePendingDelete(false);
      })
      .catch((err: any) => {
        notificationStore.showError(err, $gettext('Échec de l\'opération de suppression.'));
        settlePendingDelete(false);
      });
  }),
});

// Modules chargés par le serveur (/api/ui/modules, voir core/modules/) : leurs composants graphiques sont
// activés, et un module dont l'interface n'a pas été compilée avec ses dossiers frontend
// (`frontend_depends`) est signalé — ses écrans ne pourraient pas s'afficher.
async function activateServerModules() {
  try {
    const modules = await api.fetchServerModules();
    await activateModules(modules.map((m: any) => m.name));
    for (const entry of missingFrontendModules(modules)) {
      showNotification('error', $gettext('Le module « %{module} » attend des composants absents de cette interface (%{missing}). Recompiler l\'interface avec ces dossiers frontend.', { module: entry.module, missing: entry.missing.join(', ') }));
    }
  } catch {
    // whoami indisponible : aucun module frontend activé, l'interface de base fonctionne.
  }
  // La feuille déjà affichée est maintenant classée (page de module ou écran générique).
  modulesActivated.value = true;
  activeTab.value = tabOf(activeLeaf.value);
}

onMounted(async () => {
  // Aucune base sélectionnée (premier accès, cookie expiré/effacé) : redirection vers le
  // sélecteur avant toute autre chose — sans ça, tous les appels API qui suivent échoueraient en
  // boucle (428, voir services/api.ts::apiFetch) sans que l'utilisateur comprenne pourquoi.
  if (!getSelectedDatabase()) {
    const next = window.location.pathname + window.location.search;
    window.location.href = `/select-database?next=${encodeURIComponent(next)}`;
    return;
  }

  await loadOpenApiSpec();
  // Modules activés AVANT le premier chargement : le score et le suivi d'un calcul en cours en
  // dépendent (branchements des modules, voir modules/registry.ts).
  await activateServerModules();
  reloadAllData();
  for (const start of getModuleHooks('start')) start();

  // Jeton d'écriture périmé (voir services/api.ts::apiFetch, architecture.md "mode exclusif") :
  // le backend annonce un jeton différent de celui qu'on connaissait, sur n'importe quelle
  // réponse. Deux cas, distingués par wasWriteAttempt :
  // - Simple lecture devenue périmée (ex: on vient d'apprendre qu'une résolution automatique
  //   s'est terminée en arrière-plan) : rechargement silencieux, sans interrompre l'utilisateur.
  // - Une ÉCRITURE vient d'être activement rejetée (409 `WRITE_TOKEN_STALE`, voir
  //   core/database.py::check_write_token) parce que son jeton ne correspondait plus : les données
  //   sont rechargées ici aussi ; l'explication est le comportement du code (ci-dessous), donné par
  //   l'écran qui affiche l'erreur (`showError`, audit SEP-6 point 4).
  registerErrorBehavior('WRITE_TOKEN_STALE', () => {
    showNotification('error', $gettext('Les données ont été modifiées entre-temps (ex: une résolution automatique vient de se terminer). Votre action n\'a pas été appliquée — les données à jour ont été rechargées, merci de réessayer.'));
  });
  window.addEventListener('write-token:stale', (e: any) => {
    // Une écriture concurrente d'un autre utilisateur ou la fin d'une résolution en arrière-plan
    // rend potentiellement périmés les caches des modules (ex. : heatmap locale du calcul
    // automatique), qu'il s'agisse d'une simple lecture périmée ou d'une écriture activement
    // rejetée (les deux cas ci-dessus).
    notifyDataChanged();
    if (!e.detail?.wasWriteAttempt) {
      showNotification('info', $gettext('Les données ont été mises à jour en arrière-plan (ex: une résolution automatique vient de se terminer) et ont été rechargées.'));
    }
    reloadAllData();
  });

  // Écoute des événements de mutation pour rafraîchir les données globales d'App.vue
  window.addEventListener('resource:mutated', (e: any) => {
    const resource = e.detail?.resource_name;
    if (!resource) return;
    // Inconditionnel — n'importe quelle ressource mutée prévient les modules (ex. : la heatmap
    // locale du calcul automatique, voir modules/timetable_solver/useLocalHeatmap.ts), jamais une
    // liste à maintenir des ressources qui "comptent vraiment".
    notifyDataChanged();
    // Toute ressource mutée voit ses listes en cache marquées périmées (TanStack Query, préfixe
    // ['genericList', ressource]) : celles qu'un écran affiche se rechargent, les autres se
    // reliront à leur prochain usage (audit FRONT-1 : plus de rechargement forcé). Les
    // enregistrements liés lus par identifiant (services/relatedRecords.ts) suivent le même
    // événement. schools/period_types partagent la même clé que leur ref (bindGenericListQuery).
    void invalidateResourceCache(resource);
    for (const hook of getModuleHooks('resourceMutated')) hook(resource);
    refreshActiveGenericPanelIfMatches(resource);
  });

  // Retour/avancée navigateur (voir architecture.md, "URLs profondes") : ré-écrire urlPathIds/
  // urlSelectedIds suffit à rejouer la restauration — NotebooksTree (watch sur initialPath) et
  // GenericList (watch sur items + hasAppliedInitialSelection réarmé au changement de title)
  // surveillent déjà ces refs en continu, aucun code de re-déclenchement supplémentaire ici.
  window.addEventListener('popstate', onPopState);
  // Rafraîchissement, fermeture de l'onglet, autre adresse : boîte du navigateur (§ 15.AI).
  installBeforeUnloadGuard();
});

// Retour/avancée navigateur alors qu'une fiche est modifiée (voir architecture.md § 15.AI) : quand
// popstate arrive, l'adresse a DÉJÀ changé. Si l'utilisateur choisit de rester, on réécrit celle de
// l'écran toujours affiché (recalculée depuis l'état courant, comme le fait le watch d'URL).
async function onPopState() {
  if (!(await confirmLeave())) {
    if (currentPathIds.value.length) {
      window.history.pushState({}, '', buildUrl(currentPathIds.value, { ids: selectedParentIds.value, ...liveListState.value }));
    }
    return;
  }
  restoreFromLocation();
}

// Restauration de l'écran depuis l'URL courante : retour navigateur, et navigation demandée par un
// module (AppHost.navigate, ex. un lien de l'assistant).
function restoreFromLocation() {
  urlPathIds.value = parseLocationPath();
  const restored = readInitialUrlListState();
  urlSelectedIds.value = restored.ids;
  urlListState.value = { domain: restored.domain, groupBy: restored.groupBy, sort: restored.sort, perPage: restored.perPage, page: restored.page };
  urlListStateScreen = null;
  awaitingSelectionRestore = urlSelectedIds.value.length > 0;
}
</script>

<style scoped>
/* Extension des styles de mise en page pour l'admin */
.admin-layout {
  display: flex;
  background-color: var(--color-bg-canvas);
  height: 100%;
}

.timetable-tab-wrapper {
  display: flex;
  flex-direction: row;
  height: 100%;
  width: 100%;
  overflow: hidden;
}

.timetable-right-container {
  display: flex;
  flex-direction: column;
  flex: 1;
  height: 100%;
  overflow: hidden;
}

.timetable-controls-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  height: 65px;
  padding: 0 24px;
  background-color: var(--color-bg-muted);
  border-bottom: 1px solid var(--color-border);
  box-sizing: border-box;
  gap: 16px;
}

.filters-bar-wrapper {
  display: flex;
  align-items: center;
  gap: 16px;
}

.filters-bar-wrapper .filter-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

.filters-bar-wrapper .select-custom {
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  color: var(--color-text);
  padding: 6px 12px;
  border-radius: var(--radius-control);
  font-family: var(--font-sans);
  font-size: var(--text-sm);
  cursor: pointer;
}

.filters-bar-wrapper .select-custom:focus {
  border-color: var(--color-accent);
}

.spinner-small {
  width: 14px;
  height: 14px;
  border: 2px solid color-mix(in srgb, currentColor 30%, transparent);
  border-top-color: currentColor;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
  display: inline-block;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.admin-sidebar {
  width: 280px;
  background-color: var(--color-bg-subtle);
  border-right: 1px solid var(--color-border);
}

.admin-menu-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px;
  overflow-y: auto;
}

.admin-menu-btn {
  background: transparent;
  border: 1px solid transparent;
  color: var(--color-text-secondary);
  padding: 12px 16px;
  border-radius: var(--radius-container);
  cursor: pointer;
  text-align: left;
  font-family: var(--font-sans);
  font-size: var(--text-md);
  font-weight: 600;
  transition: all var(--transition-fast);
  display: flex;
  align-items: center;
}

.admin-menu-btn:hover {
  color: var(--color-text);
  background-color: var(--color-hover);
}

.admin-menu-btn.active {
  color: var(--color-on-accent-subtle);
  background-color: var(--color-accent-subtle);
}

.icon-title {
  width: 18px;
  height: 18px;
  margin-right: 8px;
  color: var(--color-accent);
}

.admin-main-content {
  flex: 1;
  padding: 0;
  overflow: hidden;
  position: relative;
}

.loader-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: var(--color-text-secondary);
  gap: 16px;
}

.inline-form-panel, .panel-content-wrapper {
  height: 100%;
  display: flex;
  flex-direction: column;
  flex: 1;
  overflow: hidden;
}

/* Styles pour le placeholder de selection */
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

@keyframes float {
  0%, 100% { transform: translateX(0); }
  50% { transform: translateX(-8px); }
}

.notification-icon { --icon-size: 18px; margin-top: 1px; }
.notification-error .notification-icon { color: var(--color-danger); }
.notification-success .notification-icon { color: var(--color-success); }
.notification-info .notification-icon { color: var(--color-info); }
</style>
