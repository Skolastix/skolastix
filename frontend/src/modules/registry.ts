// Registre des modules frontend (voir specs/architecture.md § 28, specs/archive/plan_modularite.md § 5.10).
//
// Un module qui a ses propres composants graphiques fournit un dossier miroir
// `frontend/src/modules/<nom>/index.ts`, du même nom que son module backend :
//
//   export default {
//     panels:   { CouncilPlanner: () => import('./CouncilPlanner.vue') },
//     widgets:  { council_slot: { component: () => import('./CouncilSlot.vue'), contexts: ['form'] } },
//     overlays: { CouncilBanner: () => import('./CouncilBanner.vue') },
//     setup:    (host) => ({ start() { … }, fetchScore() { … } }),
//   };
//
// - `overlays` : composants montés en permanence à la racine de l'application (une couche de
//   progression, un bandeau…), sans propriétés : ils lisent l'état de leur module et l'hôte
//   (`getAppHost()`).
// - `topbarItems` : petits composants ajoutés à la barre du haut, avant le thème (ex. le bouton qui
//   ouvre l'assistant), sans propriétés, comme les couches.
// - `banners` : bandeaux affichés sous la barre du haut, à côté de ceux du socle (« nouvelle
//   version », « autre base ouverte »), sans propriétés — ex. « calcul en cours, lancé par … ». Un
//   bandeau ne masque rien : l'écran reste consultable.
// - `setup` : appelé une fois, à l'activation du module, avec l'hôte (`AppHost`) ; renvoie les
//   branchements (`AppHooks`) que l'application appelle à des moments précis, sans rien savoir du
//   module. Sans module qui les fournit, l'application fait sans (ex. : pas de score affiché).
// - `llmTools` : outils que le module met à disposition de l'assistant (module llm_base), dans un
//   fichier chargé seulement quand l'assistant les demande (`loadModuleLlmTools`). Le contrat est
//   ici, dans le socle : un module métier déclare ses outils sans dépendre de llm_base (voir
//   specs/archive/reflexion_integration_llm.md §6.A).
//
// Vite découvre seul ces dossiers à la compilation (import.meta.glob ci-dessous) : ajouter un module
// revient à ajouter son dossier, sans fichier central à modifier. Le code d'un module forme un
// fichier séparé, téléchargé seulement si le serveur annonce le module comme chargé (whoami) — et
// chacun de ses composants seulement quand il est affiché.
import { loadModuleCatalog } from '../i18n';
import { defineAsyncComponent, shallowReactive } from 'vue';
import type { AsyncComponentLoader, Component, Ref } from 'vue';
import type { QueryClient } from '@tanstack/vue-query';
import { registerErrorBehaviors, registerWriteRecoveries, type ApiErrorBehavior, type WriteRecovery } from '../services/errorBehaviors';
import type { GenericRecord, GenericRow } from '../services/api';
import type { ScreenRecord } from '../composables/screenFields';

export type WidgetContext = 'list' | 'form';

/** Chargement à la demande d'un composant (`() => import('./X.vue')`). */
export type ComponentLoader = AsyncComponentLoader<Component>;

export type NotificationType = 'success' | 'error' | 'info';

/** Sélection en cours dans les écrans génériques (liste maître, formulaire, feuille de menu). */
export interface AppSelection {
  /** Ressource du panneau maître affiché (ex. « teachers »). */
  resourceKey: Readonly<Ref<string>>;
  /** Identifiants sélectionnés dans la liste maître. */
  selectedIds: Readonly<Ref<Array<string | number>>>;
  /** Enregistrement ouvert dans le formulaire. */
  record: Readonly<Ref<GenericRow>>;
  /** Identifiant de la feuille de menu affichée. */
  leafId: Readonly<Ref<string | undefined>>;
}

