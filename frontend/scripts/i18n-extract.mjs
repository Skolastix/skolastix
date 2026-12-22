#!/usr/bin/env node
// Relevé des textes à traduire de l'interface (voir specs/architecture.md § 28.L) :
//
//   npm run i18n:extract                 # langues des catalogues existants
//   npm run i18n:extract -- --lang de    # ajouter une langue
//
// Un catalogue par module d'interface, là où il se trouve (comme côté serveur) :
//   - commun : src/i18n/<langue>.po (tout src/, hors src/modules/) ;
//   - module : src/modules/<module>/i18n/<langue>.po.
// L'outil est `vue-gettext-extract` (vue3-gettext), lancé une fois par catalogue avec sa propre
// configuration. Il exige les utilitaires GNU gettext (`msgmerge`) : `apt install gettext`.
//
// Ce script crée lui-même un `.po` absent : laissé à `msginit`, l'outil recopierait chaque texte
// français comme traduction anglaise (constaté à l'étape 0 du plan des traductions).
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const FRONTEND = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SRC = path.join(FRONTEND, 'src');
const MODULES = path.join(SRC, 'modules');

const PLURAL_FORMS = {
  en: 'nplurals=2; plural=(n != 1);',
  de: 'nplurals=2; plural=(n != 1);',
  es: 'nplurals=2; plural=(n != 1);',
  it: 'nplurals=2; plural=(n != 1);',
  fr: 'nplurals=2; plural=(n > 1);',
};

/** Catalogues : { nom, dossier des sources, exclusions, dossier du `.po` }. */
function catalogs() {
  const list = [{ name: 'commun', input: 'src', exclude: ['modules/**'], output: 'src/i18n' }];
  for (const name of fs.readdirSync(MODULES).sort()) {
    if (fs.existsSync(path.join(MODULES, name, 'index.ts'))) {
      list.push({ name, input: `src/modules/${name}`, exclude: [], output: `src/modules/${name}/i18n` });
    }
  }
  return list;
}

function languages(extra) {
  const found = new Set(extra);
  const common = path.join(SRC, 'i18n');
  for (const file of fs.existsSync(common) ? fs.readdirSync(common) : []) {
    if (file.endsWith('.po')) found.add(file.slice(0, -3));
  }
  return [...found].sort();
}

function ensurePo(file, language) {
  if (fs.existsSync(file)) return;
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const plural = PLURAL_FORMS[language] || 'nplurals=2; plural=(n != 1);';
  fs.writeFileSync(file, [
    'msgid ""', 'msgstr ""',
    '"Project-Id-Version: Skolastix\\n"',
    `"Language: ${language}\\n"`,
    '"MIME-Version: 1.0\\n"',
    '"Content-Type: text/plain; charset=UTF-8\\n"',
    '"Content-Transfer-Encoding: 8bit\\n"',
    `"Plural-Forms: ${plural}\\n"`,
    '',
  ].join('\n'));
}

const args = process.argv.slice(2);
const extra = args.flatMap((arg, index) => (arg === '--lang' && args[index + 1] ? [args[index + 1]] : []));
const langs = languages(extra);
const workdir = fs.mkdtempSync(path.join(os.tmpdir(), 'klepsydrix-i18n-'));
let failed = false;
try {
  for (const catalog of catalogs()) {
    const potPath = path.join(workdir, `${catalog.name}.pot`);
    for (const language of langs) ensurePo(path.join(FRONTEND, catalog.output, `${language}.po`), language);
    const configPath = path.join(workdir, `${catalog.name}.config.cjs`);
    fs.writeFileSync(configPath, `module.exports = ${JSON.stringify({
      input: { path: catalog.input, include: ['**/*.ts', '**/*.vue'], exclude: [...catalog.exclude, '**/*.test.ts'] },
      output: { path: catalog.output, potPath, locales: langs, flat: true, linguas: false, locations: true },
    }, null, 2)};\n`);
    const result = spawnSync('npx', ['vue-gettext-extract', '--config', configPath], { cwd: FRONTEND, encoding: 'utf-8' });
    const errors = `${result.stderr || ''}`.trim();
    // vue-gettext-extract sort en succès même quand `msgmerge` manque (code 127) : il annonce
    // « Merged » sans avoir rien écrit, et les .po restent figés sans le moindre avertissement.
    if (result.status !== 0 || /msgmerge[\s\S]*code: 127|msgmerge: (command )?not found/.test(errors)) {
      failed = true;
      console.error(`✗ ${catalog.name} : échec\n${errors}`);
      if (/msgmerge|not found|ENOENT/.test(errors)) console.error('  (GNU gettext est-il installé ? apt install gettext)');
      continue;
    }
    const count = (fs.readFileSync(potPath, 'utf-8').match(/^msgid /gm) || []).length - 1;
    console.log(`✓ ${catalog.name} : ${count} textes → ${catalog.output}/{${langs.join(',')}}.po`);
  }
} finally {
  fs.rmSync(workdir, { recursive: true, force: true });
}
process.exit(failed ? 1 : 0);
