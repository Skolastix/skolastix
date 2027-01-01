// Écrans de l'application : les feuilles du menu accessibles à l'utilisateur (/api/ui/menus, déjà
// filtré par ses droits), avec leur chemin d'URL et les ressources qu'elles affichent. Partagé par
// l'assistant (liens `skolastix:`, outil list_screens) et par les tuiles du tableau de bord (lien
// d'une tuile vers la liste filtrée) — voir architecture.md § 28.Q.
import { fetchMenus } from './api';
import { buildUrl } from './urlState';
import type { DomainNode } from '../utils/domain';
import { flattenPanels } from '../utils/panels';
import type { Panel } from '../types';
import type { MenuNode } from '../types/ui';

export interface Screen {
  /** Identifiant de la feuille de menu (ui.json). */
  id: string;
  /** Chemin d'identifiants de la racine à la feuille : le chemin de l'URL. */
  path: string[];
  /** Fil d'Ariane lisible (« Emploi du temps › Cours › Liste »). */
  title: string;
  /** Ressources affichées par la feuille (resourceKey de ses panneaux), dans l'ordre. */
  resources: string[];
  /** Composant du premier panneau (GenericList, TimetableGrid…) : la nature de l'écran. */
  component?: string;
  /** Ressources dont c'est l'écran de référence (`defaultFor` du ui.json, voir screenForResource). */
  defaultFor?: string[];
  /** Panneaux de la feuille, tels que ui.json les déclare (listConfig, formConfig…) : la fiche en
   *  fenêtre d'une ressource (AppHost.openRecordForm) reprend la mise en page de son écran. */
  panels?: Panel[];
}

let cache: Promise<Screen[]> | null = null;

function collect(nodes: readonly (MenuNode | null | undefined)[], parents: { id: string; title?: string }[], out: Screen[]): void {
  for (const node of nodes || []) {
    if (!node || typeof node !== 'object' || node.action) continue;
    const chain = [...parents, { id: node.id, title: node.title }];
    if (Array.isArray(node.panels)) {
      // Panneaux à plat : un panneau imbriqué dans un conteneur compte comme les autres.
      const panels: Panel[] = flattenPanels(node.panels);
      const resources = [...new Set(panels.map((panel) => panel?.resourceKey).filter((key): key is string => Boolean(key)))];
      out.push({
        id: node.id,
        path: chain.map((entry) => entry.id),
        title: chain.map((entry) => entry.title).filter(Boolean).join(' › '),
        resources,
        component: panels.find((panel) => panel?.component)?.component,
        defaultFor: node.defaultFor || undefined,
        panels,
      });
    }
    if (Array.isArray(node.children)) collect(node.children, chain, out);
  }
}

/** Écrans accessibles (chargés une fois par session de page). */
export function loadScreens(): Promise<Screen[]> {
  if (!cache) {
    cache = fetchMenus().then((menus) => {
      const out: Screen[] = [];
      collect(Array.isArray(menus) ? menus : [], [], out);
      return out;
    }).catch((error) => {
      cache = null;
      throw error;
    });
  }
  return cache;
}

export function resetScreensForTests(): void {
  cache = null;
}

/** URL d'un écran, éventuellement sur des enregistrements (`ids`) ou une liste filtrée (`domain`). */
export function screenUrl(screen: Screen, options: { ids?: (string | number)[]; domain?: DomainNode } = {}): string {
  return buildUrl(screen.path, { ids: options.ids || [], domain: options.domain || [], groupBy: [], sort: null, perPage: null, page: null });
}

/**
 * L'écran d'une ressource (« Ouvrir dans l'écran », lien vers un enregistrement lié, tuile,
 * assistant, mise en page de la fiche en fenêtre — architecture.md § 33.E) : celui que le ui.json
 * désigne (`defaultFor`, l'action par défaut d'un modèle dans Odoo), sinon le premier du menu qui la
 * montre en **liste** dans son premier panneau, sinon le premier qui la montre dans son premier
 * panneau (tableau croisé, grille…), sinon dans n'importe quel panneau. Une liste d'abord : c'est
 * là qu'un filtre par identifiants s'applique et qu'un enregistrement s'ouvre.
 */
export function screenForResource(screens: Screen[], resource: string): Screen | undefined {
  return screens.find((screen) => screen.defaultFor?.includes(resource))
    || screens.find((screen) => screen.resources[0] === resource && screen.component === 'GenericList')
    || screens.find((screen) => screen.resources[0] === resource)
    || screens.find((screen) => screen.resources.includes(resource));
}

/** L'écran d'identifiant `id` (feuille du menu), s'il est accessible à l'utilisateur. */
export function screenById(screens: Screen[], id: string): Screen | undefined {
  return screens.find((screen) => screen.id === id);
}
