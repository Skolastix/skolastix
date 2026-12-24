// Pendant frontend de backend/app/core/time_utils.py (minutes_to_hours / get_duration_options) —
// fonctions pures, sans dépendance Vue, pour que le type de champ générique "duration"
// (GenericList.vue/GenericForm.vue) affiche et édite une durée en minutes sans jamais faire de
// requête réseau par champ (le pas de créneau, seule donnée externe nécessaire, est lu une fois
// via useTimeslotGrid().currentStandardDuration, voir DurationInput.vue).
import { $gettext } from '../i18n';
import { formatDuration, formatMinutes } from './format';

// Même borne que get_duration_options côté backend (8h) — au-delà, un champ n'a pas vocation à
// être un simple multiple du créneau standard édité via liste déroulante (voir architecture.md).
export const MAX_DURATION_MINUTES = 480;

// Mirroir exact de get_duration_options (backend) : options par pas de `stepMinutes` jusqu'à
// MAX_DURATION_MINUTES, libellées "X min" (<60min) ou au format Xh/XhYY (>=60min, via
// formatDuration, utils/format.ts). includeZero insère {value:0, label:"Aucune"} en tête — pour les champs
// où 0 est une valeur valide signifiant "modalité non utilisée" (voir ColumnConfig/FormField
// durationIncludeZero).
export function getDurationOptions(stepMinutes: number, includeZero = false, maxMinutes: number = MAX_DURATION_MINUTES): Array<{ value: number; label: string }> {
  const numSlots = Math.floor((maxMinutes || MAX_DURATION_MINUTES) / stepMinutes);
  const options = Array.from({ length: numSlots }, (_, i) => {
    const value = stepMinutes * (i + 1);
    const label = value >= 60 ? formatDuration(value) : formatMinutes(value);
    return { value, label };
  });
  if (includeZero) options.unshift({ value: 0, label: $gettext('Aucune') });
  return options;
}
