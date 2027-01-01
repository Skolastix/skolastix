/**
 * Édition en ligne refusée par le serveur (list/useInlineEdit.ts, architecture.md § 15.AX « Refus du
 * serveur ») : une erreur de validation `VALIDATION_ERROR` qui cite des champs (`details.fields`)
 * s'affiche dans la cellule de chaque colonne éditable affichée — valeur refusée gardée, bord rouge,
 * message en infobulle relié par aria-describedby, curseur dans la cellule ; corriger renvoie la ligne,
 * Échap rétablit la valeur d'origine. Les autres erreurs restent au parent (`feedback.rejected` faux).
 */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { nextTick } from 'vue';
import { ApiError } from '../services/apiError';
import { useNotificationStore } from '../stores/notifications';
import type { InlineSaveFeedback, ListItem } from './list/listTypes';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

import GenericList from './GenericList.vue';

const CAPACITY_MESSAGE = 'La capacité doit être inférieure ou égale à 500.';

function validationError(fields: Array<{ field: string; message: string }>): ApiError {
  return new ApiError('Données invalides.', {
    status: 422, code: 'VALIDATION_ERROR',
    details: { fields: fields.map((entry) => ({ ...entry, label: entry.field })) },
  });
}

let wrapper: VueWrapper | null = null;
afterEach(() => {
  wrapper?.unmount();
  wrapper = null;
  document.body.innerHTML = '';
});

async function mountList() {
  setActivePinia(createPinia());
  wrapper = mount(GenericList, {
    props: {
      title: 'rooms',
      columns: [{ key: 'name', label: 'Nom' }, { key: 'capacity', label: 'Capacité' }],
      fields: [
        { key: 'name', label: 'Nom', type: 'text' },
        { key: 'capacity', label: 'Capacité', type: 'number' },
        { key: 'code', label: 'Code', type: 'text' },
      ] as never,
      items: [{ id: 1, name: 'Salle 101', capacity: 30, code: 'C101' }, { id: 2, name: 'Salle 102', capacity: 20, code: 'C102' }],
      listConfig: { editableInline: true },
    },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true, BaseModal: { template: '<div><slot /></div>' } } },
  });
  await flushPromises();
  return wrapper;
}

const capacityCell = (w: VueWrapper, row = 0) => w.findAll('tr.body-tr')[row].findAll('td.body-td')[2];
const capacityInput = (w: VueWrapper, row = 0) => capacityCell(w, row).find('input');

/** Saisie d'une capacité dans la première ligne, puis sortie de la ligne : le brouillon part. */
async function editCapacity(w: VueWrapper, value: string) {
  const input = capacityInput(w);
  (input.element as HTMLInputElement).value = value;
  await input.trigger('change');
  await w.findAll('tr.body-tr')[0].trigger('focusout', { relatedTarget: null });
}

function sent(w: VueWrapper): Array<[ListItem, InlineSaveFeedback]> {
  return (w.emitted('update-item') || []) as Array<[ListItem, InlineSaveFeedback]>;
}

async function rejectLast(w: VueWrapper, error: unknown): Promise<boolean> {
  const calls = sent(w);
  const handled = calls[calls.length - 1][1].rejected(error);
  await flushPromises();
  await nextTick();
  return handled;
}

