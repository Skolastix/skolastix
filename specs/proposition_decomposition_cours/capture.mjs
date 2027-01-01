// Maquettes de specs/proposition_decomposition_cours.md : deux étapes, toutes deux rejouables.
//   1. Captures de l'écran réel (reel-*.jpg, 1280 × 800) sur la base de démonstration, servie par
//      l'application en développement (SKOLASTIX_BASE_URL, par défaut http://localhost:3000) :
//      l'assistant « Décomposer le cours » ouvert sur « Barrette LV2 2nde », puis la liste des groupes ;
//   2. chaque <figure class="cmp"> de maquettes.html en PNG (son id donne le nom du fichier).
// Usage, depuis la racine du dépôt :
//   node specs/proposition_decomposition_cours/capture.mjs [--reel] [--maquettes] [--chromium=/chemin]
// Sans option, les deux étapes. Réutilise playwright-core du frontend et le Chromium du système.
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(here, '../../frontend/package.json'));
const { chromium } = require('playwright-core');

const args = process.argv.slice(2);
const executablePath = (args.find((a) => a.startsWith('--chromium=')) || '--chromium=/usr/bin/chromium-browser').slice('--chromium='.length);
const doReel = args.includes('--reel') || !args.includes('--maquettes');
const doMaquettes = args.includes('--maquettes') || !args.includes('--reel');
const BASE_URL = process.env.SKOLASTIX_BASE_URL || 'http://localhost:3000';
const DEMO_DB = 'timetable';

const browser = await chromium.launch({ executablePath });

if (doReel) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
  const page = await context.newPage();
  // Compte de démonstration du jeu de données (backend/app/demo, frontend/scripts/doc-screenshots/lib.mjs).
  const login = await page.request.post(`${BASE_URL}/api/auth/login/local`, {
    headers: { 'X-Skolastix-Database': DEMO_DB },
    data: { identifier: 'demo@skolastix.app', password: 'Demo1234!' },
  });
  if (!login.ok()) throw new Error(`Connexion impossible : ${login.status()} ${await login.text()}`);
  await context.addCookies([{ name: 'skolastix_db', value: DEMO_DB, url: BASE_URL }]);

  // Liste des cours composés non placés, fiche de « Barrette LV2 2nde », menu Actions › Décomposer.
  const domain = encodeURIComponent(JSON.stringify([['is_composed', '=', true], ['status', '=', 'UNPLACED']]));
  await page.goto(`${BASE_URL}/timetable_root/courses_setting/courses_list_tab?domain=${domain}`, { waitUntil: 'domcontentloaded', timeout: 90000 });
  await page.getByRole('checkbox', { name: 'Sélectionner « Barrette LV2 2nde »' }).first().waitFor({ timeout: 90000 });
  await page.locator('tr', { has: page.getByRole('checkbox', { name: 'Sélectionner « Barrette LV2 2nde »' }) }).first().locator('td').nth(2).click();
  await page.getByRole('heading', { name: 'Barrette LV2 2nde' }).waitFor({ timeout: 30000 });
  await page.getByRole('button', { name: 'Actions' }).last().click();
  await page.getByRole('menuitem', { name: 'Décomposer le cours' }).click();
  await page.getByText('Mode de répartition temporelle').waitFor({ timeout: 30000 });
  await page.waitForTimeout(1500);
  await page.mouse.click(80, 700); // referme la liste ouverte d'office sur la première cellule
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(here, 'reel-1-assistant-modes-vides.jpg'), type: 'jpeg', quality: 88 });
  console.log('  écrit reel-1-assistant-modes-vides.jpg');
  await page.mouse.click(670, 386); // liste des groupes de la première ligne
  await page.waitForTimeout(1500);
  await page.screenshot({ path: path.join(here, 'reel-2-groupes-non-filtres.jpg'), type: 'jpeg', quality: 88 });
  console.log('  écrit reel-2-groupes-non-filtres.jpg');
  await context.close();
}

if (doMaquettes) {
  const page = await browser.newPage({ viewport: { width: 1800, height: 900 }, deviceScaleFactor: 2 });
  await page.goto(pathToFileURL(path.join(here, 'maquettes.html')).href, { waitUntil: 'networkidle' });
  await page.evaluate(() => document.fonts.ready);
  const ids = await page.locator('figure.cmp').evaluateAll((figs) => figs.map((f) => f.id));
  const onlyFigs = (args.find((a) => a.startsWith('--only=')) || '').slice('--only='.length).split(',').filter(Boolean);
  for (const id of ids.filter((x) => !onlyFigs.length || onlyFigs.includes(x))) {
    const out = path.join(here, `${id}.png`);
    await page.locator(`#${id}`).screenshot({ path: out, timeout: 120000, animations: 'disabled' });
    console.log('  écrit', path.relative(process.cwd(), out));
  }
}
await browser.close();
