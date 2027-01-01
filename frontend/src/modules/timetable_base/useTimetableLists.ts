// Listes dont la grille et la Fiche T ont besoin (établissements, types de période, périodes, groupes,
// parties de classe, matériels, matières), chargées pendant l'affichage de la grille — comme avant le module, où elles étaient
// actives sur l'onglet Emploi du temps seulement. À appeler dans le `setup` d'un panneau (TanStack
// Query) ; les valeurs restent dans l'état du module (timetable.ts) après l'affichage.
import { watch } from 'vue';
import type { Ref } from 'vue';
import { useQuery } from '@tanstack/vue-query';
import * as api from '../../services/api';
import { genericCacheKey } from '../../composables/useGenericCache';
import { periodsList, groupsList, classPartsList, materialsList, subjectsList, schoolsList, periodTypesList } from './timetable';

function bindGenericListQuery<T>(resourceName: string, target: Ref<T[]>) {
  const query = useQuery({
    queryKey: genericCacheKey(resourceName),
    queryFn: ({ signal }) => api.fetchAllGenericItems<T>(resourceName, undefined, undefined, { signal }),
  });
  watch(() => query.data.value, (val) => {
    if (val) target.value = val.items || [];
  }, { immediate: true });
  return query;
}

export function useTimetableLists(): void {
  useSchoolsList();
  // Types de période : chargés pendant l'affichage de la grille, comme avant le module (l'application
  // les chargeait quand une page de module était affichée).
  bindGenericListQuery('period_types', periodTypesList);
  bindGenericListQuery('periods', periodsList);
  bindGenericListQuery('groups', groupsList);
  bindGenericListQuery('class_parts', classPartsList);
  bindGenericListQuery('materials', materialsList);
  bindGenericListQuery('subjects', subjectsList);
}

/** Établissements (filtre de la grille, saisie des vœux), même entrée de cache que toute liste des
 *  établissements de l'application. À appeler dans le `setup` d'un panneau. */
export function useSchoolsList(): void {
  bindGenericListQuery('schools', schoolsList);
}
