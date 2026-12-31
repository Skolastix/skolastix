/**
 * Liste générique au clavier et pour les lecteurs d'écran (audit RGAA § 2.2, critère 7.3) :
 *
 * - tabindex itinérant : une seule ligne de donnée dans l'ordre de tabulation ;
 * - flèches, Début/Fin : passage d'une ligne à l'autre ;
 * - Entrée sur une ligne : exactement le clic (émet `row-click`) ;
 * - Espace sur une ligne : exactement la case à cocher, case et sélection restant synchrones ;
 * - case à cocher : pilote la sélection elle-même, porte un nom accessible ;
 * - tri : un vrai bouton, et `aria-sort` sur l'en-tête trié.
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
  { id: 1, name: '6A', size: 28 },
  { id: 2, name: '6B', size: 27 },
  { id: 3, name: '5A', size: 30 },
];

async function mountList(props: Partial<GenericListProps> = {}) {
  setActivePinia(createPinia());
  const wrapper = mount(GenericList, {
    props: {
      title: 'divisions',
      columns: [{ key: 'name', label: 'Nom de la classe' }, { key: 'size', label: 'Effectif' }],
      fields: [
        { key: 'name', label: 'Nom de la classe', type: 'text' },
        { key: 'size', label: 'Effectif', type: 'number' },
      ] as FieldDef[],
      items: ITEMS,
      ...props,
    },
    attachTo: document.body,
    global: { stubs: { GenericWizard: true, DataExportDialog: true, BaseModal: { template: '<div><slot /></div>' } } },
  });
  await flushPromises();
  return wrapper;
}

function rows(wrapper: VueWrapper) {
  return wrapper.findAll('tr.body-tr');
}

beforeEach(() => { document.body.innerHTML = ''; });

describe('GenericList — lignes au clavier', () => {
  it('une seule ligne dans l’ordre de tabulation, celle qui a eu le focus en dernier', async () => {
    const w = await mountList();
    expect(rows(w).map((r) => r.attributes('tabindex'))).toEqual(['0', '-1', '-1']);
    await rows(w)[2].trigger('focusin');
    expect(rows(w).map((r) => r.attributes('tabindex'))).toEqual(['-1', '-1', '0']);
    w.unmount();
  });

  it('Entrée sur une ligne émet la même chose qu’un clic', async () => {
    const clicked = await mountList();
    await rows(clicked)[1].trigger('click');
    const viaClick = clicked.emitted('row-click');
    clicked.unmount();

    const w = await mountList();
    await rows(w)[1].trigger('keydown', { key: 'Enter' });
    expect(w.emitted('row-click')).toEqual(viaClick);
    expect(w.emitted('row-click')?.[0]?.[0]).toEqual(ITEMS[1]);
    expect(rows(w)[1].classes()).toContain('selected-row');
    w.unmount();
  });

  it('Espace bascule la sélection de la ligne et sa case, sans ouvrir la fiche', async () => {
    const w = await mountList();
    const row = rows(w)[1];
    const checkbox = () => rows(w)[1].find('input[type="checkbox"]').element as HTMLInputElement;
    const event = new KeyboardEvent('keydown', { key: ' ', bubbles: true, cancelable: true });
    row.element.dispatchEvent(event);
    await flushPromises();
    expect(event.defaultPrevented).toBe(true); // pas de défilement de la page
    expect(rows(w)[1].classes()).toContain('selected-row');
    expect(rows(w)[1].attributes('aria-selected')).toBe('true');
    expect(checkbox().checked).toBe(true);
    expect(w.emitted('row-click')).toBeUndefined();

    await rows(w)[1].trigger('keydown', { key: ' ' });
    expect(rows(w)[1].classes()).not.toContain('selected-row');
    expect(checkbox().checked).toBe(false);
    w.unmount();
  });

  it('les touches ne sont pas interceptées quand un champ de la ligne a le focus', async () => {
    const w = await mountList();
    const input = rows(w)[1].find('input[type="text"]');
    await input.trigger('keydown', { key: ' ' });
    await input.trigger('keydown', { key: 'Enter' });
    expect(rows(w)[1].classes()).not.toContain('selected-row');
    expect(w.emitted('row-click')).toBeUndefined();
    w.unmount();
  });

  it('flèche bas / haut, Début / Fin déplacent le focus de ligne en ligne', async () => {
    const w = await mountList();
    const trs = () => rows(w).map((r) => r.element as HTMLElement);
    trs()[0].focus();
    await rows(w)[0].trigger('keydown', { key: 'ArrowDown' });
    expect(document.activeElement).toBe(trs()[1]);
    await rows(w)[1].trigger('keydown', { key: 'ArrowUp' });
    expect(document.activeElement).toBe(trs()[0]);
    await rows(w)[0].trigger('keydown', { key: 'End' });
    expect(document.activeElement).toBe(trs()[2]);
    await rows(w)[2].trigger('keydown', { key: 'Home' });
    expect(document.activeElement).toBe(trs()[0]);
    w.unmount();
  });
});

describe('GenericList — case à cocher et noms accessibles', () => {
  it('la case de la ligne pilote la sélection et porte le nom de la ligne', async () => {
    const w = await mountList();
    const box = rows(w)[0].find('input[type="checkbox"]');
    expect(box.attributes('aria-label')).toBe('Sélectionner « 6A »');
    expect(w.find('th.checkbox-th input[type="checkbox"]').attributes('aria-label')).toBe('Tout sélectionner');
    await box.trigger('click');
    expect(rows(w)[0].classes()).toContain('selected-row');
    expect((box.element as HTMLInputElement).checked).toBe(true);
    expect(w.emitted('row-click')).toBeUndefined();
    await box.trigger('click');
    expect(rows(w)[0].classes()).not.toContain('selected-row');
    expect((box.element as HTMLInputElement).checked).toBe(false);
    w.unmount();
  });

  it('corbeille et champs en ligne ont un nom accessible', async () => {
    const w = await mountList();
    expect(rows(w)[1].find('.btn-delete').attributes('aria-label')).toBe('Supprimer « 6B »');
    expect(rows(w)[1].find('input[type="text"]').attributes('aria-label')).toBe('Nom de la classe');
    expect(rows(w)[1].find('input[type="number"]').attributes('aria-label')).toBe('Effectif');
    w.unmount();
  });

  it('« Ajouter une ligne… » est un vrai bouton qui émet add une seule fois', async () => {
    const w = await mountList();
    await w.find('button.add-row-btn').trigger('click');
    expect(w.emitted('add')).toHaveLength(1);
    w.unmount();
  });
});

describe('GenericList — tri', () => {
  it('bouton de tri et aria-sort sur l’en-tête trié seulement', async () => {
    const w = await mountList();
    const headers = () => w.findAll('th.header-th').filter((th) => th.find('.th-sort-btn').exists());
    const nameButton = headers()[0].find('button.th-sort-btn');
    expect(nameButton.attributes('type')).toBe('button');
    expect(headers().every((th) => th.attributes('aria-sort') === undefined)).toBe(true);

    await nameButton.trigger('click');
    expect(headers()[0].attributes('aria-sort')).toBe('ascending');
    expect(headers()[1].attributes('aria-sort')).toBeUndefined();
    expect(rows(w).map((r) => (r.find('input[type="text"]').element as HTMLInputElement).value)).toEqual(['5A', '6A', '6B']);

    await nameButton.trigger('click');
    expect(headers()[0].attributes('aria-sort')).toBe('descending');
    w.unmount();
  });
});