describe('édition en ligne refusée par le serveur', () => {
  it('erreur dans la cellule : valeur gardée, bord rouge, infobulle reliée, curseur dans la cellule, notification courte', async () => {
    const w = await mountList();
    await editCapacity(w, '900');
    expect(sent(w)).toHaveLength(1);
    expect(sent(w)[0][0]).toMatchObject({ id: 1, capacity: 900 });

    expect(await rejectLast(w, validationError([{ field: 'capacity', message: CAPACITY_MESSAGE }]))).toBe(true);
    const cell = capacityCell(w);
    const input = capacityInput(w);
    expect(cell.classes()).toContain('cell-invalid');
    expect((input.element as HTMLInputElement).value).toBe('900');
    expect(input.attributes('aria-invalid')).toBe('true');
    const tip = document.getElementById(input.attributes('aria-describedby')!);
    expect(tip?.getAttribute('role')).toBe('tooltip');
    expect(tip?.textContent).toContain(CAPACITY_MESSAGE);
    expect(document.activeElement).toBe(input.element);
    // Focus dans la cellule : la bulle est ouverte.
    expect(tip?.classList.contains('cell-error-tip--open')).toBe(true);
    const notifications = useNotificationStore().notifications;
    expect(notifications.map((n) => n.message)).toEqual(['Enregistrement refusé : un champ est à corriger.']);

    // Ligne en erreur : ni la sortie de la ligne ni un clic hors de la liste ne la renvoient.
    await w.findAll('tr.body-tr')[0].trigger('focusout', { relatedTarget: null });
    document.body.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
    expect(sent(w)).toHaveLength(1);
  });

  it('corriger la valeur renvoie la ligne aussitôt ; acceptée, la cellule redevient normale', async () => {
    const w = await mountList();
    await editCapacity(w, '900');
    await rejectLast(w, validationError([{ field: 'capacity', message: CAPACITY_MESSAGE }]));
    const input = capacityInput(w);
    (input.element as HTMLInputElement).value = '45';
    await input.trigger('change');
    expect(sent(w)).toHaveLength(2);
    expect(sent(w)[1][0]).toMatchObject({ id: 1, capacity: 45 });
    expect(capacityCell(w).classes()).not.toContain('cell-invalid');
    expect(capacityInput(w).attributes('aria-invalid')).toBeUndefined();
    expect(document.querySelector('[role="tooltip"].cell-error-tip')).toBeNull();
  });

  it('Échap rétablit la valeur d\'origine et efface l\'erreur, sans rien renvoyer', async () => {
    const w = await mountList();
    await editCapacity(w, '900');
    await rejectLast(w, validationError([{ field: 'capacity', message: CAPACITY_MESSAGE }]));
    const escape = new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true });
    capacityInput(w).element.dispatchEvent(escape);
    await nextTick();
    expect(escape.defaultPrevented).toBe(true);
    expect(capacityCell(w).classes()).not.toContain('cell-invalid');
    expect((capacityInput(w).element as HTMLInputElement).value).toBe('30');
    await w.findAll('tr.body-tr')[0].trigger('focusout', { relatedTarget: null });
    expect(sent(w)).toHaveLength(1);
  });

  it('un champ cité qui n\'est pas une colonne affichée garde son message en notification', async () => {
    const w = await mountList();
    await editCapacity(w, '900');
    const codeMessage = 'Le code est déjà utilisé.';
    expect(await rejectLast(w, validationError([
      { field: 'capacity', message: CAPACITY_MESSAGE }, { field: 'code', message: codeMessage },
    ]))).toBe(true);
    expect(capacityCell(w).classes()).toContain('cell-invalid');
    expect(useNotificationStore().notifications.map((n) => n.message))
      .toEqual([`Enregistrement refusé : un champ est à corriger.\n${codeMessage}`]);
  });

  it('aucun champ cité affiché, ou erreur sans champs : rien dans les cellules, au parent de l\'afficher', async () => {
    const w = await mountList();
    await editCapacity(w, '900');
    expect(await rejectLast(w, validationError([{ field: 'code', message: 'Code invalide.' }]))).toBe(false);
    const unique = new ApiError('La valeur du champ « Code » est déjà utilisée.', { status: 409, code: 'UNIQUE_VIOLATION' });
    expect(await rejectLast(w, unique)).toBe(false);
    expect(w.findAll('td.cell-invalid')).toHaveLength(0);
    expect(useNotificationStore().notifications).toHaveLength(0);
    // La saisie n'est pas gardée : le parent rétablit la ligne, comme avant.
    await w.findAll('tr.body-tr')[0].trigger('focusout', { relatedTarget: null });
    expect(sent(w)).toHaveLength(1);
  });

  it('la liste démontée, une saisie refusée encore en erreur est abandonnée et la notification le dit', async () => {
    const w = await mountList();
    await editCapacity(w, '900');
    await rejectLast(w, validationError([{ field: 'capacity', message: CAPACITY_MESSAGE }]));
    const emitted = sent(w);
    w.unmount();
    wrapper = null;
    // Rien n'est renvoyé au démontage (le serveur refuserait la même saisie).
    expect(emitted).toHaveLength(1);
    expect(useNotificationStore().notifications.map((n) => n.message).pop())
      .toBe(`Modification abandonnée : le serveur l'avait refusée.\n${CAPACITY_MESSAGE}`);
  });

  it('la même liste passée à une autre ressource abandonne la saisie refusée de la précédente', async () => {
    const w = await mountList();
    await editCapacity(w, '900');
    await rejectLast(w, validationError([{ field: 'capacity', message: CAPACITY_MESSAGE }]));
    await w.setProps({ title: 'sites' });
    await flushPromises();
    expect(w.findAll('td.cell-invalid')).toHaveLength(0);
    expect(useNotificationStore().notifications.map((n) => n.message).pop())
      .toBe(`Modification abandonnée : le serveur l'avait refusée.\n${CAPACITY_MESSAGE}`);
    expect(sent(w)).toHaveLength(1);
  });
});