/** Ce que l'application (App.vue) met à disposition des modules. */
export interface AppHost {
  /** Vrai pendant un traitement qui bloque la grille (calcul, réinitialisation…). */
  loading: Ref<boolean>;
  /** Demande aux modules de recharger leurs données (branchement `reloadData`). */
  reloadData: () => void;
  /** Notification ; `action` ajoute un bouton (« Réactiver », « Annuler »…) qui l'exécute puis
   *  ferme la notification (stores/notifications.ts). Renvoie son identifiant. */
  notify: (type: NotificationType, message: string, options?: { action?: { label: string; handler: () => void } }) => number | void;
  /** Erreur d'une action : le comportement enregistré pour son code s'il y en a un (`errorBehaviors`,
   *  services/errorBehaviors.ts — fenêtre de conflit, bilan du calcul…), sinon son message en
   *  notification d'erreur (`fallback` si elle n'en a pas). */
  notifyError: (error: unknown, fallback: string) => void;
  /** Ferme une notification devenue sans objet (« Annuler » d'un geste déjà annulé par Ctrl+Z). */
  dismissNotification: (id: number) => void;
  /** Cache des requêtes de l'application (TanStack Query), partagé avec les écrans génériques. */
  queryClient: QueryClient;
  /** Marque périmées les listes et options d'une ressource modifiée. */
  invalidateResource: (resourceName: string) => Promise<void> | void;
  /** Schéma de l'interface (`/api/ui/schema`, traduit, sans les modules inactifs), chargé une seule
   *  fois par page et partagé avec l'application (services/uiSchema.ts, audit FRONT-6 point 2). */
  loadUiSchema: () => Promise<Record<string, unknown>>;
  selection: AppSelection;
  /** Ouvre une adresse de l'application (chemin de menu, `?id=`, `?domain=`…) sans recharger la
   *  page, comme le ferait l'utilisateur (voir services/urlState.ts, « URLs profondes »). */
  navigate: (url: string) => void;
  /** Largeur réservée à droite par un panneau latéral de module (0 : aucun), que l'écran laisse
   *  libre au lieu de passer dessous. */
  setSidePanelWidth: (px: number) => void;
  /** Ouvre la fiche d'un enregistrement (`id`) ou une fiche de création (`defaults`) dans une
   *  fenêtre au-dessus de l'écran en cours, avec la mise en page de l'écran de la ressource
   *  (architecture.md § 31.E). Rend l'enregistrement sauvegardé, ou null si l'utilisateur annule. */
  openRecordForm: (resource: string, options?: { id?: number | string; defaults?: GenericRow; readOnly?: boolean; wide?: boolean }) => Promise<ScreenRecord | null>;
  /** Ouvre l'assistant `actionId` de la ressource `resourceKey`, comme une feuille `action` du menu.
   *  `context` est versé dans le brouillon de l'assistant (ex. `active_model` et `active_ids` d'une
   *  action `bulk_wizard`, architecture.md § 15.AK). */
  triggerAction: (action: TriggerActionRequest) => Promise<void>;
  /** Supprime des enregistrements par le même chemin que les listes : confirmation, suppression
   *  (impact éventuel annoncé et appliqué par le serveur, `delete_confirmations`), rechargement.
   *  Rend vrai si la suppression a eu lieu, faux si l'utilisateur a renoncé ou si elle a échoué
   *  (erreur déjà notifiée). */
  deleteRecords: (resource: string, items: GenericRecord[]) => Promise<boolean>;
}

/** Placement automatique d'une sélection de cours (`AppHooks.placeCourses`). */
export interface PlaceCoursesOptions {
  /** D'où vient la demande : le volet des cours à placer (« Placer les N »), une sélection de la
   *  grille (fiche T) ou la fenêtre de conflit (cours retirés à replacer). */
  origin?: 'unplaced_panel' | 'selection' | 'conflict';
  /** Gel souple : déplacer d'autres cours s'il le faut pour placer la sélection. */
  softFreeze?: boolean;
  /** Lancer le calcul sans ouvrir l'assistant (fenêtre de conflit). */
  silent?: boolean;
}

/** Demande d'ouverture d'un assistant (menu de gauche, action `bulk_wizard` d'une liste). */
export interface TriggerActionRequest {
  resourceKey: string;
  actionId: string;
  // Enregistrement sur lequel ouvrir l'assistant (ex. « Décomposer le cours » depuis la Fiche T) ;
  // absent : le seul enregistrement d'une ressource singleton (action de menu).
  recordId?: number;
  context?: { active_model?: string; active_ids?: (number | string)[] } & GenericRow;
}

