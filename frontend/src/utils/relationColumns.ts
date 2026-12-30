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

export interface RelationColumn {
  key: string;
  label?: string;
  optional?: 'show' | 'hide';
  width?: number;
  readOnly?: boolean;
  widget?: string;
  // Agrégat en pied de liste (`sum` / `avg` d'Odoo) : seules les colonnes qui le déclarent ont un
  // total.
  aggregator?: 'sum' | 'avg';
  // Domaine et contexte de la cellule many2one / many2many (utils/fieldExpressions.ts).
  domain?: any;
  context?: Record<string, any>;
  [extra: string]: any;
}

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
export function x2manyListConfig(widgetParams: any, parentRecord: any): Record<string, any> {
  const scope = { model: parentRecord };
  const config: Record<string, any> = {};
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

export function relationColumns(widgetParams: any): RelationColumn[] {
  return Array.isArray(widgetParams?.columns) ? widgetParams.columns : [];
}

/** La colonne poignée (`widget: "handle"`), s'il y en a une. */
export function handleColumn(widgetParams: any): RelationColumn | undefined {
  return relationColumns(widgetParams).find(column => column.widget === 'handle');
}

/** listConfig d'une fenêtre de liste, avec `listConfig.columns` tiré de `widgetParams.columns`. */
export function listConfigFromColumns(widgetParams: any): any {
  const base = widgetParams?.listConfig;
  const columns = relationColumns(widgetParams).filter(column => column.widget !== 'handle');
  if (!columns.length) return base;
  const hasAggregates = columns.some(column => column.aggregator);
  const config: Record<string, any> = {};
  for (const column of columns) {
    config[column.key] = {
      visibleByDefault: column.optional !== 'hide',
      ...(column.label ? { overrideLabel: column.label } : {}),
      ...(column.width ? { width: column.width } : {}),
      ...(column.readOnly ? { readOnly: true } : {}),
      // Avec des agrégats déclarés, les autres colonnes n'ont pas de total.
      ...(column.aggregator ? { aggregator: column.aggregator } : (hasAggregates ? { hideTotal: true } : {})),
    };
  }
  return { ...(base || {}), columns: config };
}
