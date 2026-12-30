import { test, expect } from '@playwright/test';
import { loginAsDemo } from './helpers';

// Tablette et téléphone (spec.md, « Tablette et téléphone » ; specs/archive/plan_pwa_mobile.md, lot 1) : parcours de
// consultation, joués par les projets « phone » (Pixel 7, 412 px) et « tablet » (Galaxy Tab S4,
// 712 px) de playwright.config.ts. Mêmes prérequis que les autres suites : serveurs de
// start_services.sh, base de démonstration « timetable ».

const STUDENTS = '/prerentree_root/prerentree_students/students_setting';
const VIEWER = '/timetable_root/timetable_viewer';

test.beforeEach(async ({ page }) => {
  await loginAsDemo(page);
});

test('téléphone : le menu est un tiroir, sans les entrées de calcul', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'phone', 'tiroir propre au téléphone');
  await page.goto(VIEWER);
  const menu = page.getByRole('navigation', { name: 'Menu principal' });
  await expect(menu).toBeHidden();

  await page.getByRole('button', { name: 'Ouvrir le menu' }).click();
  await expect(menu).toBeVisible();
  await expect(menu.getByText('Visualiseur')).toBeVisible();
  // Lancer un calcul est réservé aux écrans d'au moins 640 px (ui.json, wideScreenOnly).
  await expect(menu.getByText('Placement automatique')).toBeHidden();

  await page.keyboard.press('Escape');
  await expect(menu).toBeHidden();
});

test('téléphone : la fiche ouverte prend l\'écran, « Retour à la liste » ramène à la liste', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'phone', 'panneaux empilés propres au téléphone');
  await page.goto(STUDENTS);
  const firstRow = page.locator('tbody tr.body-tr').first();
  await expect(firstRow).toBeVisible();
  await firstRow.getByRole('checkbox').check();

  const back = page.getByRole('button', { name: 'Retour à la liste' });
  await expect(back).toBeVisible();
  await expect(page.getByLabel(/^Prénom/).filter({ visible: true }).first()).toBeVisible();
  await expect(firstRow).toBeHidden();

  await back.click();
  await expect(firstRow).toBeVisible();
  await expect(back).toBeHidden();
});

test('téléphone : l\'emploi du temps montre un jour par écran', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'phone', 'vue jour propre au téléphone');
  await page.goto(VIEWER);
  const monday = page.locator('.timetable-grid > .grid-header-cell', { hasText: 'Lundi' });
  const tuesday = page.locator('.timetable-grid > .grid-header-cell', { hasText: 'Mardi' });
  await expect(monday).toBeInViewport();
  await expect(tuesday).not.toBeInViewport();

  // Défiler s'aimante sur un jour entier, et la colonne « Horaire » reste collée à gauche.
  const wrapper = page.locator('.grid-wrapper:has(> .timetable-grid)');
  await wrapper.evaluate((el) => el.scrollTo({ left: el.scrollWidth / 2 + 37, behavior: 'instant' }));
  await page.waitForTimeout(400);
  const offsets = await wrapper.evaluate((el) => {
    const left = el.getBoundingClientRect().left;
    const time = el.querySelector('.grid-time-cell')!.getBoundingClientRect().left - left;
    const days = [...el.querySelectorAll('.timetable-grid > .grid-header-cell')].slice(1)
      .map((cell) => Math.round(cell.getBoundingClientRect().left - left));
    return { time: Math.round(time), days };
  });
  expect(offsets.time).toBeLessThanOrEqual(1);
  expect(offsets.days).toContain(61); // un jour commence juste après la colonne « Horaire »
});

test('téléphone : filtres et réglages du visualiseur en tiroirs', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'phone', 'tiroirs propres au téléphone');
  await page.goto(VIEWER);
  const classes = page.locator('.filter-drawer').getByText('Classes', { exact: true });
  await expect(classes).toBeHidden();
  const toggle = page.locator('.filters-toggle');
  await expect(toggle).toBeVisible();
  await toggle.click();
  await expect(classes).toBeVisible();
  await page.locator('.filter-drawer-backdrop').click({ position: { x: 10, y: 10 } });
  await expect(classes).toBeHidden();

  await page.getByRole('button', { name: 'Réglages de la grille' }).click();
  const settings = page.getByRole('dialog', { name: 'Réglages de la grille' });
  const box = (await settings.boundingBox())!;
  const viewport = page.viewportSize()!;
  expect(Math.round(box.x)).toBe(0);
  expect(Math.round(box.x + box.width)).toBe(viewport.width);
  expect(Math.round(box.y + box.height)).toBe(viewport.height);
});

