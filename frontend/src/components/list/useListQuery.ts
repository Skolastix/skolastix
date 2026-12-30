// Requête de la liste générique (architecture.md § 15.AY, § 15.AT) : tri, pagination, et la source
// de données (composables/listData.ts) qui sert les lignes — le serveur pour la liste d'une
// ressource (domaine, ordre, page, groupes et sous-totaux calculés par lui), la mémoire pour une
// liste intégrée, des lignes d'assistant ou une ressource virtuelle. La liste décrit son état
// (domaine, tri, page, regroupement, arbre déplié) et lit les mêmes sorties, quelle que soit la
// source. Porte aussi le fenêtrage virtuel du mode « Tout ». Sorti de GenericList.vue (audit
// d'architecture GEN-1, étape 3) sans changement de comportement.
import { computed, ref, type ComputedRef, type Ref } from 'vue';
import { pickListData, serverDomainOf, type GroupByLevel, type ListData, type ListDataState, type ListGroupNode } from '../../composables/listData';
import { useMemoryListData } from '../../composables/useMemoryListData';
import { useServerListData, type ServerListSource } from '../../composables/useServerListData';
import type { DomainNode } from '../../utils/domain';
import type { ListConfig, FieldDef, ListItem } from './listTypes';

export interface ListQuerySource {
  items?: ListItem[];
  source?: ServerListSource | null;
  draftRows?: ListItem[];
  listConfig?: ListConfig;
}

export interface ListQueryOptions {
  isServerList: ComputedRef<boolean>;
  getFieldDef: (key: string) => FieldDef | undefined;
  getDisplayValue: (item: ListItem, key: string) => string;
  isColumnSortable: (key: string) => boolean;
  activeDomain: ComputedRef<DomainNode>;
  filtersReady: Ref<boolean>;
  internalGroupBy: Ref<GroupByLevel[]>;
  isGrouped: ComputedRef<boolean>;
  isPathExpanded: (path: string, level: number, siblings: number) => boolean;
  /** Dépliage d'office des groupes et son garde-fou (useListGrouping.ts). */
  autoExpand: () => { level: number; maxGroups: number };
  isTreeMode: ComputedRef<boolean>;
  isTreeNodeExpanded: (id: unknown, level: number) => boolean;
  subtotalColumns: ComputedRef<string[]>;
  columnAggregator: (key: string) => 'sum' | 'avg';
  // Zone défilante de la table (fenêtrage virtuel du mode « Tout »).
  tableWrapperRef: Ref<HTMLElement | null>;
}

// Pagination — PAGINATION_ALL est un SENTINEL de position dans le sélecteur "Afficher N par page"
// ("Tout"), jamais une taille de page réelle : chaque endroit qui pagine sur perPage doit d'abord
// tester isUnlimitedPerPage et renvoyer l'ensemble COMPLET, non tronqué, sans jamais s'en servir
// comme borne de .slice()/Math.min() — une ressource peut légitimement dépasser cette valeur.
// listConfig.enableFrontEndPagination === false force ce sentinel dès l'initialisation ; voir aussi
// la restauration depuis l'URL (useListUrlState.ts), qui applique la même contrainte.
export const PAGINATION_ALL = 10000;
// Options valides du sélecteur "Afficher N par page" (ListPagination.vue) — sert aussi à valider un
// perPage restauré depuis l'URL : une valeur inconnue retombe sur 30 plutôt que de désynchroniser le
// <select>.
export const PER_PAGE_OPTIONS = [10, 20, 30, 50, 100, PAGINATION_ALL];

const ROW_HEIGHT = 44; // Hauteur estimée d'une ligne
const OVERSCAN = 10; // Nombre de lignes pré-rendues hors écran

