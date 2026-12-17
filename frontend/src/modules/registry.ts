// Registre des modules frontend (voir specs/architecture.md § 28, plan_modularite.md § 5.10).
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
// - `setup` : appelé une fois, à l'activation du module, avec l'hôte (`AppHost`) ; renvoie les
//   branchements (`AppHooks`) que l'application appelle à des moments précis, sans rien savoir du
//   module. Sans module qui les fournit, l'application fait sans (ex. : pas de score affiché).
//
// Vite découvre seul ces dossiers à la compilation (import.meta.glob ci-dessous) : ajouter un module
// revient à ajouter son dossier, sans fichier central à modifier. Le code d'un module forme un
// fichier séparé, téléchargé seulement si le serveur annonce le module comme chargé (whoami) — et
// chacun de ses composants seulement quand il est affiché.
import { defineAsyncComponent, shallowReactive } from 'vue';
import type { Component, Ref } from 'vue';

export type WidgetContext = 'list' | 'form';

export type NotificationType = 'success' | 'error' | 'info';

/** Ce que l'application (App.vue) met à disposition des modules. */
export interface AppHost {
  /** Vrai pendant un traitement qui bloque la grille (calcul, réinitialisation…). */
  loading: Ref<boolean>;
  /** Recharge les données de l'emploi du temps (cours, créneaux, ressources, score). */
  reloadData: () => void;
  notify: (type: NotificationType, message: string) => void;
}

export interface TimetableScore {
  hard_score: number;
  medium_score: number;
  soft_score: number;
  summary: string;
  matches: Record<string, { hard: number; medium: number; soft: number; count: number }>;
}

/** Branchements qu'un module peut fournir à l'application — tous facultatifs. */
export interface AppHooks {
  /** L'application a démarré (base choisie, modules activés). */
  start?: () => void;
  /** Remplace l'appel au serveur d'un RPC d'assistant ; `null` : appel serveur habituel. */
  rpcOverride?: (rpc: string, kwargs: Record<string, any>) => Promise<any | null>;
  /** Un assistant vient de lancer un traitement en arrière-plan (`startsBackgroundJob`). */
  backgroundJobStarted?: () => void;
  /** Aide au placement d'un cours, par créneau ; `null` : rien à afficher. */
  fetchHeatmap?: (courseId: number) => Promise<Record<string, any> | null>;
  /** Score de l'emploi du temps. */
  fetchScore?: () => Promise<TimetableScore | null>;
  /** Message à afficher après une modification à la main, selon l'évolution du score ; `null` : le
   *  message de confirmation de l'action. */
  scoreChangeNotification?: (oldScore: TimetableScore, newScore: TimetableScore) => { type: NotificationType; message: string } | null;
  /** Un cours vient d'être placé à la main (créneau et semaine renvoyés par le serveur). */
  courseMoved?: (courseId: number, timeslotId: number | null, weekType: string | null) => void;
  /** Des données ont pu changer côté serveur (ressource modifiée, jeton d'écriture périmé). */
  dataChanged?: () => void;
}

export interface FrontendModuleDefinition {
  panels?: Record<string, () => Promise<any>>;
  widgets?: Record<string, { component: () => Promise<any>; contexts?: WidgetContext[] }>;
  overlays?: Record<string, () => Promise<any>>;
  setup?: (host: AppHost) => AppHooks;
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

const panels = shallowReactive<Record<string, Component>>({});
const widgets: Record<string, { component: Component; contexts: WidgetContext[] }> = {};
const overlays = shallowReactive<Record<string, Component>>({});
const hooks = shallowReactive<AppHooks[]>([]);
const activated = new Set<string>();
let appHost: AppHost | null = null;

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
    const definition = (await byName[name]()).default || {};
    for (const [panelName, load] of Object.entries(definition.panels || {})) {
      panels[panelName] = defineAsyncComponent(load);
    }
    for (const [widgetName, entry] of Object.entries(definition.widgets || {})) {
      widgets[widgetName] = { component: defineAsyncComponent(entry.component), contexts: entry.contexts || ['form'] };
    }
    for (const [overlayName, load] of Object.entries(definition.overlays || {})) {
      overlays[overlayName] = defineAsyncComponent(load);
    }
    if (definition.setup) {
      hooks.push(definition.setup(getAppHost()));
    }
  }
}

/** Couches fournies par les modules activés, à monter à la racine de l'application. */
export function getModuleOverlays(): Record<string, Component> {
  return overlays;
}

/** Branchements des modules activés qui fournissent `name`, dans l'ordre d'activation. */
export function getModuleHooks<K extends keyof AppHooks>(name: K): NonNullable<AppHooks[K]>[] {
  return hooks.map((entry) => entry[name]).filter((hook): hook is NonNullable<AppHooks[K]> => typeof hook === 'function');
}

/** Composant d'un panneau fourni par un module, ou null (App.vue n'en connaît pas le nom). */
export function getModulePanel(name: string | undefined): Component | null {
  return (name && panels[name]) || null;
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
  for (const key of Object.keys(widgets)) delete widgets[key];
  for (const key of Object.keys(overlays)) delete overlays[key];
  hooks.splice(0);
  activated.clear();
  appHost = null;
}
