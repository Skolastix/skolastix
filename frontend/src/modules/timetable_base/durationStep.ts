// Pas des durées des formulaires génériques (branchement `durationStep`, composables/useDurationStep.ts
// du socle) : le pas de la grille horaire, réglage `STANDARD_TIMESLOT_DURATION` du module, que le
// serveur impose aussi aux durées (validate_multiple_of_standard_timeslot). Lu dans la même entrée de
// cache que `useTimeslotGrid` (`['genericList', 'system_settings']`), par un observateur créé au
// premier besoin : rien n'est lu tant qu'aucun champ de durée n'est affiché.
import { shallowRef } from 'vue';
import { QueryObserver, type QueryClient } from '@tanstack/vue-query';
import { fetchAllGenericItems } from '../../services/api';
import { genericCacheKey } from '../../composables/useGenericCache';

type SettingRow = { key?: unknown; value?: unknown };

const settings = shallowRef<SettingRow[] | null>(null);
let observer: QueryObserver<{ total: number; items: SettingRow[] }> | null = null;

function watchSettings(queryClient: QueryClient): void {
  if (observer) return;
  observer = new QueryObserver(queryClient, {
    queryKey: genericCacheKey('system_settings'),
    queryFn: ({ signal }) => fetchAllGenericItems('system_settings', undefined, undefined, { signal }),
  });
  const apply = (result: { data?: { items: SettingRow[] } }) => {
    if (result.data) settings.value = result.data.items;
  };
  apply(observer.getCurrentResult());
  observer.subscribe(apply);
}

/** Pas de la grille horaire en minutes, ou null tant qu'il n'est pas connu (le socle prend 30). */
export function standardTimeslotStep(queryClient: QueryClient): number | null {
  watchSettings(queryClient);
  const row = settings.value?.find((item) => item.key === 'STANDARD_TIMESLOT_DURATION');
  const value = row ? Number(row.value) : NaN;
  return Number.isFinite(value) && value > 0 ? value : null;
}

