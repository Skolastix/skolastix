// Source de données d'une liste (GenericList.vue) — audit SEP-5 temps 2, architecture.md § 15.AT.
//
// Une SEULE interface, deux implémentations :
// - **serveur** (`useServerListData`) : toute liste d'une ressource, petites tables comprises — le
//   domaine, l'ordre, la page, les groupes et leurs agrégats sont calculés par le serveur (`?domain=`,
//   `order=`, `skip/limit`, `read_group`) ; les lignes d'un groupe et les enfants d'un nœud d'arbre se
//   chargent quand on le déplie ;
// - **mémoire** (`useMemoryListData`) : des lignes qui ne sont pas (encore) en base ou que le serveur
//   ne sait pas chercher — liste intégrée d'un formulaire en cours de saisie, lignes d'un assistant,
//   ressource virtuelle sans domaine (TRMD, lignes de qualité…) —, petites par nature ; filtre, tri et
//   regroupement simples, dans le navigateur.
//
// La liste ne sait pas laquelle elle a : elle lit les mêmes sorties (lignes de la page, total, groupes
// de premier niveau, enfants d'un nœud) et décrit son état par les mêmes entrées.
import { computed, type ComputedRef } from 'vue';
import { $gettext } from '../i18n';
import { isoWeekOf } from '../utils/date';
import type { DomainNode } from '../utils/domain';

/** Une ligne d'une liste : un enregistrement de l'API générique, aux champs connus à l'exécution. */
export type ListRow = Record<string, unknown>;

/** Granularité d'un regroupement par date (`champ:granularité`) — mois par défaut, comme Odoo. */
export type DateGroupGranularity = 'day' | 'week' | 'month' | 'quarter' | 'year';

/** Un niveau de regroupement : le champ, et la granularité d'un champ date. */
export interface GroupByLevel {
  key: string;
  granularity?: DateGroupGranularity;
}

/** Entrée `champ[:granularité]` d'un niveau (URL, `listConfig.groupBy`, `read_group`). */
export function groupBySpec(level: GroupByLevel): string {
  return level.granularity ? `${level.key}:${level.granularity}` : level.key;
}

/**
 * Un groupe affiché : son niveau, son libellé, son effectif (nombre de LIGNES, comme Odoo), ses
 * sous-totaux, et — une fois chargés — ses sous-groupes (`children`, pas au dernier niveau) ou ses
 * lignes (`rows`, au dernier niveau). `null` : pas encore chargés (groupe replié, ou chargement en
 * cours côté serveur).
 */
export interface ListGroupNode {
  level: number;
  fieldKey: string;
  rawValue: unknown;
  label: string;
  /** Clé stable (valeurs brutes des ancêtres et du groupe) : survit aux rechargements. */
  path: string;
  count: number;
  subtotals: Record<string, number>;
  /** Domaine des lignes du groupe (serveur, `__domain` de `read_group`). */
  domain?: DomainNode;
  children: ListGroupNode[] | null;
  rows: ListRow[] | null;
  /** Lignes du groupe non chargées (au-delà de la taille de page) : « Voir plus » les charge. */
  remaining?: number;
  loading?: boolean;
  /** Nombre de groupes affichés avec lui (la page de groupes, ou les sous-groupes de son parent) :
   *  au-delà de `listConfig.autoExpandMaxGroups`, aucun n'est déplié d'office. */
  siblings?: number;
}

/** Ordre demandé par la liste : la colonne triée, sinon l'ordre par défaut de l'écran. */
export interface ListOrder {
  key: string;
  desc: boolean;
}

/** L'état de la liste, lu par la source (getters réactifs). */
export interface ListDataState {
  domain: () => DomainNode;
  sort: () => ListOrder | null;
  /** `listConfig.defaultOrder` (« begin_date desc, id »), quand aucune colonne n'est triée. */
  defaultOrder: () => string | undefined;
  page: () => number;
  /** Lignes par page ; `null` : toutes (« Tout »). */
  perPage: () => number | null;
  groupBy: () => GroupByLevel[];
  /** Champ de la vue arbre (`listConfig.treeBy`) quand elle est active, sinon `null`. */
  treeBy: () => string | null;
  /** Colonnes dont un groupe affiche le sous-total. */
  subtotalColumns: () => string[];
  /** Agrégat d'une colonne (somme par défaut, ou moyenne). */
  aggregatorOf: (key: string) => 'sum' | 'avg';
  /** Un groupe est-il déplié ? `siblings` : nombre de groupes affichés avec lui (garde-fou). */
  isGroupExpanded: (path: string, level: number, siblings: number) => boolean;
  /** Dépliage d'office (`listConfig.autoExpandLevel`) et son garde-fou (`autoExpandMaxGroups`) :
   *  la source serveur lit les lignes des groupes dépliés d'office avec les groupes (`expand`). */
  autoExpand: () => { level: number; maxGroups: number };
  /** Un nœud de l'arbre est-il déplié ? */
  isTreeNodeExpanded: (id: unknown, level: number) => boolean;
}

