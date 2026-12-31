// Traduction de l'interface (voir specs/architecture.md § 28.L) : vue3-gettext.
//
// Le texte FRANÇAIS sert de clé : `$gettext` rend « Enregistrer » tel quel en français, sa
// traduction sinon. Un texte à trous passe ses valeurs en paramètres `%{nom}`, jamais par
// concaténation (TypeScript vérifie que chaque paramètre du texte est fourni), par exemple pour
// « Voulez-vous vraiment supprimer « %{name} » ? » : `$gettext(texte, { name: item.name })`. Le
// pluriel : `$ngettext(singulier, pluriel, n, { n })`. (Pas d'appel écrit en entier dans ce
// commentaire : l'outil de relevé le prendrait pour un texte à traduire.)
//
// Dans un gabarit, `$gettext` est disponible directement ; dans un script, on l'importe d'ici.
//
// La langue est celle du compte de l'utilisateur (à défaut, celle de l'instance) ; avant la
// connexion, celle du navigateur. Elle est connue AVANT le montage de l'application (voir main.ts) :
// un changement de langue recharge la page.
import { ref } from 'vue';
import { createGettext } from 'vue3-gettext';
import { getSelectedDatabase } from './services/dbSession';

export const DEFAULT_LANGUAGE = 'fr';

/** Langue de l'interface (« fr », « en »). */
export const language = ref<string>(DEFAULT_LANGUAGE);
/** Langues proposées, avec leur nom dans leur propre langue. */
export const languages = ref<Record<string, string>>({ fr: 'Français', en: 'English' });

export const gettext = createGettext({
  availableLanguages: { fr: 'Français', en: 'English' },
  defaultLanguage: DEFAULT_LANGUAGE,
  // Langue du texte source : règle du pluriel appliquée quand un texte n'a pas de traduction.
  sourceCodeLanguage: DEFAULT_LANGUAGE,
  translations: {},
  // Pas d'avertissement en console pour un texte non traduit (le français n'a pas de catalogue).
  silent: true,
});

export const { $gettext, $ngettext, $pgettext, $npgettext } = gettext;

/** Locale des dates et des nombres (`toLocaleDateString`, `Intl`). */
export function locale(): string {
  return language.value === 'en' ? 'en-GB' : 'fr-FR';
}

/** Catalogue d'une langue : { texte : traduction | [formes du pluriel] | { contexte : traduction } }. */
export type Catalog = Record<string, string | string[] | Record<string, string | string[]>>;

/** Remplace les traductions et la langue (chargement, tests). */
export function setMessages(lang: string, catalog: Catalog): void {
  language.value = lang;
  gettext.current = lang;
  gettext.translations = lang === DEFAULT_LANGUAGE ? {} : { [lang]: { ...catalog } };
}

// Catalogues de l'interface, un par module d'interface (voir specs/architecture.md § 28.L) :
// `src/i18n/<langue>.po` (commun) et `src/modules/<module>/i18n/<langue>.po`. Vite les compile et
// les découpe en un fichier par langue et par module (vite-plugin-po.ts) : le navigateur ne
// télécharge que la langue de l'utilisateur, et le catalogue d'un module seulement quand le module
// est activé. En français, rien n'est téléchargé.
type CatalogLoader = () => Promise<{ default: Catalog }>;
const COMMON_CATALOGS = import.meta.glob<{ default: Catalog }>('./i18n/*.po') as Record<string, CatalogLoader>;
const MODULE_CATALOGS = import.meta.glob<{ default: Catalog }>('./modules/*/i18n/*.po') as Record<string, CatalogLoader>;

/** Ajoute des traductions à celles de la langue courante. */
function addMessages(catalog: Catalog): void {
  const lang = language.value;
  gettext.translations = { [lang]: { ...(gettext.translations[lang] || {}), ...catalog } };
}

async function loadCatalog(loaders: Record<string, CatalogLoader>, path: string): Promise<void> {
  if (language.value === DEFAULT_LANGUAGE || !loaders[path]) return;
  addMessages((await loaders[path]()).default);
}

/** Catalogue d'un module d'interface, à son activation (voir modules/registry.ts). */
export function loadModuleCatalog(module: string, loaders: Record<string, CatalogLoader> = MODULE_CATALOGS): Promise<void> {
  return loadCatalog(loaders, `./modules/${module}/i18n/${language.value}.po`);
}

/** Réponse de /api/ui/preferences et /api/ui/language : la langue, et celles proposées. */
interface LanguageAnswer {
  languages?: Record<string, string>;
  effective_language?: string;
  language?: string;
}

async function fetchJson(url: string): Promise<LanguageAnswer | null> {
  try {
    const headers = new Headers();
    const database = getSelectedDatabase();
    if (database) headers.set('X-Skolastix-Database', database);
    const response = await fetch(url, { headers });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

/**
 * Détermine la langue, puis charge le catalogue commun. Connecté : la langue du compte, sinon celle
 * de l'instance (le serveur répond par la langue effective) ; avant la connexion, le serveur choisit
 * d'après le navigateur. Le serveur ne fournit que la langue : les textes de l'interface sont ici.
 */
export async function initI18n(): Promise<void> {
  const answer = (getSelectedDatabase() ? await fetchJson('/api/ui/preferences') : null) || await fetchJson('/api/ui/language');
  if (answer?.languages) languages.value = answer.languages;
  const requested = answer?.effective_language || answer?.language || DEFAULT_LANGUAGE;
  setMessages(requested in languages.value ? requested : DEFAULT_LANGUAGE, {});
  await loadCatalog(COMMON_CATALOGS, `./i18n/${language.value}.po`);
  document.documentElement.lang = language.value;
}

/** Enregistre la langue de l'utilisateur, puis recharge la page (menus, schéma et caches). */
export async function changeLanguage(lang: string, save: (lang: string) => Promise<unknown>): Promise<void> {
  await save(lang);
  window.location.reload();
}
