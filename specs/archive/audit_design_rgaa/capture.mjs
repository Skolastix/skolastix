// Capture chaque <figure class="cmp"> des pages de maquettes en PNG, dans ce dossier :
//   maquettes.html         → r1.png … r6.png, pistes.png   (chapitre 1, design)
//   maquettes-rgaa.html    → rgaa-*.png                     (chapitre 2, RGAA)
//   maquettes-widgets.html → w-*.png                        (chapitre 3, widgets)
//   maquettes-ambiance.html → amb-*.png                     (chapitre 5, ambiance)
//   maquettes-modules.html → mod-*.png                      (chapitre 5, couleur par module)
// Le nom de chaque image est l'id de sa figure.
// Usage, depuis la racine du dépôt :
//   node specs/archive/audit_design_rgaa/capture.mjs [page.html …] [--chromium=/chemin/vers/chromium]
// Sans page nommée, toutes les pages sont capturées. Réutilise playwright-core installé par le
// frontend (frontend/node_modules) ; le navigateur est celui du système (par défaut
// /usr/bin/chromium-browser), aucun téléchargement de Playwright.
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
import { compressPngs } from '../../../tools/media/compress_png.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(here, '../../../frontend/package.json'));
const { chromium } = require('playwright-core');

const args = process.argv.slice(2);
const executablePath = (args.find((a) => a.startsWith('--chromium=')) || '--chromium=/usr/bin/chromium-browser').slice('--chromium='.length);
const named = args.filter((a) => a.endsWith('.html'));
const pages = named.length ? named : ['maquettes.html', 'maquettes-rgaa.html', 'maquettes-widgets.html', 'maquettes-ambiance.html', 'maquettes-modules.html'];

const browser = await chromium.launch({ executablePath });
const page = await browser.newPage({ viewport: { width: 1800, height: 900 }, deviceScaleFactor: 2 });
for (const file of pages) {
  await page.goto(pathToFileURL(path.join(here, file)).href, { waitUntil: 'networkidle' });
  await page.evaluate(() => document.fonts.ready);
  const fonts = await page.evaluate(() => ['Outfit', 'InterLocal'].map((f) => `${f}: ${document.fonts.check(`16px "${f}"`)}`));
  console.log(`${file} — polices :`, fonts.join(', '));
  const ids = await page.locator('figure.cmp').evaluateAll((figs) => figs.map((f) => f.id));
  for (const id of ids) {
    const out = path.join(here, `${id}.png`);
    await page.locator(`#${id}`).screenshot({ path: out });
    console.log('  écrit', path.relative(process.cwd(), out));
  }
}
await browser.close();
// Captures compressées sans perte visible (tools/media/compress_png.py, audit TRANS-2).
compressPngs(here);
