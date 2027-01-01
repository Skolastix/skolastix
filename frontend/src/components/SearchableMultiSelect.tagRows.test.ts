/**
 * Repli des étiquettes (SearchableMultiSelect, `maxTagRows`) : au repos, seules les étiquettes qui
 * tiennent sur ce nombre de lignes sont montrées, suivies de « +N » ; « +N » ou l'entrée dans le champ
 * déplie tout, « Réduire » replie. happy-dom ne calcule aucune mise en page : la position des
 * étiquettes (offsetTop) est simulée, une étiquette par ligne, comme dans l'étroite fiche T.
 */
import { describe, it, expect, afterEach, beforeAll, afterAll } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import SearchableMultiSelect from './SearchableMultiSelect.vue';

const ROW = 32;
const OPTIONS = Array.from({ length: 10 }, (_, i) => ({ value: i + 1, label: `6E${i + 1} - ALL1` }));

// Une étiquette par ligne ; « +N » sur la ligne de la dernière étiquette montrée.
const isShown = (el: Element) => (el as HTMLElement).style.display !== 'none';
let originalTop: PropertyDescriptor | undefined;
let originalHeight: PropertyDescriptor | undefined;
beforeAll(() => {
  originalTop = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'offsetTop');
  originalHeight = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'offsetHeight');
  Object.defineProperty(HTMLElement.prototype, 'offsetTop', {
    configurable: true,
    get(this: HTMLElement) {
      const wrapper = this.parentElement;
      if (!wrapper) return 0;
      const tags = Array.from(wrapper.querySelectorAll(':scope > .tag-badge')).filter(isShown);
      if (this.classList.contains('tag-badge')) return tags.indexOf(this) * ROW;
      if (this.classList.contains('tag-more')) return Math.max(0, tags.length - 1) * ROW;
      return 0;
    },
  });
  Object.defineProperty(HTMLElement.prototype, 'offsetHeight', { configurable: true, get: () => 26 });
});
afterAll(() => {
  if (originalTop) Object.defineProperty(HTMLElement.prototype, 'offsetTop', originalTop);
  if (originalHeight) Object.defineProperty(HTMLElement.prototype, 'offsetHeight', originalHeight);
});

let w: VueWrapper | null = null;
async function monter(maxTagRows?: number) {
  w = mount(SearchableMultiSelect, {
    props: { modelValue: OPTIONS.map(o => o.value), options: OPTIONS, ariaLabel: 'Parties de classe', maxTagRows },
    attachTo: document.body,
  });
  await flushPromises();
  return w;
}
const shownTags = () => w!.findAll('.tag-badge').filter(t => isShown(t.element)).map(t => t.text());

afterEach(() => { w?.unmount(); w = null; });

describe('SearchableMultiSelect — repli des étiquettes (maxTagRows)', () => {
  it('sans maxTagRows, toutes les étiquettes sont montrées', async () => {
    await monter();
    expect(shownTags()).toHaveLength(10);
    expect(w!.find('.tag-more').exists()).toBe(false);
  });

  it('deux lignes au plus, puis « +N » sur la dernière', async () => {
    await monter(2);
    expect(shownTags()).toEqual(['6E1 - ALL1', '6E2 - ALL1']);
    const more = w!.find('.tag-more');
    expect(more.text()).toBe('+8');
    expect(more.attributes('aria-expanded')).toBe('false');
    expect(more.attributes('aria-label')).toBe('Afficher les 8 étiquettes masquées');
  });

  it('« +N » déplie tout, « Réduire » replie', async () => {
    await monter(2);
    await w!.find('.tag-more').trigger('click');
    await flushPromises();
    expect(shownTags()).toHaveLength(10);
    expect(w!.find('.tag-more').text()).toBe('Réduire');
    expect(w!.find('.tag-more').attributes('aria-expanded')).toBe('true');

    await w!.find('.tag-more').trigger('click');
    await flushPromises();
    expect(shownTags()).toHaveLength(2);
    expect(w!.find('.tag-more').text()).toBe('+8');
  });

  it('entrer dans le champ pour le modifier déplie tout', async () => {
    await monter(2);
    await w!.find('input.search-input').trigger('focus');
    await flushPromises();
    expect(shownTags()).toHaveLength(10);
  });
});
