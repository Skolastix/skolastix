#!/usr/bin/env node
// Capture les copies d'écran illustrant user_doc/chef_etablissement_doc.md, à partir de la base de
// démonstration (backend/app/demo/init_demo.py). Prérequis : backend + frontend démarrés
// (./start_services.sh start, voir ../../../user_doc/superadmin_doc.md §2).
//
//   node frontend/scripts/doc-screenshots/capture-chef-etablissement.mjs
//
// Idempotent : peut être rejoué après une évolution de l'IHM pour rafraîchir les images.
import path from 'node:path';
import {
  withBrowser, capture, unionBox, openTreePath, loginAsDemo,
  USER_DOC_DIR, BASE_URL, DEMO_DB,
} from './lib.mjs';

const DOC_FILE = path.join(USER_DOC_DIR, 'chef_etablissement_doc.md');

/** Attend qu'aucun bloc de la page n'affiche plus « Chargement en cours » (calculs différés). */
async function waitForLoaded(page, timeout = 60000) {
  await page.waitForFunction(() => !document.body.innerText.includes('Chargement en cours'), null, { timeout })
    .catch(() => console.warn('⚠️  Un bloc est encore en chargement au moment de la capture.'));
}
const SUBDIR = 'chef_etablissement';

async function run() {
  await withBrowser(async (page) => {
    // --- Connexion (page de login, non authentifié) ---
    await page.goto(`${BASE_URL}/login?db=${DEMO_DB}`);
    await page.waitForSelector('text=Se connecter', { timeout: 15000 }).catch(() => {});
    await capture(page, { docFile: DOC_FILE, id: 'login', caption: 'Écran de connexion', subdir: SUBDIR });

    // --- Authentification réelle (API, comme frontend/e2e/helpers.ts::loginAsDemo) puis sélection
    // de la base courante (cookie skolastix_db, posé normalement par SelectDatabase.vue — voir
    // frontend/src/services/dbSession.ts) ---
    await loginAsDemo(page);
    await page.context().addCookies([
      { name: 'skolastix_db', value: DEMO_DB, url: BASE_URL },
    ]);

    await page.goto(BASE_URL);
    await page.waitForSelector('.sidebar', { timeout: 15000 });

    // --- Tableau de bord, la page qui s'ouvre à la connexion ---
    await page.waitForSelector('text=Points à traiter', { timeout: 20000 }).catch(() => {});
    // La dotation et la qualité se calculent après l'affichage (« Chargement en cours… ») : on attend
    // leur résultat, sans quoi la capture montre deux tuiles vides.
    await waitForLoaded(page);
    await capture(page, { docFile: DOC_FILE, id: 'dashboard', caption: 'Tableau de bord', subdir: SUBDIR, waitMs: 1000 });

    // --- Visualiseur (grille EDT), ouvert depuis le menu : ce n'est plus la page d'accueil depuis
    // l'arrivée du tableau de bord. De nombreux composants (grille, filtres, volet « Cours à
    // planifier ») sont chargés en lazy et prennent plus que quelques centaines de ms à apparaître
    // sur un contexte de navigateur tout neuf — on attend un élément réellement présent dans la
    // grille rendue (une carte de cours) plutôt qu'un délai fixe trop court. Le contexte de
    // navigateur est neuf : les réglages mémorisés de la grille sont ceux par défaut.
    await openTreePath(page, ['Emploi du temps', 'Visualiseur']);
    await page.waitForSelector('.grid-settings-trigger', { timeout: 20000 });
    await page.waitForSelector('[data-course-id]', { timeout: 20000 });

    // --- Sélecteur « Classes » ouvert, avec une recherche saisie : compteur de résultats,
    // sélection épinglée (le visualiseur s'ouvre sur la première classe, 6E1), « Seulement » au
    // survol d'une ligne (2D1), et le nombre de cours à placer par classe s'il en reste (le compteur
    // s'efface sur la ligne survolée, au profit de « Seulement »). ---
    const classesPicker = page.locator('.rfp').filter({ has: page.locator('.rfp-label', { hasText: /^\s*Classes\s*$/ }) }).first();
    await classesPicker.locator('.rfp-trigger').click();
    await page.locator('.rfp-popover input').fill('1');
    const row6E1 = page.locator('.rfp-popover .rfp-option').filter({ has: page.locator('.rfp-name', { hasText: /^6E1$/ }) }).first();
    await page.locator('.rfp-popover .rfp-option').filter({ has: page.locator('.rfp-name', { hasText: /^2D1$/ }) }).first().hover();
    await capture(page, {
      docFile: DOC_FILE, id: 'timetable-resource-picker', caption: 'Visualiseur — sélecteur de classes avec recherche',
      subdir: SUBDIR, clip: await unionBox(page, ['.filter-bar', '.rfp-popover'], 12),
    });

    // --- Grille d'une classe : « Seulement » isole 6E1. ---
    await row6E1.hover();
    await row6E1.locator('.rfp-only').click();
    await page.keyboard.press('Escape');
    await page.waitForTimeout(800);
    await capture(page, { docFile: DOC_FILE, id: 'timetable-grid', caption: "Grille de l'emploi du temps d'une classe", subdir: SUBDIR, waitMs: 1000 });

    // --- Panneau de réglages (engrenage en bout de barre). Fenêtre plus haute le temps de la
    // capture : à 900 px, le corps du panneau défile et la rubrique « Provisoire » est cachée. ---
    await page.setViewportSize({ width: 1440, height: 1200 });
    await page.locator('.grid-settings-trigger').click();
    await page.waitForSelector('.grid-settings-panel');
    await capture(page, { docFile: DOC_FILE, id: 'timetable-settings', caption: 'Visualiseur — réglages de la grille', subdir: SUBDIR, locator: '.grid-settings-panel' });
    // Refermé par l'engrenage : Échap ne ferme le panneau que si le focus est dedans, et il est resté
    // sur l'engrenage. Resté ouvert, le panneau bloquait le clic sur le cours (timeout du 2027-01-01).
    await page.locator('.grid-settings-trigger').click();
    await page.waitForSelector('.grid-settings-panel', { state: 'detached' });
    await page.setViewportSize({ width: 1440, height: 900 });

    // --- Fiche T accrochée au cours cliqué, carte de chaleur et infobulle d'un créneau en conflit. ---
    // Dernier cours de la grille (le plus bas) : sa fiche s'ouvre sous les créneaux en conflit, que
    // l'infobulle peut alors montrer sans la recouvrir.
    await page.locator('.grid-wrapper [data-course-id]').last().click();
    await page.waitForSelector('.course-popin-container');
    await page.waitForSelector('.heatmap-overlay', { timeout: 20000 });
    await page.waitForTimeout(800);
    const redCells = page.locator('.heatmap-overlay:has(.heatmap-icons)');
    const redCount = await redCells.count();
    // Un conflit de ressource (« 6E1 a déjà … avec … ») illustre mieux l'infobulle qu'un simple
    // débordement de journée : on parcourt les créneaux rouges jusqu'à en trouver un. Le survol
    // peut tomber sur une carte de cours (au-dessus du fond coloré) : on vise le coin haut gauche.
    // De préférence, une infobulle qui ne recouvre pas la fiche T ; à défaut, le premier conflit.
    const overlaps = (a, b) => a && b && a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
    let fallback = -1;
    let chosen = -1;
    for (let i = 0; i < redCount && chosen < 0; i += 1) {
      await redCells.nth(i).hover({ force: true, position: { x: 4, y: 4 } }).catch(() => {});
      const tip = page.locator('.hm-tip', { hasText: 'a déjà' });
      if (!(await tip.waitFor({ timeout: 500 }).then(() => true, () => false))) continue;
      if (fallback < 0) fallback = i;
      if (!overlaps(await tip.boundingBox(), await page.locator('.course-popin-container').boundingBox())) chosen = i;
    }
    if (chosen < 0 && fallback >= 0) {
      await redCells.nth(fallback).hover({ force: true, position: { x: 4, y: 4 } });
      await page.locator('.hm-tip').waitFor({ timeout: 1000 }).catch(() => {});
    }
    await capture(page, { docFile: DOC_FILE, id: 'timetable-course-sheet', caption: 'Visualiseur — fiche T, carte de chaleur et infobulle', subdir: SUBDIR, waitMs: 500 });
    await page.keyboard.press('Escape');

    // --- Classes ---
    await openTreePath(page, ['Ressources', 'Classes']);
    await capture(page, { docFile: DOC_FILE, id: 'divisions-list', caption: 'Classes', subdir: SUBDIR });

    // --- Classes, onglet « Contraintes fixes » de la fiche (sélectionne la classe 6E1 pour
    // illustrer une vraie grille de vœux plutôt que l'état vide "Sélectionnez un élément").
    // La liste est éditable en ligne : le nom est la valeur d'un <input>, d'où input[value]. Pas de
    // .catch() ici : un échec silencieux faisait de cette capture une copie de la précédente (liste sans fiche ouverte). ---
    const row = page.locator('tr.body-tr').filter({ has: page.locator('input[value="6E1"]') }).first();
    await row.locator('td.body-td').nth(1).click();
    await page.getByRole('tab', { name: 'Contraintes fixes', exact: true }).click();
    await page.waitForSelector('text=Outil Vœu', { timeout: 15000 });
    await capture(page, { docFile: DOC_FILE, id: 'divisions-preferences', caption: 'Classes — Contraintes fixes', subdir: SUBDIR });

    // --- Enseignants ---
    await openTreePath(page, ['Ressources', 'Enseignants']);
    await capture(page, { docFile: DOC_FILE, id: 'teachers-list', caption: 'Enseignants — Liste', subdir: SUBDIR });

    // --- Cours > Liste ---
    await openTreePath(page, ['Emploi du temps', 'Cours', 'Liste']);
    await capture(page, { docFile: DOC_FILE, id: 'courses-list', caption: 'Cours — Liste', subdir: SUBDIR });

    // --- Pré-rentrée > 1. Besoins > TRMD ---
    // Écran « TRMD et dotation » : la liste des établissements en haut, le TRMD de celui qu'on
    // sélectionne en bas (vide tant qu'aucun n'est sélectionné).
    await openTreePath(page, ['Pré-rentrée', '1. Besoins', 'TRMD']);
    const school = page.locator('tr.body-tr').first();
    await school.waitFor({ timeout: 20000 });
    await school.locator('td.body-td').nth(1).click();
    await waitForLoaded(page);
    await capture(page, { docFile: DOC_FILE, id: 'trmd', caption: 'TRMD et dotation', subdir: SUBDIR, waitMs: 800 });

    // --- Paramètres > Comptes & droits > Utilisateurs ---
    await openTreePath(page, ['Paramètres', 'Comptes & droits', 'Utilisateurs']);
    await capture(page, { docFile: DOC_FILE, id: 'accounts-users', caption: 'Comptes & droits — Utilisateurs', subdir: SUBDIR });
  });
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
