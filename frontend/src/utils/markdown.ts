// Aide en Markdown réduit (audit d'architecture GEN-6 point 4, architecture.md § 15.AW) :
// le texte `help` d'un champ ou d'une colonne (ui.json, dict `info` du modèle) devient un fragment
// HTML pour les bulles d'aide (BaseTooltip) et l'aide en clair d'une case en ligne de la fiche.
// Une seule fonction pour la fiche (GenericForm) et l'en-tête de liste (GenericList), qui en avaient
// chacune une copie.
//
// Jeu reconnu : **gras**, *italique*, `code`, listes à puces (« - » ou « * » en début de ligne), et
// un retour à la ligne pour chaque saut de ligne. Tout le reste est du texte : le HTML de la source
// est ÉCHAPPÉ avant toute transformation (le résultat est injecté par innerHTML / v-html), seules
// les balises produites ici en sortent.
//
// Pas le Markdown de l'assistant IA (modules/llm_base/markdown.ts), qui reconnaît titres, liens et
// tableaux pour des réponses longues : ici, des aides de quelques lignes écrites par le projet.

const cache = new Map<string, string>();

function escapeHtml(text: string): string {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

/** Markdown réduit → HTML sûr (texte échappé). Résultat mis en cache : les aides se répètent. */
export function renderMarkdown(md: string | null | undefined): string {
  if (!md) return '';
  const cached = cache.get(md);
  if (cached !== undefined) return cached;

  let html = escapeHtml(md.replace(/\r\n/g, '\n').replace(/\r/g, '\n'));
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/\*([^*]+)\*/g, '<em>$1</em>');
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');

  // Listes et retours à la ligne.
  const lines = html.split('\n');
  const out: string[] = [];
  let inList = false;
  lines.forEach((line, index) => {
    const trimmed = line.trim();
    if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
      const item = `<li>${trimmed.substring(2)}</li>`;
      out.push(inList ? item : `<ul>${item}`);
      inList = true;
      return;
    }
    if (inList) {
      out.push('</ul>');
      inList = false;
    }
    out.push(trimmed + (index < lines.length - 1 && trimmed ? '<br/>' : ''));
  });
  if (inList) out.push('</ul>');

  const result = out.join('\n');
  cache.set(md, result);
  return result;
}
