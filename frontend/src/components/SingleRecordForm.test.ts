/**
 * Fiche d'un enregistrement unique (SingleRecordForm.vue) : chargement par son id, disposition
 * déduite des groupes des champs (`formGroup`), enregistrement d'un seul coup et invalidation des
 * ressources déclarées (`invalidates`).
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

const api = vi.hoisted(() => ({
  fetchGenericItem: vi.fn(),
  updateGenericItem: vi.fn(),
}));
vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchGenericActions: vi.fn(async () => []),
  fetchGenericItem: api.fetchGenericItem,
  updateGenericItem: api.updateGenericItem,
}));

import SingleRecordForm from './SingleRecordForm.vue';
import type { ScreenField } from '../composables/screenFields';
import { ApiError } from '../services/apiError';
import { useNotificationStore } from '../stores/notifications';

const FIELDS: ScreenField[] = [
  { key: 'SCHOOL_YEAR', label: 'Millésime', type: 'number', formGroup: 'Année scolaire' },
  { key: 'GROUP_NAME_SEPARATOR', label: 'Séparateur', type: 'text', formGroup: 'Nommage des groupes' },
  { key: 'DATABASE_LABEL', label: 'Nom de la base', type: 'text' },
];
const PANEL = { id: 'p', component: 'SingleRecordForm', resourceKey: 'system_settings_form', recordId: 1, invalidates: ['system_settings'] };

beforeEach(() => {
  api.fetchGenericItem.mockResolvedValue({ id: 1, display_name: 'Réglages', SCHOOL_YEAR: 2026, GROUP_NAME_SEPARATOR: 'G', DATABASE_LABEL: 'Base' });
  api.updateGenericItem.mockImplementation(async (_r: string, _id: number, payload: Record<string, unknown>) => ({ id: 1, display_name: 'Réglages', ...payload }));
});

async function monter() {
  setActivePinia(createPinia());
  const wrapper = mount(SingleRecordForm, {
    props: { panel: PANEL, fields: FIELDS, formConfig: { editableForm: true, outline: true } },
    attachTo: document.body,
    global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true } },
  });
  await flushPromises();
  return wrapper;
}

describe('SingleRecordForm', () => {
  it('charge l’enregistrement et range les champs par groupe', async () => {
    const w = await monter();
    expect(api.fetchGenericItem).toHaveBeenCalledWith('system_settings_form', 1);
    expect(w.findAll('h3.group-title').map((h) => h.text())).toEqual(['Année scolaire', 'Nommage des groupes']);
    expect(w.findAll('.form-outline-item')).toHaveLength(2);
    // Un champ sans groupe suit, hors groupe.
    expect(w.text()).toContain('Nom de la base');
    w.unmount();
  });

  it('enregistre et invalide les ressources déclarées', async () => {
    const events: string[] = [];
    const listener = (event: Event) => events.push((event as CustomEvent).detail.resource_name);
    window.addEventListener('resource:mutated', listener);
    const w = await monter();
    await w.find('input[type="text"]').setValue('-');
    await w.find('form').trigger('submit');
    await flushPromises();
    expect(api.updateGenericItem).toHaveBeenCalledWith('system_settings_form', 1, expect.objectContaining({ GROUP_NAME_SEPARATOR: '-' }));
    expect(events).toEqual(['system_settings_form', 'system_settings']);
    window.removeEventListener('resource:mutated', listener);
    w.unmount();
  });

  it('laisse la fiche afficher un refus du serveur sous le champ concerné', async () => {
    const message = 'Le champ « Millésime » doit valoir au plus 2100.';
    api.updateGenericItem.mockRejectedValueOnce(new ApiError(message, {
      status: 422, code: 'VALIDATION_ERROR', details: { fields: [{ field: 'SCHOOL_YEAR', label: 'Millésime', message }] },
    }));
    const w = await monter();
    await w.find('input[type="text"]').setValue('-');
    await w.find('form').trigger('submit');
    await flushPromises();
    expect(w.find('.form-field-error').text()).toBe(message);
    expect(useNotificationStore().notifications.map((n) => n.message)).toEqual(['Enregistrement refusé : un champ est à corriger.']);
    w.unmount();
  });
});
