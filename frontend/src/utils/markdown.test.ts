/**
 * Aide en Markdown réduit (utils/markdown.ts, audit GEN-6 point 4) : une seule fonction pour la fiche
 * et la liste ; le HTML de la source est échappé, seules les balises du jeu en sortent.
 */
import { describe, it, expect } from 'vitest';
import { renderMarkdown } from './markdown';

describe('renderMarkdown', () => {
  it('échappe le HTML de la source : aucune balise ni attribut ne passe', () => {
    const html = renderMarkdown('<img src=x onerror="alert(1)"> <script>alert(2)</script> a & b');
    expect(html).toBe('&lt;img src=x onerror="alert(1)"&gt; &lt;script&gt;alert(2)&lt;/script&gt; a &amp; b');
    // Lu par un navigateur, ce n'est que du texte.
    const host = document.createElement('div');
    host.innerHTML = html;
    expect(host.querySelector('img, script')).toBeNull();
    expect(host.textContent).toBe('<img src=x onerror="alert(1)"> <script>alert(2)</script> a & b');
  });

  it('échappe aussi le HTML glissé dans le gras, l\'italique, le code et les listes', () => {
    const html = renderMarkdown('**<b>x</b>** *<i>y</i>* `<u>z</u>`\n- <em>w</em>');
    expect(html).toBe('<strong>&lt;b&gt;x&lt;/b&gt;</strong> <em>&lt;i&gt;y&lt;/i&gt;</em> <code>&lt;u&gt;z&lt;/u&gt;</code><br/>\n<ul><li>&lt;em&gt;w&lt;/em&gt;</li>\n</ul>');
  });

  it('reconnaît gras, italique, code, listes et retours à la ligne', () => {
    expect(renderMarkdown('Un **gras**, un *italique* et `du code`.')).toBe('Un <strong>gras</strong>, un <em>italique</em> et <code>du code</code>.');
    expect(renderMarkdown('Choix :\n- un\n- deux\nFin')).toBe('Choix :<br/>\n<ul><li>un</li>\n<li>deux</li>\n</ul>\nFin');
    expect(renderMarkdown('a\r\nb')).toBe('a<br/>\nb');
  });

  it('rend une chaîne vide pour une aide absente', () => {
    expect(renderMarkdown(undefined)).toBe('');
    expect(renderMarkdown(null)).toBe('');
    expect(renderMarkdown('')).toBe('');
  });
});
