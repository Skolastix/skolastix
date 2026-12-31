/**
 * En-tête d'actions de la fiche générique (architecture.md § 15.AH) et détection de la saisie non
 * enregistrée (§ 15.AI).
 *
 * Ce qui est vérifié ici : Enregistrer/Annuler n'apparaissent dans le panneau que s'il y a une
 * saisie (ou une création) ; l'écho de la saisie par le parent (v-model) ne la fait pas passer
 * pour enregistrée ; seul un enregistrement réussi (saveHandler) le fait ; Annuler revient à
 * l'état enregistré ; l'assistant garde son pied de page.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { nextTick } from 'vue';
import GenericForm from './GenericForm.vue';
import type { FieldDef } from '../types/ui';
import { hasUnsavedChanges, resetUnsavedChangesForTests } from '../composables/useUnsavedChanges';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchGenericActions: vi.fn(async () => []),
}));

const FIELDS: FieldDef[] = [{ key: 'nom', label: 'Nom', type: 'text' }];

// Monte la fiche et rejoue le v-model du parent (App.vue) : chaque update:modelValue redescend en
// props, comme dans l'application — c'est cet « écho » qui faussait la référence enregistrée.
function monter(props: Partial<InstanceType<typeof GenericForm>['$props']> = {}) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericForm, {
    props: {
      title: "Modifier l'élément",
      fields: FIELDS,
      inline: true,
      modelValue: { id: 7, nom: 'Salle A', display_name: 'Salle A' },
      'onUpdate:modelValue': (value: Record<string, unknown>) => wrapper.setProps({ modelValue: value }),
      ...props,
    },
    attachTo: document.body,
    global: { stubs: { BaseModal: true, GenericWizard: true, ScreenView: true } },
  });
  return wrapper;
}

// Entrées du menu « Actions » de l'en-tête (téléporté dans le body à l'ouverture).
async function entreesDuMenu(wrapper: VueWrapper): Promise<HTMLElement[]> {
  const bouton = wrapper.find('.form-header-actions .dropdown-menu-button button');
  if (!bouton.exists()) return [];
  await bouton.trigger('click');
  await flushPromises();
  return Array.from(document.body.querySelectorAll('.dropdown-menu-item')) as HTMLElement[];
}

async function saisir(wrapper: VueWrapper, value: string) {
  await wrapper.find('.form-body input[type="text"]').setValue(value);
  await flushPromises();
}

describe('GenericForm — en-tête d’actions et saisie non enregistrée', () => {
  beforeEach(() => resetUnsavedChangesForTests());

  it('titre = nom de l’enregistrement ; sans saisie, ni Enregistrer ni Annuler, mais Supprimer', async () => {
    const w = monter();
    expect(w.find('.form-title').text()).toBe('Salle A');
    expect(w.find('.btn-save').exists()).toBe(false);
    expect(w.find('.btn-cancel').exists()).toBe(false);
    expect(w.find('.form-actions').exists()).toBe(false);
    // Supprimer n'est plus une icône de l'en-tête : dernière entrée du menu « Actions », à part,
    // en rouge.
    expect(w.find('.form-header .btn-delete').exists()).toBe(false);
    const entrees = await entreesDuMenu(w);
    const derniere = entrees[entrees.length - 1];
    expect(derniere.textContent?.trim()).toBe('Supprimer');
    expect(derniere.classList.contains('dropdown-menu-item--danger')).toBe(true);
    w.unmount();
  });

  it('une saisie fait apparaître Enregistrer et Annuler, malgré l’écho du parent', async () => {
    const w = monter();
    await saisir(w, 'Salle B');
    expect(w.props('modelValue').nom).toBe('Salle B'); // l'écho a bien eu lieu
    expect(w.find('.btn-save').exists()).toBe(true);
    expect(w.find('.btn-cancel').exists()).toBe(true);
    w.unmount();
  });

  it('Annuler revient à l’état enregistré', async () => {
    const w = monter();
    await saisir(w, 'Salle B');
    await w.find('.btn-cancel').trigger('click');
    await flushPromises();
    expect((w.find('.form-body input[type="text"]').element as HTMLInputElement).value).toBe('Salle A');
    expect(w.find('.btn-save').exists()).toBe(false);
    w.unmount();
  });

  it('création : Enregistrer visible d’emblée, pas de Supprimer', async () => {
    const w = monter({ modelValue: { nom: '' }, title: 'Ajouter un élément' });
    expect(w.find('.form-title').text()).toBe('Ajouter un élément');
    expect(w.find('.btn-save').exists()).toBe(true);
    const entrees = await entreesDuMenu(w);
    expect(entrees.map((e) => e.textContent?.trim())).not.toContain('Supprimer');
    w.unmount();
  });

  it('enregistrement réussi : plus de saisie en cours ; échec : la saisie reste', async () => {
    let result = false;
    const saveHandler = vi.fn(async () => result);
    const w = monter({ saveHandler });
    await saisir(w, 'Salle B');
    expect(hasUnsavedChanges()).toBe(true);

    await w.find('form').trigger('submit');
    await flushPromises();
    expect(saveHandler).toHaveBeenCalledWith(expect.objectContaining({ id: 7, nom: 'Salle B' }));
    expect(hasUnsavedChanges()).toBe(true);

    result = true;
    await w.find('form').trigger('submit');
    await flushPromises();
    await nextTick();
    expect(hasUnsavedChanges()).toBe(false);
    expect(w.find('.btn-save').exists()).toBe(false);
    w.unmount();
  });

  it('sans saveHandler, la fiche ne s’inscrit pas à la garde', async () => {
    const w = monter();
    await saisir(w, 'Salle B');
    expect(hasUnsavedChanges()).toBe(false);
    w.unmount();
  });

  it('actionsPlacement="footer" (assistant) : pied de page, pas d’actions dans l’en-tête', () => {
    const w = monter({ actionsPlacement: 'footer', submitLabel: 'Suivant', modelValue: { nom: '' } });
    expect(w.find('.form-header-actions').exists()).toBe(false);
    expect(w.find('.form-actions').text()).toContain('Suivant');
    w.unmount();
  });

  it('édition groupée : « Supprimer les N éléments » en dernier, en rouge, émet les enregistrements', async () => {
    const records = [{ id: 2, nom: 'A' }, { id: 5, nom: 'B' }];
    const w = monter({ modelValue: {}, selectedRecords: records });
    const entrees = await entreesDuMenu(w);
    const derniere = entrees[entrees.length - 1];
    expect(derniere.textContent?.trim()).toBe('Supprimer les 2 éléments');
    expect(derniere.classList.contains('dropdown-menu-item--danger')).toBe(true);
    derniere.click();
    await flushPromises();
    expect(w.emitted('delete-many')?.[0]?.[0]).toEqual(records);
    w.unmount();
  });
});
