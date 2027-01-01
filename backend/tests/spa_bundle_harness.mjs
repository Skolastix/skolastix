// Parcours du navigateur du test de bout en bout du bundle servi par `spa.py`
// (test_spa_bundle_e2e.py ; audit d'architecture du 2026-12-29, SEP-2). Chromium du système, piloté
// par playwright-core (frontend/node_modules), sur le serveur réel : bundle construit, politique de
// sécurité du contenu de production (`script-src 'self' 'wasm-unsafe-eval'`, sans 'unsafe-eval').
//
//   node spa_bundle_harness.mjs <url> <base> <courriel> <mot de passe> <id élève> <chromium> <frontend>
//
// Écrit un rapport JSON sur la sortie standard ; le test Python vérifie son contenu.
import { createRequire } from 'node:module';
import { join } from 'node:path';

const [baseUrl, database, email, password, studentId, chromium, frontendDir] = process.argv.slice(2);
const require = createRequire(join(frontendDir, 'package.json'));
const { chromium: browserType } = require('playwright-core');

const report = { csp: null, inlineScriptBlocked: null, violations: [], consoleErrors: [], exitReason: {} };
const browser = await browserType.launch({ executablePath: chromium, headless: true });
try {
  const context = await browser.newContext({ baseURL: baseUrl, locale: 'fr-FR' });
  // Violations de la politique de sécurité du contenu, relevées par la page elle-même.
  await context.addInitScript(() => {
    window.__cspViolations = [];
    document.addEventListener('securitypolicyviolation', (event) => {
      window.__cspViolations.push(`${event.violatedDirective} ${event.blockedURI}`);
    });
  });
  const page = await context.newPage();
  page.on('console', (message) => {
    if (message.type() === 'error' || /Content Security Policy|EvalError/i.test(message.text())) {
      report.consoleErrors.push(message.text());
    }
  });

  const login = await page.request.post('/api/auth/login/local', {
    headers: { 'X-Skolastix-Database': database },
    data: { identifier: email, password },
  });
  if (!login.ok()) throw new Error(`connexion refusée : ${login.status()} ${await login.text()}`);

  // Chemin de l'écran des élèves dans les menus de cette instance (un module peut le déplacer).
  const menus = await (await page.request.get('/api/ui/menus', { headers: { 'X-Skolastix-Database': database } })).json();
  const pathTo = (nodes, id, parents = []) => {
    for (const node of nodes || []) {
      const chain = [...parents, node.id];
      if (node.id === id) return chain;
      const found = pathTo(node.children, id, chain);
      if (found) return found;
    }
    return null;
  };
  const studentsPath = pathTo(menus, 'students_setting');
  if (!studentsPath) throw new Error('écran students_setting introuvable dans /api/ui/menus');
  const response = await page.goto(`/${studentsPath.join('/')}?id=${studentId}`);
  report.csp = response.headers()['content-security-policy'] ?? null;
  // La politique est bien appliquée à cette page : un script inline y est refusé. (Le refus de
  // `new Function` ne se vérifie pas d'ici : le code évalué par l'outil de pilotage du navigateur
  // échappe à la politique ; l'absence de 'unsafe-eval' est vérifiée sur l'en-tête.)
  report.inlineScriptBlocked = await page.evaluate(async () => {
    const script = document.createElement('script');
    script.textContent = 'window.__inlineRan = true;';
    document.head.appendChild(script);
    await new Promise((resolve) => setTimeout(resolve, 50));
    return window.__inlineRan !== true;
  });

  // En lecture seule, le champ s'affiche en texte (« Aucun ») ; modifiable, c'est une liste de choix.
  const exitReason = page.getByRole('combobox', { name: 'Motif de sortie' });
  const readOnly = async () => (await exitReason.count()) === 0 || (await exitReason.isDisabled());
  try {
    // Base neuve : l'assistant « Grille horaire » s'ouvre de lui-même, après la lecture des menus
    // puis des créneaux — parfois plus de 5 s après le chargement sur une machine de CI chargée.
    // L'attendre un temps fixe ratait alors son ouverture, et il bloquait le clic suivant (échec
    // intermittent) : Playwright le referme à tout moment où il apparaît, avant l'action qu'il
    // masquerait.
    const gridWizard = page.getByRole('dialog', { name: 'Grille horaire' });
    await page.addLocatorHandler(gridWizard, (wizard) => wizard.getByRole('button', { name: 'Annuler' }).click());
    await page.getByRole('tab', { name: 'Scolarité' }).click({ timeout: 30000 });
    await page.getByText('Motif de sortie', { exact: true }).waitFor({ timeout: 30000 });
    report.exitReason.withoutExitDate = await readOnly();
    await page.getByLabel('Date de sortie').first().fill('2027-06-30');
    await exitReason.waitFor({ state: 'visible', timeout: 5000 }).catch(() => undefined);
    report.exitReason.withExitDate = await readOnly();
  } catch (error) {
    // Diagnostic : capture et texte de la page, dans le dossier désigné par le test.
    if (process.env.SKOLASTIX_E2E_DEBUG_DIR) {
      await page.screenshot({ path: join(process.env.SKOLASTIX_E2E_DEBUG_DIR, 'bundle.png'), fullPage: true });
    }
    throw new Error(`${error.message}\nURL : ${page.url()}\nPage : ${(await page.locator('body').innerText()).slice(0, 1500)}`);
  }

  report.violations = await page.evaluate(() => window.__cspViolations);
} finally {
  await browser.close();
}
console.log(JSON.stringify(report));
