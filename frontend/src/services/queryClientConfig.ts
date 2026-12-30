// Réglages par défaut du cache TanStack Query de l'application (main.ts ; architecture.md § 15.B et
// § 15.AT, décision n° 19 du suivi de l'audit d'architecture) :
// - **Données** : périmées dès qu'elles sont lues (`staleTime` 0, comme Odoo qui relit les données à
//   chaque ouverture d'une vue). Un écran revisité s'affiche aussitôt depuis le cache, puis le serveur
//   est relu en arrière-plan et l'écran mis à jour ; un appel impératif (`fetchQuery`) relit toujours.
//   Les requêtes identiques en vol sont partagées (une seule lecture par clé). Exceptions déclarées là
//   où elles servent : la page de liste préchargée (composables/useServerListData.ts) et les lectures
//   de l'assistant IA (modules/llm_base/context.ts).
// - **Métadonnées** (schéma de l'interface, actions des modèles) : `staleTime: Infinity` porté par
//   chaque requête (services/uiSchema.ts, services/genericActions.ts), jamais par ce défaut.
// - Pas de relecture au retour sur l'onglet (`refetchOnWindowFocus`) : Odoo ne le fait pas, et toutes
//   les listes, comptages et caches affichés se reliraient à chaque changement de fenêtre. Une
//   écriture d'un autre utilisateur apparaît à la prochaine ouverture d'un écran ; une fin de calcul,
//   par le jeton d'écriture (`write-token:stale`).
import type { QueryClientConfig } from '@tanstack/vue-query';

export const QUERY_CLIENT_CONFIG: QueryClientConfig = {
  defaultOptions: {
    queries: {
      staleTime: 0,
      refetchOnWindowFocus: false,
    },
  },
};
