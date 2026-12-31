/**
 * « Dupliquer » (architecture.md § 15.AM) : entrée du menu « Actions » de la liste et de la fiche,
 * présente seulement si le parent sait dupliquer (prop `duplicable`) et que l'écran ne l'exclut
 * pas ; elle émet les enregistrements visés. Et la sélection des copies demandée par le parent
 * (nouvel `initialSelectedIds`), appliquée sans changement de ressource.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { resetUnsavedChangesForTests } from '../composables/useUnsavedChanges';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

import GenericList from './GenericList.vue';
import GenericForm from './GenericForm.vue';
import type { FieldDef } from '../types/ui';
import type { GenericListProps } from './list/listTypes';

const ITEMS = [
  { id: 1, name: 'Salle 101' },
  { id: 2, name: 'Salle 102' },
  { id: 3, name: 'Salle 103' },
];

async function monterListe(props: Partial<GenericListProps> = {}) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'classrooms',
      columns: [{ key: 'name', label: 'Nom' }],
      fields: [{ key: 'name', label: 'Nom', type: 'text' }] as FieldDef[],
      items: ITEMS,
      bulkDelete: true,
      duplicable: true,
      ...props,
    },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true, BaseModal: { template: '<div><slot /></div>' } } },
  });
  await flushPromises();
  return wrapper;
}

async function selectionner(wrapper: VueWrapper, indexes: number[]) {
  const rows = wrapper.findAll('tr.body-tr');
  await rows[indexes[0]].trigger('click');
  for (const index of indexes.slice(1)) await rows[index].trigger('click', { ctrlKey: true });
  await flushPromises();
}

async function entreesListe(wrapper: VueWrapper): Promise<HTMLButtonElement[]> {
  const menu = wrapper.find('.list-actions-menu');
  if (!menu.exists()) return [];
  await menu.find('button').trigger('click');
  return Array.from(document.querySelectorAll<HTMLButtonElement>('.dropdown-menu-item'));
}

beforeEach(() => {
  document.body.innerHTML = '';
  resetUnsavedChangesForTests();
});

describe('GenericList — dupliquer la sélection', () => {
  it('absent sans sélection ; juste avant « Supprimer » ; émet les lignes choisies', async () => {
    const w = await monterListe();
    expect((await entreesListe(w)).some((b) => b.textContent?.includes('Dupliquer'))).toBe(false);
    document.body.querySelectorAll('.dropdown-menu-item').forEach((node) => node.remove());
    await selectionner(w, [0, 2]);
    const entrees = await entreesListe(w);
    const libelles = entrees.map((b) => b.textContent?.trim());
    const index = libelles.indexOf('Dupliquer les 2 lignes sélectionnées');
    expect(index).toBeGreaterThanOrEqual(0);
    expect(libelles[index + 1]).toBe('Supprimer les 2 lignes sélectionnées');
    entrees[index].click();
    await flushPromises();
    expect(w.emitted('duplicate')?.[0]?.[0]).toEqual([ITEMS[0], ITEMS[2]]);
    w.unmount();
  });

  it('absent si le parent ne sait pas dupliquer, ou si l’écran l’exclut', async () => {
    for (const props of [{ duplicable: false }, { listConfig: { disableDuplicate: true } }]) {
      const w = await monterListe(props);
      await selectionner(w, [0]);
      expect((await entreesListe(w)).some((b) => b.textContent?.includes('Dupliquer'))).toBe(false);
      w.unmount();
      document.body.innerHTML = '';
    }
  });

  it('sélectionne les copies quand le parent le demande, sans changement de ressource', async () => {
    const w = await monterListe({ initialSelectedIds: [] });
    const copies = [...ITEMS, { id: 4, name: 'Salle 101 (copie)' }];
    await w.setProps({ items: copies });
    await w.setProps({ initialSelectedIds: [4] });
    await flushPromises();
    const derniere = w.emitted('selection-change')?.at(-1)?.[0];
    expect(derniere).toEqual([4]);
    w.unmount();
  });
});

function monterFiche(props: Partial<InstanceType<typeof GenericForm>['$props']> = {}) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericForm, {
    props: {
      title: "Modifier l'élément",
      fields: [{ key: 'name', label: 'Nom', type: 'text' }] as FieldDef[],
      inline: true,
      modelValue: { id: 7, name: 'Salle A', display_name: 'Salle A' },
      'onUpdate:modelValue': (value: Record<string, unknown>) => wrapper.setProps({ modelValue: value }),
      duplicable: true,
      ...props,
    },
    attachTo: document.body,
    global: { stubs: { BaseModal: true, GenericWizard: true, ScreenView: true } },
  });
  return wrapper;
}

async function entreesFiche(wrapper: VueWrapper): Promise<HTMLElement[]> {
  await flushPromises();
  const bouton = wrapper.find('.form-header-actions .dropdown-menu-button button');
  if (!bouton.exists()) return [];
  await bouton.trigger('click');
  await flushPromises();
  return Array.from(document.body.querySelectorAll('.dropdown-menu-item')) as HTMLElement[];
}

describe('GenericForm — dupliquer', () => {
  it('« Dupliquer » juste avant « Supprimer », émet l’enregistrement affiché', async () => {
    const w = monterFiche();
    const entrees = await entreesFiche(w);
    const libelles = entrees.map((e) => e.textContent?.trim());
    expect(libelles.slice(-2)).toEqual(['Dupliquer', 'Supprimer']);
    entrees[entrees.length - 2].click();
    await flushPromises();
    expect(w.emitted('duplicate')?.[0]?.[0]).toMatchObject([{ id: 7, name: 'Salle A' }]);
    w.unmount();
  });

  it('édition groupée : « Dupliquer les N éléments », émet la sélection', async () => {
    const records = [{ id: 2, name: 'A' }, { id: 5, name: 'B' }];
    const w = monterFiche({ modelValue: {}, selectedRecords: records });
    const entrees = await entreesFiche(w);
    const entree = entrees.find((e) => e.textContent?.trim() === 'Dupliquer les 2 éléments');
    expect(entree).toBeDefined();
    entree!.click();
    await flushPromises();
    expect(w.emitted('duplicate')?.[0]?.[0]).toEqual(records);
    w.unmount();
  });

  it('absent sans parent qui duplique, en création, ou si l’écran l’exclut', async () => {
    for (const props of [{ duplicable: false }, { modelValue: { name: '' } }, { formConfig: { duplicable: false } }]) {
      const w = monterFiche(props);
      const entrees = await entreesFiche(w);
      expect(entrees.some((e) => e.textContent?.includes('Dupliquer'))).toBe(false);
      w.unmount();
      document.body.innerHTML = '';
    }
  });
});
