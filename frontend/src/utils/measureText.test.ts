/**
 * Mesure des colonnes de liste (utils/measureText.ts) : la police vient du jeton `--font-sans` de
 * l'interface, plus d'un nom figé dans le code (audit d'architecture, SEC-5 point 4).
 */
import { describe, it, expect, afterEach } from 'vitest';
import { FALLBACK_FONT_STACK, uiFontStack } from './measureText';

afterEach(() => {
  document.documentElement.style.removeProperty('--font-sans');
});

describe('uiFontStack', () => {
  it('lit la pile de polices du jeton --font-sans', () => {
    document.documentElement.style.setProperty('--font-sans', "'Inter', system-ui, sans-serif");
    expect(uiFontStack()).toBe("'Inter', system-ui, sans-serif");
  });

  it('retombe sur Inter sans feuille de style', () => {
    expect(uiFontStack()).toBe(FALLBACK_FONT_STACK);
    expect(uiFontStack(null)).toBe(FALLBACK_FONT_STACK);
    expect(FALLBACK_FONT_STACK.startsWith("'Inter'")).toBe(true);
  });

  it("ne nomme plus l'ancienne police Outfit", () => {
    expect(FALLBACK_FONT_STACK).not.toContain('Outfit');
  });
});
