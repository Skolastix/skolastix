/**
 * Nœud « panel » de la fiche générique : un panneau fourni par un module (ex. la grille de vœux de
 * timetable_base) affiché dans le formulaire, typiquement seul dans un onglet.
 *
 * Ce qui est vérifié ici : le panneau reçoit l'enregistrement OUVERT dans la fiche (et non la ligne
 * sélectionnée de l'écran, qui peut différer dans une popin ou un assistant), tous les
 * enregistrements d'une édition groupée, et un message tant qu'il n'y a rien à suivre (création).
 */
import { describe, it, expect, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import GenericForm from './GenericForm.vue';
import type { FormElement } from '../types/ui';

// Avec une resourceKey, la fiche charge les actions de la ressource au montage : sans serveur, la
// requête serait annulée en fin de test (bruit « AbortError »), sans rapport avec ce qui est testé.
vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchGenericActions: vi.fn(async () => []),
}));

const PANNEAU: FormElement = { id: 'grille', type: 'panel', component: 'PreferenceGrid', gridConfig: { hideSelectors: true } };

type FormProps = InstanceType<typeof GenericForm>['$props'];

function monter(props: Partial<FormProps> & { modelValue: Record<string, unknown> }) {
  setActivePinia(createPinia());
  return mount(GenericForm, {
    props: {
      title: 'Fiche',
      fields: [{ key: 'nom', label: 'Nom', type: 'text' }],
      resourceKey: 'teachers',
      inline: true,
      formConfig: { fields: [PANNEAU] },
      ...props,
    },
    global: { stubs: { BaseModal: true, GenericWizard: true, ReportPrintMenu: true, ScreenView: true } },
  });
}

describe('GenericForm — nœud panel', () => {
  it("transmet au panneau sa définition et l'enregistrement ouvert", () => {
    const w = monter({ modelValue: { id: 7, nom: 'Teacher_7' } });
    const panel = w.findComponent({ name: 'ScreenView' }).props('panel');
    expect(panel.component).toBe('PreferenceGrid');
    expect(panel.gridConfig).toEqual({ hideSelectors: true });
    expect(panel.context).toEqual({ resourceKey: 'teachers', recordIds: [7] });
  });

  it("transmet tous les enregistrements d'une édition groupée", () => {
    const w = monter({ modelValue: {}, selectedRecords: [{ id: 2 }, { id: 5 }] });
    expect(w.findComponent({ name: 'ScreenView' }).props('panel').context.recordIds).toEqual([2, 5]);
  });

  it("affiche un message tant que l'enregistrement n'existe pas (création)", () => {
    const w = monter({ modelValue: { nom: '' }, formConfig: { fields: [{ ...PANNEAU, placeholderText: 'Enregistrez d’abord.' }] } });
    expect(w.findComponent({ name: 'ScreenView' }).exists()).toBe(false);
    expect(w.find('.form-panel-placeholder').text()).toBe('Enregistrez d’abord.');
  });

  it('ignore un nœud panel sans composant', () => {
    const w = monter({ modelValue: { id: 1 }, formConfig: { fields: [{ id: 'x', type: 'panel' } as FormElement] } }); // nœud volontairement incomplet
    expect(w.find('.form-layout-panel').exists()).toBe(false);
  });
});
