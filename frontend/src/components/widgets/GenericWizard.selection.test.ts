/**
 * Assistant ouvert sur la sélection d'une liste (action `bulk_wizard`, architecture.md § 15.AK) :
 * `active_ids` arrive dans le brouillon avec l'enregistrement. Le bandeau annonce la portée, et
 * l'étape transmet la sélection à sa méthode par `rpcParams`, comme n'importe quel champ. Ouvert
 * depuis le menu, sans sélection, le même assistant ne montre rien et n'envoie rien.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

const callInstanceMethod = vi.fn<(...args: unknown[]) => Promise<{ status: string }>>(async () => ({ status: 'success' }));

vi.mock('../../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../services/api')>()),
  callInstanceMethod: (...args: unknown[]) => callInstanceMethod(...args),
}));

import GenericWizard from './GenericWizard.vue';

const ETAPE = {
  id: 'confirm',
  title: 'Confirmer',
  isLast: true,
  submitLabel: 'Lancer',
  rpc: 'rpc_start',
  rpcParams: { course_ids: 'active_ids' },
  fields: [{ key: 'info_html', type: 'html', label: ' ' }],
};

function monter(model: Record<string, unknown>) {
  setActivePinia(createPinia());
  return mount(GenericWizard, {
    props: { recordId: 1, resourceKey: 'wizard_course_placements', model, steps: [ETAPE] },
    global: { stubs: { BaseModal: true, ReportPrintMenu: true } },
  });
}

beforeEach(() => callInstanceMethod.mockClear());

describe('GenericWizard — assistant ouvert sur une sélection', () => {
  it('annonce la portée et transmet la sélection à la méthode', async () => {
    const w = monter({ id: 1, info_html: '<p>Placer</p>', active_model: 'courses', active_ids: [4, 9, 12] });
    expect(w.find('.wizard-selection-scope').text()).toBe('Porte sur les 3 lignes sélectionnées.');
    await w.find('form').trigger('submit');
    await flushPromises();
    expect(callInstanceMethod).toHaveBeenCalledWith('wizard_course_placements', 1, 'rpc_start', { kwargs: { course_ids: [4, 9, 12] } });
  });

  it('sans sélection : ni bandeau ni sélection envoyée', async () => {
    const w = monter({ id: 1, info_html: '<p>Placer</p>' });
    expect(w.find('.wizard-selection-scope').exists()).toBe(false);
    await w.find('form').trigger('submit');
    await flushPromises();
    const kwargs = (callInstanceMethod.mock.calls[0][3] as { kwargs: unknown }).kwargs;
    // Clé présente mais indéfinie : JSON.stringify l'omet, la méthode garde sa valeur par défaut.
    expect(JSON.parse(JSON.stringify(kwargs))).toEqual({});
  });
  it('dit la portée choisie par l\'appelant (scope_label) au lieu des « lignes sélectionnées »', () => {
    const w = monter({ id: 1, info_html: '<p>Placer</p>', active_model: 'courses', active_ids: [4, 9], scope_label: 'Porte sur les 2 cours à placer.' });
    expect(w.find('.wizard-selection-scope').text()).toBe('Porte sur les 2 cours à placer.');
  });
});
