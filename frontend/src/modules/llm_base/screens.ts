// Écrans vus par l'assistant (spec §6.F). Le recensement des écrans et la construction de leur URL
// sont dans le socle (services/screens.ts), partagés avec le tableau de bord ; ce fichier garde ce
// qui est propre à l'assistant : les adresses `klepsydrix:` et l'icône d'un lien.
import type { DomainNode } from '../../utils/domain';
import { screenUrl, type Screen } from '../../services/screens';

export { loadScreens, resetScreensForTests, screenUrl, screenForResource, type Screen } from '../../services/screens';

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
