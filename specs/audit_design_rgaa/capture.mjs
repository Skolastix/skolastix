// Capture chaque <figure class="cmp"> de maquettes.html en PNG (r1.png … r6.png, pistes.png), dans ce dossier.
// Usage, depuis la racine du dépôt :
//   node specs/audit_design_rgaa/capture.mjs [chemin/vers/chromium]
// Réutilise playwright-core installé par le frontend (frontend/node_modules) ; le navigateur est
// celui du système (par défaut /usr/bin/chromium-browser), aucun téléchargement de Playwright.
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(here, '../../frontend/package.json'));
const { chromium } = require('playwright-core');

const executablePath = process.argv[2] || '/usr/bin/chromium-browser';
const browser = await chromium.launch({ executablePath });
const page = await browser.newPage({ viewport: { width: 1800, height: 900 }, deviceScaleFactor: 2 });
await page.goto(pathToFileURL(path.join(here, 'maquettes.html')).href, { waitUntil: 'networkidle' });
await page.evaluate(() => document.fonts.ready);

const fonts = await page.evaluate(() => ['Outfit', 'InterLocal'].map(f => `${f}: ${document.fonts.check(`16px "${f}"`)}`));
console.log('Polices chargées —', fonts.join(', '));

for (const id of ['r1', 'r2', 'r3', 'r4', 'r5', 'r6', 'pistes']) {
  const out = path.join(here, `${id}.png`);
  await page.locator(`#${id}`).screenshot({ path: out });
  console.log('écrit', path.relative(process.cwd(), out));
}
await browser.close();
