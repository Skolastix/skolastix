// Source de données « serveur » d'une liste (composables/listData.ts) : TOUTE liste d'une ressource,
// petites tables comprises (audit SEP-5 temps 2, architecture.md § 15.AT). Le navigateur ne filtre,
// ne trie, ne regroupe ni ne pagine plus : il décrit ce qu'il veut voir, le serveur le calcule.
//
// - **Page** : `GET /api/generic/{r}?domain=&order=&skip=&limit=&fields=` ; « Tout » lit toutes les
//   pages. La page affichée reste à l'écran pendant le chargement de la suivante (`placeholderData`),
//   et la page d'après est préchargée.
// - **Groupes** : `read_group` (effectifs et sous-totaux calculés par la base) ; les sous-groupes et
//   les lignes d'un groupe se chargent quand on le déplie, par son domaine (`__domain`), 80 lignes à la
//   fois (« Voir plus »).
// - **Vue arbre** : les racines de la page, puis les enfants d'un nœud quand on le déplie ; un
//   `read_group` sur le champ parent dit quelles lignes ont des enfants.
// - **Cache** : clés `['genericList', ressource, {…}]` ; l'invalidation par préfixe
//   (`invalidateQueries(['genericList', ressource])`, après toute écriture) marque tout périmé, et
//   seules les requêtes affichées se rechargent.
import { computed, ref, shallowReactive, watch, type Ref } from 'vue';
import { keepPreviousData, QueryClient, useQuery, useQueryClient, type QueryKey } from '@tanstack/vue-query';
import { $gettext } from '../i18n';
import {
  ApiRequestError, readGroup, searchAllGenericList, searchGenericIds, searchGenericList,
  type ReadGroupGroup,
} from '../services/api';
import type { DomainNode } from '../utils/domain';
import { fallbackRelationLabel } from '../utils/relationNames';
import {
  andDomain, formatDateGroupLabel, groupBySpec, normalizeDomain, orderString, orDomain,
  type GroupByLevel, type ListData, type ListDataError, type ListDataState, type ListGroupNode, type ListRow, type TreeMeta,
} from './listData';

/** Une liste servie par le serveur : la ressource, et ce que l'écran impose à toutes ses vues. */
export interface ServerListSource {
  resource: string;
  /** Filtres d'égalité et `ids` de la route de liste (`listConfig.filters`, popin d'une cellule). */
  filters?: Record<string, unknown> | null;
  /** Domaine imposé (liste détail, mode sélection) : en ET avec celui de l'utilisateur. */
  domain?: DomainNode | null;
  /** Projection (`?fields=`) ; `null` ou absent : tous les champs. */
  fields?: string[] | null;
}

export interface ServerListHelpers {
  /** Libellé d'une valeur de regroupement qui n'est ni un lien ni une date (option, booléen…). */
  displayValue: (key: string, value: unknown) => string;
}

/** Lignes d'un groupe chargées à la fois (et à chaque « Voir plus »), comme la limite d'Odoo. */
export const GROUP_ROWS_LIMIT = 80;
/** Enfants d'un nœud de l'arbre lus d'un coup. */
const TREE_CHILDREN_LIMIT = 1000;
/** Une page lue reste fraîche 30 secondes : une liste remontée, la page suivante préchargée ne
 *  sont pas relues. Toute écriture l'invalide de toute façon (`resource:mutated`, jeton d'écriture
 *  périmé) ; celle d'un autre utilisateur apparaît au prochain affichage passé ce délai. */
const LIST_STALE_TIME = 30_000;
/** Plafond d'une page de la route de liste et de `read_group` (audit BACK-4). */
const SERVER_LIMIT = 1000;

/** Filtres d'égalité de la route de liste, en domaine (pour `read_group`, qui ne lit que lui). */
export function filtersDomain(filters: Record<string, unknown> | null | undefined): DomainNode {
  const domain: DomainNode = [];
  for (const [key, value] of Object.entries(filters || {})) {
    if (value === undefined || value === null) continue;
    if (key === 'ids') {
      const ids = (Array.isArray(value) ? value : String(value).split(',')).map(Number).filter((id) => !Number.isNaN(id));
      domain.push(['id', 'in', ids]);
    } else {
      domain.push([key, '=', value]);
    }
  }
  return domain;
}

