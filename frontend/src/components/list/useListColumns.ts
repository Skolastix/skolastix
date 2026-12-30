// Colonnes de la liste générique (architecture.md § 15.AY) : colonnes affichées et leur ordre,
// largeurs (redimensionnement), réordonnancement au glisser-déposer, colonnes figées, et ce que
// chaque colonne permet (tri, filtre, saisie). Sorti de GenericList.vue (audit d'architecture GEN-1,
// étape 3) sans changement de comportement.
import { computed, ref, watch, type ComputedRef } from 'vue';
import { conditionOf, evaluateCondition } from '../../utils/fieldExpressions';
import { isFieldFilterableInDomain } from '../../utils/domain';
import { measureTextWidth } from '../../utils/measureText';
import type { ListColumn, ListConfig, FieldDef, ListItem } from './listTypes';

export interface ListColumnsSource {
  columns: ListColumn[];
  fields?: FieldDef[];
  listConfig?: ListConfig;
}

export interface ListColumnsOptions {
  getFieldDef: (key: string) => FieldDef | undefined;
  isServerList: ComputedRef<boolean>;
  isMultiSelectAllowed: ComputedRef<boolean>;
}

/** Style d'une cellule figée à gauche. */
export type FrozenStyle = { position: 'sticky'; left: string };

