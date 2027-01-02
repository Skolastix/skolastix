import { defineConfig, devices } from '@playwright/test';

// Suite end-to-end (voir architecture.md, lot 6 "Tests end-to-end frontend") — pas de CI pour ce
// chantier (voir architecture.md §16.B) : lancée manuellement en local, contre les serveurs déjà
// démarrés par start_services.sh (backend :8000, frontend :3000). N'essaie donc PAS de démarrer
// ses propres serveurs (pas de `webServer:` ici) : les flux testés (cookies, redirections
// multi-base) doivent s'exercer contre l'instance réelle telle qu'un développeur la fait tourner.
export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  // Un seul serveur de dev partagé (pas d'instance isolée par worker) : plusieurs workers en
  // parallèle sollicitent la même instance et le même compte de démonstration en même temps,
  // source de flakiness observée (timeouts intermittents) sans rapport avec le code testé.
  workers: 1,
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: 'http://localhost:3000',
    // Les tests lisent les textes français de l'interface. Avant la connexion, et pour un compte
    // sans langue choisie, l'interface suit celle du navigateur (Accept-Language) : sans ce
    // réglage, le Chromium d'un runner GitHub l'afficherait en anglais (publication 0.1.0).
    locale: 'fr-FR',
    trace: 'retain-on-failure',
    // Chromium du système plutôt que celui que télécharge Playwright, si on le désigne (même
    // logique que les scripts de captures, --chromium=…) : SKOLASTIX_E2E_CHROMIUM=/usr/bin/chromium-browser.
    ...(process.env.SKOLASTIX_E2E_CHROMIUM ? { launchOptions: { executablePath: process.env.SKOLASTIX_E2E_CHROMIUM } } : {}),
  },
  // Téléphone et tablette (specs/archive/plan_pwa_mobile.md, lot 1) : seulement les parcours de mobile.spec.ts,
  // les autres suites restent sur ordinateur.
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] }, testIgnore: /mobile\.spec\.ts/ },
    { name: 'phone', use: { ...devices['Pixel 7'] }, testMatch: /mobile\.spec\.ts/ },
    { name: 'tablet', use: { ...devices['Galaxy Tab S4'] }, testMatch: /mobile\.spec\.ts/ },
  ],
});