/** Ce que l'assistant met à disposition d'un outil pendant son exécution (module llm_base). */
export interface LlmToolContext {
  host: AppHost;
  /** Tous les enregistrements lisibles d'une ressource, depuis le cache partagé de l'interface
   *  (rechargés seulement s'ils sont périmés), avec les droits de l'utilisateur. */
  readAll: (resource: string) => Promise<GenericRecord[]>;
  /** Nom d'affichage d'un enregistrement d'une ressource. */
  displayName: (resource: string, id: number | null | undefined) => Promise<string | null>;
  /** Taille maximale du résultat sérialisé, en caractères (budget de taille, spec §6.D) : un outil
   *  qui renvoie une liste la tronque lui-même et le signale (`truncated`, `total`). */
  budget: number;
}

/** Schéma JSON des paramètres d'un outil (sous-ensemble utile, vérifié par llm_base/harness.ts). */
export interface LlmJsonSchema {
  type?: string | string[];
  description?: string;
  properties?: Record<string, LlmJsonSchema>;
  required?: string[];
  items?: LlmJsonSchema;
  enum?: unknown[];
  additionalProperties?: boolean;
  [keyword: string]: unknown;
}

/** Paramètres d'un appel d'outil : l'objet JSON écrit par le modèle. */
export type LlmToolArgs = Record<string, unknown>;

/** Outil offert au LLM : décrit dans le champ `tools` de la requête (format OpenAI), exécuté dans
 *  le navigateur. Le résultat est sérialisé en JSON et renvoyé au LLM.
 *
 *  `Args` : forme des paramètres une fois vérifiés contre `parameters` (harness.ts, validateArgs :
 *  champs obligatoires présents, types et valeurs admises) ; `Result` : ce que rend `execute`, relu
 *  par `summarize`. Méthodes (et non propriétés fonctions) : un outil typé se range dans une liste
 *  `LlmTool[]`. */
export interface LlmTool<Args extends object = LlmToolArgs, Result = unknown> {
  name: string;
  description: string;
  /** Schéma JSON des paramètres (`function.parameters` du format OpenAI). */
  parameters: LlmJsonSchema;
  execute(args: Args, context: LlmToolContext): Promise<Result>;
  /** Trace affichée sous la question (« Lu : cours de 6eB (28) ») ; par défaut, le nom de l'outil. */
  summarize?(args: Args, result: Result): string;
}

/** Règle en cause dans une case de l'aide au placement, et son effet sur le score. `label` et
 *  `resource` (champ du cours : teacher_ids…) sont ajoutés par le module de calcul. */
export interface HeatmapReason {
  name: string;
  impact_hard: number;
  impact_medium: number;
  impact_soft: number;
  label?: string;
  resource?: string;
}

/** Case de l'aide au placement : score du cours s'il était placé sur ce créneau, et pourquoi. */
export interface HeatmapCell {
  hard: number;
  medium: number;
  soft: number;
  reasons: HeatmapReason[];
}

/** Aide au placement d'un cours : une case par identifiant de créneau (clé de l'objet JSON). */
export type CourseHeatmap = Record<string, HeatmapCell>;

export interface TimetableScore {
  hard_score: number;
  medium_score: number;
  soft_score: number;
  summary: string;
  matches: Record<string, { hard: number; medium: number; soft: number; count: number }>;
}

/** Options du branchement `reloadData`. */
export interface ModuleReloadOptions {
  /** Premier chargement, au démarrage de l'application : rien n'a changé sous nos pieds, il n'y a
   *  rien à marquer périmé. Le module lit ses données sans invalider le cache : une invalidation
   *  relirait aussi les listes des mêmes ressources que l'écran affiché vient de lire ou lit
   *  (architecture.md § 15.AT, « Fraîcheur des données »). */
  initial?: boolean;
}

