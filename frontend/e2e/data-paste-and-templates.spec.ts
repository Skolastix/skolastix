import { test, expect, Page } from '@playwright/test';
import { loginAsDemo, DEMO_DB } from './helpers';

// Lot 3 de l'import/export générique (voir architecture.md § 29.K) : coller des lignes depuis un
// tableur (Ctrl+V) ouvre l'assistant d'import ; un modèle d'export s'enregistre puis se réapplique.
// Tout ce qui est créé (matériels, modèle d'export) est supprimé à la fin, par l'API.

const HEADERS = { 'X-Skolastix-Database': DEMO_DB };
const CODE = 'E2E_PASTE';

// Ligne renvoyée par l'API générique (champs lus tels quels).
type ApiItem = Record<string, unknown> & { id: number };

async function itemsWhere(page: Page, resource: string, keep: (item: ApiItem) => boolean): Promise<ApiItem[]> {
  const response = await page.request.get(`/api/generic/${resource}?limit=1000`, { headers: HEADERS });
  return (await response.json()).items.filter(keep);
}

async function cleanUp(page: Page) {
  for (const item of await itemsWhere(page, 'materials', (m) => String(m.code || '').startsWith(CODE))) {
    await page.request.delete(`/api/generic/materials/${item.id}`, { headers: HEADERS });
  }
  for (const item of await itemsWhere(page, 'export_templates', (t) => String(t.name || '').startsWith('E2E'))) {
    await page.request.delete(`/api/generic/export_templates/${item.id}`, { headers: HEADERS });
  }
}

test.describe.configure({ mode: 'serial' });

test.beforeEach(async ({ page }) => {
  await page.context().clearCookies();
  await loginAsDemo(page);
  await cleanUp(page);
});

test.afterEach(async ({ page }) => {
  await cleanUp(page);
});

test("coller trois lignes depuis un tableur ouvre l'assistant d'import, puis test et import", async ({ page }) => {
  await page.goto('/ressources_root/materials_setting');
  await expect(page.locator('th.header-th').first()).toBeVisible({ timeout: 30000 });

  // Collage qui suit les colonnes visibles : code et nom remplis, les autres laissées vides.
  const headers = (await page.locator('th.header-th').allInnerTexts()).map((h) => h.trim()).filter(Boolean);
  const line = (index: number) => headers.map((header) => (
    /^code/i.test(header) ? `${CODE}_${index}` : /nom|libell/i.test(header) ? `Matériel collé ${index}` : ''
  )).join('\t');
  const text = [1, 2, 3].map(line).join('\r\n');

  // La liste doit être celle que l'utilisateur vient de toucher : un clic dans sa zone.
  await page.locator('.generic-list-container').first().click({ position: { x: 20, y: 120 } });
  await page.evaluate((pasted) => {
    const data = new DataTransfer();
    data.setData('text/plain', pasted);
    document.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true }));
  }, text);

  await expect(page.getByText('presse-papiers.txt')).toBeVisible();
  await page.getByRole('button', { name: 'Suivant' }).click();
  await page.getByRole('button', { name: 'Tester' }).click();
  await expect(page.getByText('Aucune erreur.')).toBeVisible();
  await page.getByRole('button', { name: 'Importer', exact: true }).click();
  await expect(page.getByText(/3 créé\(s\)/)).toBeVisible();
  await page.getByRole('button', { name: 'Fermer', exact: true }).click();
  expect(await itemsWhere(page, 'materials', (m) => String(m.code || '').startsWith(CODE))).toHaveLength(3);
});

test("un modèle d'export enregistré se réapplique et pilote les colonnes exportées", async ({ page }) => {
  await page.goto('/ressources_root/teachers_setting');
  await expect(page.locator('tr.body-tr').first()).toBeVisible({ timeout: 30000 });
  const openDialog = async () => {
    await page.locator('.list-actions-menu button').click();
    await page.getByRole('menuitem', { name: 'Exporter en choisissant les colonnes…' }).click();
    await expect(page.getByText('Champs disponibles')).toBeVisible();
  };

  await openDialog();
  // Ajoute « Établissement Principal / Code UAI (RNE) » en dépliant la relation.
  const schoolNode = page.locator('.export-node', { hasText: 'Établissement Principal' }).first();
  await schoolNode.locator('.export-toggle').click();
  await page.locator('.export-field', { hasText: 'Code UAI (RNE)' }).click();
  await page.locator('#export-template-name').fill('E2E colonnes enseignants');
  await page.getByRole('button', { name: 'Enregistrer', exact: true }).click();
  await expect(page.getByText("Modèle d'export enregistré.")).toBeVisible();
  await page.getByRole('button', { name: 'Annuler' }).click();

  await openDialog();
  await page.locator('#export-template').selectOption({ label: 'E2E colonnes enseignants' });
  await expect(page.locator('.export-selected-label', { hasText: 'Code UAI (RNE)' })).toBeVisible();
  await page.locator('#export-format').selectOption('csv');
  const responsePromise = page.waitForResponse((response) => response.url().endsWith('/api/generic/teachers/export'));
  await page.locator('.export-actions').getByRole('button', { name: 'Exporter' }).click();
  const response = await responsePromise;
  expect(response.status()).toBe(200);
  expect(response.request().postDataJSON().fields).toContain('school_id/uai');
  const header = (await response.text()).replace(/^\uFEFF/, '').split(/\r?\n/)[0];
  expect(header).toContain('Établissement Principal / Code UAI (RNE)');
});
