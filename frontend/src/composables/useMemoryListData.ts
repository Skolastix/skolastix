// Source de données « mémoire » d'une liste (composables/listData.ts) : des lignes déjà dans le
// navigateur — liste intégrée d'un formulaire en cours de saisie, lignes d'un assistant, ressource
// virtuelle que le serveur ne sait pas chercher. Petits volumes par nature : filtre, tri, regroupement
// et pagination se font ici, sans requête. Toute liste d'une RESSOURCE passe par la source serveur
// (useServerListData.ts) : ce code n'est jamais le moteur de recherche d'une table.
import { computed, type Ref } from 'vue';
import { $gettext } from '../i18n';
import { localDateOfTimestamp, mondayOfWeek } from '../utils/date';
import { evaluateDomain } from '../utils/domain';
import { sortByOrder } from '../utils/fieldExpressions';
import { fallbackRelationLabel, relationNamesOf } from '../utils/relationNames';
import {
  formatDateGroupLabel, type DateGroupGranularity, type GroupByLevel, type ListData, type ListDataState,
  type ListGroupNode, type ListRow, type TreeMeta,
} from './listData';

/** Ce que la source mémoire lit d'un champ (FieldDef de GenericList). */
export interface MemoryFieldInfo {
  key: string;
  type?: string;
  options?: Array<{ value: unknown; label: string }>;
  resource?: string;
  dateTime?: boolean;
}

export interface MemoryListHelpers {
  field: (key: string) => MemoryFieldInfo | undefined;
  /** Valeur affichée d'une cellule (libellé d'option, nom d'un lien…), pour trier et regrouper. */
  displayValue: (item: ListRow, key: string) => string;
}

const NULL_BUCKET = '\u0000__null__';
const TREE_ROOT = '__tree_root__';

function truncateDate(iso: string, granularity: DateGroupGranularity): string {
  const d = new Date(iso + 'T00:00:00');
  if (isNaN(d.getTime())) return iso;
  switch (granularity) {
    case 'day':
      return iso;
    case 'week':
      return mondayOfWeek(iso);
    case 'month':
      return iso.slice(0, 7);
    case 'quarter':
      return `${d.getFullYear()}-T${Math.floor(d.getMonth() / 3) + 1}`;
    case 'year':
      return String(d.getFullYear());
  }
}

// Colonne triée sur ce qu'elle affiche (libellé d'une option, nom d'un lien) et non sur sa valeur.
function sortsByLabel(field: MemoryFieldInfo | undefined): boolean {
  return Boolean(field && (field.type === 'select' || field.options || field.resource));
}

// Comparaison de deux valeurs non vides d'une colonne : texte selon la langue, nombre sinon.
function compareRaw(a: unknown, b: unknown): number {
  if (typeof a === 'string') return a.localeCompare(String(b));
  return Number(a) - Number(b);
}

