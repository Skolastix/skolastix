// Captures des maquettes de l'audit d'architecture (specs/archive/audit_architecture.md).
// Usage, depuis la racine du dépôt : node specs/archive/audit_architecture/capture.mjs
// Playwright est pris dans frontend/node_modules ; le navigateur est le Chromium du système
// (CHROMIUM_PATH pour en désigner un autre).
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
import { compressPngs } from '../../tools/media/compress_png.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(here, '../../frontend/package.json'));
const { chromium } = require('playwright');

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || '/usr/bin/chromium-browser' });
const page = await browser.newPage({ viewport: { width: 1300, height: 900 }, deviceScaleFactor: 1.5 });
await page.goto(pathToFileURL(path.join(here, 'maquettes.html')).href);
await page.evaluate(() => document.fonts.ready);
for (const id of ['fig-resultat', 'fig-version', 'fig-liste']) {
  await page.locator(`#${id}`).screenshot({ path: path.join(here, `${id}.png`) });
  console.log(`${id}.png`);
}
await browser.close();
// Captures compressées sans perte visible (tools/media/compress_png.py, audit TRANS-2).
compressPngs(here);
