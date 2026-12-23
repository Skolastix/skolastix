// Markdown restreint des réponses de l'assistant (voir specs/archive/reflexion_integration_llm.md §6.J) :
// analysé en blocs et en morceaux de texte, puis rendu en nœuds Vue (ChatMarkdown.ts) — jamais par
// innerHTML. Le texte du modèle ne peut donc jamais devenir du HTML actif ; seuls les liens que
// l'appelant valide deviennent cliquables.
//
// Pris en charge : paragraphes, titres (# à ###), listes à puces et numérotées, tableaux, blocs de
// code, et en ligne : **gras**, *italique* ou _italique_, `code`, [libellé](adresse).

export type Inline =
  | { kind: 'text'; text: string }
  | { kind: 'strong'; children: Inline[] }
  | { kind: 'em'; children: Inline[] }
  | { kind: 'code'; text: string }
  | { kind: 'link'; label: string; href: string };

export type Block =
  | { kind: 'paragraph'; inlines: Inline[] }
  | { kind: 'heading'; level: number; inlines: Inline[] }
  | { kind: 'list'; ordered: boolean; items: Inline[][] }
  | { kind: 'table'; header: Inline[][]; rows: Inline[][][] }
  | { kind: 'code'; text: string };

// Adresse d'un lien : sans espace en général ; une adresse interne (skolastix:…) peut en contenir,
// dans le domaine JSON qu'elle transporte (« [["status", "=", "UNPLACED"]] »).
const LINK = /\[([^\]\n]+)\]\((skolastix(?:-report)?:[^)\n]+|[^)\s]+)\)/;

export function parseInline(text: string): Inline[] {
  const out: Inline[] = [];
  let rest = text;
  const pushText = (value: string) => {
    if (!value) return;
    const last = out[out.length - 1];
    if (last && last.kind === 'text') last.text += value;
    else out.push({ kind: 'text', text: value });
  };
  while (rest.length > 0) {
    const candidates: { index: number; length: number; node: Inline }[] = [];
    const code = /`([^`\n]+)`/.exec(rest);
    if (code) candidates.push({ index: code.index, length: code[0].length, node: { kind: 'code', text: code[1] } });
    const link = LINK.exec(rest);
    if (link) candidates.push({ index: link.index, length: link[0].length, node: { kind: 'link', label: link[1], href: link[2] } });
    const strong = /\*\*([^*\n]+?)\*\*/.exec(rest);
    if (strong) candidates.push({ index: strong.index, length: strong[0].length, node: { kind: 'strong', children: parseInline(strong[1]) } });
    const em = /(?:^|[^\w*])(\*([^*\n]+?)\*|_([^_\n]+?)_)(?![\w*])/.exec(rest);
    if (em) {
      const offset = em[0].length - em[1].length;
      candidates.push({ index: em.index + offset, length: em[1].length, node: { kind: 'em', children: parseInline(em[2] ?? em[3]) } });
    }
    if (candidates.length === 0) {
      pushText(rest);
      break;
    }
    candidates.sort((a, b) => a.index - b.index || b.length - a.length);
    const first = candidates[0];
    pushText(rest.slice(0, first.index));
    out.push(first.node);
    rest = rest.slice(first.index + first.length);
  }
  return out;
}

function splitRow(line: string): string[] {
  let row = line.trim();
  if (row.startsWith('|')) row = row.slice(1);
  if (row.endsWith('|')) row = row.slice(0, -1);
  return row.split('|').map((cell) => cell.trim());
}

const TABLE_SEPARATOR = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

export function parseMarkdown(source: string): Block[] {
  const lines = (source || '').replace(/\r\n?/g, '\n').split('\n');
  const blocks: Block[] = [];
  let paragraph: string[] = [];
  const flush = () => {
    if (paragraph.length) blocks.push({ kind: 'paragraph', inlines: parseInline(paragraph.join(' ')) });
    paragraph = [];
  };
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (/^\s*```/.test(line)) {
      flush();
      const code: string[] = [];
      i += 1;
      while (i < lines.length && !/^\s*```/.test(lines[i])) code.push(lines[i++]);
      blocks.push({ kind: 'code', text: code.join('\n') });
      i += 1;
      continue;
    }
    if (!line.trim()) {
      flush();
      i += 1;
      continue;
    }
    const heading = /^(#{1,3})\s+(.*)$/.exec(line);
    if (heading) {
      flush();
      blocks.push({ kind: 'heading', level: heading[1].length, inlines: parseInline(heading[2]) });
      i += 1;
      continue;
    }
    if (line.includes('|') && i + 1 < lines.length && TABLE_SEPARATOR.test(lines[i + 1])) {
      flush();
      const header = splitRow(line).map(parseInline);
      const rows: Inline[][][] = [];
      i += 2;
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) rows.push(splitRow(lines[i++]).map(parseInline));
      blocks.push({ kind: 'table', header, rows });
      continue;
    }
    const bullet = /^\s*([-*+]|\d+[.)])\s+(.*)$/.exec(line);
    if (bullet) {
      flush();
      const ordered = /\d/.test(bullet[1]);
      const items: Inline[][] = [];
      while (i < lines.length) {
        const item = /^\s*([-*+]|\d+[.)])\s+(.*)$/.exec(lines[i]);
        if (!item || /\d/.test(item[1]) !== ordered) break;
        items.push(parseInline(item[2]));
        i += 1;
      }
      blocks.push({ kind: 'list', ordered, items });
      continue;
    }
    paragraph.push(line.trim());
    i += 1;
  }
  flush();
  return blocks;
}