export function useMemoryListData(items: Ref<ListRow[]> | (() => ListRow[]), state: ListDataState, helpers: MemoryListHelpers): ListData {
  const source = () => (typeof items === 'function' ? items() : items.value) || [];

  // 1. Filtre (évaluateur des conditions, utils/domain.ts) puis tri. Un domaine invalide ne vide
  // jamais la liste : il est ignoré.
  const filtered = computed<ListRow[]>(() => {
    const domain = state.domain();
    let result: ListRow[];
    if (!domain.length) {
      result = [...source()];
    } else {
      try {
        const ctx = { isDateTime: (key: string) => helpers.field(key)?.dateTime === true };
        result = source().filter((item) => evaluateDomain(item, domain, ctx));
      } catch (error) {
        console.warn('Domaine de filtre invalide, filtrage ignoré.', error);
        result = [...source()];
      }
    }
    const sort = state.sort();
    const defaultOrder = state.defaultOrder();
    if (!sort && defaultOrder) {
      result = sortByOrder(result, defaultOrder, (item, key) => (sortsByLabel(helpers.field(key)) ? helpers.displayValue(item, key) : item[key]));
    }
    if (sort) {
      const { key, desc } = sort;
      const byLabel = sortsByLabel(helpers.field(key));
      result.sort((a, b) => {
        const valA = a[key];
        const valB = b[key];
        if (valA === undefined || valA === null) return 1;
        if (valB === undefined || valB === null) return -1;
        if (byLabel) {
          const displayA = helpers.displayValue(a, key);
          const displayB = helpers.displayValue(b, key);
          return desc ? displayB.localeCompare(displayA) : displayA.localeCompare(displayB);
        }
        return desc ? compareRaw(valB, valA) : compareRaw(valA, valB);
      });
    }
    return result;
  });

  const pageSlice = <T>(list: T[]): T[] => {
    const perPage = state.perPage();
    if (perPage === null) return list;
    const start = (state.page() - 1) * perPage;
    return list.slice(start, start + perPage);
  };

  // 2. Regroupement — libellés d'une relation lus dans les lignes (`relation_names`).
  const rowRelationLabels = computed<Record<string, string>>(() => {
    const labels: Record<string, string> = {};
    const keys = state.groupBy().map((level) => level.key).filter((key) => !!helpers.field(key)?.resource);
    if (!keys.length) return labels;
    for (const row of filtered.value) {
      for (const key of keys) {
        for (const [id, name] of Object.entries(relationNamesOf(row, key))) labels[`${key}/${id}`] = name;
      }
    }
    return labels;
  });

  function bucketOf(level: GroupByLevel, rawValue: unknown): { key: string; label: string; value: unknown } {
    if (rawValue === null || rawValue === undefined) return { key: NULL_BUCKET, label: $gettext('Aucune valeur'), value: null };
    const field = helpers.field(level.key);
    if ((field?.type === 'date' || field?.dateTime) && level.granularity) {
      // Une date-heure est en UTC (horodatage du serveur) : son jour est celui de l'heure locale.
      const day = field?.dateTime ? localDateOfTimestamp(String(rawValue)) : String(rawValue);
      const truncated = truncateDate(day, level.granularity);
      return { key: truncated, label: formatDateGroupLabel(truncated, level.granularity), value: truncated };
    }
    if (field?.resource && !field.options?.some((o) => String(o.value) === String(rawValue))) {
      const label = rowRelationLabels.value[`${level.key}/${rawValue}`] ?? fallbackRelationLabel(rawValue);
      return { key: String(rawValue), label, value: rawValue };
    }
    const label = helpers.displayValue({ [level.key]: rawValue }, level.key) || String(rawValue);
    return { key: String(rawValue), label, value: rawValue };
  }

  // Une liste multiple (many2many) met la ligne dans le groupe de chacune de ses valeurs, et dans
  // « Aucune valeur » si elle est vide, comme le regroupement par many2many d'Odoo. Groupes rangés par
  // libellé, « Aucune valeur » en dernier.
  interface Bucket { value: unknown; label: string; rows: ListRow[] }
  function buckets(rows: ListRow[], level: GroupByLevel): Bucket[] {
    const map = new Map<string, Bucket>();
    const multiple = helpers.field(level.key)?.type === 'multiselect';
    for (const row of rows) {
      const raw = row[level.key];
      const values = multiple ? (Array.isArray(raw) && raw.length > 0 ? raw : [null]) : [raw];
      for (const rawValue of values) {
        const { key, label, value } = bucketOf(level, rawValue);
        let bucket = map.get(key);
        if (!bucket) map.set(key, (bucket = { value, label, rows: [] }));
        bucket.rows.push(row);
      }
    }
    return [...map.values()].sort((a, b) => {
      if (a.value === null && b.value === null) return 0;
      if (a.value === null) return 1;
      if (b.value === null) return -1;
      return a.label.localeCompare(b.label, undefined, { numeric: true, sensitivity: 'base' });
    });
  }

  function aggregate(key: string, rows: ListRow[]): number {
    const values = rows.map((r) => r[key]).filter((v): v is number => typeof v === 'number');
    const sum = values.reduce((acc, v) => acc + v, 0);
    if (state.aggregatorOf(key) !== 'avg') return sum;
    if (!values.length) return 0;
    const avg = sum / values.length;
    return helpers.field(key)?.type === 'duration' ? Math.round(avg) : Math.round(avg * 100) / 100;
  }

  function buildNode(level: number, bucket: Bucket, ancestors: unknown[], levels: GroupByLevel[]): ListGroupNode {
    const values = [...ancestors, bucket.value];
    const last = level === levels.length - 1;
    const subtotals: Record<string, number> = {};
    for (const key of state.subtotalColumns()) subtotals[key] = aggregate(key, bucket.rows);
    return {
      level, fieldKey: levels[level].key, rawValue: bucket.value, label: bucket.label,
      path: JSON.stringify(values), count: bucket.rows.length, subtotals,
      children: last ? null : buckets(bucket.rows, levels[level + 1]).map((b, _index, all) => ({ ...buildNode(level + 1, b, values, levels), siblings: all.length })),
      rows: last ? bucket.rows : null,
    };
  }

  const groupTree = computed<ListGroupNode[]>(() => {
    const levels = state.groupBy();
    if (!levels.length) return [];
    return buckets(filtered.value, levels[0]).map((b) => buildNode(0, b, [], levels));
  });

  // 3. Vue arbre : une ligne dont le parent n'est pas dans le jeu filtré devient une racine.
  const treeChildren = computed(() => {
    const map = new Map<unknown, ListRow[]>();
    const field = state.treeBy();
    if (!field) return map;
    const ids = new Set(filtered.value.map((r) => r.id));
    for (const row of filtered.value) {
      const parentId = row[field];
      const key = parentId === null || parentId === undefined || !ids.has(parentId) ? TREE_ROOT : parentId;
      if (!map.has(key)) map.set(key, []);
      map.get(key)!.push(row);
    }
    return map;
  });
  const treeRoots = computed(() => treeChildren.value.get(TREE_ROOT) || []);
  const treeMetaById = computed(() => {
    const meta = new Map<unknown, TreeMeta>();
    if (!state.treeBy()) return meta;
    const children = treeChildren.value;
    const walk = (parent: unknown, level: number) => {
      for (const row of children.get(parent) || []) {
        meta.set(row.id, { level, hasChildren: children.has(row.id), expanded: state.isTreeNodeExpanded(row.id, level) });
        walk(row.id, level + 1);
      }
    };
    walk(TREE_ROOT, 0);
    return meta;
  });
  const treeRows = computed(() => {
    if (!state.treeBy()) return [];
    const children = treeChildren.value;
    const result: ListRow[] = [];
    const walk = (row: ListRow, level: number) => {
      result.push(row);
      if (children.has(row.id) && state.isTreeNodeExpanded(row.id, level)) {
        for (const child of children.get(row.id)!) walk(child, level + 1);
      }
    };
    for (const root of pageSlice(treeRoots.value)) walk(root, 0);
    return result;
  });

  return {
    kind: 'memory',
    rows: computed(() => pageSlice(filtered.value)),
    total: computed(() => filtered.value.length),
    // Groupes de la page ; `siblings` : leur nombre (garde-fou du dépliage d'office).
    groups: computed(() => pageSlice(groupTree.value).map((node, _index, page) => ({ ...node, siblings: page.length }))),
    groupTotal: computed(() => groupTree.value.length),
    treeRows,
    treeRootTotal: computed(() => treeRoots.value.length),
    treeMeta: (id) => treeMetaById.value.get(id) || null,
    loading: computed(() => false),
    fetching: computed(() => false),
    error: computed(() => null),
    allIds: async () => filtered.value.map((row) => row.id as number | string),
    loadMore: () => {},
  };
}