export function useListColumns(props: ListColumnsSource, options: ListColumnsOptions) {
  const { getFieldDef, isServerList, isMultiSelectAllowed } = options;

  const isEditableInline = computed(() => props.listConfig?.editableInline !== false);

  // Largeur par défaut pour un type de colonne intrinsèquement étroit (voir totalTableWidth/
  // startResize : sans width explicite, une colonne retombe sur un partage ~150px, beaucoup trop
  // large pour un simple nombre ou un bouton d'icône) — seulement un repli, une largeur explicite
  // (ui.json ColumnConfig.width, ou déjà posée sur la colonne d'origine) garde toujours priorité.
  function defaultColumnWidth(key: string): number | undefined {
    const fieldDef = getFieldDef(key);
    if (!fieldDef) return undefined;
    if (fieldDef.widget === 'relation_browser') return 70;
    if (fieldDef.type === 'number') return 100;
    return undefined;
  }

  // Gestion des colonnes internes (pour réordonner/redimensionner localement)
  const internalColumns = ref<ListColumn[]>([]);

  // Sans `deep` (audit FRONT-2) : `fields` porte les options des relations, donc l'enregistrement complet
  // de chaque ressource liée (`rawData`) ; un `watch` profond les parcourait tous à chaque rendu. Les
  // trois sources ne sont jamais modifiées sur place (configuration des écrans, champs recalculés par
  // le contrôleur d'écran à chaque rendu) : un changement de référence suffit.
  watch([() => props.columns, () => props.listConfig, () => props.fields], () => {
    const columnsConfig = props.listConfig?.columns || {};
    // Colonnes retirées par le panneau (`hidden: true`) : jamais affichées ni proposées.
    const removedKeys = new Set(Object.keys(columnsConfig).filter(key => columnsConfig[key]?.hidden === true));
    // Liste blanche seulement si une entrée au moins décrit une colonne à garder : une config faite
    // uniquement de colonnes retirées laisse toutes les autres en place.
    const configKeys = Object.keys(columnsConfig).filter(key => !removedKeys.has(key));
    if (configKeys.length > 0) {
      // Si la config spécifie des colonnes précises, on filtre et on réordonne selon la config
      const mapped: ListColumn[] = [];
      configKeys.forEach(key => {
        const originalCol = props.columns.find(c => c.key === key);
        if (originalCol) {
          const colConf = columnsConfig[key];
          const isVisible = colConf.visibleByDefault !== undefined ? colConf.visibleByDefault : true;
          mapped.push({
            ...originalCol,
            label: colConf.label || originalCol.label,
            width: colConf.width || originalCol.width || defaultColumnWidth(key) || undefined,
            visible: isVisible,
            help: colConf.help || originalCol.help,
          });
        }
      });
      internalColumns.value = mapped;
    } else {
      // Comportement par défaut (conserver toutes les colonnes d'origine, sauf celles retirées)
      internalColumns.value = props.columns.filter(c => !removedKeys.has(c.key)).map(c => ({
        ...c,
        width: c.width || defaultColumnWidth(c.key) || undefined,
        visible: c.visible !== false,
        help: c.help,
      }));
    }
  }, { immediate: true });

  const visibleColumns = computed(() => internalColumns.value.filter(c => c.visible));

  // Colonne d'actions : 40 px (suppression, annulation d'un ajout), élargie pour les libellés des
  // actions par ligne (`listConfig.rowActions`), sans quoi le <colgroup> les coupait.
  const actionsColumnWidth = computed(() => {
    const rowActions = props.listConfig?.rowActions || [];
    if (!rowActions.length) return 40;
    const buttons = rowActions.reduce((acc, action) => acc + Math.ceil(measureTextWidth(action.label, 12)) + 18 + (action.icon ? 18 : 0), 0);
    return Math.max(40, buttons + 8 * (rowActions.length - 1) + 12 + (props.listConfig?.disableDelete ? 0 : 32));
  });

  const totalTableWidth = computed(() => {
    const colsWidth = visibleColumns.value.reduce((acc, col) => acc + (col.width || 150), 0);
    const checkboxWidth = isMultiSelectAllowed.value ? 40 : 0;
    return colsWidth + checkboxWidth + actionsColumnWidth.value;
  });

  function toggleColumnVisibility(key: string) {
    const col = internalColumns.value.find(c => c.key === key);
    if (col) col.visible = !col.visible;
  }

  // --- Colonnes figées (voir listConfig.frozenColumns) ---
  const frozenColumnCount = computed(() => Math.max(0, props.listConfig?.frozenColumns || 0));

  // Offset gauche cumulé (px) de chaque colonne visible qui EST effectivement figée (les
  // frozenColumnCount premières) — undefined pour une colonne non figée. Inclut la largeur de la
  // case à cocher (si présente) comme point de départ : dès qu'au moins une colonne est figée, la
  // case à cocher doit elle aussi rester visible, sans quoi les colonnes figées se retrouveraient
  // détachées à droite d'une case à cocher qui a défilé.
  const frozenColumnLeftOffsets = computed<(number | undefined)[]>(() => {
    const count = frozenColumnCount.value;
    const offsets: (number | undefined)[] = [];
    let acc = count > 0 && isMultiSelectAllowed.value ? 40 : 0;
    visibleColumns.value.forEach((col, idx) => {
      if (idx < count) {
        offsets.push(acc);
        acc += (col.width || 150);
      } else {
        offsets.push(undefined);
      }
    });
    return offsets;
  });

  // Style à appliquer à la cellule (th/td) d'index `index` dans visibleColumns si elle est figée,
  // undefined sinon — même mécanisme sticky que la colonne Actions, déjà figée à droite (voir
  // .actions-th/.actions-td), mais côté gauche et sur un nombre de colonnes variable.
  function frozenLeftStyle(index: number): FrozenStyle | undefined {
    const left = frozenColumnLeftOffsets.value[index];
    return left === undefined ? undefined : { position: 'sticky', left: left + 'px' };
  }

  function isLastFrozenColumn(index: number): boolean {
    return frozenColumnCount.value > 0 && index === frozenColumnCount.value - 1;
  }

  // --- Ce que permet chaque colonne ---
  function isColumnReadOnly(key: string, item?: ListItem): boolean {
    if (!isEditableInline.value) return true;
    const colConf = props.listConfig?.columns?.[key];
    if (colConf?.readOnly === true) return true;
    // Condition déclarative de la colonne (domaine sur la ligne, utils/fieldExpressions.ts — audit
    // SEP-2), `parent` étant la fiche qui contient la liste.
    const scope = { model: item, parent: props.listConfig?.decorationParent };
    if (conditionOf(colConf?.readOnly) && item && evaluateCondition(colConf?.readOnly, scope)) return true;
    // Repli sur le readOnly déclaré côté backend (ex: related_field readOnly=True) — statique, ou
    // une expression PAR LIGNE (`model` = la ligne courante), même convention que GenericForm.vue
    // (voir ui.json, ex. Teacher.preferred_subject_id) : déclarée une seule fois sur le modèle
    // Python (info={"readOnlyExpr": ...}), elle s'applique alors identiquement à toute vue qui
    // liste cette ressource, formulaire ou liste, sans rien à redéclarer côté appelant.
    const fieldDef = getFieldDef(key);
    if (fieldDef?.readOnly === true) return true;
    return !!item && evaluateCondition(fieldDef?.readOnlyExpr, scope);
  }

  // Capacité publiée par le modèle pour chaque champ (generic.py::_publish_capabilities : jamais une
  // relation multiple, qui n'a pas d'ordre), que ce panneau peut surcharger
  // (listConfig.columns[key].sortable, prioritaire).
  // Une liste servie par le serveur ne trie que ce que le serveur sait trier : un champ du modèle publié
  // triable — une colonne sans champ (décorative) ou un champ calculé sans expression SQL n'est pas
  // présenté comme triable, quelle que soit la configuration de l'écran.
  function isColumnSortable(key: string): boolean {
    const colConf = props.listConfig?.columns?.[key];
    const field = getFieldDef(key);
    if (isServerList.value && (!field || field.sortable === false)) return false;
    if (colConf?.sortable === false) return false;
    if (colConf?.sortable === true) return true;
    return field?.sortable !== false;
  }

  function isColumnRequired(key: string): boolean {
    return props.listConfig?.columns?.[key]?.required === true;
  }

  // Entonnoir d'en-tête : seulement pour une colonne dont le champ peut entrer dans un filtre — même
  // règle que la liste des champs de la popin (isFieldFilterableInDomain).
  function isColumnFilterable(key: string): boolean {
    const colConf = props.listConfig?.columns?.[key];
    if (colConf?.filterable === false) return false;
    const field = (props.fields || []).find(f => f.key === key);
    return !!field && isFieldFilterableInDomain(field);
  }

  // Colonne numérique (nombre, durée) : libellé calé à droite, comme ses valeurs.
  function isNumericColumn(key: string): boolean {
    const type = getFieldDef(key)?.type;
    return type === 'number' || type === 'duration';
  }

  function columnListConfig(key: string): ListConfig | undefined {
    return props.listConfig?.columns?.[key]?.listConfig;
  }

  // Sur-en-têtes de colonnes (voir listConfig.columnGroups) : true dès qu'au moins une entrée est
  // déclarée, indépendamment des colonnes visibles — pilote la désactivation du glisser-déposer.
  const columnGroupsActive = computed(() => !!(props.listConfig?.columnGroups && Object.keys(props.listConfig.columnGroups).length));

  // --- Redimensionnement de colonnes ---
  let startX = 0;
  let startWidth = 0;
  let resizingKey: string | null = null;

  function startResize(event: MouseEvent, key: string) {
    startX = event.clientX;
    resizingKey = key;
    const col = internalColumns.value.find(c => c.key === key);
    if (col) startWidth = col.width || 150;
    document.addEventListener('mousemove', onResize);
    document.addEventListener('mouseup', stopResize);
    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';
  }

  function onResize(event: MouseEvent) {
    if (!resizingKey) return;
    const diff = event.clientX - startX;
    const col = internalColumns.value.find(c => c.key === resizingKey);
    if (col) col.width = Math.max(50, startWidth + diff);
  }

  function stopResize() {
    document.removeEventListener('mousemove', onResize);
    document.removeEventListener('mouseup', stopResize);
    resizingKey = null;
    document.body.style.cursor = '';
    document.body.style.userSelect = '';
  }

  // --- Glisser-déposer de colonnes (réordonnancement) ---
  let draggedIdx: number | null = null;

  function onDragStart(event: DragEvent, index: number) {
    if (columnGroupsActive.value) return;
    draggedIdx = index;
    if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move';
  }

  function onDragOver(event: DragEvent) {
    if (columnGroupsActive.value) return;
    event.preventDefault();
  }

  function onDrop(index: number) {
    if (columnGroupsActive.value) return;
    if (draggedIdx === null || draggedIdx === index) return;
    // Retrouver les colonnes réelles correspondantes, puis les repositionner dans internalColumns
    const visibleCols = [...visibleColumns.value];
    const targetCol = visibleCols[index];
    const sourceCol = visibleCols[draggedIdx];
    const sourceIdx = internalColumns.value.findIndex(c => c.key === sourceCol.key);
    const targetIdx = internalColumns.value.findIndex(c => c.key === targetCol.key);
    if (sourceIdx !== -1 && targetIdx !== -1) {
      const col = internalColumns.value.splice(sourceIdx, 1)[0];
      internalColumns.value.splice(targetIdx, 0, col);
    }
    draggedIdx = null;
  }

  return {
    internalColumns, visibleColumns, totalTableWidth, actionsColumnWidth, toggleColumnVisibility,
    frozenColumnCount, frozenLeftStyle, isLastFrozenColumn,
    isColumnReadOnly, isColumnSortable, isColumnRequired, isColumnFilterable, isNumericColumn, columnListConfig,
    columnGroupsActive, startResize, onDragStart, onDragOver, onDrop,
  };
}

export type ListColumns = ReturnType<typeof useListColumns>;
