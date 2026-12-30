// Totaux de la liste générique (architecture.md § 15.AY) : ligne de total en pied de tableau
// (listConfig.showColumnTotals) et sous-totaux de groupe (calculés par la source de données). Sorti
// de GenericList.vue (audit d'architecture GEN-1, étape 3) sans changement de comportement.
import { computed, type ComputedRef } from 'vue';
import { formatDuration, formatNumber } from '../../utils/format';
import type { ListColumn, ListConfig, ListField, ListItem } from './listTypes';

export interface ListTotalsSource {
  items?: ListItem[];
  listConfig?: ListConfig;
}

export interface ListTotalsOptions {
  getFieldDef: (key: string) => ListField | undefined;
  isServerList: ComputedRef<boolean>;
  visibleColumns: ComputedRef<ListColumn[]>;
  // Lignes affichées (useListQuery.ts), lues seulement quand le pied de tableau est rendu.
  displayedItems: () => ListItem[];
}

export function useListTotals(props: ListTotalsSource, options: ListTotalsOptions) {
  const { getFieldDef, isServerList, visibleColumns } = options;

  // Prédicat partagé : une colonne est "à totaliser" si son type déclaré est 'number' ou 'duration',
  // OU par repli sur le type JS réel d'au moins une valeur des lignes (en mémoire seulement) — SAUF
  // 'select'/'multiselect' (clé étrangère), jamais sommés même si leurs valeurs sont des ids
  // numériques : ce sont les deux seuls types où une déclaration de champ fait autorité contre le
  // typeof runtime (une relation sans "type" explicite retombe sur 'text' par défaut — un défaut de
  // rendu de formulaire, pas une vraie déclaration — donc le repli typeof doit rester actif pour ne
  // pas cesser de sommer un champ related réellement numérique). ListColumnConfig.hideTotal exclut une
  // colonne précise même si elle est numérique. Réutilisé par columnTotals (pied de page) ET par les
  // sous-totaux de groupe — même règle "colonne numérique", ensembles de lignes différents.
  function isSummableColumn(key: string): boolean {
    if (props.listConfig?.columns?.[key]?.hideTotal || getFieldDef(key)?.hideTotal) return false;
    const declaredType = getFieldDef(key)?.type;
    if (declaredType === 'select' || declaredType === 'multiselect') return false;
    if (declaredType === 'number' || declaredType === 'duration') return true;
    // Repli sur le type réel des valeurs : lignes en mémoire seulement (une liste servie par le
    // serveur s'en tient au type déclaré — ses sous-totaux viennent de `read_group`).
    return !isServerList.value && (props.items || []).some(item => typeof item[key] === 'number');
  }

  // Colonnes dont un groupe affiche le sous-total : les colonnes à totaliser visibles — et, pour une
  // liste servie par le serveur, seulement celles dont le champ est publié agrégeable (`aggregator`,
  // calculé par `read_group`) : un champ calculé sans expression SQL n'a pas de sous-total.
  const subtotalColumns = computed<string[]>(() => visibleColumns.value
    .map(col => col.key)
    .filter(key => isSummableColumn(key) && (!isServerList.value || !!getFieldDef(key)?.aggregator)));

  // Agrégat d'une colonne (ListColumnConfig.aggregator, sur le panneau ou sur la colonne d'un widget
  // relationnel) : somme par défaut, ou moyenne des valeurs renseignées.
  function columnAggregator(key: string): 'sum' | 'avg' {
    return (props.listConfig?.columns?.[key]?.aggregator ?? getFieldDef(key)?.aggregator) === 'avg' ? 'avg' : 'sum';
  }

  function aggregateColumn(key: string, rows: ListItem[]): number {
    const values = rows.map(r => r[key]).filter((v): v is number => typeof v === 'number');
    const sum = values.reduce((acc, v) => acc + v, 0);
    if (columnAggregator(key) !== 'avg') return sum;
    if (!values.length) return 0;
    // Moyenne arrondie : à la minute pour une durée, au centième sinon.
    const avg = sum / values.length;
    return getFieldDef(key)?.type === 'duration' ? Math.round(avg) : Math.round(avg * 100) / 100;
  }

  // Total de chaque colonne numérique visible, sur les lignes actuellement affichées — masqué (voir
  // <tfoot> dans GenericList.vue) dès que le regroupement est actif : les sous-totaux par groupe le
  // rendent redondant.
  const columnTotals = computed<Record<string, number>>(() => {
    const totals: Record<string, number> = {};
    if (!props.listConfig?.showColumnTotals) return totals;
    for (const col of visibleColumns.value) {
      if (!isSummableColumn(col.key)) continue;
      totals[col.key] = aggregateColumn(col.key, options.displayedItems());
    }
    return totals;
  });

  // Une colonne "duration" reste sommée comme n'importe quel nombre (minutes additives) — seul
  // l'AFFICHAGE du total suit le format Xh/XhYY de la colonne, cohérent avec ses propres cellules.
  function formatAggregate(key: string, value: number): string | number {
    return getFieldDef(key)?.type === 'duration' ? formatDuration(value) : formatNumber(value);
  }

  function formatColumnTotal(key: string): string | number {
    const total = columnTotals.value[key];
    if (total === undefined) return '';
    return formatAggregate(key, total);
  }

  return { isSummableColumn, subtotalColumns, columnAggregator, columnTotals, formatColumnTotal, formatSubtotal: formatAggregate };
}

export type ListTotals = ReturnType<typeof useListTotals>;
