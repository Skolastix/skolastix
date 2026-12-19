// Formats d'affichage des heures, durées, dates et nombres (voir specs/architecture.md § 28.L).
// Pendant côté serveur : core/i18n (format_time, format_duration…).
//
// Une seule fonction par type de format, jamais de format écrit à la main dans un composant.
// - Le FRANÇAIS garde exactement ses conventions (« 08h30 », « 1h30 », « 17/12/2026 »), écrites ici
//   explicitement : les formats standard du français donneraient « 08:30 ».
// - Les AUTRES LANGUES prennent les formats standard du navigateur (`Intl`, locale de i18n.ts) :
//   en anglais britannique « 08:30 », « 17/12/2026 », « 1,234.5 ».
// - Les DURÉES n'ont pas de format standard compact : un modèle traduisible (« %{h}h%{m} »).
//
// Ne concerne que l'AFFICHAGE : les échanges avec le serveur (dates ISO, minutes depuis minuit) et
// les valeurs des champs natifs (`<input type="time">` : « 08:30 ») ne changent jamais de format.
import { $gettext, DEFAULT_LANGUAGE, language, locale } from '../i18n';

const pad2 = (value: number) => String(value).padStart(2, '0');
const isFrench = () => language.value === DEFAULT_LANGUAGE;

/**
 * Heure de la journée, en minutes depuis minuit. Français : « 08h30 », ou « 8h30 » avec
 * `padHour: false` (en-têtes de la grille).
 */
export function formatTime(minutesFromMidnight: number | null | undefined, { padHour = true } = {}): string {
  if (minutesFromMidnight === null || minutesFromMidnight === undefined) return '';
  const h = Math.floor(minutesFromMidnight / 60);
  const m = minutesFromMidnight % 60;
  if (isFrench()) return `${padHour ? pad2(h) : h}h${pad2(m)}`;
  return new Intl.DateTimeFormat(locale(), { hour: padHour ? '2-digit' : 'numeric', minute: '2-digit', timeZone: 'UTC' })
    .format(new Date(Date.UTC(1970, 0, 1, h, m)));
}

/**
 * Durée, en minutes : « 1h30 », « 2h » — ou « 2h00 » avec `showZeroMinutes` (cartes de cours).
 * L'heure n'est jamais complétée d'un zéro.
 */
export function formatDuration(minutes: number | null | undefined, { showZeroMinutes = false } = {}): string {
  if (minutes === null || minutes === undefined) return '';
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (m === 0 && !showZeroMinutes) return $gettext('%{h}h', { h });
  return $gettext('%{h}h%{m}', { h, m: pad2(m) });
}

/** Durée de moins d'une heure, en minutes : « 45 min ». */
export function formatMinutes(minutes: number): string {
  return $gettext('%{m} min', { m: minutes });
}

/** Date : « 17/12/2026 ». */
export function formatDate(date: Date): string {
  return new Intl.DateTimeFormat(locale(), { day: '2-digit', month: '2-digit', year: 'numeric' }).format(date);
}

/** Date et heure : « 17/12/2026 à 15h47 » en français ; « 17/12/2026, 15:47 » en anglais. */
export function formatDateTime(date: Date): string {
  if (isFrench()) return `${formatDate(date)} à ${pad2(date.getHours())}h${pad2(date.getMinutes())}`;
  return new Intl.DateTimeFormat(locale(), { dateStyle: 'short', timeStyle: 'short' }).format(date);
}

/**
 * Nombre. Le français garde l'affichage actuel de l'application (chiffres bruts : « 1234.5 ») ;
 * les autres langues, le format standard (« 1,234.5 » en anglais britannique).
 */
export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return '';
  if (isFrench()) return String(value);
  return new Intl.NumberFormat(locale(), { maximumFractionDigits: 20 }).format(value);
}
