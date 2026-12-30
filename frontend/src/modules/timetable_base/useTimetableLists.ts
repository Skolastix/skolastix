// Listes dont la grille et la Fiche T ont besoin (périodes, groupes, parties de classe, matériels,
// matières), chargées pendant l'affichage de la grille — comme avant le module, où elles étaient
// actives sur l'onglet Emploi du temps seulement. À appeler dans le `setup` d'un panneau (TanStack
// Query) ; les valeurs restent dans l'état du module (timetable.ts) après l'affichage.
import { watch } from 'vue';
import type { Ref } from 'vue';
import { useQuery } from '@tanstack/vue-query';
import * as api from '../../services/api';
import { genericCacheKey } from '../../composables/useGenericCache';
import { periodsList, groupsList, classPartsList, materialsList, subjectsList } from './timetable';

function bindGenericListQuery(resourceName: string, target: Ref<any[]>) {
  const query = useQuery({
    queryKey: genericCacheKey(resourceName),
    queryFn: ({ signal }) => api.fetchAllGenericItems(resourceName, undefined, undefined, { signal }),
  });
  watch(() => query.data.value, (val) => {
    if (val) target.value = val.items || [];
  }, { immediate: true });
  return query;
}

export function useTimetableLists(): void {
  bindGenericListQuery('periods', periodsList);
  bindGenericListQuery('groups', groupsList);
  bindGenericListQuery('class_parts', classPartsList);
  bindGenericListQuery('materials', materialsList);
  bindGenericListQuery('subjects', subjectsList);
}
