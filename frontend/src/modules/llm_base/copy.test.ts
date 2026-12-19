import { describe, it, expect } from 'vitest';
import { answerForClipboard } from './copy';

describe('copie d\'une réponse de l\'assistant', () => {
  it('rend les liens par leur libellé et les tableaux en colonnes', () => {
    const { text, html } = answerForClipboard([
      'Il y a **8** classes. [Voir les classes](klepsydrix:divisions_list_tab)',
      '',
      '| Discipline | Besoins |',
      '|---|---:|',
      '| Mathématiques | 6 |',
      '',
      '- un',
      '- deux',
    ].join('\n'));
    expect(text).toBe('Il y a 8 classes. Voir les classes\n\nDiscipline\tBesoins\nMathématiques\t6\n\n- un\n- deux');
    expect(html).toContain('<p>Il y a <strong>8</strong> classes. Voir les classes</p>');
    expect(html).toContain('<th style="border:1px solid #ccc;padding:2px 6px">Discipline</th>');
    expect(html).toContain('<ul><li>un</li><li>deux</li></ul>');
    expect(html).not.toContain('klepsydrix:');
  });

  it('échappe tout HTML venu du modèle', () => {
    const { html } = answerForClipboard('<img src=x onerror=alert(1)> & [lien](https://exemple.org)');
    expect(html).toBe('<p>&lt;img src=x onerror=alert(1)&gt; &amp; lien</p>');
  });
});
