// Contrôleur des écrans génériques (audit d'architecture GEN-1, étape 2 : « contrôleur d'écran, sorti
// d'App.vue » ; architecture.md § 15.AV). Il porte tout ce que les panneaux du socle (liste maître et
// détail, fiche, fiche unique) partagent pour l'écran affiché :
//
// - la feuille de menu affichée et sa ressource, le classement page de module / écran générique ;
// - la liste maître (servie par le serveur, ou en mémoire pour une ressource virtuelle), sa
//   projection, ses brouillons de saisie directe ;
// - la fiche (création, modification, modification groupée, relation liée `relationName`) ;
// - la liste détail filtrée par la sélection du maître, ou annexe ;
// - la suppression (confirmation, impact annoncé par le serveur), la duplication ;
// - l'état d'URL (chemin, sélection, filtre, regroupement, tri, page) et le retour navigateur ;
// - les fiches ouvertes en fenêtre par les widgets de relation (`AppHost.openRecordForm`).
//
// Créé une fois par App.vue (`useListFormScreen`), qui le pose pour ses descendants ; les panneaux du
// socle (components/panels/) le lisent par `useScreen()`. Il ne connaît aucun panneau de module : un
// module lit la sélection par l'hôte (`AppHost.selection`).
import { computed, inject, provide, ref, shallowRef, watch, type InjectionKey, type Ref } from 'vue';
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import * as api from '../services/api';
import { $gettext } from '../i18n';
import { isDraftRecord } from '../utils/draftRecords';
import { loadScreens, screenForResource } from '../services/screens';
import { genericCacheKey } from './useGenericCache';
import { interfaceTypeOf, type ResourceSchema } from '../services/resourceSchema';
import { initialListProjection } from '../utils/listFields';
import { patchCachedRows } from '../services/listCache';
import type { ServerListSource } from './useServerListData';
import type { ListRow } from './listData';
import type { InlineSaveFeedback } from '../components/list/listTypes';
import { useNotificationStore } from '../stores/notifications';
import { getModuleHooks, isModulePage } from '../modules/registry';
import { flattenPanels } from '../utils/panels';
import { useViewport } from './useViewport';
import { parseLocationPath, parseLocationListState, syncUrl, buildUrl, type UrlListState } from '../services/urlState';
import { confirmLeave, discardUnsavedChanges } from './useUnsavedChanges';
import type { NotebookNode } from '../components/menuTree';
import type { PanelConfig } from '../types/ui';
import {
  accessAwareFormConfig, buildColumnsConfig, buildFormFields, configuredColumnKeys, configuredFieldKeys,
  type ScreenField, type ScreenPanelConfig, type ScreenRecord,
} from './screenFields';

export type ScreenTab = 'unknown' | 'admin' | 'page';
type ListState = Omit<UrlListState, 'ids'>;
type ScreenLeaf = Omit<NotebookNode, 'panels'> & { panels?: ScreenPanelConfig[] };

/** Ce que l'application (App.vue) prête au contrôleur. */
export interface ListFormScreenOptions {
  /** Service de schéma posé par l'application (services/resourceSchema.ts). */
  resourceSchema: ResourceSchema;
  /** Les modules frontend sont activés : avant, un panneau inconnu n'est pas encore classé. */
  modulesActivated: Readonly<Ref<boolean>>;
  /** Recharger les données des modules (retour sur une page de module, suppression avec impact). */
  reloadModuleData: () => Promise<void> | void;
}

/** Fiche ouverte en fenêtre par un widget de relation (AppHost.openRecordForm, architecture.md § 31.E). */
export interface RecordDialog {
  key: number;
  resource: string;
  title: string;
  // Panneaux de l'écran de la ressource : les champs sont recalculés au rendu (`fieldsFor`).
  panels: ScreenPanelConfig[] | undefined;
  formConfig: ScreenRecord;
  model: ScreenRecord;
  // Fenêtre large (bouton « Détail » d'une liste, action par ligne `open: new`).
  wide?: boolean;
  resolve: (record: ScreenRecord | null) => void;
}

// Liste visée par une suppression : la liste principale (ressource affichée, fiche associée), ou
// celle du panneau détail (`isMain` faux : ni la fiche ni la liste principale ne sont touchées).
// `server` : liste servie par le serveur — `list` n'en porte que les brouillons, ses pages se
// rechargent par l'invalidation de la ressource.
export interface DeleteTarget { resource: string; list: Ref<ScreenRecord[]>; isMain: boolean; server?: boolean }

// Ce que la liste détail lit de son panneau (ui.json, types/ui.ts).
type DetailPanelLike = Pick<PanelConfig, 'resourceKey' | 'listConfig'>;

const FULL_READ_CHUNK = 200;

