// Conditions et valeurs calculées des écrans, sous forme DÉCLARATIVE, évaluées sans `eval` (audit
// d'architecture du 2026-12-29, SEP-2 ; architecture.md § 5.F, « Conditions d'interface
// déclaratives ») : la politique de sécurité du contenu de production (`script-src 'self'
// 'wasm-unsafe-eval'`, core/spa.py) interdit `new Function`, et les anciennes expressions
// JavaScript échouaient en silence (champ jamais masqué, action jamais proposée).
//
// - Condition d'un champ ou d'une colonne (`invisibleExpr`, `requiredExpr`, `readOnlyExpr`, ou
//   `invisible` / `required` / `readOnly` d'un écran) : `true`, `false`, ou un DOMAINE évalué sur
//   l'enregistrement (utils/domain.ts, même langage que le serveur), comme les attributs
//   `invisible` / `required` / `readonly` d'Odoo : `[["kind", "=", "free"]]`.
// - Condition d'une action (`condition`) : sur la sélection — un domaine (au moins un enregistrement
//   sélectionné le vérifie), ou `{ "domain": …, "min_records": 2, "max_records": … }`.
// - Valeur calculée dans un domaine ou un contexte : `{ "field": "parent.id" }` (`model.<champ>` ou
//   `parent.<champ>`).
// - Décorations d'une ligne (`decoration-*` d'Odoo), drapeaux `create` / `edit` / `delete` d'une
//   liste intégrée : un booléen ou un domaine.
//
// Ce que voit un domaine de condition (`conditionRecord`) — trois ajouts, propres à l'interface et
// jamais envoyés au serveur :
// - `parent.<champ>` : un champ de la fiche qui contient la liste (le `parent` d'Odoo) ;
// - `<champ>.count` : le nombre d'éléments d'une liste (`[["subject_ids.count", "=", 1]]`) ;
// - un enregistrement pas encore enregistré a `id` faux (`[["id", "!=", false]]` : « déjà
//   enregistré »), et un texte vide vaut une valeur vide, comme chez Odoo.
//
// Une ancienne expression JavaScript (chaîne) n'est plus évaluée : elle est signalée une fois dans
// la console et vaut `false` (ce qu'elle valait déjà en production). Un module tiers la remplace par
// un domaine.
import { evaluateDomain, evaluateDomainStrict, type DomainNode } from './domain';
import { isDraftRecord } from './draftRecords';
import { isRecord } from './records';

export interface ExpressionScope {
  // Enregistrement de la fiche ou de la ligne, et fiche qui contient la liste : champs lus par nom.
  model?: unknown;
  parent?: unknown;
}

/** Une condition déclarée : booléen, domaine, ou (ancienne forme, plus évaluée) chaîne JavaScript. */
export type UiCondition = boolean | DomainNode | string;

const warned = new Set<string>();

function warnLegacy(what: string, value: string) {
  if (warned.has(value)) return;
  warned.add(value);
  console.warn(`${what} « ${value} » : les expressions JavaScript ne sont plus évaluées (CSP), utiliser un domaine.`);
}

const COUNT_SUFFIX = '.count';
const REFERENCE = /^(model|parent)\.([A-Za-z_][\w.]*)$/;

function emptyAsNull(value: unknown): unknown {
  return value === '' ? null : value;
}

function fieldOf(record: unknown, key: string): unknown {
  if (!isRecord(record)) return undefined;
  if (key === 'id') return isDraftRecord(record) ? false : record.id;
  if (key.endsWith(COUNT_SUFFIX)) {
    const list = record[key.slice(0, -COUNT_SUFFIX.length)];
    return Array.isArray(list) ? list.length : (list == null ? 0 : undefined);
  }
  return emptyAsNull(record[key]);
}

/** L'enregistrement tel qu'un domaine de condition le lit (voir l'en-tête de ce fichier). */
export function conditionRecord(scope: ExpressionScope): Record<string, unknown> {
  const model = scope.model ?? {};
  const parent = scope.parent;
  return new Proxy({}, {
    get(_target, key) {
      if (typeof key !== 'string') return undefined;
      if (key.startsWith('parent.')) return fieldOf(parent, key.slice('parent.'.length));
      return fieldOf(model, key);
    },
  });
}

function isReference(value: unknown): value is { field: string } | { expr: string } {
  if (!isRecord(value) || Array.isArray(value)) return false;
  return typeof value.field === 'string' || typeof value.expr === 'string';
}

