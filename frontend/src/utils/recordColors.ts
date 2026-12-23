/**
 * Couleurs DONNÉES (et non couleurs d'interface) : valeurs qu'un utilisateur choisit pour un
 * enregistrement (classe, groupe, matière…) et que l'application stocke en base, puis affiche
 * telles quelles (cartes de cours, pastilles). Elles ne suivent donc pas le thème et vivent ici,
 * hors des jetons de design (assets/tokens.css) — designTokens.test.ts autorise ce seul fichier.
 */
import { $gettext } from '../i18n';

/** Couleur proposée par défaut pour un enregistrement qui n'en a pas encore. */
export const DEFAULT_RECORD_COLOR = '#3498DB';

/** Palette de ColorSwatchPicker : 30 teintes, six par ligne. */
export const RECORD_COLOR_PALETTE: readonly string[] = [
  '#F87171', '#F97316', '#F59E0B', '#EAB308', '#84CC16', '#22C55E',
  '#10B981', '#14B8A6', '#06B6D4', '#0EA5E9', '#3B82F6', '#6366F1',
  '#8B5CF6', '#A855F7', '#D946EF', '#EC4899', '#F43F5E', '#6B7280',
  '#4F46E5', '#059669', '#DC2626', '#D97706', '#0891B2', '#2563EB',
  '#7C3AED', '#DB2777', '#0284C7', '#4B5563', '#9CA3AF', '#374151',
];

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
    '#F87171': $gettext('Rouge clair'),
    '#F97316': $gettext('Orange'),
    '#F59E0B': $gettext('Ambre'),
    '#EAB308': $gettext('Jaune'),
    '#84CC16': $gettext('Citron vert'),
    '#22C55E': $gettext('Vert'),
    '#10B981': $gettext('Émeraude'),
    '#14B8A6': $gettext('Sarcelle'),
    '#06B6D4': $gettext('Cyan'),
    '#0EA5E9': $gettext('Bleu ciel'),
    '#3B82F6': $gettext('Bleu'),
    '#6366F1': $gettext('Indigo'),
    '#8B5CF6': $gettext('Violet'),
    '#A855F7': $gettext('Pourpre'),
    '#D946EF': $gettext('Fuchsia'),
    '#EC4899': $gettext('Rose'),
    '#F43F5E': $gettext('Rose vif'),
    '#6B7280': $gettext('Gris'),
    '#4F46E5': $gettext('Indigo foncé'),
    '#059669': $gettext('Émeraude foncé'),
    '#DC2626': $gettext('Rouge'),
    '#D97706': $gettext('Ambre foncé'),
    '#0891B2': $gettext('Cyan foncé'),
    '#2563EB': $gettext('Bleu foncé'),
    '#7C3AED': $gettext('Violet foncé'),
    '#DB2777': $gettext('Rose foncé'),
    '#0284C7': $gettext('Bleu ciel foncé'),
    '#4B5563': $gettext('Gris foncé'),
    '#9CA3AF': $gettext('Gris clair'),
    '#374151': $gettext('Anthracite'),
  };
}

/** Code hexadécimal valide, avec ou sans « # » (saisie libre de ColorSwatchPicker). */
export const HEX_COLOR_PATTERN = /^#?[0-9a-f]{6}$/i;

/** Forme canonique d'un code saisi : « #RRGGBB » en majuscules (celle de la palette). */
export function normalizeHexColor(value: string): string {
  const hex = value.trim().replace(/^#/, '').toUpperCase();
  return `#${hex}`;
}

/**
 * Nom d'une couleur : celui de la palette, sinon le code lui-même (couleur saisie à la main),
 * sans distinction de casse. Chaîne vide pour « aucune couleur ».
 */
export function colorName(hex: string | null | undefined): string {
  if (!hex) return '';
  const code = hex.trim().toUpperCase();
  return recordColorNames()[code] ?? code;
}
