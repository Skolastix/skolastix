// Adresses publiques de Skolastix (site, guide en ligne, forum), écrites UNE seule fois : le menu
// « Aide » de la barre du haut les lit ici, et le site public (site/.vitepress/config.mts) importe
// ce fichier au lieu d'en garder sa propre copie. Aucun réglage d'instance : ce sont les adresses
// du projet, pas celles d'un hébergeur (voir specs/spec.md, « Aide et forum »).
//
// Ce fichier est aussi chargé par la configuration du site, hors de l'interface : il ne lit les
// constantes de compilation (build-constants.ts) qu'à l'appel, jamais au chargement.

export const SITE_URL = 'https://skolastix.app/';
export const FORUM_URL = 'https://skolastix.discourse.group/';
export const NEWS_URL = `${SITE_URL}news/`;

/** Pages du guide en ligne (nom de page sur le site, voir GUIDES dans site/scripts/sync-docs.mjs). */
export const GUIDE_PAGES = {
  schoolHead: 'school-head-guide',
  tabletAndPhone: 'tablet-and-phone',
} as const;

/** Version de l'application (package.json), ou chaîne vide hors de l'interface compilée. */
export function appVersion(): string {
  return typeof __SKOLASTIX_VERSION__ === 'string' ? __SKOLASTIX_VERSION__ : '';
}

function guideVersion(): string {
  return typeof __SKOLASTIX_GUIDE_VERSION__ === 'string' ? __SKOLASTIX_GUIDE_VERSION__ : 'latest';
}

/**
 * Adresse d'une page du guide, dans la version qui correspond à l'application (`latest` tant que le
 * code compilé ne porte pas d'étiquette de version). `target` : nom de page, suivi ou non d'une
 * ancre (`school-head-guide#8-construire-lemploi-du-temps-étape-5`), forme de la clé `guide` des
 * menus (ui.json).
 */
export function guideUrl(target: string): string {
  const [page, anchor] = target.split('#', 2);
  return `${SITE_URL}guide/${guideVersion()}/${page}${anchor ? `#${anchor}` : ''}`;
}
