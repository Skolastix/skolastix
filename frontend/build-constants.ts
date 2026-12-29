// Constantes de compilation de l'interface (`define` de Vite, partagé par vite.config.ts et
// vitest.config.ts ; déclarées dans src/build.d.ts) :
// - identifiant de la compilation (architecture.md § 32.D) : porté par l'adresse du service worker
//   (`/sw.js?build=…`), il fait installer un nouveau service worker à chaque version ;
// - version de l'application (package.json), affichée en pied du menu « Aide » pour le support ;
// - version du guide en ligne à ouvrir depuis ce menu (src/externalLinks.ts) : le dossier
//   `guide/<étiquette>/` que le site publie pour chaque étiquette de version (site/scripts/
//   sync-docs.mjs), si le code compilé porte exactement une telle étiquette ; sinon `latest`.
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';

const RELEASE_TAG = /^v\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$/;

function guideVersion(): string {
  try {
    const tag = execFileSync('git', ['describe', '--tags', '--exact-match', 'HEAD'], { stdio: ['ignore', 'pipe', 'ignore'] })
      .toString().trim();
    return RELEASE_TAG.test(tag) ? tag : 'latest';
  } catch {
    return 'latest'; // pas de dépôt git (archive), ou pas d'étiquette sur ce commit
  }
}

export function buildConstants(): Record<string, string> {
  const pkg = JSON.parse(fs.readFileSync(new URL('./package.json', import.meta.url), 'utf8'));
  return {
    __SKOLASTIX_BUILD_ID__: JSON.stringify(Date.now().toString(36)),
    __SKOLASTIX_VERSION__: JSON.stringify(pkg.version),
    __SKOLASTIX_GUIDE_VERSION__: JSON.stringify(guideVersion()),
  };
}
