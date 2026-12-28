/**
 * Icônes `data-icon` d'un champ html produit par le serveur (utils/htmlIcons.ts) : l'interface pose
 * l'icône du jeu commun, le serveur n'écrit que son nom.
 */
import { describe, it, expect } from 'vitest';
import { decorateHtmlIcons } from './htmlIcons';
import { ICONS } from '../components/icons';

describe('decorateHtmlIcons', () => {
  it("pose en tête de l'élément l'icône du jeu commun, décorative", () => {
    const html = decorateHtmlIcons('<div><p data-icon="utensils">Demi-pension</p><p>Sans icône</p></div>');
    const root = document.createElement('div');
    root.innerHTML = html;
    const [withIcon, without] = Array.from(root.querySelectorAll('p'));
    const svg = withIcon.firstElementChild as SVGElement;
    expect(svg.tagName.toLowerCase()).toBe('svg');
    expect(svg.getAttribute('aria-hidden')).toBe('true');
    expect(svg.classList.contains('form-html-icon')).toBe(true);
    // Même dessin que BaseIcon : les tracés de icons.ts (sérialisés par le DOM, d'où la comparaison
    // des attributs `d` plutôt que du texte).
    const expected = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    expected.innerHTML = ICONS.utensils;
    const dOf = (el: Element) => Array.from(el.querySelectorAll('path')).map((p) => p.getAttribute('d'));
    expect(dOf(svg)).toEqual(dOf(expected));
    expect(withIcon.textContent).toBe('Demi-pension');
    expect(without.querySelector('svg')).toBeNull();
  });

  it('reconnaît les alias du jeu et ignore un nom inconnu', () => {
    expect(decorateHtmlIcons('<p data-icon="book">x</p>')).toContain('M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z');
    expect(decorateHtmlIcons('<p data-icon="inconnue">x</p>')).not.toContain('<svg');
  });

  it('laisse intact un HTML sans data-icon', () => {
    const html = '<p>Texte <a href="/x">lien</a></p>';
    expect(decorateHtmlIcons(html)).toBe(html);
  });
});