// Le client de l'application ; hors de l'application (composant monté seul : tests, aperçus), un
// client propre — la liste reste utilisable, sans cache partagé.
function currentQueryClient(): QueryClient {
  try {
    return useQueryClient();
  } catch {
    return new QueryClient({ defaultOptions: { queries: { retry: false } } });
  }
}

function asError(error: unknown): ListDataError {
  if (error instanceof ApiRequestError) return { status: error.status, message: error.message };
  return { status: 0, message: (error as Error)?.message || $gettext('Erreur lors du chargement de la liste.') };
}

interface NodeState {
  generation: number;
  status: 'loading' | 'done' | 'error';
  groups?: ReadGroupGroup[];
  rows?: ListRow[];
  total?: number;
  limit: number;
}

/**
 * `active` : la source n'interroge le serveur que tant qu'elle est vraie — une GenericList qui passe
 * d'une ressource virtuelle (mémoire) à une ressource réelle garde ses deux sources et bascule
 * (voir `pickListData`).
 */
export function useServerListData(
  source: Ref<ServerListSource> | (() => ServerListSource),
  state: ListDataState,
  helpers: ServerListHelpers,
  active: () => boolean = () => true,
): ListData {
  const queryClient = currentQueryClient();
  const spec = () => (typeof source === 'function' ? source() : source.value);
  const isActive = computed(() => active() && !!spec().resource);
  const resource = () => spec().resource;

  // Domaine complet : celui de l'écran et celui de l'utilisateur. `read_group` et les sous-domaines
  // de l'arbre ne lisent pas les filtres d'égalité de la route : ils y sont ajoutés en domaine.
  const searchDomain = computed<DomainNode>(() => andDomain(spec().domain, state.domain()));
  const fullDomain = computed<DomainNode>(() => andDomain(filtersDomain(spec().filters), searchDomain.value));
  const order = computed(() => orderString(state.sort(), state.defaultOrder()));
  const grouped = computed(() => state.groupBy().length > 0);
  const treeField = computed(() => (grouped.value ? null : state.treeBy()));
  const limit = computed(() => state.perPage());
  const offset = computed(() => (limit.value === null ? 0 : (state.page() - 1) * limit.value));

  // Garde la page affichée pendant le chargement d'une autre vue de la MÊME ressource, jamais d'une
  // ressource à une autre.
  const sameResource = <T>(previous: T | undefined, previousQuery: { queryKey: QueryKey } | undefined) => (
    previousQuery && previousQuery.queryKey[1] === resource() ? keepPreviousData(previous) : undefined
  );

  // --- Page (mode plat) ---------------------------------------------------------------------
  const pageKey = (pageOffset: number) => ['genericList', resource(), {
    filters: spec().filters || null, domain: searchDomain.value, order: order.value,
    offset: pageOffset, limit: limit.value, fields: spec().fields || null,
  }] as const;
  // Pas de `signal` transmis : une page est petite, et une requête abandonnée au démontage serait
  // relancée par la liste remontée aussitôt (un écran remonte parfois sa liste au chargement) — non
  // abandonnée, elle sert la liste remontée sans seconde requête.
  const fetchPage = (pageOffset: number) => {
    const params = { filters: spec().filters, domain: searchDomain.value, order: order.value, fields: spec().fields };
    return limit.value === null
      ? searchAllGenericList(resource(), params)
      : searchGenericList(resource(), { ...params, offset: pageOffset, limit: limit.value });
  };
  const pageQuery = useQuery({
    queryKey: computed(() => pageKey(offset.value)),
    queryFn: () => fetchPage(offset.value),
    enabled: computed(() => isActive.value && !grouped.value && !treeField.value),
    placeholderData: sameResource,
    shallow: true,
    retry: false,
    staleTime: LIST_STALE_TIME,
  }, queryClient);
  // Page suivante préchargée : « Page suivante » s'affiche sans attendre.
  watch(() => pageQuery.data.value, (data) => {
    if (!data || pageQuery.isPlaceholderData.value || limit.value === null) return;
    const next = offset.value + limit.value;
    if (next >= data.total) return;
    void queryClient.prefetchQuery({ queryKey: pageKey(next), queryFn: () => fetchPage(next), staleTime: LIST_STALE_TIME });
  });

  // --- Groupes ------------------------------------------------------------------------------
  const levels = computed(() => state.groupBy());
  const aggregateSpecs = computed(() => state.subtotalColumns().map((key) => `${key}:${state.aggregatorOf(key)}`));
  const groupsQuery = useQuery({
    queryKey: computed(() => ['genericList', resource(), {
      readGroup: { domain: fullDomain.value, groupby: levels.value.slice(0, 1).map(groupBySpec), aggregates: aggregateSpecs.value, offset: offset.value, limit: limit.value },
    }] as const),
    queryFn: () => readGroup(resource(), {
      domain: fullDomain.value, groupby: levels.value.slice(0, 1).map(groupBySpec), aggregates: aggregateSpecs.value,
      offset: offset.value, limit: limit.value ?? SERVER_LIMIT,
    }),
    enabled: computed(() => isActive.value && grouped.value),
    placeholderData: sameResource,
    shallow: true,
    retry: false,
    staleTime: LIST_STALE_TIME,
  }, queryClient);

  // Données des nœuds dépliés (sous-groupes, lignes d'un groupe, enfants d'un nœud de l'arbre), par
  // chemin. `generation` : relues quand la vue de premier niveau est rechargée (écriture, filtre).
  const nodes = shallowReactive(new Map<string, NodeState>());
  const generation = ref(0);
  // Changer de regroupement, de domaine ou d'ordre change ce que désigne un chemin.
  watch(() => JSON.stringify([resource(), fullDomain.value, order.value, levels.value, treeField.value, spec().fields]), () => nodes.clear());

  function groupValue(level: GroupByLevel, raw: unknown): { value: unknown; label: string } {
    if (raw === null || raw === undefined) return { value: null, label: $gettext('Aucune valeur') };
    if (Array.isArray(raw)) return { value: raw[0], label: String(raw[1] ?? fallbackRelationLabel(raw[0])) };
    if (level.granularity && typeof raw === 'string') return { value: raw, label: formatDateGroupLabel(raw, level.granularity) };
    return { value: raw, label: helpers.displayValue(level.key, raw) || String(raw) };
  }

  function buildNodes(raw: ReadGroupGroup[], level: number, ancestors: unknown[]): ListGroupNode[] {
    const levelDef = levels.value[level];
    const spec0 = groupBySpec(levelDef);
    const last = level === levels.value.length - 1;
    return raw.map((group) => {
      const { value, label } = groupValue(levelDef, group[spec0]);
      const values = [...ancestors, value];
      const path = JSON.stringify(values);
      const subtotals: Record<string, number> = {};
      for (const key of state.subtotalColumns()) {
        const total = group[`${key}:${state.aggregatorOf(key)}`];
        if (typeof total === 'number') subtotals[key] = total;
      }
      const node: ListGroupNode = {
        level, fieldKey: levelDef.key, rawValue: value, label, path, count: group.__count, subtotals,
        domain: group.__domain as DomainNode, children: null, rows: null,
      };
      if (state.isGroupExpanded(path, level)) {
        const data = nodes.get(path);
        node.loading = !data || (data.status === 'loading' && !data.rows && !data.groups);
        if (data?.rows && last) {
          node.rows = data.rows;
          node.remaining = Math.max(0, (data.total ?? data.rows.length) - data.rows.length);
        }
        if (data?.groups && !last) node.children = buildNodes(data.groups, level + 1, values);
      }
      return node;
    });
  }

  const groups = computed<ListGroupNode[]>(() => (grouped.value ? buildNodes(groupsQuery.data.value?.groups || [], 0, []) : []));

  // Nœuds dépliés dont les données manquent ou datent d'une génération précédente.
  const toLoad = computed(() => {
    const wanted: Array<{ path: string; node?: ListGroupNode; treeId?: unknown }> = [];
    if (!isActive.value) return wanted;
    const walk = (list: ListGroupNode[]) => {
      for (const node of list) {
        if (!state.isGroupExpanded(node.path, node.level)) continue;
        const data = nodes.get(node.path);
        if (!data || (data.generation !== generation.value && data.status !== 'loading')) wanted.push({ path: node.path, node });
        if (node.children) walk(node.children);
      }
    };
    walk(groups.value);
    for (const id of expandedTreeIds.value) {
      const path = `tree:${id}`;
      const data = nodes.get(path);
      if (!data || (data.generation !== generation.value && data.status !== 'loading')) wanted.push({ path, treeId: id });
    }
    return wanted;
  });

  async function loadNode(path: string, node: ListGroupNode | undefined, treeId: unknown, rowLimit?: number) {
    const previous = nodes.get(path);
    const currentGeneration = generation.value;
    const wantedLimit = rowLimit ?? previous?.limit ?? GROUP_ROWS_LIMIT;
    nodes.set(path, { ...(previous || {}), generation: currentGeneration, status: 'loading', limit: wantedLimit });
    try {
      let next: NodeState;
      if (treeId !== undefined) {
        const domain = andDomain(searchDomain.value, [[treeField.value as string, '=', treeId]]);
        const params = { filters: spec().filters, domain, order: order.value, fields: spec().fields, offset: 0, limit: TREE_CHILDREN_LIMIT };
        const result = await queryClient.fetchQuery({ queryKey: ['genericList', resource(), { list: params }], queryFn: ({ signal }) => searchGenericList(resource(), { ...params, signal }) });
        next = { generation: currentGeneration, status: 'done', rows: result.items, total: result.total, limit: TREE_CHILDREN_LIMIT };
      } else if (node && node.level < levels.value.length - 1) {
        const params = { domain: node.domain || [], groupby: [groupBySpec(levels.value[node.level + 1])], aggregates: aggregateSpecs.value, limit: SERVER_LIMIT };
        const result = await queryClient.fetchQuery({ queryKey: ['genericList', resource(), { readGroup: params }], queryFn: ({ signal }) => readGroup(resource(), { ...params, signal }) });
        next = { generation: currentGeneration, status: 'done', groups: result.groups, limit: wantedLimit };
      } else {
        // Domaine du groupe (`__domain`) : il contient déjà celui de l'écran et de l'utilisateur.
        const params = { domain: node?.domain || [], order: order.value, fields: spec().fields, offset: 0, limit: wantedLimit };
        const result = await queryClient.fetchQuery({ queryKey: ['genericList', resource(), { list: params }], queryFn: ({ signal }) => searchGenericList(resource(), { ...params, signal }) });
        next = { generation: currentGeneration, status: 'done', rows: result.items, total: result.total, limit: wantedLimit };
      }
      if (nodes.get(path)?.generation === currentGeneration) nodes.set(path, next);
    } catch (error) {
      console.error('Chargement d\'un groupe impossible', error);
      if (nodes.get(path)?.generation === currentGeneration) nodes.set(path, { ...(previous || {}), generation: currentGeneration, status: 'error', limit: wantedLimit });
    }
  }

  function loadMore(node: ListGroupNode) {
    const data = nodes.get(node.path);
    void loadNode(node.path, node, undefined, (data?.limit ?? GROUP_ROWS_LIMIT) + GROUP_ROWS_LIMIT);
  }

  // --- Vue arbre ----------------------------------------------------------------------------
  // Racines : les lignes sans parent, et celles dont le parent ne vérifie pas le domaine (comme la
  // vue arbre en mémoire, une ligne ne disparaît jamais parce que son parent est filtré).
  const rootsDomain = computed<DomainNode>(() => {
    const field = treeField.value as string;
    const filtered = fullDomain.value;
    const parentOutside: DomainNode = filtered.length ? ['!', [field, 'any', normalizeDomain(filtered)]] : [];
    return andDomain(searchDomain.value, orDomain([[field, '=', false]], parentOutside));
  });
  const rootsQuery = useQuery({
    queryKey: computed(() => ['genericList', resource(), {
      tree: treeField.value, filters: spec().filters || null, domain: rootsDomain.value, order: order.value,
      offset: offset.value, limit: limit.value, fields: spec().fields || null,
    }] as const),
    queryFn: () => {
      const params = { filters: spec().filters, domain: rootsDomain.value, order: order.value, fields: spec().fields };
      return limit.value === null ? searchAllGenericList(resource(), params) : searchGenericList(resource(), { ...params, offset: offset.value, limit: limit.value });
    },
    enabled: computed(() => isActive.value && !!treeField.value),
    placeholderData: sameResource,
    shallow: true,
    retry: false,
    staleTime: LIST_STALE_TIME,
  }, queryClient);
  // Lignes qui ont des enfants (dans le domaine) : un regroupement par le champ parent.
  const parentsQuery = useQuery({
    queryKey: computed(() => ['genericList', resource(), { readGroup: { domain: fullDomain.value, groupby: [treeField.value] } }] as const),
    queryFn: () => readGroup(resource(), { domain: fullDomain.value, groupby: [treeField.value as string], limit: SERVER_LIMIT }),
    enabled: computed(() => isActive.value && !!treeField.value),
    shallow: true,
    retry: false,
  }, queryClient);
  const parentIds = computed(() => {
    const field = treeField.value;
    const ids = new Set<unknown>();
    if (!field) return ids;
    for (const group of parentsQuery.data.value?.groups || []) {
      const value = group[field];
      if (Array.isArray(value)) ids.add(value[0]);
      else if (value !== null && value !== undefined && value !== false) ids.add(value);
    }
    return ids;
  });

  const treeLayout = computed(() => {
    const meta = new Map<unknown, TreeMeta>();
    const rows: ListRow[] = [];
    const expanded: unknown[] = [];
    if (!treeField.value) return { meta, rows, expanded };
    const walk = (row: ListRow, level: number) => {
      const hasChildren = parentIds.value.has(row.id);
      const isExpanded = hasChildren && state.isTreeNodeExpanded(row.id, level);
      meta.set(row.id, { level, hasChildren, expanded: isExpanded });
      rows.push(row);
      if (!isExpanded) return;
      expanded.push(row.id);
      for (const child of nodes.get(`tree:${row.id}`)?.rows || []) walk(child, level + 1);
    };
    for (const root of rootsQuery.data.value?.items || []) walk(root, 0);
    return { meta, rows, expanded };
  });
  const expandedTreeIds = computed(() => treeLayout.value.expanded);

  // Les vues de premier niveau rechargées (écriture, invalidation) : les nœuds dépliés se relisent.
  watch(() => [groupsQuery.data.value, rootsQuery.data.value], () => { generation.value += 1; });
  watch(toLoad, (list) => {
    for (const { path, node, treeId } of list) void loadNode(path, node, treeId);
  }, { immediate: true });

  // Regroupement ou vue arbre : le nombre de lignes du domaine (les effectifs des groupes d'un lien
  // multiple compteraient deux fois une ligne de deux groupes ; l'arbre ne pagine que ses racines).
  const countQuery = useQuery({
    queryKey: computed(() => ['genericList', resource(), { total: fullDomain.value }] as const),
    queryFn: () => searchGenericList(resource(), { domain: fullDomain.value, fields: ['id'], offset: 0, limit: 1 }),
    enabled: computed(() => isActive.value && (grouped.value || !!treeField.value)),
    placeholderData: sameResource,
    shallow: true,
    retry: false,
    staleTime: LIST_STALE_TIME,
  }, queryClient);

  // --- Sorties ------------------------------------------------------------------------------
  const activeQuery = computed(() => (grouped.value ? groupsQuery : treeField.value ? rootsQuery : pageQuery));
  const error = computed<ListDataError | null>(() => {
    const query = activeQuery.value;
    return query.isError.value ? asError(query.error.value) : null;
  });

  return {
    kind: 'server',
    rows: computed(() => pageQuery.data.value?.items || []),
    total: computed(() => (grouped.value || treeField.value
      ? countQuery.data.value?.total ?? 0
      : pageQuery.data.value?.total ?? 0)),
    groups,
    groupTotal: computed(() => groupsQuery.data.value?.length ?? 0),
    treeRows: computed(() => treeLayout.value.rows),
    treeRootTotal: computed(() => rootsQuery.data.value?.total ?? 0),
    treeMeta: (id) => treeLayout.value.meta.get(id) || null,
    loading: computed(() => activeQuery.value.isPending.value && !activeQuery.value.isError.value),
    fetching: computed(() => activeQuery.value.isFetching.value),
    error,
    allIds: () => searchGenericIds(resource(), { filters: spec().filters, domain: searchDomain.value }),
    loadMore,
  };
}
