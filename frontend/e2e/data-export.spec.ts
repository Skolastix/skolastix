import { test, expect } from '@playwright/test';
import { loginAsDemo } from './helpers';

// Export générique d'une liste (voir architecture.md § 29) : le compte de démonstration est membre
// d'Admin, qui implique « Export de données ». Sélection de deux lignes, export CSV, lecture du
// fichier téléchargé. Aucune donnée modifiée.

test.beforeEach(async ({ page }) => {
  await page.context().clearCookies();
});

test("exporte les lignes sélectionnées d'une liste en CSV", async ({ page }) => {
  await loginAsDemo(page);
  await page.goto('/ressources_root/teachers_setting');

  const rows = page.locator('tr.body-tr');
  await expect(rows.first()).toBeVisible({ timeout: 30000 });
  const firstName = (await rows.nth(0).innerText()).split('\t').filter(Boolean)[0];
  await rows.nth(0).click();
  await rows.nth(1).click({ modifiers: ['Control'] });

  // Menu « Actions » de la liste (architecture.md § AK) : la section export annonce la sélection.
  await page.locator('.list-actions-menu button').click();
  await expect(page.locator('.dropdown-menu-section', { hasText: 'Importer / Exporter' })).toContainText('(2)');

  // Contenu lu sur la réponse du serveur au clic plutôt que dans le fichier téléchargé : un
  // Chromium installé en snap (confiné) n'écrit pas dans le dossier où Playwright l'attend. Le
  // téléchargement lui-même est vérifié par son événement et le nom proposé.
  const responsePromise = page.waitForResponse((response) => response.url().endsWith('/api/generic/teachers/export'));
  const downloadPromise = page.waitForEvent('download');
  await page.locator('.dropdown-menu-item', { hasText: 'CSV' }).click();
  const response = await responsePromise;
  const download = await downloadPromise;
  expect(response.status()).toBe(200);
  expect(download.suggestedFilename()).toMatch(/^teachers_.*\.csv$/);
  const request = response.request().postDataJSON();
  expect(request.ids).toHaveLength(2);
  const text = (await response.text()).replace(/^\uFEFF/, '');
  const lines = text.trim().split(/\r?\n/);
  expect(lines).toHaveLength(3); // en-tête + deux lignes
  expect(lines[0].split(';').length).toBeGreaterThan(1);
  expect(text).toContain(firstName.trim());
});

test('copie la sélection dans le presse-papiers avec Ctrl+C', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await loginAsDemo(page);
  await page.goto('/ressources_root/teachers_setting');

  const rows = page.locator('tr.body-tr');
  await expect(rows.first()).toBeVisible({ timeout: 30000 });
  await rows.nth(0).click();
  await page.keyboard.press('Control+c');
  await expect(page.getByText(/ligne\(s\) copiée\(s\)/)).toBeVisible();

  const clipboard = await page.evaluate(() => navigator.clipboard.readText());
  const lines = clipboard.split('\r\n');
  expect(lines).toHaveLength(2);
  expect(lines[0].split('\t').length).toBeGreaterThan(1);
});
