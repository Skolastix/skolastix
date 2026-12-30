// Schéma de l'interface (`/api/ui/schema` : libellés des champs, des listes et des formulaires, dans
// la langue de l'utilisateur, sans les modules désactivés de la base) — audit d'architecture
// FRONT-6 point 2, architecture.md § 15.AQ.
//
// - **Un seul chargement par page** : une requête TanStack partagée (`['uiSchema']`), lue par
//   App.vue et par les modules (l'assistant IA) par `AppHost.loadUiSchema`, au lieu d'un chargement
//   de chaque côté.
// - **Une adresse versionnée** : `whoami` (déjà appelé au démarrage) donne la version du schéma,
//   empreinte de son contenu (application, modules actifs de la base, langue) ; le front demande
//   `/api/ui/schema?v=<version>`, que le serveur sert avec `Cache-Control: immutable`. Le
//   navigateur ne retélécharge les 2,2 Mo (100 ko compressés) que si le schéma a changé.
// - **Jamais périmé dans la page** : `staleTime: Infinity`. Activer ou désactiver un module change
//   la version ; l'interface recharge alors la page (console d'instance).
import type { QueryClient } from '@tanstack/vue-query';
import { apiFetch, fetchWhoAmICached } from './api';

export const UI_SCHEMA_QUERY_KEY = ['uiSchema'] as const;

/** Document OpenAPI traduit (`components.schemas`, `paths`…), lu sans type plus précis par ses consommateurs. */
export type UiSchemaDocument = Record<string, unknown>;

/** Adresse du schéma : versionnée quand le serveur annonce une version (sinon, sans cache). */
export function uiSchemaUrl(version: string | null | undefined): string {
  return version ? `/api/ui/schema?v=${encodeURIComponent(version)}` : '/api/ui/schema';
}

async function fetchUiSchema(signal?: AbortSignal): Promise<UiSchemaDocument> {
  let version: string | null = null;
  try {
    version = (await fetchWhoAmICached()).ui_schema_version ?? null;
  } catch {
    // whoami indisponible : le schéma est demandé sans version (réponse non mise en cache).
  }
  const response = await apiFetch(uiSchemaUrl(version), { signal });
  if (!response.ok) throw new Error(`Schéma de l'interface indisponible (${response.status}).`);
  return response.json();
}

/** Schéma de l'interface, chargé une fois par page et partagé (voir l'en-tête). */
export function loadUiSchema(queryClient: QueryClient): Promise<UiSchemaDocument> {
  return queryClient.fetchQuery({
    queryKey: UI_SCHEMA_QUERY_KEY,
    queryFn: ({ signal }) => fetchUiSchema(signal),
    staleTime: Infinity,
  });
}
