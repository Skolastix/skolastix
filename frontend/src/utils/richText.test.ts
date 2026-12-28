/**
 * Texte mis en forme côté navigateur (utils/richText.ts) : même jeu de formats, même conversion d'un
 * texte sans balise et même texte brut que le serveur (backend/app/core/richtext.py).
 */
import { describe, it, expect } from 'vitest';
import { normalizeLinkUrl, plainToHtml, richTextToPlain, sanitizeRichText } from './richText';

describe('richText', () => {
  it('convertit un texte sans balise en paragraphes, retours à la ligne gardés', () => {
    expect(plainToHtml('PPS validé.\nSortie\n\nÀ revoir : a < b & c')).toBe('<p>PPS validé.<br>Sortie</p><p>À revoir : a &lt; b &amp; c</p>');
    expect(sanitizeRichText('ligne 1\nligne 2')).toBe('<p>ligne 1<br>ligne 2</p>');
  });

  it('ne garde que le jeu de formats et des liens sûrs', () => {
    const clean = sanitizeRichText('<p style="color:red" onclick="x()">Un <strong>gras</strong> <img src=x onerror="alert(1)"><a href="javascript:alert(1)">mal</a> <a href="https://ent.fr">ok</a></p><script>alert(1)</script>');
    expect(clean).not.toMatch(/style|onclick|img|script|javascript/);
    expect(clean).toContain('<strong>gras</strong>');
    expect(clean).toContain('<a href="https://ent.fr" target="_blank" rel="noopener noreferrer nofollow">ok</a>');
  });

  it('donne le texte brut : listes, liens, paragraphes', () => {
    const value = '<p><strong>PPS</strong> validé</p><ul><li><p>un</p></li><li><p>deux</p></li></ul><ol><li><p>A</p></li><li><p>B</p></li></ol><p>Pièce : <a href="https://ent.fr/x">notif</a></p>';
    expect(richTextToPlain(value)).toBe('PPS validé\n- un\n- deux\n1. A\n2. B\nPièce : notif (https://ent.fr/x)');
    expect(richTextToPlain('a < b')).toBe('a < b');
    expect(richTextToPlain(null)).toBe('');
  });

  it('normalise l\'adresse d\'un lien et refuse les autres protocoles', () => {
    expect(normalizeLinkUrl('ent.fr/pps')).toBe('https://ent.fr/pps');
    expect(normalizeLinkUrl('http://ent.fr')).toBe('http://ent.fr');
    expect(normalizeLinkUrl('vie.scolaire@college.fr')).toBe('mailto:vie.scolaire@college.fr');
    expect(normalizeLinkUrl('javascript:alert(1)')).toBeNull();
    expect(normalizeLinkUrl('  ')).toBeNull();
  });
});
