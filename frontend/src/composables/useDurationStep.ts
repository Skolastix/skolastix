// Pas des durées proposées par le champ générique « durée » (DurationInput.vue) : le socle ne sait
// pas ce qu'est une grille horaire (audit d'architecture MOD-2). Un module peut fournir ce pas
// (branchement `durationStep`, modules/registry.ts) — le module timetable_base y met le pas de sa
// grille (`STANDARD_TIMESLOT_DURATION`), contrôlé aussi par le serveur ; sans module qui le fournit,
// 30 minutes. Réactif : le pas suit l'activation des modules et la lecture du réglage.
import { computed, type ComputedRef } from 'vue';
import { getModuleHooks } from '../modules/registry';

/** Pas par défaut, en minutes (sans module qui en fournit un, ou tant qu'il n'est pas connu). */
export const DEFAULT_DURATION_STEP_MINUTES = 30;

/** Pas des durées, en minutes : celui du premier module qui en donne un valide. */
export function durationStepMinutes(): number {
  for (const step of getModuleHooks('durationStep')) {
    const value = step();
    if (typeof value === 'number' && Number.isFinite(value) && value > 0) return value;
  }
  return DEFAULT_DURATION_STEP_MINUTES;
}

export function useDurationStep(): ComputedRef<number> {
  return computed(durationStepMinutes);
}
