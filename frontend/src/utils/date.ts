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
// d'affichage qui commence à `firstDayOfWeek` — voir useTimeslotGrid.ts (seul consommateur actuel).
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
