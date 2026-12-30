// Ouvrir des enregistrements sur l'écran de leur ressource (architecture.md § 33.E, « Ouvertures ») :
// le bouton « Ouvrir dans l'écran » des fenêtres de liste, et l'ouverture qu'une méthode appelée par
// une action peut renvoyer (`{"open": {"resource", "ids" ou "domain", "target"}}`), à la façon des
// actions `ir.actions.act_window` qu'une méthode d'Odoo renvoie au client.
import type { DomainNode } from '../utils/domain';
import { getAppHost } from '../modules/registry';
import { loadScreens, screenForResource, screenUrl } from './screens';

export interface Opening {
  resource: string;
  /** Les enregistrements à montrer : la liste de l'écran est filtrée sur eux. */
  ids?: Array<number | string>;
  /** À défaut d'`ids`, un domaine de filtre calculé par le serveur. */
  domain?: DomainNode;
  /** `new` : un seul enregistrement, sa fiche en fenêtre ; `current` (défaut) : l'écran. */
  target?: 'current' | 'new';
}

/** Vrai si la valeur ressemble à une ouverture (réponse d'une méthode). */
export function isOpening(value: unknown): value is Opening {
  return !!value && typeof value === 'object' && typeof (value as Opening).resource === 'string';
}

/** Domaine d'une ouverture : ses identifiants, sinon son domaine. */
export function openingDomain(opening: Opening): DomainNode {
  if (opening.ids) return [['id', 'in', opening.ids]] as DomainNode;
  return opening.domain || [];
}

/**
 * Exécute une ouverture : l'écran de la ressource, filtré ; une fiche en fenêtre pour `target: "new"`
 * avec un seul enregistrement. Rend faux si la ressource n'a pas d'écran accessible.
 */
export async function runOpening(opening: Opening): Promise<boolean> {
  const appHost = getAppHost();
  if (opening.target === 'new' && opening.ids?.length === 1) {
    await appHost.openRecordForm(opening.resource, { id: opening.ids[0] as number });
    return true;
  }
  const screen = screenForResource(await loadScreens(), opening.resource);
  if (!screen) return false;
  appHost.navigate(screenUrl(screen, { domain: openingDomain(opening) }));
  return true;
}

/** Titre court de l'écran qui montre une ressource (« Enseignants »), s'il y en a un. */
export async function screenTitleFor(resource: string): Promise<string | null> {
  const screen = screenForResource(await loadScreens(), resource);
  return screen ? (screen.title.split(' › ').pop() || screen.title) : null;
}
