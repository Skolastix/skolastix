// Maquettes de specs/proposition_pre_rentree.md : deux étapes, toutes deux rejouables.
//   1. Captures de l'écran réel (reel-*.jpg, 1280 × 800) sur la base de démonstration, servie par
//      l'application en développement (SKOLASTIX_BASE_URL, par défaut http://localhost:3000) ;
//   2. chaque <figure class="cmp"> de maquettes.html en PNG (son id donne le nom du fichier).
// Usage, depuis la racine du dépôt :
//   node specs/proposition_pre_rentree/capture.mjs [--reel] [--maquettes] [--chromium=/chemin]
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

  // `before` : geste avant la capture (défilement horizontal du TRMD, ouverture d'une fiche).
  const scrollTableRight = async () => {
    await page.evaluate(() => {
      const el = [...document.querySelectorAll('*')].find((e) => e.scrollWidth > e.clientWidth + 50 && getComputedStyle(e).overflowX !== 'visible' && e.querySelector('table'));
      if (el) el.scrollLeft = el.scrollWidth;
    });
  };
  const shots = [
    { id: 'reel-1-trmd', url: '/prerentree_root/prerentree_controls/trmd_setting', wait: 'text=Besoins issus des services prévisionnels' },
    { id: 'reel-2-trmd-droite', url: '/prerentree_root/prerentree_controls/trmd_setting', wait: 'text=Besoins issus des services prévisionnels', before: scrollTableRight },
    { id: 'reel-3-tableau-de-bord', url: '/', wait: 'text=Heures postes employées' },
    { id: 'reel-4-discipline', url: '/settings_root/referentiels_root/ref_teaching_root/disciplines_setting', wait: 'text=MATHEMATIQUES',
      before: async () => { await page.locator('tr', { hasText: 'MATHEMATIQUES' }).first().click(); await page.waitForSelector('text=Budgets TRMD', { timeout: 15000 }); } },
    // Figures 6 et 7 : les quatre tableaux croisés, les seuils de spécialité et l'assistant des groupes.
    { id: 'reel-5-heures-discipline-mef', url: '/prerentree_root/prerentree_controls/services_by_discipline_mef', wait: 'table' },
    { id: 'reel-6-repartitions-discipline-division', url: '/prerentree_root/prerentree_controls/services_by_discipline_division_repartitions', wait: 'table' },
    { id: 'reel-7-heures-professeur-division', url: '/prerentree_root/prerentree_controls/services_by_teacher_division', wait: 'table' },
    { id: 'reel-8-professeurs-discipline-division', url: '/prerentree_root/prerentree_controls/services_by_discipline_division_teachers', wait: 'table' },
    { id: 'reel-9-seuils-specialite', url: '/prerentree_root/prerentree_students/specialty_group_configs_setting', wait: 'table' },
    { id: 'reel-10-assistant-specialites', url: '/prerentree_root/prerentree_students/generate_specialty_groups_action', wait: 'text=Niveau' },
    // Figure 8 : la loupe « Moyens définitifs » du français dans le TRMD, et l'écran Enseignants.
    { id: 'reel-11-trmd-loupe', url: '/prerentree_root/prerentree_controls/trmd_setting', wait: 'text=Besoins issus des services prévisionnels',
      before: async () => { await page.locator('tr', { hasText: 'FRANCAIS' }).first().locator('button.btn-relation-browser').nth(1).click(); await page.waitForSelector('[role=dialog]', { timeout: 15000 }); await page.waitForTimeout(3000); } },
    { id: 'reel-12-enseignants', url: '/ressources_root/teachers_setting', wait: 'table' },
  ];
  const only = (args.find((a) => a.startsWith('--only=')) || '').slice('--only='.length).split(',').filter(Boolean);
  for (const shot of shots.filter((s) => !only.length || only.includes(s.id))) {
    await page.goto(`${BASE_URL}${shot.url}`, { waitUntil: 'domcontentloaded', timeout: 90000 });
    await page.waitForSelector(shot.wait, { timeout: 90000 });
    await page.waitForTimeout(1500);
    if (shot.before) { await shot.before(); await page.waitForTimeout(800); }
    const out = path.join(here, `${shot.id}.jpg`);
    await page.screenshot({ path: out, type: 'jpeg', quality: 88 });
    console.log('  écrit', path.relative(process.cwd(), out));
  }
  await context.close();
}

if (doMaquettes) {
  const page = await browser.newPage({ viewport: { width: 1800, height: 900 }, deviceScaleFactor: 2 });
  await page.goto(pathToFileURL(path.join(here, 'maquettes.html')).href, { waitUntil: 'networkidle' });
  await page.evaluate(() => document.fonts.ready);
  const ids = await page.locator('figure.cmp').evaluateAll((figs) => figs.map((f) => f.id));
  // --only=p6-tableaux-croises,p7-seuils : ne rendre que ces figures (les grandes sont lentes).
  const onlyFigs = (args.find((a) => a.startsWith('--only=')) || '').slice('--only='.length).split(',').filter(Boolean);
  for (const id of ids.filter((x) => !onlyFigs.length || onlyFigs.includes(x))) {
    const out = path.join(here, `${id}.png`);
    await page.locator(`#${id}`).screenshot({ path: out, timeout: 120000, animations: 'disabled' });
    console.log('  écrit', path.relative(process.cwd(), out));
  }
}
await browser.close();
