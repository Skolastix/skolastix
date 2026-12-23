/**
 * Couleurs DONNÉES (et non couleurs d'interface) : valeurs qu'un utilisateur choisit pour un
 * enregistrement (classe, groupe, matière…) et que l'application stocke en base, puis affiche
 * telles quelles (cartes de cours, pastilles). Elles ne suivent donc pas le thème et vivent ici,
 * hors des jetons de design (assets/tokens.css) — designTokens.test.ts autorise ce seul fichier.
 */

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