/**
 * Valeur d'un domaine ou d'un contexte : calculée si elle s'écrit `{ field: "parent.id" }`, sinon
 * telle quelle. L'ancienne forme `{ expr: "parent.id" }` est encore lue quand c'est un simple chemin
 * (jamais évaluée comme du JavaScript).
 */
export function resolveValue(value: unknown, scope: ExpressionScope): unknown {
  if (!isReference(value)) return value;
  const path = String('field' in value ? value.field : value.expr).trim();
  const match = REFERENCE.exec(path);
  if (!match) warnLegacy('Valeur calculée', path);
  const result = match ? fieldOf(match[1] === 'parent' ? scope.parent : (scope.model ?? {}), match[2]) : undefined;
  // Valeur absente (fiche pas encore enregistrée, champ vide) : `false`, comme chez Odoo, où
  // `[("student_id", "=", False)]` ne retient que les enregistrements sans élève.
  return result === undefined || result === null ? false : result;
}

/** Domaine dont les valeurs calculées sont remplacées par leur valeur pour cette fiche. */
export function resolveDomain(domain: unknown, scope: ExpressionScope): DomainNode | null {
  if (!Array.isArray(domain) || domain.length === 0) return null;
  return domain.map((token: unknown) => (
    Array.isArray(token) ? [token[0], token[1], resolveValue(token[2], scope)] : token
  )) as DomainNode;
}

/**
 * Condition d'un champ, d'une colonne, d'une décoration ou d'un drapeau : `fallback` si elle n'est
 * pas déclarée ; un domaine invalide est signalé et vaut `false`.
 */
export function evaluateCondition(condition: unknown, scope: ExpressionScope, fallback = false): boolean {
  if (condition === undefined || condition === null) return fallback;
  if (typeof condition === 'boolean') return condition;
  if (typeof condition === 'string') {
    warnLegacy('Condition', condition);
    return false;
  }
  if (!Array.isArray(condition)) return fallback;
  try {
    return evaluateDomainStrict(conditionRecord(scope), resolveDomain(condition, scope) ?? []);
  } catch (e) {
    console.warn('Condition invalide, ignorée :', condition, e);
    return false;
  }
}

/** Condition déclarée (domaine, ou ancienne chaîne) ; `undefined` pour un booléen ou rien. */
export function conditionOf(value: unknown): DomainNode | string | undefined {
  return Array.isArray(value) || typeof value === 'string' ? (value as DomainNode | string) : undefined;
}

export interface SelectionCondition {
  domain?: DomainNode;
  min_records?: number;
  max_records?: number;
}

/**
 * Condition d'une action sur la sélection (`condition` d'une action de liste ou de fiche) : absente,
 * l'action est proposée ; un domaine : au moins un enregistrement sélectionné le vérifie ; un objet :
 * nombre d'enregistrements (`min_records`, `max_records`) et, s'il y en a un, son domaine.
 */
export function selectionConditionMet(condition: unknown, records: readonly unknown[]): boolean {
  if (condition === undefined || condition === null) return true;
  if (typeof condition === 'boolean') return condition;
  if (typeof condition === 'string') {
    warnLegacy('Condition d\'action', condition);
    return false;
  }
  if (typeof condition !== 'object') return true;
  const spec: SelectionCondition = Array.isArray(condition) ? { domain: condition as DomainNode } : (condition as SelectionCondition);
  if (spec.min_records !== undefined && records.length < spec.min_records) return false;
  if (spec.max_records !== undefined && records.length > spec.max_records) return false;
  if (!spec.domain) return true;
  return records.some((record) => evaluateCondition(spec.domain, { model: record }));
}

/** Options qui satisfont le domaine (évalué sur l'enregistrement complet de chaque option). */
export function filterOptionsByDomain<T extends { value: unknown; rawData?: unknown }>(options: T[], domain: DomainNode | null): T[] {
  if (!domain) return options;
  return options.filter((option) => evaluateDomain(option.rawData ?? { id: option.value }, domain));
}

/**
 * Valeurs par défaut d'une création (`context` d'Odoo) : `{ default_<champ>: valeur }` devient
 * `{ <champ>: valeur }` ; les autres clés sont ignorées.
 */
export function contextDefaults(context: unknown, scope: ExpressionScope): Record<string, unknown> {
  const defaults: Record<string, unknown> = {};
  if (!isRecord(context)) return defaults;
  for (const [key, value] of Object.entries(context)) {
    if (!key.startsWith('default_')) continue;
    const resolved = resolveValue(value, scope);
    // Une valeur calculée absente ne préremplit rien.
    if (isReference(value) && resolved === false) continue;
    defaults[key.slice('default_'.length)] = resolved;
  }
  return defaults;
}

