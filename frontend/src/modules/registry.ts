// Registre des modules frontend (voir specs/architecture.md § 28, plan_modularite.md § 5.10).
//
// Un module qui a ses propres composants graphiques fournit un dossier miroir
// `frontend/src/modules/<nom>/index.ts`, du même nom que son module backend :
//
//   export default {
//     panels:  { CouncilPlanner: () => import('./CouncilPlanner.vue') },
//     widgets: { council_slot: { component: () => import('./CouncilSlot.vue'), contexts: ['form'] } },
//   };
//
// Vite découvre seul ces dossiers à la compilation (import.meta.glob ci-dessous) : ajouter un module
// revient à ajouter son dossier, sans fichier central à modifier. Le code d'un module forme un
// fichier séparé, téléchargé seulement si le serveur annonce le module comme chargé (whoami) — et
// chacun de ses composants seulement quand il est affiché.
import { defineAsyncComponent, shallowReactive } from 'vue';
import type { Component } from 'vue';

export type WidgetContext = 'list' | 'form';

export interface FrontendModuleDefinition {
  panels?: Record<string, () => Promise<any>>;
  widgets?: Record<string, { component: () => Promise<any>; contexts?: WidgetContext[] }>;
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
const activated = new Set<string>();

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
  }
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
  activated.clear();
}
