// Lignes d'une liste servie par le serveur, modifiées sur place dans le cache de TanStack Query
// (architecture.md § 15.AT) : la réponse du serveur à une saisie directe s'affiche aussitôt, sans
// attendre le rechargement que déclenche l'invalidation de la ressource (`resource:mutated`).
import type { QueryClient } from '@tanstack/vue-query';

interface CachedPage {
  total: number;
  items: Array<{ id?: unknown }>;
}

function isPage(data: unknown): data is CachedPage {
  return !!data && typeof data === 'object' && Array.isArray((data as CachedPage).items);
}

/**
 * Applique `patch` à la ligne `id` de toutes les pages en cache de la ressource (clés
 * `['genericList', ressource, …]`) ; les autres entrées (groupes de `read_group`, comptes) ne sont pas
 * touchées. Renvoie vrai si au moins une page portait la ligne.
 */
export function patchCachedRows<Row extends { id?: unknown }>(queryClient: QueryClient, resource: string, id: unknown, patch: (row: Row) => Row): boolean {
  let found = false;
  queryClient.setQueriesData({ queryKey: ['genericList', resource] }, (data: unknown) => {
    if (!isPage(data) || !data.items.some(row => row?.id === id)) return data;
    found = true;
    return { ...data, items: data.items.map(row => (row?.id === id ? patch(row as Row) : row)) };
  });
  return found;
}
