// Calculs des tuiles du tableau de bord (panneau GenericDashboard, architecture.md § 28.Q).
//
// Fonctions pures, sans Vue. Une étape et un point à traiter ne lisent que des NOMBRES de lignes
// (`CountOf` : la ressource et un domaine) : le tableau de bord et le menu guidé les demandent au
// serveur (services/tileData.ts, audit SEP-5 temps 2), avec le domaine même que la liste qu'ouvre la
// tuile — une tuile affiche donc toujours le nombre de lignes de cette liste. Un anneau ou des
// statistiques lisent les enregistrements d'une ressource virtuelle (TRMD, lignes de qualité), que le
// serveur ne sait pas regrouper : ils restent calculés ici, avec `evaluateDomain`.
import { evaluateDomain, type DomainNode } from './domain';
import type { MenuNode, PanelConfig, TileConfig as UiTileConfig } from '../types/ui';
import { flattenPanels } from './panels';
import { isRecord } from './records';
import { $gettext } from '../i18n';

export type TileType = 'step' | 'counter' | 'donut' | 'stats';
export type Severity = 'blocking' | 'error' | 'warning';
/** Unité d'une valeur numérique : minutes (affichées « 1h30 »), heures, ou simple nombre. */
export type TileUnit = 'minutes' | 'hours' | 'count';

/** Tuile d'un tableau de bord : celle du ui.json (une seule définition, types/ui.ts — `type` : `step`,
 *  `counter`, `donut` ou `stats` ; `screen` : écran ouvert au clic, filtré par le domaine de la tuile ;
 *  `deferred` : chargée après les autres ; `categories` de `groupBy`, pas `groups`, qui est la balise
 *  de droits). */
export type TileConfig = UiTileConfig;

export type StepState = 'todo' | 'running' | 'done';

/** Nombre de lignes de `resource` qui vérifient `domain` ; `undefined` : pas (encore) connu. */
export type CountOf = (resource: string | undefined, domain?: DomainNode | null) => number | undefined;

/** Un nombre de lignes à demander : la ressource et le domaine. */
export interface CountRequest {
  resource: string;
  domain: DomainNode;
}

/** Clé d'un comptage (ressource et domaine), pour le retrouver. */
export function countKey(resource: string | undefined, domain?: DomainNode | null): string {
  return `${resource ?? ''}|${JSON.stringify(domain || [])}`;
}

/** Les comptages d'une étape (commencée, détail, total) ou d'un point à traiter ; rien pour les
 *  autres tuiles, qui lisent des enregistrements (`tileRecordResources`). */
