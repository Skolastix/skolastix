// Traduction de l'interface (voir specs/architecture.md § 28.L, plan_modularite.md § 5.8).
//
// Le texte FRANÇAIS sert de clé : `_t('Enregistrer')` rend « Enregistrer » en français, sa traduction
// sinon. Un texte à trous passe ses valeurs en paramètres, jamais par concaténation :
//
//   _t('Voulez-vous vraiment supprimer « {name} » ?', { name: item.name })
//
// Les traductions viennent des fichiers `.po` du socle et des modules, servies par le serveur
// (GET /api/ui/translations). La langue est celle du compte de l'utilisateur (à défaut, celle de
// l'instance) ; avant la connexion, celle du navigateur. Elle est connue AVANT le montage de
// l'application (voir main.ts) : un changement de langue recharge la page.
import { ref } from 'vue';
import { getSelectedDatabase } from './services/dbSession';

export const DEFAULT_LANGUAGE = 'fr';

/** Langue de l'interface (« fr », « en »). */
export const language = ref<string>(DEFAULT_LANGUAGE);
/** Langues proposées, avec leur nom dans leur propre langue. */
export const languages = ref<Record<string, string>>({ fr: 'Français', en: 'English' });

let messages: Record<string, string> = {};

/** Traduit `text` (texte français) dans la langue de l'interface, et le complète. */
export function _t(text: string, values?: Record<string, unknown>): string {
  const translated = messages[text] ?? text;
  if (!values) return translated;
  return translated.replace(/\{(\w+)\}/g, (match, key) => (key in values ? String(values[key]) : match));
}

/** Locale des dates et des nombres (`toLocaleDateString`, `Intl`). */
export function locale(): string {
  return language.value === 'en' ? 'en-GB' : 'fr-FR';
}

/** Pour les tests : remplace le catalogue et la langue. */
export function setMessages(lang: string, catalog: Record<string, string>): void {
  language.value = lang;
  messages = { ...catalog };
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
    language.value = DEFAULT_LANGUAGE;
    return;
  }
  const catalog = await fetchJson(requested ? `/api/ui/translations?lang=${encodeURIComponent(requested)}` : '/api/ui/translations');
  if (!catalog) return;
  languages.value = catalog.languages || languages.value;
  language.value = catalog.language || DEFAULT_LANGUAGE;
  messages = catalog.messages || {};
  document.documentElement.lang = language.value;
}

/** Enregistre la langue de l'utilisateur, puis recharge la page (menus, schéma et caches). */
export async function changeLanguage(lang: string, save: (lang: string) => Promise<unknown>): Promise<void> {
  await save(lang);
  window.location.reload();
}
