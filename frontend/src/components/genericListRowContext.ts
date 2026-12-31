import type { InjectionKey } from 'vue';
import type { FieldDef, ListConfig, RowAction } from '../types/ui';
import type { ResolvedWidget } from './widgets/registry';
import type { ListItem } from './list/listTypes';

// Bouton d'action sur chaque ligne d'une liste (listConfig.rowActions, architecture.md « Actions
// par ligne des listes ») : appelle la méthode `method` du modèle par l'appel générique de méthode
// (droits habituels). Dans une liste de ressource, sur l'enregistrement de la ligne ; dans une
// liste intégrée (list_preview), sur l'enregistrement de la fiche, avec la ligne en paramètre
// `row` (ListPreviewField.vue). Défini avec les autres clés des écrans (types/ui.ts, GEN-4).
export type { RowAction };

// Contexte partagé entre GenericList.vue (racine, propriétaire de tout l'état) et les composants de
// ligne qu'il instancie — GenericListRow.vue (ligne de donnée) et GenericListGroupHeaderRow.vue
// (ligne de groupe récursive, voir architecture.md). Fourni via provide()/inject() plutôt que des
// props transmises à la main à travers chaque niveau de récursion : un futur ajout à cette surface
// commune ne nécessite qu'un seul point de mise à jour (GenericList.vue), jamais chaque composant
// intermédiaire de la récursion — l'endroit le moins testé, sinon le plus facile à oublier.
export interface GenericListRowContext {
  // Ressource de la liste (adresse de l'avatar d'une colonne photo, utils/avatarUrl.ts).
  resourceKey?: () => string | undefined;
  visibleColumns: () => Array<{ key: string; label: string; width?: number }>;
  isMultiSelectAllowed: () => boolean;
  isRowSelected: (id: number | string) => boolean;
  disableDelete: () => boolean;
  // Classes de décoration d'une ligne (ListConfig.decorations, `decoration-*` d'Odoo).
  rowDecorations: (item: ListItem) => string[];
  // Actions par ligne (RowAction, GenericList.vue) visibles pour cette ligne, et leur exécution.
  rowActions: (item: ListItem) => RowAction[];
  onRowAction: (action: RowAction, item: ListItem) => void;
  isRowActionPending: (action: RowAction, item: ListItem) => boolean;
  getFieldDef: (key: string) => FieldDef | undefined;
  // Widget d'une cellule (registry.ts::resolveWidget, types simples compris) : jamais nul en liste.
  cellWidget: (key: string, item: ListItem) => ResolvedWidget;
  isColumnReadOnly: (key: string, item?: ListItem) => boolean;
  isColumnRequired: (key: string) => boolean;
  columnListConfig: (key: string) => ListConfig | undefined;
  rowSource: (item: ListItem) => ListItem;
  updateInline: (item: ListItem, key: string, value: unknown) => void;
  // Envoie tout de suite le brouillon de la ligne, sans attendre que le focus la quitte : pour une
  // valeur choisie dans une fenêtre (« Rechercher plus… », création — architecture.md § 31.E), le
  // focus est déjà sorti de la ligne quand le choix arrive.
  commitInline: (item: ListItem) => void;
  onRowFocusOut: (item: ListItem, event: FocusEvent) => void;
  // Refus du serveur (list/useInlineEdit.ts) : message d'erreur de la cellule (null sans erreur), et
  // Échap dans une cellule en erreur — vrai si la saisie de la cellule a été annulée.
  cellError: (item: ListItem, key: string) => string | null;
  cancelCellEdit: (item: ListItem, key: string) => boolean;
  // Clic sur la ligne, ou touche Entrée sur la ligne focalisée (même chemin, voir onRowKeydown).
  onRowClick: (item: ListItem, event: MouseEvent | KeyboardEvent) => void;
  // Clavier et lecteurs d'écran (audit RGAA § 2.2, critère 7.3) — tabindex itinérant : une seule
  // ligne de donnée à tabindex 0 (la dernière focalisée, la première affichée à défaut), toutes les
  // autres à -1 ; flèches, Début/Fin, Entrée et Espace gérés par onRowKeydown. La case à cocher
  // pilote la sélection par le même chemin que le clic dans sa cellule (onRowCheckboxClick).
  rowTabIndex: (id: number | string) => 0 | -1;
  onRowFocusIn: (item: ListItem) => void;
  onRowKeydown: (item: ListItem, event: KeyboardEvent) => void;
  onRowCheckboxClick: (item: ListItem, event: MouseEvent) => void;
  // Libellé lisible d'une ligne pour les noms accessibles (« Sélectionner « 6B » »…).
  rowLabel: (item: ListItem) => string;
  onDeleteItem: (item: ListItem) => void;
  frozenLeftStyle: (index: number) => { position: 'sticky'; left: string } | undefined;
  isLastFrozenColumn: (index: number) => boolean;
  frozenColumnCount: () => number;
  // Vue arbre parent/enfant (voir ListConfig.treeBy, GenericList.vue) — isTreeMode gate le rendu
  // de la colonne dépli/repli ; treeMetaFor(id) est null pour toute ligne hors mode arbre.
  isTreeMode: () => boolean;
  treeMetaFor: (id: number | string) => { level: number; hasChildren: boolean; expanded: boolean } | null;
  toggleTreeNode: (id: number | string) => void;
}

export const GENERIC_LIST_ROW_CONTEXT: InjectionKey<GenericListRowContext> = Symbol('GenericListRowContext');
