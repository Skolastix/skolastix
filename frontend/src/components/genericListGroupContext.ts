import type { InjectionKey } from 'vue';
import type { ListGroupNode } from '../composables/listData';

// Contexte spécifique au regroupement (voir GenericListGroupHeaderRow.vue), fourni séparément de
// GENERIC_LIST_ROW_CONTEXT (genericListRowContext.ts) — ces fonctions n'ont de sens que pour une
// ligne de GROUPE, jamais pour une ligne de donnée (GenericListRow.vue n'en a pas besoin).
export interface GenericListGroupContext {
  isNodeExpanded: (node: ListGroupNode) => boolean;
  toggleNodeExpanded: (node: ListGroupNode) => void;
  // Même prédicat "colonne à totaliser" que columnTotals (voir isSummableColumn dans
  // GenericList.vue) — détermine à la fois quelles colonnes affichent un sous-total ET où s'arrête
  // la cellule fusionnée flèche/libellé/compteur (voir architecture.md).
  isSummableColumn: (key: string) => boolean;
  formatSubtotal: (key: string, value: number) => string | number;
  // Liste servie par le serveur : charge les lignes suivantes d'un groupe déplié (« Voir plus »).
  loadMore: (node: ListGroupNode) => void;
}

export const GENERIC_LIST_GROUP_CONTEXT: InjectionKey<GenericListGroupContext> = Symbol('GenericListGroupContext');
