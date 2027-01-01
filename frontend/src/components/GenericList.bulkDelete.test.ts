/**
 * Entrée « Supprimer » du menu « Actions » de la liste (voir architecture.md § 15.AJ et § AK) :
 * présente dès qu'une ligne est sélectionnée, seulement si le parent sait supprimer une sélection
 * (bulkDelete) et que la suppression n'est pas désactivée ; elle émet les lignes sélectionnées.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';

vi.mock('../services/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/api')>()),
  fetchWhoAmICached: async () => ({ id: 7, capabilities: { export: false, import: false } }),
  fetchGenericActions: async () => [],
  fetchAllGenericItems: async () => ({ items: [], total: 0 }),
}));

import GenericList from './GenericList.vue';
import type { FieldDef } from '../types/ui';
import type { GenericListProps } from './list/listTypes';

const ITEMS = [
  { id: 1, name: 'Salle 101' },
  { id: 2, name: 'Salle 102' },
  { id: 3, name: 'Salle 103' },
];

async function monter(props: Partial<GenericListProps> = {}) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'classrooms',
      columns: [{ key: 'name', label: 'Nom' }],
      fields: [{ key: 'name', label: 'Nom', type: 'text' }] as FieldDef[],
      items: ITEMS,
      bulkDelete: true,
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

// Ouvre le menu « Actions » s'il existe et rend l'entrée « Supprimer… » (téléportée dans <body>).
async function entreeSupprimer(wrapper: VueWrapper): Promise<HTMLButtonElement | undefined> {
  const menu = wrapper.find('.list-actions-menu');
  if (!menu.exists()) return undefined;
  await menu.find('button').trigger('click');
  return Array.from(document.querySelectorAll<HTMLButtonElement>('.dropdown-menu-item'))
    .find((button) => button.textContent?.includes('Supprimer'));
}

beforeEach(() => { document.body.innerHTML = ''; });

describe('GenericList — supprimer la sélection', () => {
  it('absent sans sélection, présent dès une ligne sélectionnée, émet les lignes choisies', async () => {
    const w = await monter();
    expect(await entreeSupprimer(w)).toBeUndefined();
    await selectionner(w, [0, 2]);
    const entree = await entreeSupprimer(w);
    expect(entree?.textContent).toContain('Supprimer les 2 lignes sélectionnées');
    // Dernière entrée, en rouge : action destructrice, à part des autres.
    expect(entree?.classList.contains('dropdown-menu-item--danger')).toBe(true);
    entree!.click();
    await flushPromises();
    expect(w.emitted('delete-many')?.[0]?.[0]).toEqual([ITEMS[0], ITEMS[2]]);
    w.unmount();
  });

  it('absent si le parent ne gère pas la suppression groupée, ou si elle est désactivée', async () => {
    const sansParent = await monter({ bulkDelete: false });
    await selectionner(sansParent, [0, 1]);
    expect(await entreeSupprimer(sansParent)).toBeUndefined();
    sansParent.unmount();

    const lectureSeule = await monter({ listConfig: { disableDelete: true } });
    await selectionner(lectureSeule, [0, 1]);
    expect(await entreeSupprimer(lectureSeule)).toBeUndefined();
    lectureSeule.unmount();
  });
});
