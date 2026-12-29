// Options des widgets relationnels calculées d'après la fiche, comme les attributs `domain`,
// `context`, `create` / `edit` / `delete` et `decoration-*` d'Odoo (architecture.md § 31.E).
//
// Une expression est du JavaScript évalué avec deux noms, comme `invisibleExpr` :
// - `model` : l'enregistrement qui porte le champ (la fiche, ou la ligne d'une liste) ;
// - `parent` : la fiche qui contient la liste, pour une ligne d'une liste intégrée (le `parent`
//   d'Odoo) ; `undefined` ailleurs.
// Dans un domaine ou un contexte, une valeur calculée s'écrit `{ "expr": "parent.id" }` ; toute
// autre valeur est prise telle quelle.
import { evaluateDomain, type DomainNode } from './domain';

export interface ExpressionScope {
  model?: any;
  parent?: any;
}

const compiled = new Map<string, Function>();

/** Valeur d'une expression ; `undefined` (avec un avertissement) si elle est invalide. */
export function evalExpression(expr: string, scope: ExpressionScope): any {
  try {
    let fn = compiled.get(expr);
    if (!fn) {
      fn = new Function('model', 'parent', `return (${expr});`);
      compiled.set(expr, fn);
    }
    return fn(scope.model ?? {}, scope.parent);
  } catch (e) {
    console.warn(`Expression « ${expr} » invalide :`, e);
    return undefined;
  }
}

function isExprValue(value: any): value is { expr: string } {
  return !!value && typeof value === 'object' && !Array.isArray(value) && typeof value.expr === 'string';
}

/** Valeur d'un domaine ou d'un contexte : calculée si elle s'écrit `{ expr }`, sinon telle quelle. */
export function resolveValue(value: any, scope: ExpressionScope): any {
  if (!isExprValue(value)) return value;
  const result = evalExpression(value.expr, scope);
  // Valeur absente (fiche pas encore enregistrée, champ vide) : `false`, comme chez Odoo, où
  // `[("student_id", "=", False)]` ne retient que les enregistrements sans élève.
  return result === undefined || result === null ? false : result;
}

/** Domaine dont les valeurs calculées sont remplacées par leur valeur pour cette fiche. */
export function resolveDomain(domain: any, scope: ExpressionScope): DomainNode | null {
  if (!Array.isArray(domain) || domain.length === 0) return null;
  return domain.map((token: any) => (
    Array.isArray(token) ? [token[0], token[1], resolveValue(token[2], scope)] : token
  )) as DomainNode;
}

/** Options qui satisfont le domaine (évalué sur l'enregistrement complet de chaque option). */
export function filterOptionsByDomain<T extends { value: any; rawData?: any }>(options: T[], domain: DomainNode | null): T[] {
  if (!domain) return options;
  return options.filter((option) => evaluateDomain(option.rawData ?? { id: option.value }, domain));
}

/**
 * Valeurs par défaut d'une création (`context` d'Odoo) : `{ default_<champ>: valeur }` devient
 * `{ <champ>: valeur }` ; les autres clés sont ignorées.
 */
export function contextDefaults(context: any, scope: ExpressionScope): Record<string, any> {
  const defaults: Record<string, any> = {};
  if (!context || typeof context !== 'object') return defaults;
  for (const [key, value] of Object.entries(context)) {
    if (!key.startsWith('default_')) continue;
    const resolved = resolveValue(value, scope);
    // Une valeur calculée absente ne préremplit rien.
    if (isExprValue(value) && resolved === false) continue;
    defaults[key.slice('default_'.length)] = resolved;
  }
  return defaults;
}

/**
 * Drapeau booléen ou expression (`create`, `edit`, `delete` d'une liste intégrée) ; `fallback`
 * s'il n'est pas déclaré.
 */
export function evalFlag(flag: any, scope: ExpressionScope, fallback: boolean): boolean {
  if (flag === undefined || flag === null) return fallback;
  if (typeof flag === 'boolean') return flag;
  if (typeof flag === 'string') return !!evalExpression(flag, scope);
  return fallback;
}

/** Décorations d'une ligne (`decoration-*` d'Odoo) : classes CSS des expressions vraies. */
export const DECORATIONS = ['muted', 'danger', 'warning', 'success', 'info', 'bf', 'it'] as const;
export type Decoration = typeof DECORATIONS[number];

export function rowDecorationClasses(decorations: Record<string, string> | undefined, scope: ExpressionScope): string[] {
  if (!decorations) return [];
  const classes: string[] = [];
  for (const name of DECORATIONS) {
    const expr = decorations[name];
    if (expr && evalExpression(expr, scope)) classes.push(`decoration-${name}`);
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
export function compareValues(a: any, b: any): number {
  const emptyA = a === undefined || a === null || a === '';
  const emptyB = b === undefined || b === null || b === '';
  if (emptyA || emptyB) return emptyA === emptyB ? 0 : (emptyA ? 1 : -1);
  if (typeof a === 'string' && typeof b === 'string') return a.localeCompare(b);
  return a < b ? -1 : (a > b ? 1 : 0);
}

/** Lignes triées selon un `default_order` (tri stable, vides en dernier). */
export function sortByOrder<T>(rows: T[], order: string | undefined, valueOf: (row: T, key: string) => any = (row: any, key) => row?.[key]): T[] {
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