/**
 * Drapeau booléen ou domaine sur la fiche (`create`, `edit`, `delete` d'une liste intégrée) ;
 * `fallback` s'il n'est pas déclaré.
 */
export function evalFlag(flag: unknown, scope: ExpressionScope, fallback: boolean): boolean {
  return evaluateCondition(flag, scope, fallback);
}

/** Décorations d'une ligne (`decoration-*` d'Odoo) : classes CSS des expressions vraies. */
export const DECORATIONS = ['muted', 'danger', 'warning', 'success', 'info', 'bf', 'it'] as const;
export type Decoration = typeof DECORATIONS[number];

export function rowDecorationClasses(decorations: Record<string, UiCondition> | undefined, scope: ExpressionScope): string[] {
  if (!decorations) return [];
  const classes: string[] = [];
  for (const name of DECORATIONS) {
    if (evaluateCondition(decorations[name], scope)) classes.push(`decoration-${name}`);
  }
  return classes;
}

/** Clés de tri d'un `default_order` d'Odoo (`"begin_date desc, id"`). */
export function parseOrder(order: string | undefined): Array<{ key: string; desc: boolean }> {
  if (!order || typeof order !== 'string') return [];
  return order.split(',')
    .map((part) => part.trim().split(/\s+/))
    .filter(([key]) => !!key)
    .map(([key, direction]) => ({ key, desc: (direction || '').toLowerCase() === 'desc' }));
}

/** Compare deux valeurs pour un tri (vides en dernier, texte selon la langue). */
export function compareValues(a: unknown, b: unknown): number {
  const emptyA = a === undefined || a === null || a === '';
  const emptyB = b === undefined || b === null || b === '';
  if (emptyA || emptyB) return emptyA === emptyB ? 0 : (emptyA ? 1 : -1);
  if (typeof a === 'string' && typeof b === 'string') return a.localeCompare(b);
  return a < b ? -1 : (a > b ? 1 : 0);
}

/** Lignes triées selon un `default_order` (tri stable, vides en dernier). */
export function sortByOrder<T>(rows: T[], order: string | undefined, valueOf: (row: T, key: string) => unknown = (row, key) => (isRecord(row) ? row[key] : undefined)): T[] {
  const keys = parseOrder(order);
  if (!keys.length) return rows;
  return rows.map((row, index) => ({ row, index }))
    .sort((x, y) => {
      for (const { key, desc } of keys) {
        const a = valueOf(x.row, key);
        const b = valueOf(y.row, key);
        const emptyA = a === undefined || a === null || a === '';
        const emptyB = b === undefined || b === null || b === '';
        // Les vides restent en dernier, quel que soit le sens.
        const cmp = emptyA || emptyB ? compareValues(a, b) : (desc ? -compareValues(a, b) : compareValues(a, b));
        if (cmp !== 0) return cmp;
      }
      return x.index - y.index;
    })
    .map(({ row }) => row);
}

/**
 * Champs de l'enregistrement qu'une condition lit (audit FRONT-1, projection `?fields=` d'une liste,
 * architecture.md § 15.AS) : le premier segment du chemin de chaque terme (`teacher_ids.count` →
 * `teacher_ids`), et les `model.<champ>` de ses valeurs calculées. Une condition qui n'est pas un
 * domaine (booléen, ancienne chaîne) ne lit rien ; `parent.<champ>` et le sous-filtre d'un `any`
 * (champs de la ressource liée) ne sont pas des champs de cet enregistrement. Accepte aussi la
 * forme `{ domain: … }` d'une condition d'action.
 */
export function domainFieldNames(condition: unknown): string[] {
  const wrapped = condition && typeof condition === 'object' && !Array.isArray(condition)
    ? (condition as { domain?: unknown }).domain
    : undefined;
  const domain = Array.isArray(wrapped) ? wrapped : condition;
  if (!Array.isArray(domain)) return [];
  const names = new Set<string>();
  for (const token of domain) {
    if (!Array.isArray(token) || typeof token[0] !== 'string') continue;
    const [path, , value] = token;
    if (!path.startsWith('parent.')) names.add(path.split('.')[0]);
    if (isReference(value)) {
      const match = REFERENCE.exec(String('field' in value ? value.field : value.expr).trim());
      if (match && match[1] === 'model') names.add(match[2].split('.')[0]);
    }
  }
  return [...names];
}