/** Branchements qu'un module peut fournir à l'application — tous facultatifs. */
export interface AppHooks {
  /** L'application a démarré (base choisie, modules activés). */
  start?: () => void;
  /** Remplace l'appel au serveur d'un RPC d'assistant ; `null` : appel serveur habituel. */
  rpcOverride?: (rpc: string, kwargs: GenericRow) => Promise<unknown>;
  /** Un assistant vient de lancer un traitement en arrière-plan (`startsBackgroundJob`). */
  backgroundJobStarted?: () => void;
  /** Placement automatique d'une sélection de cours, fourni par le module de calcul ; sans lui, la
   *  grille ne propose pas « Placer les N ». */
  placeCourses?: (courseIds: number[], options?: PlaceCoursesOptions) => Promise<void>;
  /** Aide au placement d'un cours, par créneau ; `null` : rien à afficher. */
  fetchHeatmap?: (courseId: number) => Promise<CourseHeatmap | null>;
  /** Score de l'emploi du temps. */
  fetchScore?: () => Promise<TimetableScore | null>;
  /** Message à afficher après une modification à la main, selon l'évolution du score ; `null` : le
   *  message de confirmation de l'action. */
  scoreChangeNotification?: (oldScore: TimetableScore, newScore: TimetableScore) => { type: NotificationType; message: string } | null;
  /** Un cours vient d'être placé à la main (créneau et semaine renvoyés par le serveur). */
  courseMoved?: (courseId: number, timeslotId: number | null, weekType: string | null) => void;
  /** Des données ont pu changer côté serveur (ressource modifiée, jeton d'écriture périmé). */
  dataChanged?: () => void;
  /** Charger les données du module : au démarrage (`initial`), puis à chaque rechargement (retour sur
   *  une page du module, jeton périmé, fin d'un calcul…). */
  reloadData?: (options?: ModuleReloadOptions) => Promise<void> | void;
  /** Une ressource vient d'être modifiée (événement `resource:mutated`). */
  resourceMutated?: (resourceName: string) => void;
  /** L'utilisateur change de feuille de menu. */
  leafChanged?: () => void;
  /** Options des champs horaires (`type: time`) des formulaires génériques. */
  formTimeOptions?: () => { value: string; label: string }[];
  /** Pas des durées proposées par le champ générique « durée », en minutes ; `null` : pas encore
   *  connu (composables/useDurationStep.ts, 30 minutes sans module qui en fournit un). Lu dans un
   *  `computed` : une valeur réactive suffit à le tenir à jour. */
  durationStep?: () => number | null;
  /** Comportements par code d'erreur de l'API (audit SEP-6 point 4) : ex. `PLACEMENT_CONFLICT`
   *  ouvre la fenêtre de conflit, d'où que vienne l'erreur (grille, formulaire générique…). Lancés par
   *  `AppHost.notifyError` ; enregistrés à l'activation du module (services/errorBehaviors.ts). */
  errorBehaviors?: Record<string, ApiErrorBehavior>;
  /** Rattrapage d'un enregistrement de fiche refusé, par code d'erreur : ex. `PLACEMENT_CONFLICT`
   *  depuis la fiche d'un cours, « Retirer et placer » enregistre la saisie avec la place. Lancés par
   *  `updateGenericItem` (services/errorBehaviors.ts). */
  writeRecoveries?: Record<string, WriteRecovery>;
}

export interface FrontendModuleDefinition {
  panels?: Record<string, ComponentLoader>;
  /** Panneaux qui occupent toute leur page (ex. la grille d'emploi du temps) : leur feuille n'est
   *  pas un écran générique de liste et de formulaire. */
  pages?: string[];
  widgets?: Record<string, { component: ComponentLoader; contexts?: WidgetContext[] }>;
  /** Types de tuiles propres au module, pour le tableau de bord (architecture.md § 28.Q). */
  tiles?: Record<string, ComponentLoader>;
  overlays?: Record<string, ComponentLoader>;
  topbarItems?: Record<string, ComponentLoader>;
  banners?: Record<string, ComponentLoader>;
  setup?: (host: AppHost) => AppHooks;
  /** Outils pour l'assistant, chargés à la demande (voir `LlmTool`). */
  llmTools?: () => Promise<{ default: LlmTool[] }>;
}

export interface ServerModule {
  name: string;
  frontend_depends?: string[];
}

type Loader = () => Promise<{ default: FrontendModuleDefinition }>;

const LOADERS = import.meta.glob<{ default: FrontendModuleDefinition }>('./*/index.ts') as Record<string, Loader>;

function moduleName(path: string): string {
  return path.split('/')[1];
}

/** Modules frontend présents dans l'interface compilée. */
export function availableFrontendModules(loaders: Record<string, Loader> = LOADERS): string[] {
  return Object.keys(loaders).map(moduleName).sort();
}

