// Colonnes d'un widget relationnel (archive/proposition_widgets_relationnels.md, § 3.2) : une seule
// syntaxe, `widgetParams.columns`, liste ordonnée d'objets `{ key, label?, optional?, width?,
// readOnly?, widget?, aggregator?, domain?, context? }` — comme les `<field>` d'une sous-liste chez Odoo :
// - `key` seul : libellé, type et éditeur viennent du modèle cible ;
// - `optional: "hide"` : proposée dans le choix des colonnes, masquée au départ ; `"show"` (ou
//   rien) : affichée ;
// - `widget: "handle"` : la poignée de réordonnancement (voir useRowReorder.ts), pas une colonne.
// La liste générique (GenericList) lit, elle, `listConfig.columns` (un objet par clé) : cette
// fonction traduit l'une dans l'autre pour les fenêtres de liste (one2many_tags,
// relation_browser).

import { evalFlag } from './fieldExpressions';
import type { ColumnConfig, Condition, Domain, FieldDef, ListConfig, RelationColumn, RowAction, WidgetParams } from '../types/ui';

// Colonne d'un widget relationnel : celle du ui.json (une seule définition, types/ui.ts), qui peut
// aussi surcharger les propriétés du champ (`type`, `resource`, `emptyText`…, OwnedRelationField.vue).
export type { RelationColumn };

/** Options d'un widget relationnel : celles du ui.json, et les actions par ligne qu'un module peut
 *  passer avec les colonnes (loupes du TRMD), hors du schéma. */
export type RelationWidgetParams = WidgetParams & { rowActions?: RowAction[] };

/**
 * Colonne d'une liste en mémoire (widget list_preview, widgets/ListPreviewField.vue) : à la fois
 * colonne (libellé, largeur, visibilité) et champ (type, widget, options, conditions…) de la liste
 * générique. Déclarée par un assistant (`__actions__`, wizard_*.py) ou construite par la liste
 * intégrée d'un one2many (OwnedRelationField.vue, champ du schéma complété par sa `RelationColumn`).
 */
export type ListPreviewColumn = Omit<Partial<FieldDef>, 'key' | 'type' | 'readOnly'> & {
  key: string;
  // Type de saisie (FieldDef), ou celui que surcharge une colonne du ui.json (`RelationColumn.type`).
  type?: string;
  // Booléen, ou condition sur la ligne (`RelationColumn.readOnly`).
  readOnly?: Condition;
  width?: number;
  visible?: boolean;
  optional?: 'show' | 'hide';
  domain?: Domain;
  context?: Record<string, unknown>;
  emptyText?: string;
  // Fiche qui contient la liste : le `parent` du domaine et du contexte d'une cellule
  // (widgets/registry.ts, utils/fieldExpressions.ts).
  relationParent?: Record<string, unknown>;
  // Pré-remplissage depuis un champ clé étrangère de la même ligne (ListPreviewField.vue::applyPrefills).
  prefillFromField?: { sourceField: string; sourceItemField: string; onlyIfEmpty?: boolean };
};

/** Options du widget list_preview : celles d'un widget relationnel, avec ses colonnes en mémoire et
 *  les réglages de liste que le code y ajoute (`decorationParent`, x2manyListConfig). */
export type ListPreviewParams = Omit<RelationWidgetParams, 'columns' | 'listConfig'> & {
  columns?: ListPreviewColumn[];
  listConfig?: ListConfig;
};

/**
 * Réglages de liste tirés des options d'un widget one2many / many2many (`widgetParams`), comme les
 * attributs d'une sous-liste d'Odoo :
 * - `createText` : texte du bouton d'ajout (`create_text`) ;
 * - `defaultOrder` : ordre des lignes (`default_order`, ex. `"begin_date desc"`) ;
 * - `decorations` : `{ muted: <domaine> }` (`decoration-*`), domaine sur la ligne, où
 *   `parent.<champ>` désigne un champ de la fiche (utils/fieldExpressions.ts) ;
 * - `create`, `edit`, `delete` : booléen ou domaine sur la fiche, qui retire l'ajout,
 *   la modification ou la suppression ;
 * - colonnes déclarant `aggregator` : pied de liste avec leur seul total ou moyenne.
 * `parentRecord` est la fiche qui porte le champ.
 */
export function x2manyListConfig(widgetParams: RelationWidgetParams | null | undefined, parentRecord: Record<string, unknown> | undefined): ListConfig {
  const scope = { model: parentRecord };
  const config: ListConfig = {};
  if (widgetParams?.createText) config.addLabel = widgetParams.createText;
  if (widgetParams?.defaultOrder) config.defaultOrder = widgetParams.defaultOrder;
  if (widgetParams?.decorations) {
    config.decorations = widgetParams.decorations;
    config.decorationParent = parentRecord;
  }
  if (!evalFlag(widgetParams?.create, scope, true)) config.disableAdd = true;
  if (!evalFlag(widgetParams?.delete, scope, true)) config.disableDelete = true;
  if (!evalFlag(widgetParams?.edit, scope, true)) {
    config.editableInline = false;
    config.disableEditModal = true;
  }
  if (relationColumns(widgetParams).some(column => column.aggregator)) config.showColumnTotals = true;
  return config;
}

export function relationColumns(widgetParams: RelationWidgetParams | null | undefined): RelationColumn[] {
  return Array.isArray(widgetParams?.columns) ? widgetParams.columns : [];
}

/** La colonne poignée (`widget: "handle"`), s'il y en a une. */
export function handleColumn(widgetParams: RelationWidgetParams | null | undefined): RelationColumn | undefined {
  return relationColumns(widgetParams).find(column => column.widget === 'handle');
}

/** listConfig d'une fenêtre de liste, avec `listConfig.columns` tiré de `widgetParams.columns`. */
export function listConfigFromColumns(widgetParams: RelationWidgetParams | null | undefined): ListConfig | undefined {
  const base = widgetParams?.listConfig;
  const columns = relationColumns(widgetParams).filter(column => column.widget !== 'handle');
  if (!columns.length) return base;
  const hasAggregates = columns.some(column => column.aggregator);
  const config: Record<string, ColumnConfig> = {};
  for (const column of columns) {
    config[column.key] = {
      visibleByDefault: column.optional !== 'hide',
      ...(column.label ? { label: column.label } : {}),
      ...(column.width ? { width: column.width } : {}),
      ...(column.readOnly ? { readOnly: true } : {}),
      // Avec des agrégats déclarés, les autres colonnes n'ont pas de total.
      ...(column.aggregator ? { aggregator: column.aggregator } : (hasAggregates ? { hideTotal: true } : {})),
    };
  }
  // Actions par ligne déclarées avec les colonnes (ex. « Ouvrir la fiche » des loupes du TRMD).
  return { ...(base || {}), columns: config, ...(widgetParams?.rowActions ? { rowActions: widgetParams.rowActions } : {}) };
}
