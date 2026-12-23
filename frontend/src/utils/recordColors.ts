/**
 * Couleurs DONNÉES (et non couleurs d'interface) : valeurs qu'un utilisateur choisit pour un
 * enregistrement (classe, groupe, matière…) et que l'application stocke en base, puis affiche
 * telles quelles (cartes de cours, pastilles). Elles ne suivent donc pas le thème et vivent ici,
 * hors des jetons de design (assets/tokens.css) — designTokens.test.ts autorise ce seul fichier.
 */
import { $gettext } from '../i18n';

/**
 * Palette de ColorSwatchPicker (audit § 3.8) : 12 teintes accordées à la charte (accent
 * « sarcelle »), quatre par ligne, toutes assez foncées pour qu'un texte blanc y reste lisible
 * (contraste ≥ 4,5:1, vérifié par ColorSwatchPicker.test.ts) — elles servent de fond aux cartes de
 * cours et aux étiquettes. Une couleur déjà enregistrée hors de cette palette reste affichée
 * telle quelle (« Personnalisée »).
 */
export const RECORD_COLOR_PALETTE: readonly string[] = [
  '#0F766E', '#0E7490', '#1D4ED8', '#4338CA',
  '#7E22CE', '#BE185D', '#B91C1C', '#C2410C',
  '#B45309', '#4D7C0F', '#15803D', '#4B5563',
];

/** Couleur proposée par défaut pour un enregistrement qui n'en a pas encore (dans la palette). */
export const DEFAULT_RECORD_COLOR = '#1D4ED8';

/**
 * Noms français des teintes de la palette (RGAA 1.1 et 3.1 : une pastille ne se désigne pas par
 * sa seule couleur). Courts et distincts deux à deux : le lecteur d'écran les annonce sur chaque
 * pastille, et le bouton de ColorSwatchPicker affiche celui de la couleur choisie (« Bleu »).
 *
 * Une fonction plutôt qu'une constante : `$gettext` doit s'exécuter APRÈS le chargement du
 * catalogue de la langue (main.ts), alors que ce module est importé avant.
 */
export function recordColorNames(): Record<string, string> {
  return {
    '#0F766E': $gettext('Sarcelle'),
    '#0E7490': $gettext('Cyan'),
    '#1D4ED8': $gettext('Bleu'),
    '#4338CA': $gettext('Indigo'),
    '#7E22CE': $gettext('Violet'),
    '#BE185D': $gettext('Rose'),
    '#B91C1C': $gettext('Rouge'),
    '#C2410C': $gettext('Orange'),
    '#B45309': $gettext('Ambre'),
    '#4D7C0F': $gettext('Olive'),
    '#15803D': $gettext('Vert'),
    '#4B5563': $gettext('Gris'),
  };
}

/** Luminance relative WCAG d'une couleur « #RRGGBB ». */
export function relativeLuminance(hex: string): number {
  const code = hex.replace(/^#/, '');
  const [r, g, b] = [0, 2, 4].map((i) => {
    const c = parseInt(code.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Rapport de contraste WCAG entre deux couleurs. */
export function contrastRatio(a: string, b: string): number {
  const [hi, lo] = [relativeLuminance(a), relativeLuminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

/** Texte lisible (blanc ou noir) sur un fond de couleur donnée — étiquettes, pastilles. */
export function readableTextOn(hex: string): '#FFFFFF' | '#000000' {
  return contrastRatio(hex, '#FFFFFF') >= contrastRatio(hex, '#000000') ? '#FFFFFF' : '#000000';
}

/** Code hexadécimal valide, avec ou sans « # » (saisie libre de ColorSwatchPicker). */
export const HEX_COLOR_PATTERN = /^#?[0-9a-f]{6}$/i;

/** Forme canonique d'un code saisi : « #RRGGBB » en majuscules (celle de la palette). */
export function normalizeHexColor(value: string): string {
  const hex = value.trim().replace(/^#/, '').toUpperCase();
  return `#${hex}`;
}

/**
 * Nom d'une couleur : celui de la palette, sinon « Personnalisée (#RRGGBB) » (couleur saisie à la
 * main ou enregistrée avant la palette actuelle), sans distinction de casse. Chaîne vide pour
 * « aucune couleur ».
 */
export function colorName(hex: string | null | undefined): string {
  if (!hex) return '';
  const code = hex.trim().toUpperCase();
  return recordColorNames()[code] ?? $gettext('Personnalisée (%{code})', { code });
}
