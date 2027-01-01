// Mesure réelle (canvas) de la largeur d'un texte, pour ajuster automatiquement les colonnes de
// liste (App.vue, buildColumnsConfig). Une estimation par nombre de caractères est beaucoup trop
// imprécise pour une police proportionnelle (accents français compris).
//
// La police de mesure est celle de l'interface, lue dans le jeton `--font-sans` (tokens.css,
// Inter, hébergée avec l'application), jamais recopiée ici : un nom de police figé dans le code
// a déjà dérivé une fois (« Outfit », plus chargée depuis le passage à Inter — audit
// d'architecture, SEC-5 point 4), et le navigateur mesurait alors avec une police de remplacement.

/** Pile de polices de repli si le jeton est introuvable (tests, document sans feuille de style). */
export const FALLBACK_FONT_STACK = "'Inter', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";

/** Pile de polices de l'interface, lue dans `--font-sans` sur la racine du document. */
export function uiFontStack(root: Element | null = typeof document !== 'undefined' ? document.documentElement : null): string {
  if (!root || typeof getComputedStyle === 'undefined') return FALLBACK_FONT_STACK;
  const value = getComputedStyle(root).getPropertyValue('--font-sans').trim();
  return value || FALLBACK_FONT_STACK;
}

let measureCtx: CanvasRenderingContext2D | null = null;
let measureFont: string | null = null;

/** Largeur en pixels de `text` dans la police de l'interface, à `sizePx` (13 px : `.body-td`). */
export function measureTextWidth(text: string, sizePx = 13): number {
  if (!measureCtx && typeof document !== 'undefined') {
    measureCtx = document.createElement('canvas').getContext('2d');
  }
  if (!measureCtx) return text.length * 7; // repli si canvas indisponible
  // Pile lue une seule fois : le jeton ne change pas en cours de session (thème sombre compris).
  if (measureFont === null) measureFont = uiFontStack();
  measureCtx.font = `${sizePx}px ${measureFont}`;
  return measureCtx.measureText(text).width;
}
