// Guidage d'une rubrique du menu (`guided: true`) : pastille d'état de chaque sous-groupe qui désigne
// une étape du tableau de bord (`step`), compteur à côté de chaque écran qu'ouvre un point à traiter
// (architecture.md § 28.Q, « Le menu guidé » ; spec.md, « Menu de la pré-rentrée »).
//
// Aucun chiffre propre au menu : les tuiles sont celles des panneaux GenericDashboard du menu
// (utils/tiles.ts::menuTiles), les états et nombres sortent des mêmes fonctions que le tableau de bord
// (stepState). Les NOMBRES de lignes sont demandés au serveur (services/tileData.ts, audit SEP-5
// temps 2 : plus de ressource entière téléchargée pour la compter), sous le préfixe de cache de leur
// ressource, et seulement tant qu'une rubrique guidée est visible ; comme une liste, le menu suit donc
// toute invalidation de ce cache (resource:mutated, assistants).
import { computed, type Ref } from 'vue';
import { useQueries, useQueryClient } from '@tanstack/vue-query';
import { countQueryOptions } from '../services/tileData';
import { useResourceSchema } from '../services/resourceSchema';
import type { DomainNode } from '../utils/domain';
import {
  countKey, guidedPlan, menuTiles, screenBadge, stepState,
  type CounterResult, type CountOf, type CountRequest, type GuidedMenuNode, type GuidedPlan, type ScreenBadge, type StepState,
} from '../utils/tiles';

export function useMenuGuidance(menu: Ref<GuidedMenuNode[]>, visibleRootIds: Ref<string[]>) {
  const plans = computed<Record<string, GuidedPlan>>(() => {
    const tiles = menuTiles(menu.value);
    return Object.fromEntries(menu.value.filter((root) => root.guided).map((root) => [root.id, guidedPlan(root, tiles)]));
  });

  const queryClient = useQueryClient();
  const resourceSchema = useResourceSchema();

  // Comptages des rubriques visibles, sans doublon. Le schéma décide si le serveur sait compter : on
  // attend qu'il soit chargé.
  const requests = computed<CountRequest[]>(() => {
    if (!resourceSchema.loaded.value) return [];
    const byKey = new Map<string, CountRequest>();
    for (const id of visibleRootIds.value) {
      for (const request of plans.value[id]?.counts || []) byKey.set(countKey(request.resource, request.domain), request);
    }
    return [...byKey.values()];
  });

  const queries = useQueries({
    queries: computed(() => requests.value.map((request) => countQueryOptions(queryClient, resourceSchema, request.resource, request.domain))),
  });

  // Nombres connus (chargés sans erreur) ; un nombre absent d'ici (en cours, illisible) ne donne ni
  // pastille ni compteur.
  const counts = computed<Record<string, number>>(() => {
    const loaded: Record<string, number> = {};
    requests.value.forEach((request, index) => {
      const query = queries.value[index];
      if (query && typeof query.data === 'number' && !query.isError) loaded[countKey(request.resource, request.domain)] = query.data;
    });
    return loaded;
  });
  const countOf: CountOf = (resource, domain) => counts.value[countKey(resource, domain)];
  const isCounted = (resource: string | undefined, domains: Array<DomainNode | null | undefined>) => domains.every((domain) => countOf(resource, domain) !== undefined);

  const counterResults = computed<CounterResult[]>(() => {
    const seen = new Set<string>();
    const results: CounterResult[] = [];
    for (const id of visibleRootIds.value) {
      for (const tile of plans.value[id]?.counters || []) {
        const count = countOf(tile.resourceKey, tile.domain);
        if (seen.has(tile.id) || count === undefined) continue;
        seen.add(tile.id);
        results.push({ tile, count });
      }
    }
    return results;
  });

  // État de l'étape de chaque sous-groupe des rubriques visibles (id du sous-groupe → état). Absent :
  // le sous-groupe ne désigne pas d'étape, ou tout n'est pas encore chargé.
  const groupStates = computed<Record<string, StepState>>(() => {
    const states: Record<string, StepState> = {};
    for (const id of visibleRootIds.value) {
      const plan = plans.value[id];
      for (const [groupId, step] of Object.entries(plan?.steps || {})) {
        const weighing = plan.counters.filter((tile) => tile.step === step.id && (tile.severity === 'blocking' || tile.severity === 'error'));
        if (!isCounted(step.resourceKey, [step.startedDomain]) || weighing.some((tile) => !isCounted(tile.resourceKey, [tile.domain]))) continue;
        states[groupId] = stepState(step, countOf, counterResults.value);
      }
    }
    return states;
  });

  // Compteur de chaque écran des rubriques visibles (id de la feuille → compteur). Absent : rien à
  // traiter, ou pas encore chargé.
  const leafBadges = computed<Record<string, ScreenBadge>>(() => {
    const badges: Record<string, ScreenBadge> = {};
    for (const id of visibleRootIds.value) {
      for (const [leafId, tiles] of Object.entries(plans.value[id]?.screenCounters || {})) {
        const ids = new Set(tiles.map((tile) => tile.id));
        const badge = screenBadge(counterResults.value.filter((result) => ids.has(result.tile.id)));
        if (badge) badges[leafId] = badge;
      }
    }
    return badges;
  });

  return { groupStates, leafBadges };
}
