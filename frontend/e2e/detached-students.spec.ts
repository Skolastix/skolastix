import { test, expect, type Route } from '@playwright/test';
import { loginAsDemo } from './helpers';

// Élèves détachés et aménagements d'emploi du temps (spec.md, section du même nom ; architecture.md
// § 33). Mêmes prérequis que les autres suites : serveurs de start_services.sh, base de
// démonstration « timetable » (au moins un cours placé). Toute écriture est interceptée : les tests
// vérifient ce que l'interface DEMANDE au serveur, sans toucher aux données.

const VIEWER = '/timetable_root/timetable_viewer';
const PROJECTS = '/ressources_root/students_root/accompaniment_projects_setting';

test.beforeEach(async ({ page }) => {
  await loginAsDemo(page);
});

test('Fiche T : ajouter un élève détaché envoie detached_student_ids', async ({ page }) => {
  const writes: Array<{ detached_student_ids: number[] }> = [];
  await page.route('**/api/generic/courses/*', (route: Route) => {
    if (route.request().method() === 'GET') return route.continue();
    writes.push(route.request().postDataJSON());
    return route.abort();
  });
  await page.goto(VIEWER);
  await page.locator('.placed-course[data-placed="true"]').first().click();
  const sheet = page.getByRole('dialog', { name: 'Fiche du cours' });
  await expect(sheet).toBeVisible();

  // Sans élève détaché, la ressource se révèle par « Ajouter : élèves détachés ».
  const reveal = sheet.getByRole('button', { name: 'élèves détachés', exact: true });
  if (await reveal.isVisible()) await reveal.click();
  const picker = sheet.getByRole('combobox', { name: 'Élèves détachés' });
  await picker.click();
  // Liste déroulante du sélecteur (téléportée dans <body>), pas les <option> des filtres de la page.
  await page.locator('[role="listbox"] [role="option"]:visible').first().click();

  await expect.poll(() => writes.length).toBeGreaterThan(0);
  expect(Object.keys(writes[0])).toEqual(['detached_student_ids']);
  expect(writes[0].detached_student_ids.length).toBeGreaterThan(0);
});

test('changement de dates d\'un projet : fenêtre de confirmation, puis enregistrement rejoué avec les choix', async ({ page }) => {
  // Un projet fictif (lecture interceptée) dont un accompagnant a ses propres dates.
  const project = {
    id: 9042, student_id: 1, project_type_id: 1, start_date: '2026-09-01', end_date: '2027-07-04', notes: null,
    notified_accompaniment_minutes: null, course_minutes: 0, accompanied_minutes: 0, unaccompanied_course_count: 0,
    below_notification: false, staff_link_ids: [], course_adjustment_ids: [], accompaniment_intro_html: '',
    display_name: 'PPS — Élève de test',
  };
  const spec = {
    title: 'Changement de dates du projet',
    message: 'Ces lignes ont leurs propres dates.',
    items: [{
      key: 'staff:7', label: 'Accompagnant Nora Benali (… – 01/06/2027)', detail: 'déborde de la nouvelle période',
      choices: [{ value: 'shrink', label: 'Raccourcir à la nouvelle période' }, { value: 'delete', label: 'Supprimer' }],
      default: 'shrink',
    }],
  };
  const patches: string[] = [];
  await page.route('**/api/generic/student_accompaniment_projects?*', (route: Route) =>
    route.fulfill({ json: { total: 1, items: [project] } }));
  await page.route('**/api/generic/student_accompaniment_projects/9042*', (route: Route) => {
    const request = route.request();
    if (request.method() === 'GET') return route.fulfill({ json: project });
    patches.push(request.url());
    if (patches.length === 1) return route.fulfill({ status: 409, json: { code: 'CONFIRMATION_REQUIRED', message: spec.title, details: { confirmation_required: spec } } });
    return route.fulfill({ json: { ...project, ...request.postDataJSON() } });
  });

  await page.goto(`${PROJECTS}?id=9042`);
  const endDate = page.getByRole('textbox', { name: 'Date de fin' }).first();
  await endDate.fill('2027-03-01');
  await page.getByRole('button', { name: 'Enregistrer' }).first().click();

  const dialog = page.getByRole('dialog', { name: 'Changement de dates du projet' });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText('déborde de la nouvelle période')).toBeVisible();
  await expect(dialog.getByRole('radio', { name: 'Raccourcir à la nouvelle période' })).toBeChecked();
  await dialog.getByRole('radio', { name: 'Supprimer' }).check();
  await dialog.getByRole('button', { name: 'Enregistrer' }).click();

  await expect.poll(() => patches.length).toBe(2);
  expect(patches[0]).not.toContain('confirmations=');
  const answers = JSON.parse(new URL(patches[1]).searchParams.get('confirmations')!);
  expect(answers).toEqual({ 'staff:7': 'delete' });
  await expect(dialog).toBeHidden();
});
