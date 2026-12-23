import { test, expect } from '@playwright/test';

// Application installable (architecture.md § 32.D, specs/archive/plan_pwa_mobile.md lot 2) : le service worker
// s'enregistre, le manifeste est lisible, et une page de l'application demandée sans réseau tombe
// sur la page de repli. Aucune connexion nécessaire : la page de connexion charge déjà main.ts.

test('le service worker s\'enregistre et le manifeste est complet', async ({ page }) => {
  await page.goto('/login');
  const registration = await page.evaluate(async () => {
    const reg = await navigator.serviceWorker.ready;
    return { scope: reg.scope, script: reg.active?.scriptURL ?? '' };
  });
  expect(new URL(registration.scope).pathname).toBe('/');
  expect(registration.script).toMatch(/\/sw\.js\?build=/);

  const manifest = await (await page.request.get('/manifest.webmanifest')).json();
  expect(manifest.display).toBe('standalone');
  expect(manifest.icons.map((icon: { sizes: string }) => icon.sizes)).toEqual(expect.arrayContaining(['192x192', '512x512']));
  expect(manifest.icons.some((icon: { purpose: string }) => icon.purpose === 'maskable')).toBe(true);
});

test('sans réseau, une page de l\'application affiche la page de repli', async ({ page, context }) => {
  await page.goto('/login');
  await page.evaluate(() => navigator.serviceWorker.ready);
  // Le service worker contrôle la page après un rechargement.
  await page.reload();
  await context.setOffline(true);
  await page.goto('/timetable_root/timetable_viewer').catch(() => undefined);
  await expect(page.getByRole('heading', { name: 'Vous êtes hors ligne' })).toBeVisible();
  await context.setOffline(false);
});