export function useListQuery(props: ListQuerySource, options: ListQueryOptions) {
  const { isServerList, getFieldDef, isGrouped, isTreeMode, tableWrapperRef } = options;

  // --- Tri ---
  const sortBy = ref<string | null>(null);
  const sortDesc = ref(false);

  function toggleSort(key: string) {
    if (!options.isColumnSortable(key)) return;
    if (sortBy.value === key) {
      if (!sortDesc.value) {
        sortDesc.value = true;
      } else {
        sortBy.value = null;
        sortDesc.value = false;
      }
    } else {
      sortBy.value = key;
      sortDesc.value = false;
    }
  }

  // --- Pagination ---
  const currentPage = ref(1);
  const perPage = ref(props.listConfig?.enableFrontEndPagination === false ? PAGINATION_ALL : 30);
  const isUnlimitedPerPage = computed(() => perPage.value === PAGINATION_ALL);

  // --- Source de données ---
  const listState: ListDataState = {
    // Au serveur, une date-heure filtrée par jour devient l'intervalle de ce jour local (en UTC).
    domain: () => (isServerList.value
      ? serverDomainOf(options.activeDomain.value, (key) => getFieldDef(key)?.dateTime === true)
      : options.activeDomain.value),
    sort: () => (sortBy.value ? { key: sortBy.value, desc: sortDesc.value } : null),
    defaultOrder: () => props.listConfig?.defaultOrder,
    page: () => currentPage.value,
    perPage: () => (isUnlimitedPerPage.value ? null : perPage.value),
    groupBy: () => options.internalGroupBy.value,
    treeBy: () => (isTreeMode.value ? props.listConfig?.treeBy ?? null : null),
    subtotalColumns: () => (isGrouped.value ? options.subtotalColumns.value : []),
    aggregatorOf: (key: string) => options.columnAggregator(key),
    isGroupExpanded: (path: string, level: number, siblings: number) => options.isPathExpanded(path, level, siblings),
    autoExpand: () => options.autoExpand(),
    isTreeNodeExpanded: (id: unknown, level: number) => options.isTreeNodeExpanded(id, level),
  };
  // Les deux sources existent ; seule celle qui sert la liste travaille (pickListData) : la même
  // instance peut passer d'une ressource virtuelle à une ressource réelle.
  const listData: ListData = pickListData(
    () => isServerList.value,
    useServerListData(() => props.source ?? { resource: '' }, listState, {
      displayValue: (key, value) => options.getDisplayValue({ [key]: value }, key),
    }, () => isServerList.value && options.filtersReady.value),
    useMemoryListData(() => (isServerList.value ? [] : props.items || []), listState, {
      field: (key) => getFieldDef(key),
      displayValue: options.getDisplayValue,
    }),
  );

  // Nombre de lignes qui vérifient le filtre (badge « N éléments sur T », « Tout sélectionner T »).
  const listTotal = computed(() => listData.total.value + (isServerList.value ? (props.draftRows || []).length : 0));
  // Filtre que le serveur refuse (400 : filtre enregistré devenu invalide, champ qui n'est plus
  // filtrable…) : un message clair à la place des lignes, jamais un écran cassé.
  const listError = computed(() => listData.error.value);

  // Lignes de la page (toutes avec « Tout ») : celles de la source, précédées des brouillons d'une
  // liste servie par le serveur (lignes pas encore enregistrées, hors domaine et hors ordre).
  const pageRows = computed<ListItem[]>(() => {
    const drafts = isServerList.value ? props.draftRows || [] : [];
    return drafts.length ? [...drafts, ...listData.rows.value] : listData.rows.value;
  });

  // Lignes chargées, par identifiant (page, lignes des groupes dépliés, nœuds de l'arbre, brouillons) :
  // la sélection, les actions groupées et la copie les lisent sans requête.
  const loadedRowsById = computed(() => {
    const map = new Map<unknown, ListItem>();
    for (const row of props.draftRows || []) map.set(row.id, row);
    for (const row of listData.rows.value) map.set(row.id, row);
    for (const row of listData.treeRows.value) map.set(row.id, row);
    const walk = (nodes: ListGroupNode[]) => {
      for (const node of nodes) {
        for (const row of node.rows || []) map.set(row.id, row);
        if (node.children) walk(node.children);
      }
    };
    walk(listData.groups.value);
    return map;
  });

  // --- Fenêtrage virtuel (« Tout ») ---
  // En mode groupé, la pagination porte sur le nombre de groupes de premier niveau (typiquement bien
  // plus petit que le nombre de lignes brutes) — le fenêtrage virtuel, conçu pour une liste PLATE de
  // nombreuses lignes, ne s'applique donc jamais en mode groupé. Limitation v1 assumée : aucune
  // virtualisation À L'INTÉRIEUR d'un groupe déplié, même très grand.
  const isVirtualMode = computed(() => isUnlimitedPerPage.value && !isGrouped.value && !isTreeMode.value);
  const scrollTop = ref(0);
  // Tableau défilé vers le bas : l'en-tête, figé, porte une ombre légère qui le détache des lignes.
  const tableScrolled = ref(false);

  function onScroll(e: Event) {
    const top = (e.target as HTMLElement).scrollTop;
    tableScrolled.value = top > 0;
    if (isVirtualMode.value) scrollTop.value = top;
  }

  const virtualStartIndex = computed(() => {
    if (!isVirtualMode.value) return 0;
    return Math.max(0, Math.floor(scrollTop.value / ROW_HEIGHT) - OVERSCAN);
  });

  const virtualEndIndex = computed(() => {
    if (!isVirtualMode.value) return pageRows.value.length;
    // Hauteur de la zone supposée de 800 px tant qu'elle n'est pas mesurée.
    const containerHeight = tableWrapperRef.value ? tableWrapperRef.value.clientHeight : 800;
    const visibleCount = Math.ceil(containerHeight / ROW_HEIGHT) + (OVERSCAN * 2);
    return Math.min(pageRows.value.length, virtualStartIndex.value + visibleCount);
  });

  const virtualPaddingTop = computed(() => virtualStartIndex.value * ROW_HEIGHT);
  const virtualPaddingBottom = computed(() => (pageRows.value.length - virtualEndIndex.value) * ROW_HEIGHT);

  // Pagination : sur les groupes de premier niveau quand le regroupement est actif, sur les racines en
  // vue arbre (un enfant déplié n'est jamais coupé sur la page suivante), sur les lignes sinon.
  const totalPages = computed(() => {
    if (isUnlimitedPerPage.value) return 1;
    if (isGrouped.value) return Math.ceil(listData.groupTotal.value / perPage.value) || 1;
    if (isTreeMode.value) return Math.ceil(listData.treeRootTotal.value / perPage.value) || 1;
    return Math.ceil(listTotal.value / perPage.value);
  });

  const paginatedItems = computed(() => (
    isVirtualMode.value ? pageRows.value.slice(virtualStartIndex.value, virtualEndIndex.value) : pageRows.value
  ));

  const displayedItems = computed(() => (isTreeMode.value ? listData.treeRows.value : paginatedItems.value));

  return {
    sortBy, sortDesc, toggleSort, currentPage, perPage, isUnlimitedPerPage,
    listData, listTotal, listError, pageRows, loadedRowsById,
    isVirtualMode, tableScrolled, onScroll, virtualStartIndex, virtualPaddingTop, virtualPaddingBottom,
    totalPages, paginatedItems, displayedItems,
  };
}

export type ListQuery = ReturnType<typeof useListQuery>;
