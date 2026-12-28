/**
 * Icônes dans un champ `type: "html"` produit par le serveur (GenericForm, architecture.md,
 * « Encart ») : le serveur marque une ligne d'un attribut `data-icon="utensils"`, jamais d'un dessin,
 * et l'interface y insère en tête l'icône du jeu commun (icons.ts, celle de BaseIcon) — un seul
 * dessin par icône dans toute l'application.
 *
 * Seuls les noms connus du jeu sont reconnus (alias compris) : un nom inconnu laisse la ligne sans
 * icône, plutôt qu'un cercle de repli qui ne voudrait rien dire. L'icône est décorative
 * (aria-hidden) : le texte de la ligne porte le sens.
 */
import { ICONS, ICON_ALIASES } from '../components/icons';

const cache = new Map<string, string>();
const CACHE_LIMIT = 200;

function iconSvg(name: string): string | null {
  const markup = ICONS[ICON_ALIASES[name] ?? name];
  if (!markup) return null;
  return '<svg class="base-icon form-html-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    + 'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
    + markup + '</svg>';
}

/** Le HTML, chaque élément `[data-icon]` précédé de son icône. Résultat mis en cache par texte source. */
export function decorateHtmlIcons(html: string): string {
  if (!html || !html.includes('data-icon')) return html;
  const cached = cache.get(html);
  if (cached !== undefined) return cached;
  const template = document.createElement('template');
  template.innerHTML = html;
  template.content.querySelectorAll<HTMLElement>('[data-icon]').forEach((element) => {
    const svg = iconSvg(element.dataset.icon || '');
    if (svg) element.insertAdjacentHTML('afterbegin', svg);
  });
  const decorated = template.innerHTML;
  if (cache.size >= CACHE_LIMIT) cache.clear();
  cache.set(html, decorated);
  return decorated;
}
