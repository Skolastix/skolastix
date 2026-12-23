/**
 * Bouton de menu (motif WAI-ARIA « menu button », audit RGAA § 2.2) : ouverture au clavier avec le
 * focus sur une entrée, parcours aux flèches, Échap qui referme et rend le focus au bouton.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import DropdownMenuButton, { type DropdownMenuItem } from './DropdownMenuButton.vue';

const items: DropdownMenuItem[] = [
  { id: 'a', label: 'Dupliquer' },
  { id: 'b', label: 'Archiver', disabled: true },
  { id: 'c', label: 'Bulletin', section: 'Imprimer' },
  { id: 'd', label: 'Supprimer', danger: true, separated: true },
];

let wrapper: VueWrapper | null = null;

function monter() {
  wrapper = mount(DropdownMenuButton, { props: { items }, slots: { default: 'Actions' }, attachTo: document.body });
  return wrapper;
}

const trigger = () => wrapper!.find('button').element as HTMLButtonElement;
const menu = () => document.body.querySelector<HTMLElement>('[role="menu"]');
const focusedLabel = () => (document.activeElement as HTMLElement | null)?.textContent?.trim();

function press(target: Element, key: string) {
  target.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }));
}

describe('DropdownMenuButton', () => {
  afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
  });

  it('annonce le menu et porte le focus sur la première entrée à l\'ouverture', async () => {
    monter();
    expect(trigger().getAttribute('aria-haspopup')).toBe('menu');
    expect(trigger().getAttribute('aria-expanded')).toBe('false');

    await wrapper!.find('button').trigger('click');
    await flushPromises();

    expect(trigger().getAttribute('aria-expanded')).toBe('true');
    expect(trigger().getAttribute('aria-controls')).toBe(menu()!.id);
    expect(focusedLabel()).toBe('Dupliquer');
    const entries = menu()!.querySelectorAll('[role="menuitem"]');
    expect(entries).toHaveLength(4);
    entries.forEach((entry) => expect(entry.getAttribute('tabindex')).toBe('-1'));
    // Section nommée par son intitulé, séparateur explicite.
    const group = menu()!.querySelector('[role="group"]')!;
    expect(document.getElementById(group.getAttribute('aria-labelledby')!)!.textContent).toBe('Imprimer');
    expect(menu()!.querySelector('[role="separator"]')).not.toBeNull();
  });

  it('parcourt les entrées actives aux flèches, saute les désactivées et boucle', async () => {
    monter();
    press(trigger(), 'ArrowDown');
    await flushPromises();
    expect(focusedLabel()).toBe('Dupliquer');

    press(document.activeElement!, 'ArrowDown');
    expect(focusedLabel()).toBe('Bulletin'); // « Archiver » est désactivé
    press(document.activeElement!, 'ArrowDown');
    expect(focusedLabel()).toBe('Supprimer');
    press(document.activeElement!, 'ArrowDown');
    expect(focusedLabel()).toBe('Dupliquer');
    press(document.activeElement!, 'End');
    expect(focusedLabel()).toBe('Supprimer');
    press(document.activeElement!, 'Home');
    expect(focusedLabel()).toBe('Dupliquer');
  });

  it('Flèche haut ouvre sur la dernière entrée', async () => {
    monter();
    press(trigger(), 'ArrowUp');
    await flushPromises();
    expect(focusedLabel()).toBe('Supprimer');
  });

  it('Échap referme le menu et rend le focus au bouton', async () => {
    monter();
    press(trigger(), 'ArrowDown');
    await flushPromises();
    press(document.activeElement!, 'Escape');
    await flushPromises();
    expect(menu()).toBeNull();
    expect(document.activeElement).toBe(trigger());
    expect(trigger().getAttribute('aria-expanded')).toBe('false');
  });

  it('choisir une entrée émet `select`, referme et rend le focus au bouton', async () => {
    monter();
    press(trigger(), 'ArrowDown');
    await flushPromises();
    (document.activeElement as HTMLButtonElement).click();
    await flushPromises();
    expect(wrapper!.emitted('select')![0]).toEqual([items[0]]);
    expect(menu()).toBeNull();
    expect(document.activeElement).toBe(trigger());
  });
});