test('téléphone : le tiroir « à planifier » se ferme par sa croix et s\'efface pendant le glisser', async ({ page, context }, testInfo) => {
  test.skip(testInfo.project.name !== 'phone', 'tiroir propre au téléphone');
  const moves: string[] = [];
  // Geste de la grille : méthode `set_placement` de Course, par l'appel générique (audit GEN-5).
  await page.route('**/api/generic/courses/*/call/set_placement', (route) => {
    moves.push(route.request().method());
    return route.abort();
  });
  await page.goto(VIEWER);
  await page.locator('.grid-wrapper .timetable-grid').waitFor();
  await page.waitForTimeout(500);
  const tab = page.locator('.sidebar-tab');
  test.skip(!(await tab.isVisible()), 'aucun cours à placer dans la base de démonstration');
  const sheet = page.locator('.sidebar-wrapper');
  await tab.click();
  await expect(sheet).toBeVisible();
  await page.getByRole('button', { name: 'Masquer le volet' }).click();
  await expect(sheet).toBeHidden();

  await tab.click();
  const card = sheet.locator('[draggable="true"]').first();
  const from = (await card.boundingBox())!;
  const cdp = await context.newCDPSession(page);
  const touch = (type: string, x?: number, y?: number) => cdp.send('Input.dispatchTouchEvent', {
    type, touchPoints: x === undefined ? [] : [{ x, y: y!, id: 1, radiusX: 2, radiusY: 2, force: 1 }],
  });
  const start = { x: from.x + from.width / 2, y: from.y + from.height / 2 };
  await touch('touchStart', start.x, start.y);
  await page.waitForTimeout(500); // appui long
  await expect(sheet).toBeHidden(); // la grille est libre
  // Pas d'attente de l'aide au placement : son voile de chargement laisse passer le dépôt.
  const cell = (await page.locator('.grid-time-cell').nth(6).boundingBox())!;
  const end = { x: cell.x + cell.width + 120, y: cell.y + cell.height / 2 };
  for (let i = 1; i <= 10; i++) {
    await touch('touchMove', start.x + ((end.x - start.x) * i) / 10, start.y + ((end.y - start.y) * i) / 10);
  }
  await touch('touchEnd');
  await expect.poll(() => moves).toEqual(['POST']);
});

test('tablette : menu en rail, liste et fiche côte à côte, semaine entière', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'tablet', 'disposition propre à la tablette');
  await page.goto(STUDENTS);
  await expect(page.getByRole('navigation', { name: 'Menu principal' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Ouvrir le menu' })).toHaveCount(0);

  const firstRow = page.locator('tbody tr.body-tr').first();
  await firstRow.getByRole('checkbox').check();
  await expect(firstRow).toBeVisible();
  await expect(page.getByRole('button', { name: 'Retour à la liste' })).toHaveCount(0);

  await page.goto(VIEWER);
  await expect(page.locator('.timetable-grid > .grid-header-cell', { hasText: 'Vendredi' })).toBeInViewport();
});

test('cibles tactiles d\'au moins 44 px', async ({ page }) => {
  await page.goto(VIEWER);
  const box = await page.locator('.topbar-icon-btn').first().boundingBox();
  expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
});

test('tablette : un appui long saisit un cours et le lâcher le déplace', async ({ page, context }, testInfo) => {
  test.skip(testInfo.project.name !== 'tablet', 'glisser au doigt sur tablette');
  // Écriture bloquée : le test vérifie que le déplacement est DEMANDÉ, sans toucher aux données.
  const moves: string[] = [];
  await page.route('**/api/generic/courses/*/call/set_placement', (route) => {
    moves.push(`${route.request().method()} ${new URL(route.request().url()).pathname}`);
    return route.abort();
  });
  await page.goto(VIEWER);
  const card = page.locator('[draggable="true"]').first();
  const from = (await card.boundingBox())!;
  const thursday = (await page.locator('.timetable-grid > .grid-header-cell', { hasText: 'Jeudi' }).boundingBox())!;
  const start = { x: from.x + from.width / 2, y: from.y + from.height / 2 };
  const end = { x: thursday.x + thursday.width / 2, y: start.y };

  const cdp = await context.newCDPSession(page);
  const touch = (type: string, x?: number, y?: number) => cdp.send('Input.dispatchTouchEvent', {
    type, touchPoints: x === undefined ? [] : [{ x, y: y!, id: 1, radiusX: 2, radiusY: 2, force: 1 }],
  });
  await touch('touchStart', start.x, start.y);
  await page.waitForTimeout(500); // appui long (350 ms)
  // Pas d'attente de l'aide au placement : son voile de chargement laisse passer le dépôt.
  for (let i = 1; i <= 10; i++) {
    await touch('touchMove', start.x + ((end.x - start.x) * i) / 10, start.y);
  }
  await touch('touchEnd');
  await expect.poll(() => moves).toEqual([expect.stringMatching(/^POST \/api\/generic\/courses\/\d+\/call\/set_placement$/)]);
});

test('téléphone : le volet de l\'assistant tient dans l\'écran', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'phone', 'pleine largeur propre au téléphone');
  await page.goto(VIEWER);
  const toggle = page.locator('.assistant-toggle');
  await page.locator('.grid-wrapper .timetable-grid').waitFor();
  test.skip(!(await toggle.isVisible()), 'module de l\'assistant absent');
  await toggle.click();
  const panel = page.locator('.assistant-panel');
  const viewport = page.viewportSize()!;
  // Mesuré une fois l'animation d'entrée finie.
  await expect.poll(async () => Math.round((await panel.boundingBox())?.x ?? -1)).toBe(0);
  expect(Math.round((await panel.boundingBox())!.width)).toBe(viewport.width);
  // Le volet couvre la barre du haut : on le ferme par sa propre croix.
  await panel.getByRole('button', { name: 'Fermer' }).click();
  await expect(panel).toHaveCount(0);
});
