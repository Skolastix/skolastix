// Catalogues de traduction de l'interface (voir specs/architecture.md § 28.L) : un fichier `.po`
// importé par le code devient, à la compilation de l'interface (et à la volée par le serveur de
// développement et par vitest), le module JavaScript de ses traductions, au format de
// `vue-gettext-compile` : { texte: traduction | [formes du pluriel] | { contexte: traduction } }.
//
// Pourquoi pas la commande `vue-gettext-compile` elle-même ? Elle écrit des fichiers JSON à
// produire avant chaque compilation (et à versionner ou régénérer partout) ; ce greffon applique les
// mêmes règles — entrées « à relire » (fuzzy), obsolètes et non traduites écartées — sans fichier
// intermédiaire, et Vite découpe naturellement un fichier par langue et par module. Le test
// `src/i18n/catalogs.test.ts` vérifie que le résultat est identique à celui de la commande.
import fs from 'node:fs';
import PO from 'pofile';
import type { Plugin } from 'vite';

export type CompiledCatalog = Record<string, string | string[] | Record<string, string | string[]>>;

/** Mêmes règles que `vue-gettext-compile` (sanitizePoData). */
export function compilePo(content: string): CompiledCatalog {
  const catalog = PO.parse(content);
  const messages: Record<string, Record<string, string | string[]>> = {};
  for (const item of catalog.items) {
    const context = item.msgctxt || '';
    if (item.msgstr[0] && item.msgstr[0].length > 0 && !item.flags.fuzzy && !item.obsolete) {
      messages[item.msgid] ??= {};
      messages[item.msgid][context] = item.msgstr.length === 1 ? item.msgstr[0] : item.msgstr;
    }
  }
  const result: CompiledCatalog = {};
  for (const [msgid, byContext] of Object.entries(messages)) {
    const contexts = Object.keys(byContext);
    result[msgid] = contexts.length === 1 && contexts[0] === '' ? byContext[''] : byContext;
  }
  return result;
}

export default function poCatalogs(): Plugin {
  return {
    name: 'klepsydrix-po-catalogs',
    load(id) {
      const path = id.split('?')[0];
      if (!path.endsWith('.po')) return null;
      this.addWatchFile(path);
      return `export default ${JSON.stringify(compilePo(fs.readFileSync(path, 'utf-8')))};`;
    },
  };
}
