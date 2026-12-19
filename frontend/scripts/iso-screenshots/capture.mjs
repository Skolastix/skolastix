// Captures d'écran de la référence d'isofonctionnalité (voir specs/plan_modularite.md § 7.1 et
// backend/tools/iso_reference.py, qui lance ce script contre un serveur dédié, sur la base de
// démonstration). Une capture par feuille du menu reçu par le compte de démonstration (Admin),
// à l'adresse de la page, plus l'état de la console du navigateur pour chaque page.
//
// Utilisation : node capture.mjs <url-du-serveur> <dossier-de-sortie>
import { chromium } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const [baseUrl, outDir] = process.argv.slice(2);
if (!baseUrl || !outDir) {
  console.error('Utilisation : node capture.mjs <url-du-serveur> <dossier-de-sortie>');
  process.exit(2);
}

const DEMO_DB = 'timetable';
const DEMO_IDENTIFIER = 'demo@klepsydrix.fr';
const DEMO_PASSWORD = 'Demo1234!';

// Neutralise ce qui varie d'une capture à l'autre sans rapport avec le code : animations,
// transitions, curseur clignotant.
const FREEZE_CSS = `*, *::before, *::after {
  transition: none !important; animation: none !important; caret-color: transparent !important;
}`;

function leaves(nodes, prefix = []) {
  const result = [];
  for (const node of nodes) {
    const pathIds = [...prefix, node.id];
    if (node.children && node.children.length) {
      result.push(...leaves(node.children, pathIds));
    } else {
      result.push(pathIds);
    }
  }
  return result;
}

function chromiumExecutable() {
  if (process.env.KLEPSYDRIX_CHROMIUM) return process.env.KLEPSYDRIX_CHROMIUM;
  const bundled = chromium.executablePath();
  if (bundled && fs.existsSync(bundled)) return undefined;
  for (const candidate of ['/snap/bin/chromium', '/usr/bin/chromium', '/usr/bin/chromium-browser', '/usr/bin/google-chrome']) {
    if (fs.existsSync(candidate)) return candidate;
  }
  return undefined;
}

const browser = await chromium.launch({ executablePath: chromiumExecutable() });
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  deviceScaleFactor: 1,
  locale: 'fr-FR',
  timezoneId: 'Europe/Paris',
  reducedMotion: 'reduce',
});
await context.addCookies([{ name: 'klepsydrix_db', value: DEMO_DB, url: baseUrl }]);
const page = await context.newPage();

const login = await page.request.post(`${baseUrl}/api/auth/login/local`, {
  headers: { 'X-Klepsydrix-Database': DEMO_DB },
  data: { identifier: DEMO_IDENTIFIER, password: DEMO_PASSWORD },
});
if (!login.ok()) {
  console.error(`Échec de connexion : ${login.status()} ${await login.text()}`);
  process.exit(1);
}
const menusResponse = await page.request.get(`${baseUrl}/api/ui/menus`, { headers: { 'X-Klepsydrix-Database': DEMO_DB } });
const menus = await menusResponse.json();

fs.mkdirSync(outDir, { recursive: true });
const consoleLog = {};
let messages = [];
page.on('console', (msg) => {
  if (msg.type() === 'error' || msg.type() === 'warning') messages.push(`${msg.type()}: ${msg.text()}`);
});
page.on('pageerror', (error) => messages.push(`pageerror: ${error.message}`));

for (const pathIds of leaves(menus)) {
  const name = pathIds.join('__');
  messages = [];
  await page.goto(`${baseUrl}/${pathIds.join('/')}`, { waitUntil: 'networkidle' });
  await page.addStyleTag({ content: FREEZE_CSS });
  await page.waitForTimeout(400);
  await page.waitForLoadState('networkidle');
  await page.mouse.move(0, 0);
  await page.screenshot({ path: path.join(outDir, `${name}.png`) });
  consoleLog[name] = messages;
  console.log(`✓ ${name}`);
}

fs.writeFileSync(path.join(outDir, 'console.json'), JSON.stringify(consoleLog, null, 1) + '\n');
await browser.close();
