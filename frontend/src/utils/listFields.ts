// Champs qu'une liste demande au serveur (`?fields=`, audit d'architecture SEP-5 temps 1, FRONT-1 ;
// architecture.md § 15.AS) — le `read(fields)` d'une vue liste d'Odoo : les colonnes déclarées par
// l'écran, et tout ce que la liste lit sur une ligne en dehors de ses colonnes (arbre, regroupement,
// tri, décorations, conditions des colonnes et des actions, filtres appliqués, vignettes). Un champ
// calculé coûteux qu'aucune colonne ne montre (les élèves d'un cours : 2,5 ko par cours) n'est plus
// ni calculé ni transféré.
//
// Tant que les listes filtrent, trient et regroupent dans le navigateur (avant SEP-5 temps 2), un
// champ lu sans avoir été demandé donnerait un résultat faux sans rien dire : la liste annonce donc
// ce qu'elle lit (GenericList.vue, `needed-fields`), et l'écran redemande les lignes avec ce champ
// en plus (App.vue). Une liste sans colonnes déclarées montre tous les champs : pas de projection.
import type { DomainNode } from './domain';
import { domainFieldNames } from './fieldExpressions';
import { thumbnailVersionKey } from './avatarUrl';

/** Ce qu'une liste lit d'une ligne (sous-ensemble de `ListConfig`, GenericList.vue). */
export interface ProjectedListConfig {
  columns?: Record<string, { readOnly?: unknown; visibleByDefault?: boolean }>;
  treeBy?: string;
  groupBy?: Array<string | { key: string }>;
  defaultOrder?: string;
  decorations?: Record<string, unknown>;
  // Actions par ligne : la ligne doit satisfaire leur `domain` pour montrer le bouton.
  rowActions?: Array<{ domain?: DomainNode }>;
  predefinedFilters?: Array<{ domain?: DomainNode }>;
}

/** Ce que la liste lit d'un champ, hors sa valeur : ses conditions, sa vignette. */
export interface ProjectedField {
  key: string;
  type?: string;
  widget?: string;
  readOnlyExpr?: unknown;
  requiredExpr?: unknown;
  invisibleExpr?: unknown;
}

/** État courant d'une liste : filtre appliqué, regroupement (`clé` ou `clé:granularité`), tri. */
export interface ProjectedListState {
  domain?: DomainNode | null;
  groupBy?: string[];
  order?: Array<{ key: string }> | string | null;
}

/** Clé d'un niveau de regroupement ou de tri (`created_at:month`, `name desc` → le champ). */
function fieldOfSpec(spec: string): string {
  return spec.trim().split(/[:\s]/)[0];
}

/**
 * Champs lus sur une ligne par une liste dont les colonnes visibles sont `columnKeys`, avec ses
 * champs `fields`, sa configuration `listConfig`, son état `state`, et des conditions en plus
 * (`conditions` : actions du modèle). Toujours `id` et `display_name`.
 */
export function listReadFields(params: {
  columnKeys: Iterable<string>;
  fields?: ProjectedField[];
  listConfig?: ProjectedListConfig | null;
  state?: ProjectedListState | null;
  conditions?: unknown[];
}): Set<string> {
  const names = new Set<string>(['id', 'display_name']);
  const fieldsByKey = new Map((params.fields || []).map((field) => [field.key, field]));
  const config = params.listConfig || {};
  const addCondition = (condition: unknown) => domainFieldNames(condition).forEach((name) => names.add(name));

  for (const key of params.columnKeys) {
    names.add(key);
    const field = fieldsByKey.get(key);
    addCondition(field?.readOnlyExpr);
    addCondition(field?.requiredExpr);
    addCondition(field?.invisibleExpr);
    addCondition(config.columns?.[key]?.readOnly);
    // Colonne photo : la vignette s'affiche d'après son empreinte (architecture.md § 15.AR).
    if (field?.type === 'binary' && field.widget === 'image') names.add(thumbnailVersionKey(key));
  }
  if (config.treeBy) names.add(config.treeBy);
  for (const level of config.groupBy || []) names.add(fieldOfSpec(typeof level === 'string' ? level : level.key));
  for (const part of (config.defaultOrder || '').split(',')) if (part.trim()) names.add(fieldOfSpec(part));
  Object.values(config.decorations || {}).forEach(addCondition);
  (config.rowActions || []).forEach((action) => addCondition(action.domain));
  (config.predefinedFilters || []).forEach((filter) => addCondition(filter.domain));
  (params.conditions || []).forEach(addCondition);

  const state = params.state || {};
  addCondition(state.domain);
  for (const level of state.groupBy || []) names.add(fieldOfSpec(level));
  if (typeof state.order === 'string') {
    for (const part of state.order.split(',')) if (part.trim()) names.add(fieldOfSpec(part));
  } else {
    for (const sort of state.order || []) names.add(fieldOfSpec(sort.key));
  }
  return names;
}

/**
 * Projection initiale d'une liste (avant son premier affichage) : toutes ses colonnes déclarées,
 * visibles ou non (en montrer une ne recharge rien), et ce que lisent sa configuration et l'état
 * restauré de l'adresse. `null` sans colonnes déclarées (tous les champs). Seuls les champs que la
 * route renvoie (`available`) sont gardés : un nom inconnu serait refusé (400).
 */
export function initialListProjection(params: {
  listConfig?: ProjectedListConfig | null;
  fields?: ProjectedField[];
  state?: ProjectedListState | null;
  extra?: Iterable<string>;
  available: Iterable<string>;
}): string[] | null {
  const declared = Object.keys(params.listConfig?.columns || {});
  if (!declared.length) return null;
  const names = listReadFields({ columnKeys: declared, fields: params.fields, listConfig: params.listConfig, state: params.state });
  for (const name of params.extra || []) names.add(name);
  return restrictToAvailable(names, params.available);
}

/** Les noms de `names` que la route renvoie, triés (clé de cache stable). */
export function restrictToAvailable(names: Iterable<string>, available: Iterable<string>): string[] {
  const allowed = new Set(available);
  return [...new Set(names)].filter((name) => allowed.has(name)).sort();
}
