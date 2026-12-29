/**
 * Sélecteur de ressources de la barre de filtres (ResourceFilterPicker.vue, spec.md « Filtres
 * Cumulatifs » § 5) : résumé de la sélection, recherche sans accents ni casse, « Seulement »,
 * « Cocher les N résultats », compteur de cours à placer, flèches ◀ ▶.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { mount, type VueWrapper } from '@vue/test-utils';
import ResourceFilterPicker from './ResourceFilterPicker.vue';

const OPTIONS = [
  { id: 1, label: 'Thérèse Martin' },
  { id: 2, label: 'Paul Durand' },
  { id: 3, label: 'Théo Bernard' },
];

let wrapper: VueWrapper<any> | null = null;

function mountPicker(props: Record<string, unknown> = {}) {
  wrapper = mount(ResourceFilterPicker, {
    props: { label: 'Enseignants', options: OPTIONS, modelValue: [], ...props },
    attachTo: document.body,
  });
  return wrapper;
}

const popover = () => document.body.querySelector('.rfp-popover') as HTMLElement | null;
const optionNames = () => Array.from(document.body.querySelectorAll('.rfp-option .rfp-name')).map(n => n.textContent?.trim());

afterEach(() => {
  wrapper?.unmount();
  wrapper = null;
});

describe('ResourceFilterPicker', () => {
  it('résume la sélection', async () => {
    const w = mountPicker({ allLabel: 'Tous' });
    expect(w.find('.rfp-value').text()).toBe('Tous');
    await w.setProps({ modelValue: [2] });
    expect(w.find('.rfp-value').text()).toBe('Paul Durand');
    await w.setProps({ modelValue: [1, 2] });
    expect(w.find('.rfp-value').text()).toBe('2 sélectionnés');
  });

  it('cherche sans tenir compte des accents ni de la casse, et coche les seuls résultats', async () => {
    const w = mountPicker();
    await w.find('.rfp-trigger').trigger('click');
    const input = popover()!.querySelector('input')!;
    input.value = 'THE';
    input.dispatchEvent(new Event('input'));
    await w.vm.$nextTick();
    expect(optionNames()).toEqual(['Thérèse Martin', 'Théo Bernard']);
    (popover()!.querySelector('.rfp-actions .rfp-link') as HTMLButtonElement).click();
    expect(w.emitted('update:modelValue')!.at(-1)).toEqual([[1, 3]]);
  });

  it('épingle la sélection en tête et isole une ressource avec « Seulement »', async () => {
    const w = mountPicker({ modelValue: [3] });
    await w.find('.rfp-trigger').trigger('click');
    expect(optionNames()[0]).toBe('Théo Bernard');
    const paul = Array.from(document.body.querySelectorAll('.rfp-option')).find(o => o.textContent?.includes('Paul'))!;
    (paul.querySelector('.rfp-only') as HTMLButtonElement).click();
    expect(w.emitted('update:modelValue')!.at(-1)).toEqual([[2]]);
  });

  it('affiche le nombre de cours à placer', async () => {
    const w = mountPicker({ pendingCounts: { 2: 3 } });
    await w.find('.rfp-trigger').trigger('click');
    expect(popover()!.textContent).toContain('3 à placer');
  });

  it('passe à la ressource voisine avec les flèches, sans dépasser les bords', async () => {
    const w = mountPicker({ modelValue: [1] });
    expect(w.find('.rfp-step-prev').attributes('disabled')).toBeDefined();
    await w.find('.rfp-step-next').trigger('click');
    expect(w.emitted('update:modelValue')!.at(-1)).toEqual([[2]]);
    await w.setProps({ modelValue: [1, 2] });
    expect(w.find('.rfp-step-next').exists()).toBe(false);
  });

  it('range les options par groupe (élèves par classe) et cherche aussi sur le groupe', async () => {
    const w = mountPicker({ label: 'Élèves', options: [
      { id: 1, label: 'Léa Bernard', group: '6A' },
      { id: 2, label: 'Hugo Petit', group: '6A' },
      { id: 3, label: 'Chloé Robert', group: '6B' },
    ] });
    await w.find('.rfp-trigger').trigger('click');
    const groups = () => Array.from(document.body.querySelectorAll('.rfp-group')).map(n => n.textContent?.trim());
    expect(groups()).toEqual(['6A', '6B']);
    const input = document.body.querySelector('.rfp-search input') as HTMLInputElement;
    input.value = '6b';
    input.dispatchEvent(new Event('input'));
    await w.vm.$nextTick();
    expect(optionNames()).toEqual(['Chloé Robert']);
  });
});
