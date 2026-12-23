// Rendu d'une réponse de l'assistant (voir markdown.ts) en nœuds Vue, sans jamais passer par du
// HTML. Un lien n'est cliquable que si `resolveLink` le reconnaît (écran de l'application, rapport) ;
// sinon son libellé s'affiche en texte simple (spec §6.F).
import { defineComponent, h, type PropType, type VNode } from 'vue';
import BaseIcon from '../../components/BaseIcon.vue';
import { parseMarkdown, type Block, type Inline } from './markdown';

/** Lien reconnu : un écran de l'application, ou un rapport à télécharger (par l'API, qui exige
 *  l'en-tête de la base : jamais un simple lien vers l'adresse du rapport). */
export interface ResolvedLink {
  kind: 'screen' | 'download';
  /** Icône de la cible (BaseIcon) : liste, grille, fiche, tableau croisé, téléchargement. */
  icon: string;
  label: string;
  open: () => void;
}

function renderInlines(inlines: Inline[], resolveLink: (href: string, label: string) => ResolvedLink | null): (VNode | string)[] {
  return inlines.map((inline) => {
    switch (inline.kind) {
      case 'text':
        return inline.text;
      case 'strong':
        return h('strong', renderInlines(inline.children, resolveLink));
      case 'em':
        return h('em', renderInlines(inline.children, resolveLink));
      case 'code':
        return h('code', inline.text);
      case 'link': {
        const link = resolveLink(inline.href, inline.label);
        if (!link) return inline.label;
        return h('a', {
          class: 'assistant-chip',
          href: '#',
          onClick: (event: MouseEvent) => { event.preventDefault(); link.open(); },
        }, [h(BaseIcon, { name: link.icon, 'aria-hidden': 'true' }), link.label]);
      }
    }
  });
}

function renderBlock(block: Block, resolveLink: (href: string, label: string) => ResolvedLink | null): VNode {
  switch (block.kind) {
    case 'paragraph':
      return h('p', renderInlines(block.inlines, resolveLink));
    case 'heading':
      return h(`h${Math.min(6, block.level + 3)}`, renderInlines(block.inlines, resolveLink));
    case 'list':
      return h(block.ordered ? 'ol' : 'ul', block.items.map((item) => h('li', renderInlines(item, resolveLink))));
    case 'code':
      return h('pre', [h('code', block.text)]);
    case 'table':
      return h('div', { class: 'assistant-table-wrapper' }, [h('table', [
        h('thead', [h('tr', block.header.map((cell) => h('th', renderInlines(cell, resolveLink))))]),
        h('tbody', block.rows.map((row) => h('tr', row.map((cell) => h('td', renderInlines(cell, resolveLink)))))),
      ])]);
  }
}

export default defineComponent({
  name: 'ChatMarkdown',
  props: {
    text: { type: String, required: true },
    resolveLink: { type: Function as PropType<(href: string, label: string) => ResolvedLink | null>, default: () => null },
  },
  setup(props) {
    return () => h('div', { class: 'assistant-markdown' }, parseMarkdown(props.text).map((block) => renderBlock(block, props.resolveLink)));
  },
});
