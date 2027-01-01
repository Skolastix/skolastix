// Client TanStack Query d'un composant : celui de l'application ; hors de l'application (composant
// monté seul : tests, aperçus), un client propre — le composant reste utilisable, sans cache partagé.
// À appeler pendant le `setup` (comme `useQueryClient`).
import { QueryClient, useQueryClient } from '@tanstack/vue-query';

export function currentQueryClient(): QueryClient {
  try {
    return useQueryClient();
  } catch {
    return new QueryClient({ defaultOptions: { queries: { retry: false } } });
  }
}
