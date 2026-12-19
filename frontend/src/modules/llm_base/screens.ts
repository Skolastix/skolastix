// Écrans de l'application vus par l'assistant (spec §6.F) : les feuilles du menu accessibles à
// l'utilisateur (/api/ui/menus, déjà filtré par ses droits), avec leur chemin d'URL et les ressources
// qu'elles affichent. Sert à la ligne de contexte du panneau, à l'outil list_screens et à la
// validation des liens `klepsydrix:` que le modèle écrit.
import { fetchMenus } from '../../services/api';
import { buildUrl } from '../../services/urlState';
import type { DomainNode } from '../../utils/domain';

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
}

let cache: Promise<Screen[]> | null = null;

function collect(nodes: any[], parents: { id: string; title?: string }[], out: Screen[]): void {
  for (const node of nodes || []) {
    if (!node || typeof node !== 'object' || node.action) continue;
    const chain = [...parents, { id: node.id, title: node.title }];
    if (Array.isArray(node.panels)) {
      const resources = [...new Set(node.panels.map((panel: any) => panel?.resourceKey).filter(Boolean))] as string[];
      out.push({
        id: node.id,
        path: chain.map((entry) => entry.id),
        title: chain.map((entry) => entry.title).filter(Boolean).join(' › '),
        resources,
        component: node.panels.find((panel: any) => panel?.component)?.component,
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

/** Le premier écran qui affiche une ressource, de préférence en liste (panneau maître). */
export function screenForResource(screens: Screen[], resource: string): Screen | undefined {
  return screens.find((screen) => screen.resources[0] === resource) || screens.find((screen) => screen.resources.includes(resource));
}

/**
 * Adresse interne écrite par le modèle : `klepsydrix:<feuille>?id=12&domain=[...]`. Renvoie l'écran
 * et l'URL de l'application, ou null si la feuille n'existe pas ou n'est pas accessible (le lien
 * s'affiche alors en texte simple, spec §6.F).
 */
export function resolveInternalLink(href: string, screens: Screen[]): { screen: Screen; url: string; hasIds: boolean } | null {
  const match = /^klepsydrix:([A-Za-z0-9_]+)(?:\?(.*))?$/.exec(href.trim());
  if (!match) return null;
  const screen = screens.find((candidate) => candidate.id === match[1]);
  if (!screen) return null;
  const params = new URLSearchParams(match[2] || '');
  const ids = (params.get('id') || '').split(',').map((value) => value.trim()).filter(Boolean);
  let domain: DomainNode = [];
  const rawDomain = params.get('domain');
  if (rawDomain) {
    try {
      const parsed = JSON.parse(rawDomain);
      if (Array.isArray(parsed)) domain = parsed;
    } catch {
      return null;
    }
  }
  return { screen, url: screenUrl(screen, { ids, domain }), hasIds: ids.length > 0 };
}

/**
 * Icône d'un lien vers un écran (MenuIcon), selon ce qu'il ouvre : une grille (emploi du temps,
 * préférences), un tableau croisé, une fiche (formulaire seul, ou liste ouverte sur des
 * enregistrements précis), sinon une liste.
 */
export function screenIcon(screen: Screen, hasIds = false): string {
  switch (screen.component) {
    case 'TimetableGrid':
    case 'PreferenceGrid':
      return 'grid';
    case 'GenericPivot':
      return 'bar-chart-2';
    case 'GenericForm':
      return 'file-text';
    case 'GenericList':
      return hasIds ? 'file-text' : 'list';
    default:
      return 'arrow-right';
  }
}
