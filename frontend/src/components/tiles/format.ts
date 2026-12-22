// Affichage d'une valeur de tuile selon son unité (voir utils/format.ts : un seul format par type).
import { formatDuration, formatNumber } from '../../utils/format';
import type { TileUnit } from '../../utils/tiles';

export function formatTileValue(value: number, unit: TileUnit = 'minutes'): string {
  if (unit === 'count') return formatNumber(Math.round(value * 10) / 10);
  const minutes = Math.round(unit === 'hours' ? value * 60 : value);
  return minutes < 0 ? `-${formatDuration(-minutes)}` : formatDuration(minutes);
}

/** Couleur d'un segment ou d'un indicateur, à partir des jetons de main.css. */
export function toneColor(tone: string | undefined): string {
  switch (tone) {
    case 'success': return 'var(--accent-success)';
    case 'warning': return 'var(--accent-warning)';
    case 'danger': return 'var(--accent-danger)';
    case 'primary': return 'var(--accent-primary)';
    default: return 'var(--border-color-strong)';
  }
}
