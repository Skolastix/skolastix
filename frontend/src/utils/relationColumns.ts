// Colonnes d'un widget relationnel (archive/proposition_widgets_relationnels.md, § 3.2) : une seule
// syntaxe, `widgetParams.columns`, liste ordonnée d'objets `{ key, label?, optional?, width?,
// readOnly?, widget? }` — comme les `<field>` d'une sous-liste chez Odoo :
// - `key` seul : libellé, type et éditeur viennent du modèle cible ;
// - `optional: "hide"` : proposée dans le choix des colonnes, masquée au départ ; `"show"` (ou
//   rien) : affichée ;
// - `widget: "handle"` : la poignée de réordonnancement (voir useRowReorder.ts), pas une colonne.
// La liste générique (GenericList) lit, elle, `listConfig.columns` (un objet par clé) : cette
// fonction traduit l'une dans l'autre pour les fenêtres de liste (one2many_tags,
// relation_browser).

export interface RelationColumn {
  key: string;
  label?: string;
  optional?: 'show' | 'hide';
  width?: number;
  readOnly?: boolean;
  widget?: string;
  [extra: string]: any;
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
  const config: Record<string, any> = {};
  for (const column of columns) {
    config[column.key] = {
      visibleByDefault: column.optional !== 'hide',
      ...(column.label ? { overrideLabel: column.label } : {}),
      ...(column.width ? { width: column.width } : {}),
      ...(column.readOnly ? { readOnly: true } : {}),
    };
  }
  return { ...(base || {}), columns: config };
}
