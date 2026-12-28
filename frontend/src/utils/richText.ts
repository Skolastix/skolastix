// Texte mis en forme côté navigateur (architecture.md « Texte mis en forme », pendant de
// backend/app/core/richtext.py) : même jeu de formats, même conversion d'un texte sans balise, même
// texte brut hors de la fiche. Le serveur nettoie à chaque écriture ; ce nettoyage-ci protège
// l'affichage en lecture seule (défense en profondeur) et prépare le contenu de l'éditeur.
//
// Nettoyage par reconstruction : la valeur est lue dans un document inerte (DOMParser : aucun script
// exécuté, aucune image chargée), puis seuls les éléments et attributs du jeu sont recopiés dans un
// arbre neuf, le texte étant échappé à la sérialisation. Pour un jeu de neuf balises, c'est plus sûr
// et plus simple qu'une bibliothèque de nettoyage générale (pas de dépendance).

/** Jeu de formats (décision du 29 décembre 2026) — identique à ALLOWED_TAGS côté serveur. */
export const RICH_TEXT_TAGS = ['p', 'br', 'strong', 'em', 'u', 'ul', 'ol', 'li', 'a'];
// Éléments retirés avec leur contenu ; les autres éléments hors du jeu (span, div, h1…) sont
// remplacés par leur contenu, comme côté serveur.
const DROPPED_WITH_CONTENT = new Set(['script', 'style', 'template', 'iframe', 'object', 'embed', 'noscript', 'svg', 'math', 'head', 'title', 'textarea', 'select']);
// Gras et italique à l'ancienne (import, collage) : gardés sous leur forme du jeu.
const LEGACY_MARKS: Record<string, string> = { b: 'strong', i: 'em' };
const SAFE_URL = /^(?:https?:|mailto:)/i;
const HTML_HINT = /<\s*\/?\s*(p|br|strong|em|u|ul|ol|li|a|b|i|div|span|h[1-6])\b[^>]*>/i;

/** La valeur contient-elle des balises (sinon c'est un texte, d'avant la conversion ou importé) ? */
export function looksLikeHtml(value: string): boolean {
  return HTML_HINT.test(value);
}

function escapeHtml(text: string): string {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

/** Texte → HTML : un paragraphe par bloc séparé d'une ligne vide, `<br>` pour un retour à la ligne. */
export function plainToHtml(text: string): string {
  return text.replace(/\r\n/g, '\n').trim().split(/\n\s*\n/)
    .filter((block) => block.trim())
    .map((block) => `<p>${block.split('\n').map(escapeHtml).join('<br>')}</p>`)
    .join('');
}

/** HTML du jeu de formats, prêt à afficher : balises et attributs hors du jeu retirés, liens sûrs seulement. */
export function sanitizeRichText(value: string | null | undefined): string {
  if (!value) return '';
  const source = looksLikeHtml(value) ? value : plainToHtml(value);
  const parsed = new DOMParser().parseFromString(source, 'text/html');
  const out = parsed.createElement('div');
  const copy = (from: Node, to: Element) => {
    from.childNodes.forEach((child) => {
      if (child.nodeType === Node.TEXT_NODE) {
        to.appendChild(parsed.createTextNode(child.textContent ?? ''));
        return;
      }
      if (child.nodeType !== Node.ELEMENT_NODE) return; // commentaires, instructions
      const element = child as Element;
      const source = element.tagName.toLowerCase();
      if (DROPPED_WITH_CONTENT.has(source)) return;
      const tag = LEGACY_MARKS[source] ?? source;
      if (!RICH_TEXT_TAGS.includes(tag)) { copy(element, to); return; }
      const clean = parsed.createElement(tag);
      if (tag === 'a') {
        // Liens : seulement https, http et mailto, ouverts dans un nouvel onglet (comme le serveur).
        const href = element.getAttribute('href') || '';
        if (SAFE_URL.test(href.trim())) clean.setAttribute('href', href.trim());
        clean.setAttribute('target', '_blank');
        clean.setAttribute('rel', 'noopener noreferrer nofollow');
      }
      copy(element, clean);
      to.appendChild(clean);
    });
  };
  copy(parsed.body, out);
  return out.innerHTML;
}

/**
 * Texte brut d'une valeur mise en forme (cellule de liste, infobulle, assistant IA) : une ligne par
 * paragraphe, « - » ou « 1. » devant un élément de liste, l'adresse d'un lien entre parenthèses
 * quand elle diffère de son texte. Même règle que html_to_text côté serveur.
 */
export function richTextToPlain(value: string | null | undefined): string {
  if (!value) return '';
  if (!looksLikeHtml(value)) return value;
  const doc = new DOMParser().parseFromString(`<div>${value}</div>`, 'text/html');
  const lines: string[] = [];
  let current = '';
  const flush = () => { if (current.trim()) lines.push(current.replace(/\s+$/, '')); current = ''; };
  const walk = (node: Node, lists: { ordered: boolean; rank: number }[]) => {
    if (node.nodeType === Node.TEXT_NODE) { current += node.textContent ?? ''; return; }
    if (!(node instanceof Element)) return;
    const tag = node.tagName.toLowerCase();
    if (tag === 'br') { flush(); return; }
    if (tag === 'ul' || tag === 'ol') {
      flush();
      const nested = [...lists, { ordered: tag === 'ol', rank: 0 }];
      node.childNodes.forEach((child) => walk(child, nested));
      flush();
      return;
    }
    if (tag === 'li') {
      flush();
      const list = lists[lists.length - 1];
      const marker = list?.ordered ? `${++list.rank}. ` : '- ';
      current = '  '.repeat(Math.max(lists.length - 1, 0)) + marker;
      node.childNodes.forEach((child) => {
        // Le paragraphe que l'éditeur met dans un élément de liste n'ouvre pas de ligne.
        if (child instanceof Element && child.tagName.toLowerCase() === 'p') child.childNodes.forEach((c) => walk(c, lists));
        else walk(child, lists);
      });
      flush();
      return;
    }
    if (tag === 'a') {
      const label = node.textContent ?? '';
      const href = node.getAttribute('href') || '';
      current += label;
      if (href && href !== label && !href.endsWith(label)) current += ` (${href.replace(/^mailto:/, '')})`;
      return;
    }
    node.childNodes.forEach((child) => walk(child, lists));
    if (tag === 'p') flush();
  };
  walk(doc.body.firstElementChild!, []);
  flush();
  return lines.join('\n').trim();
}

/** Adresse saisie pour un lien : « ent.fr » devient « https://ent.fr » ; null si elle n'est pas acceptée. */
export function normalizeLinkUrl(input: string): string | null {
  const url = input.trim();
  if (!url) return null;
  if (SAFE_URL.test(url)) return url;
  if (/^[a-z][a-z0-9+.-]*:/i.test(url)) return null; // autre protocole (javascript:, data:, ftp:…)
  if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(url)) return `mailto:${url}`;
  return `https://${url}`;
}
