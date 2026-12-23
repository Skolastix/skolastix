/**
 * Sélecteur de couleur (audit RGAA § 3.8) : bouton nommé par la couleur, grille parcourue aux
 * flèches (tabindex itinérant), Entrée qui choisit, saisie hexadécimale contrôlée.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils';
import ColorSwatchPicker from './ColorSwatchPicker.vue';
import { RECORD_COLOR_PALETTE, DEFAULT_RECORD_COLOR, colorName, contrastRatio, readableTextOn, recordColorNames } from '../utils/recordColors';

let wrapper: VueWrapper | null = null;

function monter(props: Record<string, unknown> = { modelValue: '#1D4ED8' }) {
  wrapper = mount(ColorSwatchPicker, { props: props as { modelValue: string }, attachTo: document.body });
  return wrapper;
}

const trigger = () => wrapper!.find('button.swatch-trigger').element as HTMLButtonElement;
const swatches = () => Array.from(document.body.querySelectorAll<HTMLButtonElement>('.swatch-btn'));
const press = (target: Element, key: string) =>
  target.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }));

describe('recordColors', () => {
  it('nomme chaque teinte de la palette, sans doublon', () => {
    const names = recordColorNames();
    expect(RECORD_COLOR_PALETTE.every((color) => names[color])).toBe(true);
    expect(new Set(Object.values(names)).size).toBe(RECORD_COLOR_PALETTE.length);
    expect(colorName('#1d4ed8')).toBe('Bleu');
    expect(colorName('#123456')).toBe('Personnalisée (#123456)');
    expect(colorName('')).toBe('');
  });

  it('palette de 12 teintes, chacune lisible sous un texte blanc ou noir (≥ 4,5:1)', () => {
    expect(RECORD_COLOR_PALETTE).toHaveLength(12);
    expect(RECORD_COLOR_PALETTE).toContain(DEFAULT_RECORD_COLOR);
    for (const color of RECORD_COLOR_PALETTE) {
      expect(contrastRatio(color, readableTextOn(color))).toBeGreaterThanOrEqual(4.5);
    }
    expect(readableTextOn('#FDE68A')).toBe('#000000');
  });
});

describe('ColorSwatchPicker', () => {
  afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
  });

  it('est un bouton nommé par la couleur choisie', () => {
    monter();
    expect(trigger().getAttribute('aria-haspopup')).toBe('dialog');
    expect(trigger().getAttribute('aria-expanded')).toBe('false');
    expect(trigger().getAttribute('aria-label')).toBe('Couleur : Bleu');
    expect(trigger().textContent).toContain('Bleu');
  });

  it('annonce « Aucune couleur » sans valeur, et ne s\'ouvre pas désactivé', async () => {
    monter({ modelValue: '', disabled: true });
    expect(trigger().getAttribute('aria-label')).toBe('Aucune couleur');
    expect(trigger().disabled).toBe(true);
    await wrapper!.find('button.swatch-trigger').trigger('click');
    expect(document.body.querySelector('[role="dialog"]')).toBeNull();
  });

  it('porte le focus sur la pastille choisie, se parcourt aux flèches et choisit avec Entrée', async () => {
    monter();
    await wrapper!.find('button.swatch-trigger').trigger('click');
    await flushPromises();
    const blue = RECORD_COLOR_PALETTE.indexOf('#1D4ED8');
    expect(document.activeElement).toBe(swatches()[blue]);
    expect(swatches()[blue].getAttribute('aria-pressed')).toBe('true');
    expect(swatches()[blue].getAttribute('aria-label')).toBe('Bleu');
    expect(swatches().filter((s) => s.tabIndex === 0)).toHaveLength(1);

    press(document.activeElement!, 'ArrowRight');
    await flushPromises();
    expect(document.activeElement).toBe(swatches()[blue + 1]);
    press(document.activeElement!, 'ArrowDown');
    await flushPromises();
    expect(document.activeElement).toBe(swatches()[blue + 1 + 4]);
    expect(swatches()[blue + 1 + 4].tabIndex).toBe(0);
    press(document.activeElement!, 'ArrowUp');
    press(document.activeElement!, 'ArrowLeft');
    await flushPromises();
    expect(document.activeElement).toBe(swatches()[blue]);
    press(document.activeElement!, 'Home');
    await flushPromises();
    expect(document.activeElement).toBe(swatches()[0]);
    press(document.activeElement!, 'End');
    await flushPromises();
    expect(document.activeElement).toBe(swatches()[RECORD_COLOR_PALETTE.length - 1]);

    // Entrée sur un <button> déclenche son clic natif.
    (document.activeElement as HTMLButtonElement).click();
    await flushPromises();
    const last = RECORD_COLOR_PALETTE[RECORD_COLOR_PALETTE.length - 1];
    expect(wrapper!.emitted('change')![0]).toEqual([last]);
    expect(document.body.querySelector('[role="dialog"]')).toBeNull();
    expect(document.activeElement).toBe(trigger());
  });

  it('Échap referme et rend le focus au bouton', async () => {
    monter();
    await wrapper!.find('button.swatch-trigger').trigger('click');
    await flushPromises();
    press(document.activeElement!, 'Escape');
    await flushPromises();
    expect(document.body.querySelector('[role="dialog"]')).toBeNull();
    expect(document.activeElement).toBe(trigger());
  });

  it("n'émet pas un code hexadécimal invalide et signale l'erreur", async () => {
    monter();
    await wrapper!.find('button.swatch-trigger').trigger('click');
    await flushPromises();
    const input = document.body.querySelector<HTMLInputElement>('.hex-input')!;
    const label = document.body.querySelector<HTMLLabelElement>(`label[for="${input.id}"]`)!;
    expect(label.textContent).toBe('Code hexadécimal');

    input.value = '12345G';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new Event('change'));
    await flushPromises();
    expect(wrapper!.emitted('change')).toBeUndefined();
    expect(input.getAttribute('aria-invalid')).toBe('true');
    const error = document.getElementById(input.getAttribute('aria-describedby')!)!;
    expect(error.textContent).toContain('Code invalide');

    input.value = 'a1b2c3';
    input.dispatchEvent(new Event('input'));
    press(input, 'Enter');
    await flushPromises();
    expect(wrapper!.emitted('change')![0]).toEqual(['#A1B2C3']);
  });
});