// Registre UNIQUE des panneaux d'écran (audit d'architecture GEN-1) : ceux du socle (liste, fiche,
// tableau croisé, tableau de bord… — components/panels/index.ts, enregistrés par App.vue) et ceux des
// modules (`panels` de leur définition) s'y enregistrent de la même façon ; ScreenView.vue y cherche
// le composant de tout panneau d'un écran (`component` dans ui.json). Un nom déjà pris est refusé : le
// premier enregistré gagne (le socle, enregistré avant l'activation des modules).
const panels = shallowReactive<Record<string, Component>>({});
const panelOwners: Record<string, string> = {};
const widgets: Record<string, { component: Component; contexts: WidgetContext[] }> = {};
const overlays = shallowReactive<Record<string, Component>>({});
const tiles = shallowReactive<Record<string, Component>>({});
const topbarItems = shallowReactive<Record<string, Component>>({});
const banners = shallowReactive<Record<string, Component>>({});
const pages = new Set<string>();
const hooks = shallowReactive<AppHooks[]>([]);
const llmToolLoaders: Record<string, () => Promise<{ default: LlmTool[] }>> = {};
const activated = new Set<string>();
let appHost: AppHost | null = null;

/**
 * Enregistre des panneaux d'écran au nom de `owner` (« socle » ou le nom d'un module). Chaque panneau
 * est chargé à la demande, à son premier affichage. Un nom déjà enregistré par un autre est refusé et
 * signalé dans la console.
 */
export function registerPanels(owner: string, definitions: Record<string, ComponentLoader>): void {
  for (const [panelName, load] of Object.entries(definitions)) {
    const current = panelOwners[panelName];
    if (current && current !== owner) {
      console.warn(`Panneau « ${panelName} » déjà enregistré par ${current} : celui de ${owner} est ignoré.`);
      continue;
    }
    panelOwners[panelName] = owner;
    panels[panelName] = defineAsyncComponent(load);
  }
}

/** Déclare l'hôte transmis au `setup` des modules — par App.vue, avant `activateModules`. */
export function setAppHost(host: AppHost): void {
  appHost = host;
}

/** L'hôte de l'application (pour les composants des modules). */
export function getAppHost(): AppHost {
  if (!appHost) throw new Error("Hôte de l'application non déclaré (setAppHost).");
  return appHost;
}

/**
 * Charge le `index.ts` des modules que le serveur annonce comme chargés, et enregistre leurs
 * panneaux et widgets. Un module frontend présent mais non annoncé n'est jamais téléchargé.
 */
export async function activateModules(names: string[], loaders: Record<string, Loader> = LOADERS): Promise<void> {
  const byName = Object.fromEntries(Object.entries(loaders).map(([path, loader]) => [moduleName(path), loader]));
  for (const name of names) {
    if (activated.has(name) || !byName[name]) continue;
    activated.add(name);
    // Le catalogue de traduction du module arrive avec lui (rien en français, voir i18n.ts).
    const [loaded] = await Promise.all([byName[name](), loadModuleCatalog(name)]);
    const definition = loaded.default || {};
    registerPanels(name, definition.panels || {});
    for (const [widgetName, entry] of Object.entries(definition.widgets || {})) {
      widgets[widgetName] = { component: defineAsyncComponent(entry.component), contexts: entry.contexts || ['form'] };
    }
    for (const [tileType, load] of Object.entries(definition.tiles || {})) {
      tiles[tileType] = defineAsyncComponent(load);
    }
    for (const pageName of definition.pages || []) {
      pages.add(pageName);
    }
    for (const [overlayName, load] of Object.entries(definition.overlays || {})) {
      overlays[overlayName] = defineAsyncComponent(load);
    }
    for (const [itemName, load] of Object.entries(definition.topbarItems || {})) {
      topbarItems[itemName] = defineAsyncComponent(load);
    }
    for (const [bannerName, load] of Object.entries(definition.banners || {})) {
      banners[bannerName] = defineAsyncComponent(load);
    }
    if (definition.llmTools) {
      llmToolLoaders[name] = definition.llmTools;
    }
    if (definition.setup) {
      const moduleHooks = definition.setup(getAppHost());
      hooks.push(moduleHooks);
      if (moduleHooks.errorBehaviors) registerErrorBehaviors(moduleHooks.errorBehaviors);
      if (moduleHooks.writeRecoveries) registerWriteRecoveries(moduleHooks.writeRecoveries);
    }
  }
}

