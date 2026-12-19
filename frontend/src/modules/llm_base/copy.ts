// Copie d'une réponse de l'assistant, pour la coller dans un courriel, un compte rendu ou un tableur.
// Deux formes, posées ensemble dans le presse-papiers : du texte brut (tableaux en colonnes séparées
// par des tabulations, qu'un tableur range en cellules) et du HTML (paragraphes, listes et vrais
// tableaux pour un traitement de texte ou une messagerie). Les liens deviennent leur libellé : une
// adresse klepsydrix: ne veut rien dire hors de l'application. Le HTML est produit depuis l'analyse
// du Markdown (markdown.ts), tout texte échappé : jamais le texte du modèle tel quel.
import { parseMarkdown, type Block, type Inline } from './markdown';

function inlineText(inlines: Inline[]): string {
  return inlines.map((inline) => {
    switch (inline.kind) {
      case 'text':
      case 'code':
        return inline.text;
      case 'strong':
      case 'em':
        return inlineText(inline.children);
      case 'link':
        return inline.label;
    }
  }).join('');
}

const escapeHtml = (value: string) => value
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

function inlineHtml(inlines: Inline[]): string {
  return inlines.map((inline) => {
    switch (inline.kind) {
      case 'text':
        return escapeHtml(inline.text);
      case 'code':
        return `<code>${escapeHtml(inline.text)}</code>`;
      case 'strong':
        return `<strong>${inlineHtml(inline.children)}</strong>`;
      case 'em':
        return `<em>${inlineHtml(inline.children)}</em>`;
      case 'link':
        return escapeHtml(inline.label);
    }
  }).join('');
}

function blockText(block: Block): string {
  switch (block.kind) {
    case 'paragraph':
    case 'heading':
      return inlineText(block.inlines);
    case 'list':
      return block.items.map((item, i) => `${block.ordered ? `${i + 1}.` : '-'} ${inlineText(item)}`).join('\n');
    case 'table':
      return [block.header, ...block.rows].map((row) => row.map((cell) => inlineText(cell).replace(/\t/g, ' ')).join('\t')).join('\n');
    case 'code':
      return block.text;
  }
}

const CELL = 'border:1px solid #ccc;padding:2px 6px';

function blockHtml(block: Block): string {
  switch (block.kind) {
    case 'paragraph':
      return `<p>${inlineHtml(block.inlines)}</p>`;
    case 'heading':
      return `<p><strong>${inlineHtml(block.inlines)}</strong></p>`;
    case 'list': {
      const tag = block.ordered ? 'ol' : 'ul';
      return `<${tag}>${block.items.map((item) => `<li>${inlineHtml(item)}</li>`).join('')}</${tag}>`;
    }
    case 'table':
      return `<table style="border-collapse:collapse"><thead><tr>${block.header.map((cell) => `<th style="${CELL}">${inlineHtml(cell)}</th>`).join('')}</tr></thead>`
        + `<tbody>${block.rows.map((row) => `<tr>${row.map((cell) => `<td style="${CELL}">${inlineHtml(cell)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
    case 'code':
      return `<pre>${escapeHtml(block.text)}</pre>`;
  }
}

/** Une réponse en texte brut et en HTML, prête pour le presse-papiers. */
export function answerForClipboard(markdown: string): { text: string; html: string } {
  const blocks = parseMarkdown(markdown);
  return {
    text: blocks.map(blockText).join('\n\n'),
    html: blocks.map(blockHtml).join(''),
  };
}

/**
 * Repli quand l'API du presse-papiers est absente ou refusée (contexte non sécurisé, navigateur
 * intégré, permission retirée) : le HTML, produit ci-dessus et donc sûr, est posé dans un élément hors
 * écran, sélectionné, puis copié par la commande « copier » du navigateur — même rendu au collage.
 */
function copyWithSelection(text: string, html: string): boolean {
  const holder = document.createElement('div');
  holder.setAttribute('aria-hidden', 'true');
  holder.style.cssText = 'position:fixed;left:-9999px;top:0;white-space:pre-wrap;';
  if (html) holder.innerHTML = html;
  else holder.textContent = text;
  document.body.appendChild(holder);
  const selection = window.getSelection();
  const previous = selection && selection.rangeCount ? selection.getRangeAt(0) : null;
  try {
    const range = document.createRange();
    range.selectNodeContents(holder);
    selection?.removeAllRanges();
    selection?.addRange(range);
    return document.execCommand('copy');
  } catch {
    return false;
  } finally {
    selection?.removeAllRanges();
    if (previous) selection?.addRange(previous);
    holder.remove();
  }
}

/** Copie une réponse (texte brut et HTML) ; lève une erreur si le navigateur refuse toute copie. */
export async function copyAnswer(markdown: string): Promise<void> {
  const { text, html } = answerForClipboard(markdown);
  const clipboard = navigator.clipboard;
  if (clipboard && typeof ClipboardItem !== 'undefined' && clipboard.write) {
    try {
      await clipboard.write([new ClipboardItem({
        'text/plain': new Blob([text], { type: 'text/plain' }),
        'text/html': new Blob([html], { type: 'text/html' }),
      })]);
      return;
    } catch {
      // Refus (permission, HTML non accepté) : replis ci-dessous.
    }
  }
  if (clipboard?.writeText) {
    try {
      await clipboard.writeText(text);
      return;
    } catch {
      // Refus : copie par sélection ci-dessous.
    }
  }
  if (!copyWithSelection(text, html)) throw new Error('clipboard');
}
