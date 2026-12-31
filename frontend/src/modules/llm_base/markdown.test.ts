import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { h } from 'vue';
import { parseInline, parseMarkdown, type Block } from './markdown';
import ChatMarkdown from './ChatMarkdown';

describe('Markdown restreint de l\'assistant', () => {
  it('reconnaît gras, italique, code et liens', () => {
    expect(parseInline('Le **cours** de *maths* en `6eB` : [ouvrir](skolastix:courses_list)')).toEqual([
      { kind: 'text', text: 'Le ' },
      { kind: 'strong', children: [{ kind: 'text', text: 'cours' }] },
      { kind: 'text', text: ' de ' },
      { kind: 'em', children: [{ kind: 'text', text: 'maths' }] },
      { kind: 'text', text: ' en ' },
      { kind: 'code', text: '6eB' },
      { kind: 'text', text: ' : ' },
      { kind: 'link', label: 'ouvrir', href: 'skolastix:courses_list' },
    ]);
  });

  it('accepte des espaces dans le domaine JSON d\'une adresse interne', () => {
    expect(parseInline('[Cours](skolastix:courses_list_tab?domain=[["status", "=", "UNPLACED"]])')).toEqual([
      { kind: 'link', label: 'Cours', href: 'skolastix:courses_list_tab?domain=[["status", "=", "UNPLACED"]]' },
    ]);
  });

  it('ne prend pas un nom avec soulignés pour de l\'italique', () => {
    expect(parseInline('le champ timeslot_id_ref reste tel quel')).toEqual([{ kind: 'text', text: 'le champ timeslot_id_ref reste tel quel' }]);
  });

  it('découpe titres, listes, tableaux et code', () => {
    const blocks = parseMarkdown('# Bilan\n\n- un\n- deux\n\n1. a\n2. b\n\n| Classe | Heures |\n|---|---:|\n| 6eA | 26 |\n\n```\ncode\n```\nfin');
    expect(blocks.map((b) => b.kind)).toEqual(['heading', 'list', 'list', 'table', 'code', 'paragraph']);
    const table = blocks[3] as Extract<Block, { kind: 'table' }>;
    expect(table.rows).toHaveLength(1);
    expect(table.rows[0][1]).toEqual([{ kind: 'text', text: '26' }]);
  });

  it('n\'interprète jamais le HTML du modèle', () => {
    const wrapper = mount({ render: () => h(ChatMarkdown, { text: '<img src=x onerror="alert(1)"> **gras**' }) });
    expect(wrapper.find('img').exists()).toBe(false);
    expect(wrapper.text()).toContain('<img src=x onerror="alert(1)">');
    expect(wrapper.find('strong').text()).toBe('gras');
  });

  it('un lien non reconnu reste du texte ; un lien reconnu devient une pastille', async () => {
    let opened = '';
    const wrapper = mount({
      render: () => h(ChatMarkdown, {
        text: '[site](https://exemple.org) et [Cours](skolastix:courses_list)',
        resolveLink: (href: string, label: string) => href.startsWith('skolastix:') ? { kind: 'screen' as const, icon: 'list', label, open: () => { opened = href; } } : null,
      }),
    });
    const links = wrapper.findAll('a');
    expect(links).toHaveLength(1);
    expect(wrapper.text()).toContain('site');
    await links[0].trigger('click');
    expect(opened).toBe('skolastix:courses_list');
  });
});