export function tileCountRequests(tile: TileConfig): CountRequest[] {
  if (!tile.resourceKey) return [];
  const resource = tile.resourceKey;
  if (tile.type === 'counter') return [{ resource, domain: tile.domain || [] }];
  if (tile.type !== 'step') return [];
  const requests: CountRequest[] = [{ resource, domain: tile.startedDomain || [] }];
  if (tile.detail?.label) {
    requests.push({ resource, domain: tile.detail.domain || [] }, { resource, domain: tile.detail.totalDomain || [] });
  }
  const seen = new Set<string>();
  return requests.filter((request) => {
    const key = countKey(request.resource, request.domain);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/** Ressources dont une tuile lit les enregistrements (anneau, statistiques, types des modules). */
export function tileRecordResources(tile: TileConfig): string[] {
  return tile.type === 'step' || tile.type === 'counter' ? [] : tileResources(tile);
}

/** Comptage sur des enregistrements déjà chargés (ressource → lignes). */
export function recordsCountOf(records: Record<string, readonly unknown[] | undefined>): CountOf {
  return (resource, domain) => {
    const rows = resource ? records[resource] : undefined;
    return rows ? countMatching(rows, domain) : undefined;
  };
}

const SEVERITY_ORDER: Record<string, number> = { blocking: 0, error: 1, warning: 2 };

/** Ressources lues par une tuile (la sienne et, pour un anneau, celle de la comparaison). */
export function tileResources(tile: TileConfig): string[] {
  const keys = [tile.resourceKey, tile.compare?.resourceKey].filter((key): key is string => !!key);
  return [...new Set(keys)];
}

export function filterRecords<T>(records: readonly T[], domain?: DomainNode | null): readonly T[] {
  if (!domain || domain.length === 0) return records;
  return records.filter((record) => evaluateDomain(record, domain));
}

export function countMatching(records: readonly unknown[], domain?: DomainNode | null): number {
  return filterRecords(records, domain).length;
}

/** Remplace `%{nom}` dans un libellé déjà traduit (même syntaxe que vue3-gettext). */
export function fillTemplate(label: string, values: Record<string, string | number>): string {
  return label.replace(/%\{(\w+)\}/g, (match, name) => (name in values ? String(values[name]) : match));
}

/** Conjonction de deux domaines (notation préfixée, termes de haut niveau implicitement en ET). */
export function andDomains(...domains: (DomainNode | null | undefined)[]): DomainNode {
  return domains.flatMap((domain) => domain || []);
}

// --- Étapes -------------------------------------------------------------------------------

export interface CounterResult {
  tile: TileConfig;
  count: number;
  /** Ressource encore en chargement : `count` n'est pas encore connu (0 en attendant). */
  pending?: boolean;
}

/**
 * État d'une étape : *à faire* si rien ne la commence ; *terminée* si elle est commencée et
 * qu'aucun point à traiter bloquant ou à corriger de cette étape n'est au-dessus de zéro ; *en
 * cours* sinon. Les points « à vérifier » n'empêchent pas une étape d'être terminée.
 */
export function stepState(step: TileConfig, countOf: CountOf, counters: CounterResult[]): StepState {
  if ((countOf(step.resourceKey, step.startedDomain) ?? 0) === 0) return 'todo';
  const open = counters.some((counter) => counter.tile.step === step.id && counter.count > 0
    && (counter.tile.severity === 'blocking' || counter.tile.severity === 'error'));
  return open ? 'running' : 'done';
}

/** Ligne de détail d'une étape : « %{count} / %{total} cours placés ». */
export function stepDetail(step: TileConfig, countOf: CountOf): string {
  if (!step.detail?.label) return '';
  const count = countOf(step.resourceKey, step.detail.domain) ?? 0;
  const total = countOf(step.resourceKey, step.detail.totalDomain) ?? 0;
  return fillTemplate(step.detail.label, { count, total });
}

// --- Points à traiter ---------------------------------------------------------------------

/**
 * Points à traiter à afficher : ceux qui comptent au moins un élément, triés par gravité puis
 * par ordre des étapes (`stepOrder` : id des étapes dans l'ordre de la frise), puis par `sequence`.
 * Le rang ne dépend que de la tuile, jamais du nombre : un point encore en calcul (`pending`) prend
 * donc sa place dès le départ, et la liste ne bouge pas quand il arrive. `keepZero` garde aussi les
 * points à zéro, le temps que les derniers calculs se terminent (GenericDashboard).
 */
export function sortCounters(counters: CounterResult[], stepOrder: string[], { keepZero = false } = {}): CounterResult[] {
  const stepRank = (id?: string) => {
    const index = id ? stepOrder.indexOf(id) : -1;
    return index === -1 ? stepOrder.length : index;
  };
  return counters
    .filter((counter) => counter.pending || keepZero || counter.count > 0)
    .sort((a, b) => (SEVERITY_ORDER[a.tile.severity || 'warning'] ?? 3) - (SEVERITY_ORDER[b.tile.severity || 'warning'] ?? 3)
      || stepRank(a.tile.step) - stepRank(b.tile.step)
      || (a.tile.sequence ?? 0) - (b.tile.sequence ?? 0));
}

// --- Anneau -------------------------------------------------------------------------------

/** Valeur numérique d'un champ d'une ligne (0 si elle est absente ou n'est pas un nombre). */
function numberField(record: unknown, field: string): number {
  return Number(isRecord(record) ? record[field] : undefined) || 0;
}

export function sumField(records: readonly unknown[], field: string): number {
  return records.reduce<number>((total, record) => total + numberField(record, field), 0);
}

/** Convertit une valeur en minutes selon son unité (les heures saisies, par exemple, en Réel). */
export function toMinutes(value: number, unit: TileUnit = 'minutes'): number {
  return unit === 'hours' ? value * 60 : value;
}

export interface DonutData {
  segments: { label: string; value: number; tone: string; share: number }[];
  outside: { label: string; value: number } | null;
  center: number;
  compare: { label: string; needed: number; allowed: number; allowedLabel: string; exceeded: boolean } | null;
}

export function donutData(tile: TileConfig, records: readonly unknown[], compareRecords: readonly unknown[] = []): DonutData {
  const rows = filterRecords(records, tile.domain);
  const segments = (tile.segments || []).map((segment, index) => ({
    label: segment.label,
    value: sumField(rows, segment.field),
    tone: segment.tone || (index === 0 ? 'success' : 'warning'),
    share: 0,
  }));
  const center = segments.reduce((total, segment) => total + segment.value, 0);
  for (const segment of segments) segment.share = center > 0 ? segment.value / center : 0;
  const outside = tile.outside ? { label: tile.outside.label, value: sumField(rows, tile.outside.field) } : null;
  let compare: DonutData['compare'] = null;
  if (tile.compare) {
    const needed = toMinutes(sumField(rows, tile.compare.field), tile.compare.unit || tile.unit || 'minutes');
    const allowed = toMinutes(sumField(compareRecords, tile.compare.allowedField), tile.compare.allowedUnit || 'minutes');
    compare = { label: tile.compare.label, needed, allowed, allowedLabel: tile.compare.allowedLabel || '', exceeded: needed > allowed };
  }
  return { segments, outside, center, compare };
}

// --- Statistiques -------------------------------------------------------------------------

export interface StatsRow {
  key: string;
  label: string;
  /** Effectif (somme des poids) : le dénominateur de la moyenne — toute la population. */
  population: number;
  mean: number;
  max: number;
  overCount: number;
  /** Domaine des lignes au-delà du seuil dans ce groupe : celui du lien vers la liste. */
  overDomain: DomainNode;
}

/**
 * Moyenne pondérée, maximum et nombre au-delà du seuil, par groupe. Le dénominateur de la moyenne
 * est la somme des poids de TOUTES les lignes du groupe, y compris celles à zéro.
 */
export function statsRows(tile: TileConfig, records: readonly unknown[]): StatsRow[] {
  const field = tile.field || '';
  const weightOf = (record: unknown) => (tile.weightField ? numberField(record, tile.weightField) : 1);
  const rows = filterRecords(records, tile.domain);
  const groups = tile.groupBy
    ? (tile.categories || [...new Set(rows.map((row) => (isRecord(row) ? row[tile.groupBy!] : undefined)))].map((value) => ({ value, label: String(value) })))
    : [{ value: undefined, label: tile.title || '' }];
  return groups.map((group) => {
    const groupDomain: DomainNode = tile.groupBy ? [[tile.groupBy, '=', group.value]] : [];
    const members = filterRecords(rows, groupDomain);
    const population = members.reduce<number>((total, row) => total + weightOf(row), 0);
    const weighted = members.reduce<number>((total, row) => total + numberField(row, field) * weightOf(row), 0);
    const max = members.reduce<number>((best, row) => Math.max(best, numberField(row, field)), 0);
    const overDomain = andDomains(tile.domain, groupDomain, tile.overDomain);
    const overCount = tile.overDomain ? filterRecords(members, tile.overDomain).reduce<number>((total, row) => total + weightOf(row), 0) : 0;
    return { key: String(group.value ?? 'all'), label: group.label, population, mean: population > 0 ? weighted / population : 0, max, overCount, overDomain };
  });
}

// --- Serpentin des étapes -----------------------------------------------------------------------

/** Une étape placée dans le serpentin : son rang dans la frise et sa colonne dans sa ligne. */
export interface TrailCell {
  index: number;
  col: number;
}

/** Un tronçon du trait, entre l'étape `index` et la suivante, dans une ligne (`line`) ou d'une ligne à l'autre (`turn`). */
export interface TrailSegment {
  index: number;
  done: boolean;
}

export interface TrailRow {
  cells: TrailCell[];
  /** Tronçons horizontaux : de la colonne `fromCol` à la suivante (`fromCol + 1`). */
  lines: (TrailSegment & { fromCol: number })[];
  /** Virage vers la ligne suivante, du côté où cette ligne se termine. */
  turn: (TrailSegment & { side: 'left' | 'right' }) | null;
}

export interface TrailLayout {
  perRow: number;
  rows: TrailRow[];
}

/**
 * Nombre d'étapes par ligne : au plus `maxPerRow`, réparties en lignes aussi égales que possible
 * (4 étapes sur 3 colonnes au plus donnent 2 + 2, pas 3 + 1).
 */
export function trailPerRow(count: number, maxPerRow: number): number {
  if (count <= 0) return 1;
  const max = Math.max(1, maxPerRow);
  const rowCount = Math.ceil(count / max);
  return Math.ceil(count / rowCount);
}

/**
 * Disposition en serpentin : les lignes paires vont de gauche à droite, les impaires de droite à
 * gauche, et un virage relie chaque ligne à la suivante du côté où elle se termine. Un tronçon est
 * « fait » quand toutes les étapes jusqu'à celle d'où il part sont terminées : le trait est coloré
 * jusqu'à la première étape qui ne l'est pas.
 */
export function trailLayout(states: StepState[], maxPerRow: number): TrailLayout {
  const count = states.length;
  const perRow = trailPerRow(count, maxPerRow);
  const firstUndone = states.findIndex((state) => state !== 'done');
  const doneUpTo = firstUndone === -1 ? count : firstUndone; // tronçons 0 … doneUpTo-1 faits
  const colOf = (index: number) => {
    const row = Math.floor(index / perRow);
    const position = index % perRow;
    return row % 2 === 0 ? position : perRow - 1 - position;
  };
  const rows: TrailRow[] = [];
  for (let start = 0; start < count; start += perRow) {
    const row = rows.length;
    const indexes = Array.from({ length: Math.min(perRow, count - start) }, (_, i) => start + i);
    const last = indexes[indexes.length - 1];
    rows.push({
      cells: indexes.map((index) => ({ index, col: colOf(index) })),
      lines: indexes.slice(0, -1).map((index) => ({
        index,
        done: index < doneUpTo,
        fromCol: Math.min(colOf(index), colOf(index + 1)),
      })),
      turn: last < count - 1 ? { index: last, done: last < doneUpTo, side: row % 2 === 0 ? 'right' : 'left' } : null,
    });
  }
  return { perRow, rows };
}

// --- Menu guidé -----------------------------------------------------------------------------
// Pastilles d'état et compteurs d'une rubrique du menu marquée `guided: true` (architecture.md
// § 28.Q, « Le menu guidé ») : le menu réutilise les tuiles du tableau de bord, sans déclarer de
// chiffres à lui. Un sous-groupe désigne une tuile `step` par sa clé `step` ; un compteur s'affiche à
// côté de l'écran que désigne le `screen` d'une tuile `counter`.

/** Nœud du menu (`MenuNode`, types/ui.ts), réduit à ce que lit le guidage. */
export type GuidedMenuNode = Pick<MenuNode, 'id'> & Partial<Pick<MenuNode, 'title' | 'guided' | 'step' | 'action'>> & {
  children?: GuidedMenuNode[];
  panels?: Partial<Pick<PanelConfig, 'component' | 'tiles' | 'panels'>>[];
};

/** Tuiles de tous les panneaux `GenericDashboard` du menu (déjà filtré par les droits), par `id`. */
export function menuTiles(menu: GuidedMenuNode[]): TileConfig[] {
  const byId = new Map<string, TileConfig>();
  const walk = (nodes: GuidedMenuNode[] | undefined) => {
    for (const node of nodes || []) {
      for (const panel of flattenPanels(node.panels)) {
        if (panel.component !== 'GenericDashboard') continue;
        for (const tile of panel.tiles || []) if (tile?.id && !byId.has(tile.id)) byId.set(tile.id, tile);
      }
      walk(node.children);
    }
  };
  walk(menu);
  return [...byId.values()];
}

export interface GuidedPlan {
  /** Tuile `step` de chaque sous-groupe qui en désigne une (id du sous-groupe → tuile). */
  steps: Record<string, TileConfig>;
  /** Tuiles `counter` utiles : celles qui pèsent sur l'état d'une étape, et celles dont l'écran est une feuille de la rubrique. */
  counters: TileConfig[];
  /** Feuille de la rubrique → tuiles `counter` dont c'est l'écran. */
  screenCounters: Record<string, TileConfig[]>;
  /** Nombres de lignes à demander pour tout calculer (étapes et points à traiter). */
  counts: CountRequest[];
}

function leafIds(node: GuidedMenuNode, into: Set<string> = new Set()): Set<string> {
  for (const child of node.children || []) {
    if (child.children && child.children.length) leafIds(child, into);
    else into.add(child.id);
  }
  return into;
}

/**
 * Ce que le guidage d'une rubrique doit calculer. Les tuiles `deferred` (calcul coûteux du moteur)
 * sont ignorées : le menu ne lance jamais ce calcul. Un compteur pèse sur l'état d'une étape s'il lui
 * est rattaché et qu'il est bloquant ou à corriger (voir `stepState`).
 */
export function guidedPlan(root: GuidedMenuNode, tiles: TileConfig[]): GuidedPlan {
  const eager = tiles.filter((tile) => !tile.deferred);
  const stepTiles = new Map(eager.filter((tile) => tile.type === 'step').map((tile) => [tile.id, tile]));
  const steps: Record<string, TileConfig> = {};
  for (const group of root.children || []) {
    const tile = group.step ? stepTiles.get(group.step) : undefined;
    if (tile) steps[group.id] = tile;
  }
  const stepIds = new Set(Object.values(steps).map((tile) => tile.id));
  const leaves = leafIds(root);
  const counters = eager.filter((tile) => tile.type === 'counter' && (
    (tile.screen && leaves.has(tile.screen))
    || (tile.step && stepIds.has(tile.step) && (tile.severity === 'blocking' || tile.severity === 'error'))
  ));
  const screenCounters: Record<string, TileConfig[]> = {};
  for (const tile of counters) {
    // `badge: false` : le point reste au tableau de bord (et ouvre son écran), sans compter dans le
    // compteur du menu de cet écran.
    if (tile.screen && leaves.has(tile.screen) && tile.badge !== false) (screenCounters[tile.screen] ||= []).push(tile);
  }
  const seen = new Set<string>();
  const counts = [...Object.values(steps), ...counters].flatMap(tileCountRequests).filter((request) => {
    const key = countKey(request.resource, request.domain);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  return { steps, counters, screenCounters, counts };
}

/** Compteur affiché à côté d'un écran : la somme de ses points à traiter, et la plus forte gravité. */
export interface ScreenBadge {
  count: number;
  severity: Severity;
  /** Libellés des points comptés, pour l'infobulle (« 14 Services sans enseignant »). */
  labels: string[];
}

/** Gravité d'un point à traiter, en clair (tableau de bord, infobulle du compteur du menu). */
export function severityLabel(severity: Severity | string | null | undefined): string {
  switch (severity) {
    case 'blocking': return $gettext('bloquant');
    case 'error': return $gettext('à corriger');
    default: return $gettext('à vérifier');
  }
}

export function screenBadge(results: CounterResult[]): ScreenBadge | null {
  const open = results.filter((result) => result.count > 0);
  if (!open.length) return null;
  const severity = open
    .map((result) => (result.tile.severity || 'warning') as Severity)
    .sort((a, b) => (SEVERITY_ORDER[a] ?? 3) - (SEVERITY_ORDER[b] ?? 3))[0];
  return {
    count: open.reduce((total, result) => total + result.count, 0),
    severity,
    // Le point d'abord, son nombre ensuite, puis sa gravité : « Établissements dont les HSA
    // nécessaires dépassent la DHG : 2 (à vérifier) ».
    labels: open.map((result) => `${result.tile.title || result.tile.id} : ${result.count} (${severityLabel(result.tile.severity)})`),
  };
}
