// Actions d'un modèle (`GET /api/generic/{ressource}/actions` : assistants, rapports, actions groupées
// — architecture.md § 15.AK, § 22) en cache TanStack Query (audit d'architecture GEN-6 point 4,
// architecture.md § 15.AY). Elles ne changent qu'au changement de base ou à l'activation d'un
// module : clé `['genericActions', ressource]`, jamais périmée pendant la session — ouvrir la liste
// puis la fiche (ou le tableau croisé) d'une même ressource ne les redemande plus.
// `invalidateGenericActions` les fait relire (changement de base, module activé ou désactivé).
import { computed, type ComputedRef } from 'vue';
import { useQuery, type QueryClient } from '@tanstack/vue-query';
import { fetchGenericActions } from './api';
import { currentQueryClient } from '../composables/currentQueryClient';

/** Étape d'un assistant, telle que le modèle la déclare (`__actions__`) et que GenericWizard.vue
 *  l'affiche : ses champs, sa méthode (`rpc`) et ses paramètres. */
export interface WizardStepConfig {
  id: string;
  title?: string;
  fields: unknown[];
  submitLabel?: string;
  rpc?: string;
  rpcParams?: Record<string, string>;
  isLast?: boolean;
  startsBackgroundJob?: boolean;
  editableForm?: boolean;
}

/** Action du modèle (`GET /api/generic/{ressource}/actions`, architecture.md § 15.AK et § 22). */
export interface ModelAction {
  id: string | number;
  type?: string;
  label?: string;
  name?: string;
  // Condition déclarative (utils/fieldExpressions.ts).
  condition?: unknown;
  // Action mise en avant (le `oe_highlight` d'Odoo) : quand cette condition est vraie sur la fiche
  // affichée, l'action sort du menu « Actions » en bouton principal de l'en-tête (form/FormHeader.vue).
  highlight?: unknown;
  // Assistant : étapes (GenericWizard.vue) ou composant à part, annulation, largeur de la fenêtre.
  steps?: WizardStepConfig[];
  component?: string;
  cancelRpc?: string;
  dialogWidth?: string;
  // Impression : le rapport à produire.
  report?: string;
  // Action groupée ouvrant un assistant d'une autre ressource (`bulk_wizard`, § 15.AK).
  resourceKey?: string;
  actionId?: string;
  // Action groupée offerte aussi sans sélection (liste vide comprise), appelée avec `ids: []`.
  selection?: 'optional';
}

const GENERIC_ACTIONS_KEY = 'genericActions';

function genericActionsQueryKey(resource: string) {
  return [GENERIC_ACTIONS_KEY, resource] as const;
}

/**
 * Actions de la ressource, réactives (une liste vide tant qu'elles ne sont pas lues, ou si la
 * ressource n'en publie pas — une erreur n'est pas une anomalie : le menu reste simplement sans
 * elles). À appeler pendant le `setup`.
 */
export function useGenericActions(resource: () => string | null | undefined): ComputedRef<ModelAction[]> {
  const query = useQuery({
    queryKey: computed(() => genericActionsQueryKey(resource() || '')),
    queryFn: ({ queryKey }) => fetchGenericActions<ModelAction>(queryKey[1]),
    enabled: computed(() => !!resource()),
    staleTime: Infinity,
    gcTime: Infinity,
    retry: false,
  }, currentQueryClient());
  return computed(() => (resource() ? query.data.value ?? [] : []));
}

/** Fait relire les actions de toutes les ressources (changement de base, module activé ou désactivé). */
export function invalidateGenericActions(queryClient: QueryClient): Promise<void> {
  return queryClient.invalidateQueries({ queryKey: [GENERIC_ACTIONS_KEY] });
}
