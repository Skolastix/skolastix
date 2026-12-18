// Traduction de l'interface (voir specs/architecture.md § 28.L) : vue3-gettext.
//
// Le texte FRANÇAIS sert de clé : `$gettext('Enregistrer')` rend « Enregistrer » en français, sa
// traduction sinon. Un texte à trous passe ses valeurs en paramètres `%{nom}`, jamais par
// concaténation (TypeScript vérifie que chaque paramètre du texte est fourni) :
//
//   $gettext('Voulez-vous vraiment supprimer « %{name} » ?', { name: item.name })
//   $ngettext('%{n} élément', '%{n} éléments', n, { n })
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

async function fetchJson(url: string): Promise<any | null> {
  try {
    const headers = new Headers();
    const database = getSelectedDatabase();
    if (database) headers.set('X-Klepsydrix-Database', database);
    const response = await fetch(url, { headers });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

/**
 * Détermine la langue et charge les traductions. Connecté : la langue du compte, sinon celle de
 * l'instance (le serveur répond par la langue effective) ; avant la connexion, le serveur choisit
 * d'après le navigateur. En français, aucune traduction n'est chargée.
 */
export async function initI18n(): Promise<void> {
  const preferences = getSelectedDatabase() ? await fetchJson('/api/ui/preferences') : null;
  const requested = preferences?.effective_language;
  if (preferences?.languages) languages.value = preferences.languages;
  if (requested === DEFAULT_LANGUAGE) {
    setMessages(DEFAULT_LANGUAGE, {});
    return;
  }
  const catalog = await fetchJson(requested ? `/api/ui/translations?lang=${encodeURIComponent(requested)}` : '/api/ui/translations');
  if (!catalog) return;
  languages.value = catalog.languages || languages.value;
  // Transition (étape 4 du plan des traductions) : les catalogues servis par le serveur écrivent
  // encore les paramètres `{nom}`, l'interface `%{nom}`.
  const toGettext = (text: string) => text.replace(/\{(\w+)\}/g, '%{$1}');
  const messages: Record<string, string> = {};
  for (const [msgid, msgstr] of Object.entries<string>(catalog.messages || {})) messages[toGettext(msgid)] = toGettext(msgstr);
  setMessages(catalog.language || DEFAULT_LANGUAGE, messages);
  document.documentElement.lang = language.value;
}

/** Enregistre la langue de l'utilisateur, puis recharge la page (menus, schéma et caches). */
export async function changeLanguage(lang: string, save: (lang: string) => Promise<unknown>): Promise<void> {
  await save(lang);
  window.location.reload();
}