function createListFormScreen(options: ListFormScreenOptions) {
  const { resourceSchema, modulesActivated } = options;
  const notificationStore = useNotificationStore();
  const queryClient = useQueryClient();
  const notify = (type: 'success' | 'error' | 'info', message: string) => notificationStore.showNotification(type, message);
  const mutated = (resource: string) => window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: resource } }));

  // ==========================================
  // Feuille affichée
  // ==========================================
  // 'admin' pour un écran générique (listes, formulaires), 'page' pour une page de module (ex. la
  // grille d'emploi du temps, voir modules/registry.ts::isModulePage), 'unknown' tant que la première
  // feuille n'est pas connue. Les requêtes dont le `enabled` dépend de activeTab n'attendent ainsi
  // rien de faux.
  const activeTab = ref<ScreenTab>('unknown');
  const activeLeaf = ref<ScreenLeaf | null>(null);
  const activeAdminModel = ref('schools');

  function tabOf(leaf: ScreenLeaf | null): ScreenTab {
    if (!leaf || !modulesActivated.value) return 'unknown';
    return flattenPanels(leaf.panels).some((p) => isModulePage(p.component)) ? 'page' : 'admin';
  }
  /** Reclasse la feuille affichée (après l'activation des modules). */
  function classifyActiveLeaf() {
    activeTab.value = tabOf(activeLeaf.value);
  }
  // Panneaux à plat (panneaux imbriqués, utils/panels.ts) : les rôles ne dépendent pas de la place.
  const panelsOf = () => flattenPanels(activeLeaf.value?.panels);
  const masterListPanel = () => panelsOf().find((p) => p.component === 'GenericList' && p.role !== 'detail');
  const formPanel = () => panelsOf().find((p) => p.component === 'GenericForm');
  // Sélection d'office de l'unique ligne (architecture.md § 15.E, décision 12 de
  // proposition_pre_rentree.md) : la liste principale qui pilote une fiche ou une liste de détail
  // sélectionne d'elle-même sa ligne quand elle n'en a qu'une (useListSelection.ts). Sur téléphone,
  // non : ouvrir la fiche la ferait passer devant la liste — l'utilisateur touche la ligne.
  const { isPhone } = useViewport();
  const masterAutoSelectSingle = computed(() => {
    const master = masterListPanel();
    if (!master || isPhone.value || master.listConfig?.autoSelectSingle === false) return false;
    return !!formPanel() || panelsOf().some((p) => p.component === 'GenericList' && p.role === 'detail');
  });
  // Panneau liste de la feuille affichée : ses droits valent pour la popin de repli de la même ressource.
  const activeListPanel = computed(() => panelsOf().find((p) => p.component === 'GenericList'));

  const isInlineMode = computed(() => panelsOf().some((p) => p.component === 'GenericForm'));
  const isListEditableInline = computed(() => {
    const listPanel = panelsOf().find((p) => p.component === 'GenericList');
    return !!listPanel && listPanel.listConfig?.editableInline !== false;
  });
  const isEditModalDisabled = computed(() => {
    const listPanel = panelsOf().find((p) => p.component === 'GenericList');
    return !!listPanel && listPanel.listConfig?.disableEditModal === true;
  });

  // ==========================================
  // État d'URL (architecture.md, « URLs profondes »)
  // ==========================================
  // `urlPathIds`/`urlSelectedIds` sont lus une fois au chargement (état initial de l'URL), puis remis
  // à jour uniquement sur un retour navigateur — NotebooksTree/GenericList les surveillent en continu
  // et se resynchronisent dessus. `currentPathIds` reflète au contraire le chemin RÉELLEMENT actif à
  // tout instant : c'est lui, avec `selectedParentIds`, qui pilote l'écriture de l'URL.
  const initialUrlListState = parseLocationListState();
  const urlPathIds = ref<string[]>(parseLocationPath());
  const urlSelectedIds = ref<Array<string | number>>(initialUrlListState.ids);
  // Reste de l'état d'URL (domaine, regroupement, tri, pagination) restauré au premier chargement
  // d'une liste — voir list/useListUrlState.ts. Vidé quand on quitte l'écran où il a été
  // appliqué (voir onInitialListStateApplied).
  const urlListState = ref<ListState | undefined>({
    domain: initialUrlListState.domain,
    groupBy: initialUrlListState.groupBy,
    sort: initialUrlListState.sort,
    perPage: initialUrlListState.perPage,
    page: initialUrlListState.page,
  });
  // État LIVE de la liste affichée (voir @list-state-change) — reflété en continu dans l'URL,
  // initialisé sur le MÊME état que urlListState pour que le tout premier déclenchement du watch
  // d'écriture d'URL ne réécrive pas l'URL avec des valeurs par défaut.
  const liveListState = ref<ListState>({
    domain: initialUrlListState.domain,
    groupBy: initialUrlListState.groupBy,
    sort: initialUrlListState.sort,
    perPage: initialUrlListState.perPage ?? 30,
    page: initialUrlListState.page ?? 1,
  });
  const currentPathIds = ref<string[]>([]);
  let lastSyncedPathKey: string | null = null;
  // Garde d'un tick (voir le watch d'URL) armée chaque fois qu'une restauration de sélection depuis
  // l'URL vient d'être déclenchée : évite d'écraser l'URL avec l'état transitoire « sélection vidée »
  // que produit onLeafChange avant que la restauration asynchrone n'arrive.
  let awaitingSelectionRestore = urlSelectedIds.value.length > 0;
  // Écran (feuille + ressource) sur lequel urlListState a été appliqué ; null tant qu'il ne l'a pas
  // été. L'état n'est PAS vidé dès son application : toute liste remontée sur le même écran doit le
  // retrouver. Vidé quand on change d'écran.
  let urlListStateScreen: string | null = null;
  const currentScreenKey = () => `${activeLeaf.value?.id ?? ''}|${activeAdminModel.value ?? ''}`;

  // ==========================================
  // Fiche (formulaire en panneau ou en fenêtre de repli)
  // ==========================================
  const showFormModal = ref(false);
  const formTitle = ref('');
  const formModel = ref<ScreenRecord>({});
  const isEditing = ref(false);
  const selectedParentIds = ref<Array<string | number>>([]);
  const selectedRelatedRecords = ref<ScreenRecord[]>([]);
  const isAddingInline = ref(false);
  const inlineFormTitle = computed(() => (isEditing.value ? $gettext("Modifier l'élément") : $gettext('Ajouter un élément')));

  async function onLeafChange(leaf: ScreenLeaf, pathIds: string[] = []) {
    // Les modules réagissent au changement de feuille (ex. : la Fiche T du module timetable_base se
    // ferme quand on quitte la grille).
    for (const hook of getModuleHooks('leafChanged')) hook();
    activeLeaf.value = leaf;
    currentPathIds.value = pathIds;
    // L'état de liste reflété dans l'URL est celui du nouvel écran, jamais celui du précédent. État à
    // restaurer depuis l'URL pas encore appliqué (lien profond, retour navigateur) : on part de lui.
    const pending = urlListStateScreen === null ? urlListState.value : undefined;
    liveListState.value = {
      domain: pending?.domain ?? [],
      groupBy: pending?.groupBy ?? [],
      sort: pending?.sort ?? null,
      perPage: pending?.perPage ?? 30,
      page: pending?.page ?? 1,
    };
    // Page de module ou écran générique : décidé par le panneau affiché, jamais par l'id de la feuille.
    activeTab.value = tabOf(leaf);

    if (!leaf.panels) return;
    const leafPanels = flattenPanels(leaf.panels);
    const listPanel = leafPanels.find((p) => p.component === 'GenericList');
    if (listPanel?.resourceKey) {
      activeAdminModel.value = listPanel.resourceKey;
      formModel.value = {};
      isEditing.value = false;
      selectedParentIds.value = [];
      return;
    }
    // Feuille « formulaire singleton » : un panneau GenericForm SANS GenericList sœur (ex. un
    // assistant à enregistrement fixe) — charge et sélectionne directement son unique enregistrement.
    const singleForm = leafPanels.find((p) => p.component === 'GenericForm');
    if (singleForm?.resourceKey) {
      activeAdminModel.value = singleForm.resourceKey;
      isAddingInline.value = false;
      try {
        const res = await api.fetchAllGenericItems(singleForm.resourceKey);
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

  // ==========================================
  // Liste maître
  // ==========================================
  // `shallowRef` (audit FRONT-2) : les lignes ne sont jamais modifiées sur place (le tableau est
  // remplacé, voir setGenericItemAt) ; TanStack Query rend d'ailleurs ses résultats en lecture seule.
  const genericItems = shallowRef<ScreenRecord[]>([]);
  const genericLoading = ref(false);
  function setGenericItemAt(idx: number, value: ScreenRecord) {
    if (idx === -1) return;
    const next = [...genericItems.value];
    next[idx] = value;
    genericItems.value = next;
  }

  // Projection (`?fields=`, audit SEP-5 temps 1, FRONT-1 ; utils/listFields.ts) : les colonnes
  // déclarées par l'écran et tout ce que la liste lit d'une ligne ; la liste annonce en plus ce qu'elle
  // se met à lire (`needed-fields`). `null` : tous les champs (liste sans colonnes déclarées). Les
  // lignes projetées ne nourrissent jamais une fiche telle quelle (`readFullRecords`).
  const listExtraFields = ref<string[]>([]);
  watch(currentScreenKey, () => { listExtraFields.value = []; });
  const listProjection = computed<string[] | null>(() => {
    const panel = masterListPanel();
    if (!panel) return null;
    const available = Object.keys(resourceSchema.listProperties(activeAdminModel.value));
    if (!available.length) return null;
    const state = liveListState.value;
    const detailMasterField = getDetailPanel()?.listConfig?.filterFromMasterField;
    // Conditions et type des champs, lus dans le schéma.
    const fields = Object.entries(resourceSchema.properties(activeAdminModel.value)).map(([key, prop]) => ({
      key, type: interfaceTypeOf(prop).type, widget: prop.widget,
      readOnlyExpr: prop.readOnlyExpr, requiredExpr: prop.requiredExpr, invisibleExpr: prop.invisibleExpr,
    }));
    return initialListProjection({
      listConfig: panel.listConfig,
      fields,
      state: { domain: state.domain, groupBy: state.groupBy, order: state.sort ? [{ key: state.sort.key }] : null },
      // Le champ du maître qui filtre une liste détail, et ce que la liste a annoncé lire.
      extra: [...(detailMasterField ? [detailMasterField] : []), ...listExtraFields.value],
      available,
    });
  });
  function onListNeededFields(names: string[]) {
    const current = new Set(listProjection.value || []);
    const missing = names.filter((name) => !current.has(name) && !listExtraFields.value.includes(name));
    if (missing.length) listExtraFields.value = [...listExtraFields.value, ...missing].sort();
  }
  const isListProjected = computed(() => listProjection.value !== null);

  // Liste principale servie par le serveur (audit SEP-5 temps 2, architecture.md § 15.AT) : toute
  // ressource que le serveur sait chercher. Une ressource virtuelle (TRMD, lignes de qualité…) est lue
  // en entier (genericListQuery, source « mémoire »). Rien tant que le schéma n'est pas chargé.
  const masterListMode = computed<'pending' | 'server' | 'memory'>(() => {
    if (!resourceSchema.loaded.value) return 'pending';
    return resourceSchema.isSearchable(activeAdminModel.value) ? 'server' : 'memory';
  });
  const masterListSource = computed<ServerListSource | null>(() => {
    if (masterListMode.value !== 'server') return null;
    return { resource: activeAdminModel.value, filters: masterListPanel()?.listConfig?.filters || null, fields: listProjection.value };
  });
  // Lignes ajoutées en saisie directe, pas encore enregistrées (id « new_… ») : en tête de la page.
  const mainDraftRows = shallowRef<ListRow[]>([]);
  watch(currentScreenKey, () => { mainDraftRows.value = []; });

  // Une ligne de la liste principale remplacée sur place : le brouillon, la page en cache (liste
  // servie par le serveur), ou le tableau en mémoire.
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
    const idx = genericItems.value.findIndex(x => x.id === id);
    if (idx !== -1) setGenericItemAt(idx, patch(genericItems.value[idx]));
  }

  // Ressource virtuelle (source « mémoire ») : UNE copie en cache TanStack Query, clé réactive
  // (architecture.md §15.T) ; projection élargie : les lignes affichées restent pendant la relecture.
  const genericListQueryKey = computed(() => {
    const filters = panelsOf().find((p) => p.component === 'GenericList')?.listConfig?.filters;
    const projection = listProjection.value;
    return genericCacheKey(activeAdminModel.value, projection ? { ...(filters || {}), fields: projection.join(',') } : filters);
  });
  const genericListQuery = useQuery({
    queryKey: genericListQueryKey,
    // `signal` (audit FRONT-4) : quitter l'écran ou changer de ressource annule les pages en vol.
    queryFn: ({ signal }) => api.fetchAllGenericItems(
      genericListQueryKey.value[1] as string,
      undefined,
      genericListQueryKey.value[2] as ScreenRecord | undefined,
      { signal },
    ),
    enabled: computed(() => activeTab.value === 'admin' && masterListMode.value === 'memory'),
    shallow: true,
    placeholderData: (previous, previousQuery) => (
      previousQuery && previousQuery.queryKey[1] === activeAdminModel.value ? previous : undefined
    ),
  });
  // flush: 'sync' impératif : refreshActiveGenericPanel attend la fin de l'invalidation puis lit
  // aussitôt genericItems (via loadDetailListItems) — avec le flush 'pre' par défaut, la valeur
  // pourrait être encore périmée.
  watch(() => genericListQuery.data.value, (val) => {
    genericItems.value = val?.items || [];
  }, { flush: 'sync' });
  // Spinner tant qu'aucune donnée n'est en cache pour cette clé (`isPending`, pas `isFetching`, ni
  // `isLoading` : la liste serait montée une première fois vide, puis remontée).
  watch(() => activeTab.value === 'admin' && (
    masterListMode.value === 'pending' || (masterListMode.value === 'memory' && genericListQuery.isPending.value)
  ), (val) => {
    genericLoading.value = val;
  }, { immediate: true });

  // Une ressource modifiée : ses listes en cache sont marquées périmées, seules celles qu'un écran
  // affiche se rechargent (invalidation par préfixe `['genericList', ressource]`, audit FRONT-1).
  async function invalidateResourceCache(resourceName: string) {
    await queryClient.invalidateQueries({ queryKey: ['genericList', resourceName] });
  }

  // Relecture du panneau maître (navigation, après création, après suppression…).
  async function loadGenericItems() {
    try {
      // Liste servie par le serveur : ses pages en cache sont périmées, celle affichée se recharge.
      if (masterListMode.value === 'server') {
        await invalidateResourceCache(activeAdminModel.value);
        return;
      }
      await genericListQuery.refetch();
    } catch (err) {
      notificationStore.showError(err, $gettext('Erreur lors du chargement des ressources'));
    }
  }

  // ==========================================
  // Champs et colonnes (composables/screenFields.ts)
  // ==========================================
  // `panel` : le panneau qui consomme ces champs — sert uniquement à savoir quels champs TECHNIQUES il
  // réclame explicitement. Options des champs horaires : fournies par le module qui porte la grille.
  function getFormFieldsConfig(resourceKey?: string, panel?: ScreenPanelConfig | ScreenPanelConfig[] | null): ScreenField[] {
    const requestedKeys = new Set([...configuredFieldKeys(panel), ...configuredColumnKeys(panel)]);
    const [timeOptionsHook] = getModuleHooks('formTimeOptions');
    return buildFormFields(resourceSchema, resourceKey || activeAdminModel.value, requestedKeys, timeOptionsHook ? timeOptionsHook() : []);
  }
  // Tous les panneaux de l'onglet : la liste et le formulaire partagent ces métadonnées de champ.
  const formFieldsConfig = computed(() => getFormFieldsConfig(undefined, panelsOf()));
  const columnsConfig = computed(() => buildColumnsConfig(resourceSchema, activeAdminModel.value, genericItems.value, configuredColumnKeys(masterListPanel())));
  // Filtre d'une liste multiple (architecture.md § 15.AO) : champs d'une autre ressource, pour le
  // sous-filtre « correspond à » (`any`).
  provide('resolveResourceFields', (resource: string) => getFormFieldsConfig(resource));

  // Le rechargement du panneau maître sur navigation est géré par genericListQuery (clé réactive +
  // `enabled`) ; seul le rechargement des données des modules au retour sur une de leurs pages reste
  // explicite (pas à la première feuille : le démarrage les charge déjà).
  watch([activeTab, activeAdminModel], ([newTab], [oldTab]) => {
    if (newTab === 'page' && newTab !== oldTab && oldTab !== 'unknown') {
      void options.reloadModuleData();
    }
  });

  // Point unique de synchronisation de l'URL : `push` (nouvelle entrée d'historique) uniquement quand
  // le CHEMIN change ; `replace` quand seule la sélection ou l'état de liste change. Une restauration
  // de sélection armée (montage, popstate) fait ignorer UN déclenchement (voir awaitingSelectionRestore).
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

  // État complet de la liste affichée à chaque changement (GenericList.vue::list-state-change) :
  // alimente liveListState (reflété dans l'URL) ; urlListState ne sert qu'à la restauration.
  function onListStateChange(state: ListState) {
    liveListState.value = state;
    // Restauration déjà appliquée sur cet écran : l'état à restaurer suit la saisie, pour qu'une liste
    // remontée reprenne l'état courant, pas celui de l'URL d'origine.
    if (urlListStateScreen !== null && urlListState.value) urlListState.value = state;
  }
  function onInitialListStateApplied() {
    urlListStateScreen = currentScreenKey();
  }
  function onInitialSelectionApplied() {
    urlSelectedIds.value = [];
  }
  watch([() => activeLeaf.value?.id, () => activeAdminModel.value], () => {
    if (urlListStateScreen !== null && currentScreenKey() !== urlListStateScreen) {
      urlListState.value = undefined;
      urlListStateScreen = null;
    }
  });

  // Restauration de l'écran depuis l'URL courante : retour navigateur, et navigation demandée par un
  // module (AppHost.navigate).
  function restoreFromLocation() {
    urlPathIds.value = parseLocationPath();
    const restored = parseLocationListState();
    urlSelectedIds.value = restored.ids;
    urlListState.value = { domain: restored.domain, groupBy: restored.groupBy, sort: restored.sort, perPage: restored.perPage, page: restored.page };
    urlListStateScreen = null;
    awaitingSelectionRestore = urlSelectedIds.value.length > 0;
  }

  // Retour/avancée navigateur alors qu'une fiche est modifiée (§ 15.AI) : quand popstate arrive,
  // l'adresse a DÉJÀ changé. Si l'utilisateur choisit de rester, on réécrit celle de l'écran affiché.
  async function onPopState() {
    if (!(await confirmLeave())) {
      if (currentPathIds.value.length) {
        window.history.pushState({}, '', buildUrl(currentPathIds.value, { ids: selectedParentIds.value, ...liveListState.value }));
      }
      return;
    }
    restoreFromLocation();
  }

  /** Ouvre une adresse de l'application comme l'utilisateur (AppHost.navigate). */
  async function navigate(url: string) {
    if (!(await confirmLeave())) return;
    if (url !== window.location.pathname + window.location.search) window.history.pushState({}, '', url);
    restoreFromLocation();
  }

  // ==========================================
  // Création, ouverture, sélection
  // ==========================================
  async function onAddGeneric() {
    // Une fiche modifiée est affichée : la quitter pour une création se confirme (§ 15.AI).
    if (!(await confirmLeave())) return;
    formTitle.value = $gettext('Ajouter un élément');
    // Valeurs par défaut : schéma (statiques) puis serveur (dynamiques, CRUDMixin.default_get) puis
    // champs fixes ui.json (prioritaires).
    const defaults: ScreenRecord = {};
    formFieldsConfig.value.forEach((field) => {
      if (field.default !== undefined) defaults[field.key] = field.default;
    });
    Object.assign(defaults, await api.fetchDefaults(activeAdminModel.value, {}));
    const fixedFields = formPanel()?.formConfig?.fixedFields;
    if (fixedFields) Object.assign(defaults, fixedFields);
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
    if (!isInlineMode.value) showFormModal.value = true;
    else isAddingInline.value = true;
  }

  // Fiche ouverte depuis une ligne : une ligne projetée n'a pas tous les champs de la fiche —
  // l'enregistrement complet est relu (une requête, § 15.AR). Liste servie par le serveur : la ligne
  // peut n'être qu'un identifiant — toujours relue. Par paquets de 200 identifiants ; une même
  // relecture demandée deux fois en même temps (`row-click` puis `selection-change`) ne part qu'une fois.
  const fullRecordReads = new Map<string, Promise<ScreenRecord[]>>();
  async function readFullRecords(items: ScreenRecord[]): Promise<ScreenRecord[]> {
    const ids = items.map((item) => item?.id).filter((id): id is number => typeof id === 'number');
    if ((!isListProjected.value && masterListMode.value !== 'server') || !ids.length) return items.map((item) => ({ ...item }));
    const resource = activeAdminModel.value;
    const key = `${resource}|${ids.join(',')}`;
    let read = fullRecordReads.get(key);
    if (!read) {
      const chunks: number[][] = [];
      for (let i = 0; i < ids.length; i += FULL_READ_CHUNK) chunks.push(ids.slice(i, i + FULL_READ_CHUNK));
      read = Promise.all(chunks.map((chunk) => api.searchGenericList(resource, { offset: 0, limit: chunk.length, filters: { ids: chunk.join(',') } })))
        .then((pages) => pages.flatMap((res) => (res.items || []) as ScreenRecord[]))
        .finally(() => fullRecordReads.delete(key));
      fullRecordReads.set(key, read);
    }
    try {
      const records = await read;
      const byId = new Map(records.map((record) => [record.id, record]));
      return items.map((item) => ({ ...item, ...(byId.get(item?.id) || {}) }));
    } catch (e) {
      console.error('Relecture des enregistrements complets impossible', e);
      return items.map((item) => ({ ...item }));
    }
  }

  // La dernière demande gagne : une relecture plus lente d'une ligne quittée entre-temps est ignorée.
  let editRequestSeq = 0;
  function onEditGeneric(item: ScreenRecord) {
    const seq = ++editRequestSeq;
    const open = (record: ScreenRecord) => {
      if (seq !== editRequestSeq) return;
      formTitle.value = $gettext("Modifier l'élément");
      formModel.value = record;
      selectedRelatedRecords.value = [];
      isEditing.value = true;
      isAddingInline.value = false;
      if (!isInlineMode.value && !isListEditableInline.value) showFormModal.value = true;
    };
    if ((isListProjected.value || masterListMode.value === 'server') && typeof item?.id === 'number') {
      void readFullRecords([item]).then(([record]) => open(record));
      return;
    }
    open({ ...item });
  }

  async function onRowClickGeneric(item: ScreenRecord) {
    if (!isInlineMode.value) return;
    // Clic sur la ligne déjà ouverte : rien à recharger — et surtout pas la ligne par-dessus la saisie.
    if (isEditing.value && !isAddingInline.value && formModel.value?.id === item.id) return;
    if (!(await confirmLeave())) return;
    onEditGeneric(item);
  }

  async function ensureRelatedRecord(parentId: string | number, relationName: string): Promise<ScreenRecord | null> {
    return api.callInstanceMethod(activeAdminModel.value, parentId as number, 'ensure_related_record', { args: [relationName] });
  }

  async function onSelectionChangeGeneric(ids: Array<string | number>) {
    selectedParentIds.value = ids;
    isAddingInline.value = false;
    const relationName = formPanel()?.relationName;

    if (ids.length > 1) {
      isEditing.value = true; // Modification groupée
      if (relationName) {
        try {
          const resList = await Promise.all(ids.map(id => ensureRelatedRecord(id, relationName)));
          selectedRelatedRecords.value = resList.filter((record): record is ScreenRecord => !!record);
        } catch (e) {
          console.error('Échec de la récupération des relations liées', e);
          selectedRelatedRecords.value = [];
        }
      } else {
        // Lignes projetées : les enregistrements complets (valeurs communes de la fiche groupée). Une
        // ligne d'une autre page n'est qu'un identifiant : relue comme les autres. Au-delà de 200
        // lignes, pas de relecture : la fiche groupée montre les champs vides.
        const rows = ids
          .map(id => genericItems.value.find(x => x.id === id) ?? (typeof id === 'number' ? { id } : null))
          .filter((row): row is ScreenRecord => !!row);
        const seq = ++editRequestSeq;
        const records = rows.length > FULL_READ_CHUNK ? rows.map((row) => ({ ...row })) : await readFullRecords(rows);
        if (seq !== editRequestSeq) return;
        selectedRelatedRecords.value = records;
      }
      formModel.value = {};
    } else if (ids.length === 1) {
      selectedRelatedRecords.value = [];
      const item = genericItems.value.find(x => x.id === ids[0])
        ?? (masterListMode.value === 'server' && typeof ids[0] === 'number' ? { id: ids[0] } : undefined);
      if (!item) return;
      if (relationName) {
        try {
          const res = await ensureRelatedRecord(ids[0], relationName);
          formModel.value = res ? { ...res } : {};
          isEditing.value = !!res;
        } catch (e) {
          console.error('Échec de la récupération de la relation liée', e);
          formModel.value = {};
          isEditing.value = false;
        }
      } else if (isInlineMode.value || !isEditModalDisabled.value) {
        // `disableEditModal` (ui.json) veut dire « ne pas OUVRIR LA POPIN d'édition au clic sur une
        // ligne » — pas « ne pas charger l'enregistrement » : sur une feuille liste + formulaire, la
        // fiche doit se remplir, sans quoi « Enregistrer » créerait un nouvel enregistrement.
        onEditGeneric(item);
      }
    } else {
      selectedRelatedRecords.value = [];
      formModel.value = {};
      isEditing.value = false;
    }
  }

  // ==========================================
  // Enregistrement
  // ==========================================
  // `true` si l'enregistrement a abouti : GenericForm.vue (saveHandler) en a besoin pour savoir que sa
  // saisie est enregistrée, et la garde des modifications non enregistrées pour quitter la page. Un
  // refus du serveur est levé : la fiche l'affiche (champs en erreur, ou notification).
  async function onSubmitGeneric(value: ScreenRecord): Promise<boolean> {
    // Ressource réelle : celle du formulaire en panneau, sinon la ressource affichée.
    const panel = formPanel();
    const targetResource = (isInlineMode.value && panel?.resourceKey) || activeAdminModel.value;
    if (selectedParentIds.value.length > 1) {
      if (Object.keys(value).length === 0) {
        notify('info', $gettext('Aucun champ modifié n\'a été détecté.'));
        return true;
      }
      // Les réponses du serveur (pas le payload envoyé) : un champ peut être recalculé en effet de
      // bord. Vide pour la branche relationName (autre ressource : pas de patch local).
      let updatedItems: ScreenRecord[] = [];
      if (panel?.relationName) {
        const relationName = panel.relationName;
        await Promise.all(selectedParentIds.value.map(async (parentId) => {
          const res = await ensureRelatedRecord(parentId, relationName);
          if (res && res.id) await api.updateGenericItem(targetResource, res.id as number, value);
        }));
      } else {
        updatedItems = await Promise.all(selectedParentIds.value.map(id => api.updateGenericItem(targetResource, id as number, value)));
      }
      notify('success', $gettext('Ressources modifiées en masse avec succès !'));
      if (targetResource === activeAdminModel.value) {
        selectedParentIds.value.forEach((id, index) => {
          updateMainRow(id, (row) => ({ ...row, ...(updatedItems[index] || value) }));
        });
      }
      await onSelectionChangeGeneric([...selectedParentIds.value]);
    } else if (isEditing.value) {
      // La réponse du serveur, pas le payload : une mise à jour peut recalculer d'AUTRES champs.
      // Pas d'invalidation directe : `resource:mutated` (fin de fonction) s'en charge (§15.T).
      const updated = await api.updateGenericItem(targetResource, value.id as number, value);
      notify('success', $gettext('Ressource modifiée avec succès !'));
      if (targetResource === activeAdminModel.value) {
        updateMainRow(value.id, (row) => ({ ...row, ...updated }));
      }
      if (isInlineMode.value) {
        // En mode inline, l'élément sélectionné reste actif.
        if (panel?.relationName && selectedParentIds.value.length === 1) {
          const res = await ensureRelatedRecord(selectedParentIds.value[0], panel.relationName);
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
      notify('success', $gettext('Ressource créée avec succès !'));
      // Liste en mémoire : rechargée (champs calculés, ordre) ; servie par le serveur :
      // `resource:mutated`, en fin de fonction, la recharge.
      if (masterListMode.value !== 'server') await loadGenericItems();
      showFormModal.value = false;
      if (isInlineMode.value) {
        // La fiche reste sur l'enregistrement créé, en modification (sinon un second clic sur
        // « Enregistrer » créerait un second enregistrement) — d'après la réponse du serveur.
        formModel.value = { ...created };
        selectedParentIds.value = created?.id ? [created.id] : [];
        isEditing.value = true;
      } else {
        formModel.value = {};
        isEditing.value = false;
      }
    }
    mutated(targetResource || activeAdminModel.value);
    return true;
  }

  // `feedback` (list/listTypes.ts::InlineSaveFeedback) : la liste montre elle-même un refus de
  // validation champ par champ (erreur dans la cellule, saisie gardée dans son brouillon).
  async function onUpdateGenericInline(item: ScreenRecord, feedback?: InlineSaveFeedback) {
    // Affichage optimiste : la modification est appliquée localement tout de suite.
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
        notify('success', $gettext('Élément créé directement !'));
      } else {
        // La réponse du serveur, pas le payload (champs recalculés en effet de bord).
        const updated = await api.updateGenericItem(activeAdminModel.value, item.id as number, item);
        if (current) updateMainRow(item.id, () => updated);
        notify('success', $gettext('Élément mis à jour directement !'));
      }
      mutated(activeAdminModel.value);
    } catch (err) {
      if (!feedback?.rejected(err)) notificationStore.showError(err, $gettext('Échec de l\'enregistrement en ligne.'));
      // L'ancienne valeur est rétablie, sauf pour une nouvelle ligne (la saisie n'est pas perdue) ;
      // une saisie refusée champ par champ reste affichée par le brouillon de la liste.
      if (oldItem && !String(item.id).startsWith('new_')) updateMainRow(item.id, () => oldItem);
    }
  }

  // ==========================================
  // Suppression (confirmation, impact annoncé par le serveur — audit SEP-4)
  // ==========================================
  const showDeleteConfirmModal = ref(false);
  const deleteConfirmMessage = ref('');
  // Exécuté par onConfirmPendingDelete, posé par deleteRecords avant d'ouvrir ConfirmModal.
  let pendingDeleteCallback: (() => Promise<void>) | null = null;
  // Suppression demandée par un module (AppHost.deleteRecords) : la promesse rendue au module se
  // résout à la fin du parcours de confirmation — vrai si la suppression a eu lieu.
  let pendingDeleteResolve: ((deleted: boolean) => void) | null = null;
  function settlePendingDelete(deleted: boolean) {
    const resolve = pendingDeleteResolve;
    pendingDeleteResolve = null;
    resolve?.(deleted);
  }

  function recordLabel(item: ScreenRecord): string {
    return String(item.display_name || item.name || item.code || $gettext('cet élément'));
  }

  // Liste principale : ses brouillons (liste servie par le serveur) ou ses lignes en mémoire.
  function mainDeleteTarget(): DeleteTarget {
    const server = masterListMode.value === 'server';
    return { resource: activeAdminModel.value, list: server ? mainDraftRows : genericItems, isMain: true, server };
  }

  // Un seul chemin pour supprimer un ou plusieurs enregistrements : confirmation, puis suppression —
  // DELETE /{id} pour un seul, une requête unique tout-ou-rien pour plusieurs ; l'impact éventuel est
  // annoncé (409 `CONFIRMATION_REQUIRED`, SaveConfirmationDialog) et appliqué par le serveur.
  async function deleteRecords(items: ScreenRecord[], target: DeleteTarget = mainDeleteTarget()) {
    // Lignes pas encore enregistrées (id « new_… ») : leur ajout est annulé, sans confirmation.
    const drafts = new Set(items.filter(isDraftRecord).map(item => item.id));
    if (drafts.size) target.list.value = target.list.value.filter(item => !drafts.has(item.id));
    const resource = target.resource;
    const ids: number[] = items.map(item => item.id).filter((id): id is number => typeof id === 'number');
    if (!ids.length) return;
    const many = ids.length > 1;

    const performDelete = async (): Promise<boolean> => {
      const result = many ? await api.deleteGenericItems(resource, ids) : await api.deleteGenericItem(resource, ids[0]);
      // La saisie en cours portait sur un enregistrement supprimé : plus rien à enregistrer. Pas pour
      // le panneau détail : la fiche ouverte est celle de la liste principale.
      if (target.isMain) discardUnsavedChanges();
      return Boolean(result?.confirmed);
    };
    // Après la suppression : la liste principale et sa fiche se rechargent ; le panneau détail retire
    // simplement les lignes supprimées.
    const refreshAfterDelete = async () => {
      if (target.isMain) {
        showFormModal.value = false;
        formModel.value = {};
        if (!target.server) await loadGenericItems();
      } else if (!target.server) {
        const deleted = new Set<unknown>(ids);
        target.list.value = target.list.value.filter(item => !deleted.has(item.id));
      }
    };

    deleteConfirmMessage.value = many
      ? $gettext('Voulez-vous vraiment supprimer ces %{count} éléments ? Cette action est irréversible.', { count: ids.length })
      : $gettext('Voulez-vous vraiment supprimer « %{name} » ? Cette action est irréversible.', { name: recordLabel(items[0]) });
    pendingDeleteCallback = async () => {
      const withImpact = await performDelete();
      notify('success', many
        ? $gettext('%{count} éléments supprimés avec succès !', { count: ids.length })
        : $gettext('Ressource supprimée avec succès !'));
      if (withImpact) {
        // Des données d'autres écrans ont changé (cours retirés de la grille). Séquentiel : lancés en
        // parallèle sur la même clé, TanStack Query annulerait l'une des requêtes (§15.T).
        await invalidateResourceCache(resource);
        await refreshAfterDelete();
        await options.reloadModuleData();
        return;
      }
      void refreshAfterDelete();
      mutated(resource);
    };
    showDeleteConfirmModal.value = true;
  }

  // Confirmation de ConfirmModal : exécute la suppression. Une confirmation d'impact refusée ensuite
  // (api.ConfirmationCancelledError) n'est pas une erreur.
  async function onConfirmPendingDelete() {
    showDeleteConfirmModal.value = false;
    let deleted = false;
    const callback = pendingDeleteCallback;
    if (callback) {
      try {
        await callback();
        deleted = true;
      } catch (err) {
        if (!(err instanceof api.ConfirmationCancelledError)) {
          notificationStore.showError(err, $gettext('Échec de l\'opération de suppression.'));
        }
      } finally {
        pendingDeleteCallback = null;
      }
    }
    settlePendingDelete(deleted);
  }

  function onCancelPendingDelete() {
    showDeleteConfirmModal.value = false;
    pendingDeleteCallback = null;
    settlePendingDelete(false);
  }

  /** Suppression demandée par un module (AppHost.deleteRecords) : même parcours, sur une liste à part. */
  function deleteRecordsFor(resource: string, items: ScreenRecord[]): Promise<boolean> {
    return new Promise<boolean>((resolve) => {
      settlePendingDelete(false);
      pendingDeleteResolve = resolve;
      deleteRecords(items, { resource, list: ref<ScreenRecord[]>([...items]), isMain: false })
        .then(() => {
          // Rien à confirmer (aucun identifiant enregistré) : la promesse ne resterait jamais tranchée.
          if (!showDeleteConfirmModal.value) settlePendingDelete(false);
        })
        .catch((err) => {
          notificationStore.showError(err, $gettext('Échec de l\'opération de suppression.'));
          settlePendingDelete(false);
        });
    });
  }

  async function onDeleteGeneric(item: ScreenRecord) {
    await deleteRecords([item]);
  }
  // Supprimer la sélection (§ 15.AJ) : barre d'actions de la liste ou fiche en édition groupée.
  async function onDeleteManyGeneric(items: ScreenRecord[]) {
    await deleteRecords(items);
  }

  // ==========================================
  // Duplication (architecture.md § 15.AM)
  // ==========================================
  // Proposée si le modèle le permet (`copyable: false` sinon) et si l'utilisateur a le droit de
  // création (`panel.access.create`) ; le serveur revérifie tout à l'appel.
  function isDuplicable(resource: string | undefined, panel?: ScreenPanelConfig | null): boolean {
    if (!resource) return false;
    if (panel?.access && panel.access.create === false) return false;
    return resourceSchema.isCopyable(resource);
  }
  // Fiche en panneau : seulement quand elle montre un enregistrement de la ressource affichée — pas
  // une fiche liée (`relationName`), que duplicateRecords ne vise pas.
  function isFormPanelDuplicable(panel: ScreenPanelConfig): boolean {
    if (panel?.relationName) return false;
    if (panel?.resourceKey && panel.resourceKey !== activeAdminModel.value) return false;
    return isDuplicable(activeAdminModel.value, panel);
  }
  // Une seule requête, tout ou rien, puis sélection des copies — une copie s'ouvre dans la fiche,
  // plusieurs passent en édition groupée.
  async function duplicateRecords(items: ScreenRecord[]) {
    const resource = activeAdminModel.value;
    const ids: number[] = items.map(item => item.id).filter((id): id is number => typeof id === 'number');
    if (!ids.length) return;
    // On duplique ce qui est enregistré : une saisie en cours se décide d'abord (§ 15.AI).
    if (!(await confirmLeave())) return;
    try {
      const copies = await api.copyGenericItems(resource, ids);
      notify('success', copies.length > 1
        ? $gettext('%{count} éléments dupliqués.', { count: copies.length })
        : $gettext('Élément dupliqué.'));
      showFormModal.value = false;
      if (masterListMode.value !== 'server') await loadGenericItems();
      mutated(resource);
      if (isInlineMode.value) {
        // GenericList applique cette sélection, puis `selection-change` charge la fiche.
        urlSelectedIds.value = copies.map(copy => copy.id);
      } else if (copies.length === 1) {
        onEditGeneric(copies[0]);
      }
    } catch (err) {
      notificationStore.showError(err, $gettext('Impossible de dupliquer.'));
    }
  }

  // ==========================================
  // Liste détail (filtrée par la sélection du maître, ou annexe)
  // ==========================================
  const detailListItems = ref<ScreenRecord[]>([]);
  const detailListLoading = ref(false);
  // Liste détail servie par le serveur : son domaine (valeurs du champ du maître dans
  // `filterByField`), ses brouillons. `null` : pas de maître choisi ; liste annexe : tout.
  const detailFilterValues = shallowRef<unknown[] | null>(null);
  const detailDraftRows = shallowRef<ListRow[]>([]);

  function getDetailPanel(): (ScreenPanelConfig & DetailPanelLike) | undefined {
    return panelsOf().find((p) => p.component === 'GenericList' && p.role === 'detail');
  }
  function isDetailServerList(panel: DetailPanelLike | undefined = getDetailPanel()): boolean {
    return !!panel?.resourceKey && resourceSchema.isSearchable(panel.resourceKey);
  }
  // Panneau détail sans champ de filtre : liste annexe qui montre TOUTE sa ressource (ex. les temps
  // de trajet sous la liste des sites, architecture.md § 15.E, « Liste annexe »).
  function isUnfilteredDetail(panel: DetailPanelLike | null | undefined): boolean {
    return !!panel && !panel.listConfig?.filterFromMasterField && !panel.listConfig?.filterByField;
  }
  const detailListSource = computed<ServerListSource | null>(() => {
    const panel = getDetailPanel();
    if (!panel?.resourceKey || !isDetailServerList(panel)) return null;
    if (isUnfilteredDetail(panel)) return { resource: panel.resourceKey };
    const field = panel.listConfig?.filterByField;
    return { resource: panel.resourceKey, domain: [[field as string, 'in', detailFilterValues.value || []]] };
  });
  watch(() => getDetailPanel()?.resourceKey, () => { detailDraftRows.value = []; });
  const detailColumnsConfig = computed(() => {
    const detailPanel = getDetailPanel();
    if (!detailPanel?.resourceKey) return [];
    return buildColumnsConfig(resourceSchema, detailPanel.resourceKey, detailListItems.value, configuredColumnKeys(detailPanel));
  });

  // Valeurs du champ du maître qui filtrent la liste détail : lues sur la ligne du maître affichée,
  // sinon sur l'enregistrement relu par son id. `null` : pas exactement un maître choisi.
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

  async function loadDetailListItems() {
    const detailPanel = getDetailPanel();
    if (!detailPanel?.resourceKey) {
      detailListItems.value = [];
      return;
    }
    // Schéma pas encore chargé : relancé à son arrivée (watch plus bas).
    if (!resourceSchema.loaded.value) return;
    // Liste servie par le serveur : GenericList charge ses pages ; il ne reste qu'à lire les valeurs
    // du maître qui la filtrent.
    if (isDetailServerList(detailPanel)) {
      detailFilterValues.value = isUnfilteredDetail(detailPanel) ? null : await masterFilterValues(detailPanel);
      return;
    }
    if (isUnfilteredDetail(detailPanel)) {
      // Spinner au premier chargement seulement.
      detailListLoading.value = detailListItems.value.length === 0;
      try {
        detailListItems.value = (await api.fetchAllGenericItems(detailPanel.resourceKey)).items;
      } catch (err) {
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
      // Filtrage côté client sur l'ensemble des valeurs du champ maître (ressource virtuelle).
      const res = await api.fetchAllGenericItems(detailPanel.resourceKey);
      const filterSet = new Set(filterValues);
      detailListItems.value = res.items.filter((item: ScreenRecord) => filterSet.has(item[filterField]));
    } catch (err) {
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
    if (!isUnfilteredDetail(getDetailPanel())) void loadDetailListItems();
  });

  // Ajout d'une ligne dans le panneau détail : brouillon local (id « new_… »), pré-rempli avec les
  // défauts du schéma puis du serveur (CRUDMixin.default_get, avec la ressource et l'id du maître en
  // contexte). Créée au serveur à la première saisie (onUpdateDetailGenericInline).
  async function onAddDetailGeneric() {
    const detailPanel = getDetailPanel();
    if (!detailPanel?.resourceKey || (!isUnfilteredDetail(detailPanel) && selectedParentIds.value.length !== 1)) return;
    const masterPanel = masterListPanel();
    const masterItem = genericItems.value.find(x => x.id === selectedParentIds.value[0]);
    const newItem: ScreenRecord = {};
    getFormFieldsConfig(detailPanel.resourceKey, detailPanel).forEach((field) => {
      if (field.default !== undefined) newItem[field.key] = field.default;
    });
    const masterId = masterItem?.id ?? (selectedParentIds.value.length === 1 ? selectedParentIds.value[0] : undefined);
    const context = masterPanel && masterId !== undefined ? { resource: masterPanel.resourceKey, id: masterId } : {};
    Object.assign(newItem, await api.fetchDefaults(detailPanel.resourceKey, context));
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

  async function onUpdateDetailGenericInline(item: ScreenRecord) {
    const detailPanel = getDetailPanel();
    if (!detailPanel?.resourceKey) return;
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
        notify('success', $gettext('Élément créé directement !'));
      } else {
        const updated = await api.updateGenericItem(resource, item.id as number, item);
        if (current) updateDetailRow(resource, item.id, () => updated);
        notify('success', $gettext('Élément mis à jour directement !'));
      }
      mutated(resource);
    } catch (err) {
      notificationStore.showError(err, $gettext('Échec de l\'enregistrement en ligne.'));
      if (oldItem && !String(item.id).startsWith('new_')) updateDetailRow(resource, item.id, () => oldItem);
    }
  }

  // Panneau détail : même chemin que la liste principale, sur la ressource du panneau détail.
  async function onDeleteDetailGeneric(item: ScreenRecord) {
    const detailPanel = getDetailPanel();
    if (!detailPanel?.resourceKey) return;
    const server = isDetailServerList(detailPanel);
    await deleteRecords([item], { resource: detailPanel.resourceKey, list: server ? detailDraftRows : detailListItems, isMain: false, server });
  }

  // ==========================================
  // Rafraîchissements
  // ==========================================
  // Rafraîchit le panneau maître et, s'il dépend du même enregistrement sélectionné, le panneau
  // détail — quelle que soit la ressource affichée (jeton d'écriture périmé, fin d'un calcul).
  // invalidateQueries (pas refetch) : plusieurs invalidations de la même clé dans le même tick ne
  // relancent qu'une requête (§15.T).
  async function refreshActiveGenericPanel() {
    if (activeTab.value !== 'admin') return;
    await queryClient.invalidateQueries({ queryKey: ['genericList', activeAdminModel.value] });
    const detailResource = getDetailPanel()?.resourceKey;
    if (detailResource && detailResource !== activeAdminModel.value) await invalidateResourceCache(detailResource);
    await loadDetailListItems();
  }

  // Variante ciblée pour `resource:mutated` : on ne rafraîchit que si la ressource mutée est
  // affichée (maître ou détail).
  async function refreshActiveGenericPanelIfMatches(resource: string) {
    if (activeTab.value !== 'admin') return;
    if (resource === activeAdminModel.value) {
      // La fiche ouverte est un INSTANTANÉ pris à la sélection : une mutation hors du cycle
      // enregistrer/modifier (ex. un assistant qui écrit par RPC) ne le rafraîchit pas d'elle-même.
      // Liste servie par le serveur : la fiche peut venir d'une autre page — relue par son id.
      if (formModel.value?.id != null) {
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
    if (detailPanel && resource === detailPanel.resourceKey) await loadDetailListItems();
  }

  // ==========================================
  // Fiches en fenêtre ouvertes par les widgets de relation (AppHost.openRecordForm, § 31.E)
  // ==========================================
  // GenericForm en mode fenêtre et getFormFieldsConfig, avec les panneaux de l'écran qui affiche la
  // ressource (services/screens.ts) : la mise en page ui.json de cet écran, en lecture seule sans
  // droit d'écriture.
  const recordDialogs = ref<RecordDialog[]>([]);
  let recordDialogSeq = 0;

  async function openRecordForm(
    resource: string,
    openOptions: { id?: number | string; defaults?: ScreenRecord; readOnly?: boolean; wide?: boolean } = {},
  ): Promise<ScreenRecord | null> {
    let panels: ScreenPanelConfig[] = [];
    let screenTitle = '';
    try {
      const screens = await loadScreens();
      const screen = screenForResource(screens, resource);
      panels = ((screen?.panels || []) as ScreenPanelConfig[]).filter((panel) => panel?.resourceKey === resource);
      screenTitle = screen?.title.split(' › ').pop() || '';
      // Pas de fiche sur l'écran de la ressource : celle déclarée pour la ressource sur un autre
      // écran (2026-12-31), comme la vue formulaire par défaut d'Odoo — qu'elle soit portée par un
      // panneau fiche ou par la liste qui l'ouvre (`formConfig` d'un panneau liste, « Détail »).
      if (!panels.some((p) => p.formConfig)) {
        const declared = screens.flatMap((s) => (s.panels || []) as ScreenPanelConfig[])
          .find((p) => p?.resourceKey === resource && p.formConfig);
        if (declared) panels = [declared];
      }
    } catch {
      // Menus indisponibles : fiche construite à partir du seul schéma.
    }
    const panel = panels.find((p) => p.formConfig) || panels[0];
    let model: ScreenRecord = { ...(openOptions.defaults || {}) };
    if (openOptions.id !== undefined && openOptions.id !== null) {
      try {
        const res = await api.fetchGenericList(resource, 0, 1, undefined, { ids: String(openOptions.id) });
        if (!res.items[0]) throw new Error($gettext('Élément introuvable.'));
        model = { ...res.items[0] };
      } catch (e) {
        notificationStore.showError(e, $gettext('Élément introuvable.'));
        return null;
      }
    }
    const baseConfig = (panel?.access?.readOnly ? accessAwareFormConfig(panel) : panel?.formConfig) || {};
    const formConfig = openOptions.readOnly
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
        wide: openOptions.wide,
        resolve,
      });
    });
  }

  function closeRecordDialog(dialog: RecordDialog, record: ScreenRecord | null) {
    recordDialogs.value = recordDialogs.value.filter((d) => d.key !== dialog.key);
    dialog.resolve(record);
  }

  async function saveRecordDialog(dialog: RecordDialog, value: ScreenRecord): Promise<boolean> {
    // Un refus du serveur est levé vers la fiche en fenêtre (GenericForm.vue, saveHandler), qui
    // l'affiche : champ par champ pour une erreur de validation, en notification sinon.
    const saved = dialog.model.id
      ? await api.updateGenericItem(dialog.resource, dialog.model.id as number, value)
      : await api.createGenericItem(dialog.resource, value);
    notify('success', dialog.model.id ? $gettext('Ressource modifiée avec succès !') : $gettext('Ressource créée avec succès !'));
    mutated(dialog.resource);
    closeRecordDialog(dialog, saved);
    return true;
  }

  // Un assistant soumis vient de lancer un traitement en arrière-plan (startsBackgroundJob,
  // GenericWizard.vue) : les modules sont prévenus (le calcul automatique suit la résolution).
  function onWizardJobStarted(payload: { startsBackgroundJob: boolean }) {
    if (payload?.startsBackgroundJob) {
      for (const hook of getModuleHooks('backgroundJobStarted')) hook();
    }
  }

  return {
    // feuille et classement
    activeTab, activeLeaf, activeAdminModel, activeListPanel, classifyActiveLeaf, onLeafChange,
    isInlineMode, inlineFormTitle,
    // URL
    urlPathIds, urlSelectedIds, urlListState, onListStateChange, onInitialListStateApplied,
    onInitialSelectionApplied, restoreFromLocation, onPopState, navigate,
    // liste maître
    genericItems, genericLoading, masterListSource, mainDraftRows, columnsConfig, onListNeededFields, masterAutoSelectSingle,
    invalidateResourceCache, loadGenericItems,
    // champs
    formFieldsConfig, getFormFieldsConfig,
    // fiche
    showFormModal, formTitle, formModel, isEditing, selectedParentIds, selectedRelatedRecords, isAddingInline,
    onAddGeneric, onEditGeneric, onRowClickGeneric, onSelectionChangeGeneric, onSubmitGeneric, onUpdateGenericInline,
    // suppression et duplication
    showDeleteConfirmModal, deleteConfirmMessage, deleteRecords, deleteRecordsFor, onConfirmPendingDelete, onCancelPendingDelete,
    onDeleteGeneric, onDeleteManyGeneric, isDuplicable, isFormPanelDuplicable, duplicateRecords,
    // liste détail
    detailListItems, detailListLoading, detailListSource, detailDraftRows, detailColumnsConfig, isUnfilteredDetail,
    onAddDetailGeneric, onUpdateDetailGenericInline, onDeleteDetailGeneric,
    // rafraîchissements
    refreshActiveGenericPanel, refreshActiveGenericPanelIfMatches,
    // fenêtres
    recordDialogs, openRecordForm, closeRecordDialog, saveRecordDialog, onWizardJobStarted,
  };
}

/** Le contrôleur d'écran (voir createListFormScreen). */
export type ListFormScreen = ReturnType<typeof createListFormScreen>;

/** Clé d'injection typée du contrôleur (posée par App.vue). */
export const LIST_FORM_SCREEN_KEY: InjectionKey<ListFormScreen> = Symbol('listFormScreen');

/** Crée le contrôleur des écrans génériques et le pose pour les descendants (une fois, par App.vue). */
export function useListFormScreen(options: ListFormScreenOptions): ListFormScreen {
  const screen = createListFormScreen(options);
  provide(LIST_FORM_SCREEN_KEY, screen);
  return screen;
}

/** Le contrôleur de l'écran affiché, pour un panneau du socle (components/panels/). */
export function useScreen(): ListFormScreen {
  const screen = inject(LIST_FORM_SCREEN_KEY, null);
  if (!screen) throw new Error("Contrôleur d'écran absent (useListFormScreen n'a pas été appelé par l'application).");
  return screen;
}