/** Erreur d'une source : un 400 est une demande que le serveur refuse (filtre devenu invalide). */
export interface ListDataError {
  status: number;
  message: string;
}

/** Métadonnées d'une ligne de la vue arbre. */
export interface TreeMeta {
  level: number;
  hasChildren: boolean;
  expanded: boolean;
}

export interface ListData {
  readonly kind: 'server' | 'memory';
  /** Lignes de la page (toutes avec « Tout ») — mode plat. */
  rows: ComputedRef<ListRow[]>;
  /** Nombre de lignes qui vérifient le domaine. */
  total: ComputedRef<number>;
  /** Groupes de premier niveau de la page (regroupement actif). */
  groups: ComputedRef<ListGroupNode[]>;
  /** Nombre de groupes de premier niveau (pagination du regroupement). */
  groupTotal: ComputedRef<number>;
  /** Vue arbre : lignes affichées dans l'ordre (racines de la page, enfants des nœuds dépliés). */
  treeRows: ComputedRef<ListRow[]>;
  /** Vue arbre : nombre de racines (pagination de l'arbre). */
  treeRootTotal: ComputedRef<number>;
  treeMeta: (id: unknown) => TreeMeta | null;
  /** Premier chargement (aucune ligne à montrer encore). */
  loading: ComputedRef<boolean>;
  /** Rechargement en cours, la page précédente restant affichée. */
  fetching: ComputedRef<boolean>;
  error: ComputedRef<ListDataError | null>;
  /** Identifiants de TOUTES les lignes qui vérifient le domaine (sélection « les N lignes »). */
  allIds: () => Promise<Array<number | string>>;
  /** Charge la suite des lignes d'un groupe (« Voir plus »). */
  loadMore: (node: ListGroupNode) => void;
}

const MONTH_LABELS = () => [$gettext('Janvier'), $gettext('Février'), $gettext('Mars'), $gettext('Avril'), $gettext('Mai'), $gettext('Juin'), $gettext('Juillet'), $gettext('Août'), $gettext('Septembre'), $gettext('Octobre'), $gettext('Novembre'), $gettext('Décembre')];

/**
 * Libellé d'un groupe de dates, à partir de sa valeur : « 2026-03-14 » (jour), le lundi de la
 * semaine (« W11 2026 », semaine ISO, comme Odoo), « 2026-03 » ou le premier du mois (« Mars
 * 2026 »), « 2026-T1 » (trimestre), « 2026 » ou le 1er janvier (année) — la mémoire tronque la date,
 * le serveur (`read_group`) renvoie le premier jour de la période.
 */
export function formatDateGroupLabel(value: string, granularity: DateGroupGranularity): string {
  switch (granularity) {
    case 'day':
      return value.slice(0, 10);
    case 'week': {
      const { week, year } = isoWeekOf(value.slice(0, 10));
      return $gettext('W%{week} %{year}', { week: String(week), year: String(year) });
    }
    case 'month': {
      const [y, m] = value.split('-');
      return `${MONTH_LABELS()[Number(m) - 1] || m} ${y}`;
    }
    case 'quarter': {
      const [year, quarter] = value.split('-T');
      return $gettext('%{year} - T%{quarter}', { year, quarter });
    }
    case 'year':
      return value.slice(0, 4);
  }
}

/** Ordre d'une liste au format d'Odoo (« name desc ») : la colonne triée, sinon l'ordre par défaut. */
export function orderString(sort: ListOrder | null, defaultOrder?: string): string | null {
  if (sort) return `${sort.key}${sort.desc ? ' desc' : ''}`;
  return defaultOrder?.trim() || null;
}

/**
 * Un domaine en UNE expression : les termes de premier niveau, implicitement en ET, reçoivent leurs
 * `&` explicites (`[A, B]` → `['&', A, B]`). Nécessaire avant de combiner des domaines en OU :
 * `['|', A, B, C]` vaudrait `(A ou B) et C`, pas `A ou (B et C)`.
 */