/** Couches fournies par les modules activés, à monter à la racine de l'application. */
export function getModuleOverlays(): Record<string, Component> {
  return overlays;
}

/** Éléments de la barre du haut fournis par les modules activés. */
export function getModuleTopbarItems(): Record<string, Component> {
  return topbarItems;
}

/** Bandeaux fournis par les modules activés, affichés sous la barre du haut. */
export function getModuleBanners(): Record<string, Component> {
  return banners;
}

/** Branchements des modules activés qui fournissent `name`, dans l'ordre d'activation. */
export function getModuleHooks<K extends keyof AppHooks>(name: K): NonNullable<AppHooks[K]>[] {
  return hooks.map((entry) => entry[name]).filter((hook): hook is NonNullable<AppHooks[K]> => typeof hook === 'function');
}

/**
 * Outils pour l'assistant de tous les modules activés, chargés à la demande : le fichier `llmTools`
 * d'un module n'est téléchargé qu'ici. Un nom d'outil déjà pris est refusé (le premier module gagne,
 * dans l'ordre d'activation) et signalé dans la console.
 */
export async function loadModuleLlmTools(): Promise<LlmTool[]> {
  const loaded = await Promise.all(Object.entries(llmToolLoaders).map(async ([module, load]) => ({ module, tools: (await load()).default || [] })));
  const byName = new Map<string, LlmTool>();
  for (const { module, tools } of loaded) {
    for (const tool of tools) {
      if (byName.has(tool.name)) {
        console.warn(`Outil d'assistant « ${tool.name} » déclaré deux fois (module ${module}) : ignoré.`);
        continue;
      }
      byName.set(tool.name, tool);
    }
  }
  return [...byName.values()];
}

/** Composant d'un panneau d'écran (socle ou module), ou null si aucun ne porte ce nom. */
export function getPanel(name: string | undefined): Component | null {
  return (name && panels[name]) || null;
}

/** Vrai si le panneau occupe toute sa page (déclaré dans `pages` par son module). */
export function isModulePage(name: string | undefined): boolean {
  return !!name && pages.has(name);
}

/** Type de tuile du tableau de bord fourni par un module, ou null. */
export function getModuleTile(type: string | undefined): Component | null {
  return (type && tiles[type]) || null;
}

/** Widget de champ fourni par un module, pour le contexte demandé, ou null. */
export function getModuleWidget(name: string | undefined, context: WidgetContext): Component | null {
  if (!name) return null;
  const entry = widgets[name];
  return entry && entry.contexts.includes(context) ? entry.component : null;
}

/**
 * Dossiers frontend attendus par les modules chargés côté serveur (`frontend_depends` de leur
 * manifeste) mais absents de l'interface compilée — à signaler clairement : l'interface a été
 * compilée sans eux, leurs écrans ne pourront pas s'afficher.
 */
export function missingFrontendModules(serverModules: ServerModule[], available: string[] = availableFrontendModules()): { module: string; missing: string[] }[] {
  const present = new Set(available);
  return serverModules
    .map((module) => ({ module: module.name, missing: (module.frontend_depends || []).filter((dep) => !present.has(dep)) }))
    .filter((entry) => entry.missing.length > 0);
}

/** Pour les tests : remet le registre à zéro. */
export function resetModuleRegistry(): void {
  for (const key of Object.keys(panels)) delete panels[key];
  for (const key of Object.keys(panelOwners)) delete panelOwners[key];
  for (const key of Object.keys(widgets)) delete widgets[key];
  for (const key of Object.keys(overlays)) delete overlays[key];
  for (const key of Object.keys(tiles)) delete tiles[key];
  for (const key of Object.keys(topbarItems)) delete topbarItems[key];
  for (const key of Object.keys(banners)) delete banners[key];
  pages.clear();
  hooks.splice(0);
  for (const key of Object.keys(llmToolLoaders)) delete llmToolLoaders[key];
  activated.clear();
  appHost = null;
}
