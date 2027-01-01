import { test, expect, Page } from '@playwright/test';
import { loginAsDemo, DEMO_DB } from './helpers';

// Import générique par l'assistant (voir architecture.md § 29.J) : fichier → correspondance → test →
// import. Le compte de démonstration est membre d'Admin, qui implique « Import de données ». Les
// enseignants créés sont supprimés à la fin, par l'API, même si le test échoue.

const CODE = 'E2E_IMPORT';
// Établissement de la base de démonstration (backend/app/demo/init_demo.py) : obligatoire pour un enseignant.
const SCHOOL = 'Collège Claude Bernard';
const HEADERS = { 'X-Skolastix-Database': DEMO_DB };

// Ligne renvoyée par l'API générique (champs lus tels quels).
type ApiItem = Record<string, unknown> & { id: number };

async function teachersWithCode(page: Page): Promise<ApiItem[]> {
  const response = await page.request.get(`/api/generic/teachers?limit=1000`, { headers: HEADERS });
  const data: { items: ApiItem[] } = await response.json();
  return data.items.filter((t) => String(t.code || '').startsWith(CODE));
}

async function cleanUp(page: Page) {
  for (const teacher of await teachersWithCode(page)) {
    await page.request.delete(`/api/generic/teachers/${teacher.id}`, { headers: HEADERS });
  }
}

async function openImport(page: Page, csv: string) {
  await page.goto('/ressources_root/teachers_setting');
  await expect(page.locator('tr.body-tr').first()).toBeVisible({ timeout: 30000 });
  await page.locator('.list-actions-menu button').click();
  await page.getByRole('menuitem', { name: 'Importer…' }).click();
  await expect(page.getByText('1. Fichier').first()).toBeVisible();
  await page.locator('input[type="file"]').setInputFiles({
    name: 'enseignants.csv', mimeType: 'text/csv', buffer: Buffer.from(csv, 'utf-8'),
  });
  await page.getByRole('button', { name: 'Suivant' }).click();
  await expect(page.getByText(/colonne\(s\) dont/)).toBeVisible();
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

test("importe un CSV valide : test d'abord, puis import, et la liste se met à jour", async ({ page }) => {
  await openImport(page, `code;Prénom;Nom de famille;Établissement principal\n${CODE}_1;Grace;Hopper;${SCHOOL}\n`);
  await page.getByRole('button', { name: 'Tester' }).click();
  await expect(page.getByText('Aucune erreur.')).toBeVisible();
  expect(await teachersWithCode(page)).toHaveLength(0); // le test n'écrit rien

  await page.getByRole('button', { name: 'Importer', exact: true }).click();
  await expect(page.getByText(/1 créé\(s\)/)).toBeVisible();
  await page.getByRole('button', { name: 'Fermer', exact: true }).click();
  expect(await teachersWithCode(page)).toHaveLength(1);
});

test("un fichier fautif affiche ses erreurs et n'écrit rien", async ({ page }) => {
  await openImport(page, `code;Prénom;Nom de famille;Établissement principal\n${CODE}_2;Alan;Turing;Établissement inconnu\n`);
  await page.getByRole('button', { name: 'Tester' }).click();
  await expect(page.getByText(/aucun enregistrement de ce nom/)).toBeVisible();
  await page.getByRole('button', { name: 'Importer', exact: true }).click();
  await expect(page.getByText(/rien n'a été écrit/)).toBeVisible();
  expect(await teachersWithCode(page)).toHaveLength(0);
});

test('réimporter avec la colonne id met à jour au lieu de créer', async ({ page }) => {
  await openImport(page, `id;code;Prénom;Nom de famille;Établissement principal\ne2e.prof_1;${CODE}_3;Ada;Lovelace;${SCHOOL}\n`);
  await page.getByRole('button', { name: 'Tester' }).click();
  await page.getByRole('button', { name: 'Importer', exact: true }).click();
  await expect(page.getByText(/1 créé\(s\)/)).toBeVisible();
  await page.getByRole('button', { name: 'Fermer', exact: true }).click();

  await openImport(page, `id;code;Prénom;Nom de famille;Établissement principal\ne2e.prof_1;${CODE}_3;Augusta;Lovelace;${SCHOOL}\n`);
  await page.getByRole('button', { name: 'Tester' }).click();
  await page.getByRole('button', { name: 'Importer', exact: true }).click();
  await expect(page.getByText(/0 créé\(s\), 1 mis à jour/)).toBeVisible();
  const teachers = await teachersWithCode(page);
  expect(teachers).toHaveLength(1);
  expect(teachers[0].first_name).toBe('Augusta');
});
