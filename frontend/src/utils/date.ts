// Pendant frontend de backend/app/core/date_utils.py — fonctions pures, sans dépendance Vue.
import { $gettext } from '../i18n';

// Fonction plutôt que constante de module : une constante serait évaluée avant le chargement des
// traductions (voir i18n.ts) et resterait toujours en français.
export function dayNames(): Record<number, string> {
  return {
    1: $gettext('Lundi'), 2: $gettext('Mardi'), 3: $gettext('Mercredi'), 4: $gettext('Jeudi'), 5: $gettext('Vendredi'), 6: $gettext('Samedi'), 7: $gettext('Dimanche'),
  };
}

// Jour au fil d'une phrase (« revient lundi 10h00 ») : en minuscule en français, pas en anglais.
export function dayNameInSentence(dayOfWeek: number): string {
  const names: Record<number, string> = {
    1: $gettext('lundi'), 2: $gettext('mardi'), 3: $gettext('mercredi'), 4: $gettext('jeudi'), 5: $gettext('vendredi'), 6: $gettext('samedi'), 7: $gettext('dimanche'),
  };
  return names[dayOfWeek] || dayOfWeekLabel(dayOfWeek);
}

// Mirroir exact de day_of_week_label (backend). Convention day_of_week: 1=lundi ... 7=dimanche.
export function dayOfWeekLabel(dayOfWeek: number): string {
  return dayNames()[dayOfWeek] || $gettext('Jour %{day}', { day: dayOfWeek });
}

// Mirroir exact de day_of_week_sort_key (backend) : position 0-based d'un jour dans une semaine
// d'affichage qui commence à `firstDayOfWeek` — voir modules/timetable_base/composables/useTimeslotGrid.ts (seul consommateur actuel).
export function dayOfWeekSortKey(dayOfWeek: number, firstDayOfWeek: number): number {
  return ((dayOfWeek - firstDayOfWeek) % 7 + 7) % 7;
}

// "08:00" (valeur native d'un <input type="time">) <-> 480 : format d'échange, jamais traduit
// (l'affichage passe par formatTime, utils/format.ts).
export function minutesToTimeInputValue(minutesFromMidnight: number | null | undefined): string {
  if (minutesFromMidnight === null || minutesFromMidnight === undefined) return '';
  const h = Math.floor(minutesFromMidnight / 60);
  const m = minutesFromMidnight % 60;
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
}

export function timeInputValueToMinutes(value: string): number | null {
  if (!value) return null;
  const [h, m] = value.split(':').map(Number);
  if (Number.isNaN(h) || Number.isNaN(m)) return null;
  return h * 60 + m;
}

// Lundi de la semaine d'une date « AAAA-MM-JJ », au même format (regroupement par semaine de
// GenericList). Calculé en heure locale, jamais par toISOString() : il convertit en UTC, et le lundi
// minuit d'un fuseau en avance sur UTC (Paris) devenait le dimanche.
export function mondayOfWeek(iso: string): string {
  const d = new Date(iso + 'T00:00:00');
  if (Number.isNaN(d.getTime())) return iso;
  d.setDate(d.getDate() - (d.getDay() + 6) % 7);
  return localIsoDate(d);
}

// « AAAA-MM-JJ » d'une date, en heure locale.
function localIsoDate(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

// Jour local « AAAA-MM-JJ » d'un horodatage du serveur (create_date, write_date…), en UTC mais
// renvoyé sans fuseau (« 2026-12-28T23:30:00 ») : 23h30 UTC le 28 est déjà le 29 à Paris.
export function localDateOfTimestamp(value: string): string {
  const hasZone = /([zZ]|[+-]\d{2}:?\d{2})$/.test(value);
  const d = new Date(hasZone ? value : value + 'Z');
  if (Number.isNaN(d.getTime())) return value.slice(0, 10);
  return localIsoDate(d);
}

// Numéro de semaine ISO et année de cette semaine (« W53 2026 » d'Odoo), à partir d'une date
// « AAAA-MM-JJ » : la semaine appartient à l'année de son jeudi, dont elle est la
// (quantième du jeudi / 7) + 1 -ième. En UTC de bout en bout : ni fuseau ni changement d'heure.
export function isoWeekOf(iso: string): { week: number; year: number } {
  const [y, m, d] = iso.split('-').map(Number);
  const date = new Date(Date.UTC(y, m - 1, d));
  const thursday = new Date(Date.UTC(y, m - 1, d + 3 - (date.getUTCDay() + 6) % 7));
  const year = thursday.getUTCFullYear();
  const dayOfYear = Math.round((thursday.getTime() - Date.UTC(year, 0, 1)) / 86400000);
  return { week: Math.floor(dayOfYear / 7) + 1, year };
}