export function normalizeDomain(domain: DomainNode): DomainNode {
  let expressions = 0;
  let pending = 0;
  for (const token of domain) {
    if (pending === 0) expressions += 1;
    else pending -= 1;
    if (token === '&' || token === '|') pending += 2;
    else if (token === '!') pending += 1;
  }
  return expressions > 1 ? ([...new Array(expressions - 1).fill('&'), ...domain] as DomainNode) : [...domain];
}

/** Conjonction de domaines (termes vides ignorés) : en notation préfixée, des expressions
 *  juxtaposées sont en ET. */
export function andDomain(...domains: Array<DomainNode | null | undefined>): DomainNode {
  return domains.filter((domain): domain is DomainNode => !!domain && domain.length > 0).flat() as DomainNode;
}

/** Disjonction de domaines (termes vides ignorés) : chacun ramené à une expression. */
export function orDomain(...domains: Array<DomainNode | null | undefined>): DomainNode {
  const parts = domains.filter((domain): domain is DomainNode => !!domain && domain.length > 0).map(normalizeDomain);
  if (parts.length <= 1) return parts[0] ?? [];
  return [...new Array(parts.length - 1).fill('|'), ...parts.flat()] as DomainNode;
}

/**
 * L'une ou l'autre source, selon `useServer` (réactif) : une même liste peut afficher une ressource
 * virtuelle (mémoire) puis une ressource réelle (serveur) sans être recréée — la source inactive ne
 * fait aucune requête et ne calcule rien.
 */
export function pickListData(useServer: () => boolean, server: ListData, memory: ListData): ListData {
  const pick = () => (useServer() ? server : memory);
  return {
    get kind() { return pick().kind; },
    rows: computed(() => pick().rows.value),
    total: computed(() => pick().total.value),
    groups: computed(() => pick().groups.value),
    groupTotal: computed(() => pick().groupTotal.value),
    treeRows: computed(() => pick().treeRows.value),
    treeRootTotal: computed(() => pick().treeRootTotal.value),
    treeMeta: (id) => pick().treeMeta(id),
    loading: computed(() => pick().loading.value),
    fetching: computed(() => pick().fetching.value),
    error: computed(() => pick().error.value),
    allIds: () => pick().allIds(),
    loadMore: (node) => pick().loadMore(node),
  };
}

// --- Date-heure : le jour local de l'utilisateur, en bornes UTC --------------------------------

/** Instant UTC (« AAAA-MM-JJTHH:MM:SS », sans fuseau, comme les horodatages du serveur) du début du
 *  jour local `day` (« AAAA-MM-JJ »), décalé de `offsetDays` jours. */
function utcStartOfLocalDay(day: string, offsetDays = 0): string {
  const [y, m, d] = day.slice(0, 10).split('-').map(Number);
  return new Date(y, m - 1, d + offsetDays).toISOString().slice(0, 19);
}

/**
 * Domaine envoyé au serveur : une condition sur une date-heure (`create_date`…) saisie comme un JOUR
 * (le filtre la présente comme une date) devient l'intervalle de ce jour en heure locale, exprimé en
 * UTC — le serveur compare des horodatages UTC (architecture.md § 5.I). « = 28/12 » trouve tout ce
 * qui a été créé ce jour-là pour l'utilisateur, comme le fait l'évaluateur en mémoire.
 */
export function serverDomainOf(domain: DomainNode, isDateTime: (field: string) => boolean): DomainNode {
  const result: unknown[] = [];
  for (const token of domain) {
    if (!Array.isArray(token)) {
      result.push(token);
      continue;
    }
    const [field, op, value] = token as [string, string, unknown];
    if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value) || !isDateTime(field)) {
      result.push(token);
      continue;
    }
    const start = utcStartOfLocalDay(value);
    const end = utcStartOfLocalDay(value, 1);
    switch (op) {
      case '=': result.push('&', [field, '>=', start], [field, '<', end]); break;
      case '!=': result.push('|', [field, '<', start], [field, '>=', end]); break;
      case '>': result.push([field, '>=', end]); break;
      case '>=': result.push([field, '>=', start]); break;
      case '<': result.push([field, '<', start]); break;
      case '<=': result.push([field, '<', end]); break;
      default: result.push(token);
    }
  }
  return result as DomainNode;
}
