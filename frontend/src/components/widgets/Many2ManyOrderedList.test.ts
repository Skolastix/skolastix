/**
 * Mini-liste de relation (Many2ManyOrderedList.vue) : flèches d'ordre.
 *
 * Les flèches ▲▼ ne s'affichent que si l'ordre est réellement enregistré, c'est-à-dire si
 * `widgetParams.orderColumn` nomme la colonne qui le porte. Sans elle, réordonner ne changerait que
 * l'affichage local et l'ordre serait perdu à l'enregistrement — un contrôle trompeur (constaté sur
 * l'onglet Cours de la fiche d'un groupe).
 */
import { describe, it, expect, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import Many2ManyOrderedList from './Many2ManyOrderedList.vue';

vi.mock('../../services/api', () => ({
  fetchAllGenericItems: vi.fn(async () => ({ items: [] })),
  createGenericItem: vi.fn(),
  updateGenericItem: vi.fn(),
  deleteGenericItem: vi.fn(),
}));

const FIELD = {
  resource: 'courses',
  options: [
    { value: 1, label: 'Cours 1', rawData: {} },
    { value: 2, label: 'Cours 2', rawData: {} },
  ],
};

function monter(props: any = {}) {
  return mount(Many2ManyOrderedList, {
    props: { modelValue: [1, 2], field: FIELD, ...props },
    global: { plugins: [createPinia()] },
  });
}

describe('Many2ManyOrderedList — flèches d\'ordre', () => {
  it('n\'affiche pas de flèches sans colonne d\'ordre', () => {
    const w = monter({ widgetParams: {} });
    expect(w.findAll('.order-btn')).toHaveLength(0);
    expect(w.find('th.order-col').exists()).toBe(false);
  });

  it('affiche les flèches quand orderColumn est configuré, et réordonne', async () => {
    const w = monter({ widgetParams: { orderColumn: 'sequence_order' } });
    expect(w.findAll('.order-btn')).toHaveLength(4);

    // Deuxième ligne, flèche « Monter ».
    await w.findAll('.order-btn')[2].trigger('click');
    expect(w.emitted('update:modelValue')?.[0]).toEqual([[2, 1]]);
  });

  it('n\'affiche aucun contrôle en lecture seule, même avec orderColumn', () => {
    const w = monter({ widgetParams: { orderColumn: 'sequence_order' }, disabled: true });
    expect(w.findAll('.order-btn')).toHaveLength(0);
    // Ni bouton de retrait, ni sélecteur d'ajout : la liste n'est plus qu'une consultation.
    expect(w.findAll('.delete-btn')).toHaveLength(0);
    expect(w.find('th.actions-col').exists()).toBe(false);
    expect(w.find('.add-container').exists()).toBe(false);
  });

  it('en lecture seule, la ligne « aucun élément » ne compte que les colonnes de données', () => {
    const w = monter({ modelValue: [], disabled: true, widgetParams: { columns: [{ key: 'label', label: 'X' }] } });
    expect(w.find('.empty-state').attributes('colspan')).toBe('1');
  });

  it('garde la ligne « aucun élément » sur toute la largeur du tableau', () => {
    const w = monter({ modelValue: [], widgetParams: { columns: [{ key: 'label', label: 'X' }] } });
    // Une colonne de données + la colonne d'action, pas de colonne d'ordre.
    expect(w.find('.empty-state').attributes('colspan')).toBe('2');
  });
});
