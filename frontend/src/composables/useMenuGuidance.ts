// Guidage d'une rubrique du menu (`guided: true`) : pastille d'état de chaque sous-groupe qui désigne
// une étape du tableau de bord (`step`), compteur à côté de chaque écran qu'ouvre un point à traiter
// (architecture.md § 28.Q, « Le menu guidé » ; spec.md, « Menu de la pré-rentrée »).
//
// Aucun chiffre propre au menu : les tuiles sont celles des panneaux GenericDashboard du menu
// (utils/tiles.ts::menuTiles), les états et nombres sortent des mêmes fonctions que le tableau de bord
// (stepState, countMatching). Les ressources se chargent par le cache partagé avec les listes
// (genericCacheKey/fetchAllGenericItems) et seulement tant qu'une rubrique guidée est visible ; comme
// une liste, le menu suit donc toute invalidation de ce cache (resource:mutated, assistants).
import { computed, type Ref } from 'vue';
import { useQueries } from '@tanstack/vue-query';
import { fetchAllGenericItems } from '../services/api';
import { genericCacheKey } from './useGenericCache';
import {
  countMatching, guidedPlan, menuTiles, screenBadge, stepState,
  type CounterResult, type GuidedMenuNode, type GuidedPlan, type ScreenBadge, type StepState,
} from '../utils/tiles';

export function useMenuGuidance(menu: Ref<GuidedMenuNode[]>, visibleRootIds: Ref<string[]>) {
  const plans = computed<Record<string, GuidedPlan>>(() => {
    const tiles = menuTiles(menu.value);
    return Object.fromEntries(menu.value.filter((root) => root.guided).map((root) => [root.id, guidedPlan(root, tiles)]));
  });

  const resources = computed(() => [...new Set(visibleRootIds.value.flatMap((id) => plans.value[id]?.resources || []))]);

  const queries = useQueries({
    queries: computed(() => resources.value.map((key) => ({
      queryKey: genericCacheKey(key),
      queryFn: ({ signal }: { signal: AbortSignal }) => fetchAllGenericItems(key, undefined, undefined, { signal }),
    }))),
  });

  // Enregistrements des ressources chargées sans erreur ; une ressource absente d'ici (en cours de
  // chargement, illisible) ne donne ni pastille ni compteur.
  const records = computed<Record<string, any[]>>(() => {
    const loaded: Record<string, any[]> = {};
    resources.value.forEach((key, index) => {
      const query = queries.value[index];
      if (query?.data && !query.isError) loaded[key] = query.data.items || [];
    });
    return loaded;
  });

  const isLoaded = (keys: (string | undefined)[]) => keys.every((key) => !!key && key in records.value);

  const counterResults = computed<CounterResult[]>(() => {
    const seen = new Set<string>();
    const results: CounterResult[] = [];
    for (const id of visibleRootIds.value) {
      for (const tile of plans.value[id]?.counters || []) {
        if (seen.has(tile.id) || !isLoaded([tile.resourceKey])) continue;
        seen.add(tile.id);
        results.push({ tile, count: countMatching(records.value[tile.resourceKey as string], tile.domain) });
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
        if (!isLoaded([step.resourceKey, ...weighing.map((tile) => tile.resourceKey)])) continue;
        states[groupId] = stepState(step, records.value[step.resourceKey as string], counterResults.value);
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
