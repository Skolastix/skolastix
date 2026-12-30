// Chiffres du tableau de bord et du menu guidé (architecture.md § 28.Q et § 15.AT, audit SEP-5
// temps 2) : un nombre de lignes se demande au SERVEUR — la route de liste avec le domaine de la
// tuile, une ligne d'une colonne (`limit=1&fields=id`), son `total` — au lieu de télécharger la
// ressource entière pour la compter dans le navigateur (≈ 7,6 Mo sur une copie de la démo, entrée 17
// du suivi de l'audit).
//
// Deux replis, sans rien changer au chiffre affiché :
// - un domaine qui porte sur un champ que le serveur ne filtre pas (champ calculé ni stocké, ni
//   `hybrid_property`, ni à méthode de recherche ; aucun point à traiter aujourd'hui) : seules les
//   colonnes de ce domaine sont lues (`?fields=`), puis comptées par l'évaluateur des conditions
//   (utils/domain.ts). Les heures des enseignants, les salles à attribuer d'un cours, les effectifs des
//   classes et la conformité d'un service de demi-pension sont stockés, et les cours sans accompagnant
//   d'un projet d'accompagnement (qui dépendent du jour) déclarent une méthode de recherche (§ 5.I,
//   point 6) : tous publiés `filterable`, donc comptés au serveur ;
// - une ressource virtuelle (TRMD, lignes de l'audit STS…), qui calcule ses lignes elle-même : elle
//   est lue en entier, une fois, par le cache partagé avec les listes — un anneau ou des statistiques
//   en lisent de toute façon les enregistrements.
import type { QueryClient } from '@tanstack/vue-query';
import {
  ApiError, countGenericList, fetchAllGenericItems, searchAllGenericList,
} from './api';
import { genericCacheKey } from '../composables/useGenericCache';
import type { DomainNode } from '../utils/domain';
import type { ResourceSchema } from './resourceSchema';
import { domainFieldNames } from '../utils/fieldExpressions';
import { countMatching } from '../utils/tiles';

/** Un nombre (et ce qu'il a fallu lire pour le calculer) est périmé dès qu'il est lu (décision n° 19
 *  du suivi de l'audit) : le tableau de bord le relit à chaque ouverture, en montrant d'abord celui du
 *  cache ; toute écriture sur sa ressource l'invalide. Les lectures simultanées d'une même clé (un
 *  chargement du tableau de bord, le menu guidé) restent partagées : TanStack ne lance qu'une requête
 *  par clé en vol. */
const COUNT_STALE_TIME = 0;

/** Ce que le comptage lit du schéma (services/resourceSchema.ts) : la ressource se cherche-t-elle, et
 *  les capacités publiées (`filterable`) des champs d'une ligne de liste. */
export type CountSchema = Pick<ResourceSchema, 'isSearchable' | 'listProperties'>;

/** Le serveur sait-il compter ce domaine (ressource réelle, champs publiés filtrables) ? */
export function serverCanCount(schema: CountSchema, resource: string, domain: DomainNode): boolean {
  if (!schema.isSearchable(resource)) return false;
  const properties = schema.listProperties(resource);
  return domainFieldNames(domain).every((field) => field === 'id' || (field in properties && (properties[field] as { filterable?: unknown }).filterable !== false));
}

/** Enregistrements entiers d'une ressource, par le cache partagé avec les listes (ressource virtuelle). */
export async function loadAllRecords(queryClient: QueryClient, resource: string, force = false): Promise<Array<Record<string, unknown>>> {
  if (force) await queryClient.invalidateQueries({ queryKey: genericCacheKey(resource), exact: true });
  const result = await queryClient.fetchQuery({
    queryKey: genericCacheKey(resource),
    queryFn: ({ signal }) => fetchAllGenericItems(resource, undefined, undefined, { signal }),
    staleTime: COUNT_STALE_TIME,
  });
  return result?.items || [];
}

/** Enregistrements d'une ressource déjà en cache (lus par `loadAllRecords`), sans rien demander. */
export function cachedRecords(queryClient: QueryClient, resource: string): Array<Record<string, unknown>> | undefined {
  return queryClient.getQueryData<{ items?: Array<Record<string, unknown>> }>(genericCacheKey(resource))?.items;
}

/** Clé de cache d'un comptage : sous le préfixe de la ressource, invalidé par toute écriture. */
export function countQueryKey(resource: string, domain: DomainNode) {
  return ['genericList', resource, { count: domain }] as const;
}

/**
 * Options TanStack Query du nombre de lignes de `resource` qui vérifient `domain` : au serveur quand
 * il sait le compter (un 400 — champ devenu non filtrable — bascule sur le repli), sinon par les
 * colonnes du domaine lues puis comptées ici, ou par la ressource virtuelle entière.
 */
export function countQueryOptions(queryClient: QueryClient, schema: CountSchema, resource: string, domain: DomainNode) {
  return {
    queryKey: countQueryKey(resource, domain),
    // Relu à chaque nouvel abonné (menu guidé) ou appel (tableau de bord), et après une écriture sur
    // la ressource (invalidation par préfixe).
    staleTime: COUNT_STALE_TIME,
    queryFn: async ({ signal }: { signal?: AbortSignal }): Promise<number> => {
      if (serverCanCount(schema, resource, domain)) {
        try {
          return await countGenericList(resource, { domain, signal });
        } catch (error) {
          if (!(error instanceof ApiError && error.status === 400)) throw error;
        }
      }
      if (!schema.isSearchable(resource)) return countMatching(await loadAllRecords(queryClient, resource), domain);
      const fields = [...new Set(['id', ...domainFieldNames(domain)])].sort();
      // Partagée par les comptages qui lisent les mêmes colonnes (« est vide », « n'est pas vide »).
      const result = await queryClient.fetchQuery({
        queryKey: ['genericList', resource, { fields }],
        queryFn: ({ signal: inner }) => searchAllGenericList(resource, { fields, signal: inner }),
        staleTime: COUNT_STALE_TIME,
      });
      return countMatching(result.items, domain);
    },
  };
}
