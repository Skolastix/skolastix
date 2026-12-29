// Captures « avant » de l'écran réel (reel-*.jpg) pour specs/archive/proposition_texte_mis_en_forme.md :
// fiche d'un aménagement, commentaire saisi sur plusieurs lignes (jamais enregistré), et liste des
// cours avec la colonne Mémo. Contre les serveurs de développement (start_services.sh), compte de
// démonstration de frontend/scripts/doc-screenshots/lib.mjs.
// Usage, depuis la racine du dépôt :
//   node specs/archive/texte_mis_en_forme/capture_reel.mjs [--chromium=/chemin/vers/chromium]
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(here, '../../../frontend/package.json'));
const { chromium } = require('playwright-core');
const { BASE_URL, DEMO_DB, DEMO_IDENTIFIER, DEMO_PASSWORD } = await import('../../../frontend/scripts/doc-screenshots/lib.mjs');

const args = process.argv.slice(2);
const executablePath = (args.find((a) => a.startsWith('--chromium=')) || '--chromium=/usr/bin/chromium-browser').slice('--chromium='.length);

const browser = await chromium.launch({ executablePath });
const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
const page = await context.newPage();
// Même ordre que frontend/scripts/doc-screenshots/capture-chef-etablissement.mjs : la page de
// connexion choisit la base (cookie skolastix_db), puis la connexion passe par l'API.
await page.goto(`${BASE_URL}/login?db=${DEMO_DB}`);
const login = await page.request.post(`${BASE_URL}/api/auth/login/local`, {
  headers: { 'X-Skolastix-Database': DEMO_DB },
  data: { identifier: DEMO_IDENTIFIER, password: DEMO_PASSWORD },
});
if (!login.ok()) throw new Error(`Connexion refusée : ${login.status()}`);

// 1. Fiche d'un aménagement : commentaire sur plusieurs lignes, sans mise en forme possible.
await page.goto(`${BASE_URL}/ressources_root/student_course_adjustments_setting?groupBy=student_id`);
await page.getByText('Ajouter une ligne...').first().click();
const comment = page.getByRole('textbox', { name: 'Commentaire' });
await comment.click();
await comment.fill("PPS validé en équipe de suivi le 12/11.\nSortie de cours d'anglais pour la séance d'orthophonie (jeudi, 10 h).\nÀ revoir au conseil de classe du 2e trimestre : maintien ou retour en classe.");
await page.waitForTimeout(400);
await page.screenshot({ path: path.join(here, 'reel-1-fiche-amenagement.jpg'), quality: 85 });
console.log('écrit reel-1-fiche-amenagement.jpg');

await browser.close();
