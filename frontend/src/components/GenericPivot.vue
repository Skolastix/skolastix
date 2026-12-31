<template>
  <div class="generic-pivot-container">
    <!-- Barre d'outils (architecture.md § 15.L) : « Filtrer » et « Colonnes », chacun masquable depuis
         le ui.json (`showFilterWidget`, `showColumnPicker`), puis la sélection et ses actions groupées. -->
    <div v-if="toolbarVisible" class="pivot-toolbar">
      <GenericListFilterPicker
        v-if="filterWidgetVisible"
        :predefined-filters="predefinedFilters"
        :custom-filters="filters.customFilters.value"
        :active-predefined-names="filters.activePredefinedNames.value"
        :active-custom-ids="filters.activeCustomIds.value"
        :current-user-id="currentUserId"
        :has-custom-domain="filters.adhocCustomDomain.value.length > 0"
        @toggle-predefined="filters.togglePredefinedFilter"
        @toggle-custom="filters.toggleCustomFilter"
        @open-custom-builder="filters.openCustomFilterModal(null)"
        @delete-custom-filter="filters.deleteCustomFilter"
        @clear-custom-domain="filters.onCustomFilterApplied([])"
      />
      <PivotGroupByPicker
        v-if="groupByPickerVisible"
        :choices="groupByChoices"
        :model-value="activeGroupBy"
        @update:model-value="activeGroupBy = $event"
      />
      <PivotColumnPicker
        v-if="columnPickerVisible"
        :options="columnOptions"
        :grouped="!!matrixGroupBy"
        :hidden="hiddenValues"
        :hide-empty-columns="hideEmptyColumns"
        :hide-empty-rows="hideEmptyRows"
        @toggle="toggleHiddenValue"
        @show-all="hiddenValues = new Set()"
        @update:hide-empty-columns="hideEmptyColumns = $event"
        @update:hide-empty-rows="hideEmptyRows = $event"
      />
      <template v-if="selectionEnabled && selectedRecordIds.length > 0">
        <span class="selection-badge">{{ selectionBadge }}</span>
        <span v-if="actionError" class="pivot-action-error">{{ actionError }}</span>
        <BaseButton
          v-for="action in availableActions"
          :key="action.id"
          variant="primary"
          size="sm"
          :loading="actionLoading"
          @click="runAction(action)"
        >
          {{ action.label }}
        </BaseButton>
      </template>
    </div>

    <div v-if="loading" class="loader-container">
      <div class="spinner"></div>
    </div>
    <div v-else-if="error" class="pivot-error">{{ error }}</div>
    <div v-else class="table-wrapper">
      <table ref="tableEl" class="pivot-table">
        <thead>
          <tr>
            <th
              v-for="(dim, i) in rowDims"
              :key="'dim-' + i"
              :rowspan="headerRowCount"
              :class="frozenClass(i)"
              :style="frozenStyle(i)"
            >{{ dimHeaderLabel(dim) }}</th>
            <th
              v-for="(col, j) in fixedColumns"
              :key="col.key"
              :rowspan="headerRowCount"
              :class="frozenClass(rowDims.length + j)"
              :style="frozenStyle(rowDims.length + j)"
            >{{ col.label || fieldLabel(col.field) }}</th>
            <!-- Tableau regroupé (`matrix.groupBy`) : un en-tête par groupe, qui se plie et se déplie ;
                 plié, il occupe les deux lignes d'en-tête et n'a qu'une colonne, son sous-total. -->
            <template v-if="headerGroups">
              <th
                v-for="group in headerGroups"
                :key="'group-' + group.key"
                :colspan="group.span"
                :rowspan="group.folded ? headerRowCount : 1"
                class="pivot-group-th"
                :class="{ 'is-folded': group.folded }"
              >
                <button
                  type="button"
                  class="pivot-group-toggle"
                  :aria-expanded="group.folded ? 'false' : 'true'"
                  :title="group.folded ? $gettext('Déplier') : $gettext('Plier')"
                  @click="toggleGroup(group.key)"
                >
                  <BaseIcon :name="group.folded ? 'chevron-right' : 'chevron-down'" />
                  <span>{{ group.label }}</span>
                </button>
              </th>
            </template>
            <template v-else>
              <th v-for="col in displayColumns" :key="col.key">{{ col.label }}</th>
            </template>
          </tr>
          <tr v-if="headerRowCount === 2" class="pivot-second-header">
            <th
              v-for="col in unfoldedColumns"
              :key="col.key"
              :class="{ 'pivot-subtotal': col.kind === 'subtotal' }"
              :style="secondHeaderStyle"
            >{{ col.label }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in visibleRows" :key="row.key">
            <td
              v-for="(label, i) in row.labels"
              :key="'label-' + i"
              class="pivot-label-cell"
              :class="frozenClass(i)"
              :style="frozenStyle(i)"
            >{{ label }}</td>
            <td
              v-for="(col, j) in fixedColumns"
              :key="col.key"
              class="pivot-measure-cell"
              :class="frozenClass(rowDims.length + j)"
              :style="frozenStyle(rowDims.length + j)"
            >
              {{ formatMeasure(rowMeasure(row, col), col.field) }}
            </td>
            <template v-for="col in displayColumns" :key="col.key">
              <td
                v-if="col.kind === 'value'"
                class="pivot-cell"
                :class="{ 'is-selected': isCellSelected(row.key, col.values[0]), 'is-hatched': cellColor(row.key, col.values[0]) === 'HATCHED' }"
                :style="cellStyle(row.key, col.values[0])"
              >
                <div class="pivot-cell-inner">
                  <input
                    v-if="selectionEnabled && hasCellContent(row.key, col.values[0])"
                    type="checkbox"
                    class="pivot-cell-checkbox"
                    :checked="isCellSelected(row.key, col.values[0])"
                    @change="toggleCell(row.key, col.values[0])"
                  />
                  <template v-if="matrixCell.type === 'aggregate'">
                    <span class="pivot-cell-value">{{ formatMeasure(cellMeasure(row.key, col.values[0]), matrixCell.field) }}</span>
                  </template>
                  <template v-else>
                    <!-- Une étiquette par valeur, sur plusieurs lignes si besoin (2026-12-31) : le résumé
                         « N valeur(s) » cachait les valeurs dès 40 caractères. -->
                    <span class="pivot-cell-value pivot-cell-list-summary">
                      <span v-for="(tag, index) in listCellSummary(row.key, col.values[0]).labels" :key="index" class="pivot-cell-tag">{{ tag }}</span>
                      <template v-if="listCellSummary(row.key, col.values[0]).labels.length === 0">—</template>
                    </span>
                    <button
                      v-if="hasCellContent(row.key, col.values[0])"
                      class="btn-edit-cell"
                      :title="$gettext('Modifier')"
                      :aria-label="$gettext('Modifier')"
                      @click.stop="openCell(row.key, col.values[0])"
                    ><BaseIcon name="edit" /></button>
                  </template>
                </div>
              </td>
              <!-- Sous-total d'un groupe, déplié ou plié : la somme de ses colonnes, masquées comprises ;
                   case « liste » d'un groupe plié : les valeurs de toutes ses colonnes, sans doublon. -->
              <td v-else class="pivot-cell pivot-subtotal" :class="{ 'is-list': matrixCell.type !== 'aggregate' }">
                <span v-if="matrixCell.type === 'aggregate'" class="pivot-cell-value">{{ formatMeasure(cellsMeasure(row.key, col.values), matrixCell.field) }}</span>
                <div v-else class="pivot-cell-inner">
                  <span class="pivot-cell-value pivot-cell-list-summary">
                    <span v-for="(tag, index) in groupListLabels(row.key, col.values)" :key="index" class="pivot-cell-tag">{{ tag }}</span>
                    <template v-if="groupListLabels(row.key, col.values).length === 0">—</template>
                  </span>
                  <!-- Crayon d'un groupe plié : les enregistrements de toutes ses colonnes, en une fenêtre. -->
                  <button
                    v-if="col.values.some((colVal) => hasCellContent(row.key, colVal))"
                    class="btn-edit-cell"
                    :title="$gettext('Modifier')"
                    :aria-label="$gettext('Modifier')"
                    @click.stop="openCell(row.key, col.values, col.label)"
                  ><BaseIcon name="edit" /></button>
                </div>
              </td>
            </template>
          </tr>
          <tr v-if="visibleRows.length === 0">
            <td :colspan="rowDims.length + fixedColumns.length + displayColumns.length" class="pivot-empty">
              {{ $gettext('Aucune donnée.') }}
            </td>
          </tr>
        </tbody>
        <!-- Ligne de total (pivotConfig.showColumnTotals) : chaque enregistrement compté une fois
             par colonne, même quand une dimension de ligne est explosée (voir columnTotals). -->
        <tfoot v-if="showColumnTotals && visibleRows.length > 0">
          <tr class="pivot-total-row">
            <td
              v-for="(dim, i) in rowDims"
              :key="'total-dim-' + i"
              class="pivot-total-label"
              :class="frozenClass(i)"
              :style="frozenStyle(i)"
            >{{ i === 0 ? $gettext('Total') : '' }}</td>
            <td
              v-for="(col, j) in fixedColumns"
              :key="'total-' + col.key"
              class="pivot-measure-cell"
              :class="frozenClass(rowDims.length + j)"
              :style="frozenStyle(rowDims.length + j)"
            >{{ formatMeasure(columnTotals.fixed[col.key] ?? 0, col.field) }}</td>
            <td
              v-for="col in displayColumns"
              :key="'total-' + col.key"
              class="pivot-measure-cell"
              :class="{ 'pivot-subtotal': col.kind !== 'value' }"
            >
              <template v-if="matrixCell.type === 'aggregate'">{{ formatMeasure(columnTotalOf(col.values), matrixCell.field) }}</template>
            </td>
          </tr>
        </tfoot>
      </table>
    </div>

    <GenericListModal
      v-if="cellPopin"
      :resourceKey="cellPopin.resourceKey"
      :ids="cellPopin.ids"
      :title="cellPopin.title"
      :readOnly="cellPopin.readOnly"
      :listConfig="cellPopin.listConfig"
      @close="closeCellPopin"
    />
    <GenericListCustomFilterModal
      v-if="filterWidgetVisible"
      v-model="filters.showCustomFilterModal.value"
      :resource="resourceKey"
      :fields="filterableFields"
      :initial-domain="filters.adhocCustomDomain.value"
      :append-field="filters.customFilterAppendField.value"
      :resolve-fields="filters.resolveResourceFields.value"
      @apply="filters.onCustomFilterApplied"
      @saved="filters.onCustomFilterSaved"
    />
  </div>
</template>

<script setup lang="ts">
import BaseIcon from './BaseIcon.vue';
// Vue pivot générique (architecture.md section 15.L) : un tableau où les lignes sont les
// enregistrements d'une ressource de base (avec explosion optionnelle sur un champ m2m), les
// colonnes sont les valeurs distinctes d'un champ, et chaque cellule agrège ou résume les
// enregistrements du croisement ligne x colonne. Jamais d'édition directe sur une cellule agrégée
// (voir section 15.L) — l'édition d'une cellule "liste" passe par GenericListModal, réutilisé tel
// quel et filtré par la liste d'IDs déjà résolue ici (voir son prop `ids`), pas par un filtre
// serveur sur les axes ligne/colonne : ce sont souvent des champs dérivés (related_field, ex:
// division_id/mef_id) non filtrables en SQL.
import { ref, computed, inject, onMounted, onBeforeUnmount, watch, nextTick } from 'vue';
import { useResourceSchema, useSchemaReady, type SchemaProperty } from '../services/resourceSchema';
import { useQueryClient, type QueryKey } from '@tanstack/vue-query';
import * as api from '../services/api';
import { getAppHost } from '../modules/registry';
import BaseButton from './BaseButton.vue';
import GenericListModal from './GenericListModal.vue';
import GenericListFilterPicker from './GenericListFilterPicker.vue';
import GenericListCustomFilterModal from './GenericListCustomFilterModal.vue';
import PivotColumnPicker, { type PivotColumnOption } from './pivot/PivotColumnPicker.vue';
import PivotGroupByPicker from './pivot/PivotGroupByPicker.vue';
import { buildColumns, groupsOf, orderedValues, NO_GROUP, type PivotColumnMeta } from './pivot/pivotColumns';
import { useListFilters } from './list/useListFilters';
import { andDomain } from '../composables/listData';
import type { DomainNode, RelatedFilterField, ResolveResourceFields } from '../utils/domain';
import { genericCacheKey } from '../composables/useGenericCache';
import { errorMessage } from '../services/apiError';
import { useGenericActions, type ModelAction } from '../services/genericActions';
import { formatDuration, formatNumber } from '../utils/format';
import { $gettext, $ngettext } from '../i18n';
import { selectionConditionMet } from '../utils/fieldExpressions';
import { fallbackRelationLabel, relationNamesOf } from '../utils/relationNames';
import { readChildRecordNames } from '../utils/childRecordNames';
import type { ColumnConfig, ListConfig, PivotConfig, PivotDimension } from '../types/ui';

const queryClient = useQueryClient();

type RowDim = PivotDimension;

// Réglages du tableau croisé : une seule définition, celle du ui.json (types/ui.ts, PivotConfig) —
// `allowSelection` (vrai par défaut) : case à cocher et barre d'actions groupées ; `selectionLabel` :
// texte du compteur de sélection, `%{count}` remplacé par le nombre d'enregistrements choisis, traduit
// par le serveur comme les autres libellés.
const props = defineProps<{
  resourceKey: string;
  pivotConfig: PivotConfig;
}>();

const resourceSchema = useResourceSchema();
const schemaReady = useSchemaReady();

const loading = ref(true);
const error = ref<string | null>(null);
const actionError = ref<string | null>(null);
const actionLoading = ref(false);
const records = ref<api.GenericRecord[]>([]);
// Noms des enregistrements liés, par champ puis identifiant : lus dans les lignes (`relation_names`)
// ou dans les groupes de `read_group` (`[id, nom]`) — plus aucune ressource liée chargée entière.
const nameMaps = ref<Record<string, Record<string, string>>>({});
// Mode `read_group` : effectifs et agrégats des croisements (clé `ligne colonne`) et des lignes.
const groupedCells = ref<Map<string, { count: number; value: number }>>(new Map());
const groupedRows = ref<Array<{ key: string; combo: unknown[]; measures: Record<string, number> }>>([]);
// Mode `read_group` : totaux de la ligne de pied (`showColumnTotals`), par clé de colonne fixe et par
// valeur de la colonne explosée.
const groupedTotals = ref<PivotTotals>({ fixed: {}, matrix: {} });
// Actions du modèle, en cache partagé avec la liste et la fiche (services/genericActions.ts).
const genericActions = useGenericActions(() => props.resourceKey);
const selectedCells = ref<Set<string>>(new Set());
const cellPopin = ref<{ resourceKey: string; ids: number[]; title: string; listConfig: ListConfig; readOnly: boolean } | null>(null);

const rowDims = computed<RowDim[]>(() => {
  const r = props.pivotConfig?.row;
  return Array.isArray(r) ? r : (r ? [r] : []);
});
const fixedColumns = computed(() => props.pivotConfig?.columns || []);
const matrixField = computed(() => props.pivotConfig?.matrix?.field);
const matrixCell = computed(() => props.pivotConfig?.matrix?.cell || { type: 'aggregate' as const, field: '', agg: 'sum' });
const colorField = computed(() => props.pivotConfig?.colorField);
const selectionEnabled = computed(() => props.pivotConfig?.allowSelection !== false);
const showColumnTotals = computed(() => props.pivotConfig?.showColumnTotals === true);
// Colonnes rangées sous un en-tête commun (`matrix.groupBy`) et ordonnées (`matrix.orderBy`) : par
// le serveur (voir loadColumnMeta), un lien suivant l'ordre déclaré de sa cible.
// Regroupement des colonnes : celui du ui.json au chargement, puis celui que l'utilisateur choisit
// parmi `matrix.groupByChoices` (bouton « Regrouper les colonnes »).
const activeGroupBy = ref<string | null>(props.pivotConfig?.matrix?.groupBy || null);
const matrixGroupBy = computed(() => activeGroupBy.value);
const groupByChoices = computed(() => {
  const keys = [...new Set([...(props.pivotConfig?.matrix?.groupByChoices || []), props.pivotConfig?.matrix?.groupBy]
    .filter((key): key is string => !!key))];
  return keys.map((key) => ({ key, label: fieldLabel(key) }));
});
// Le bouton n'apparaît que si le ui.json propose des regroupements.
const groupByPickerVisible = computed(() => (props.pivotConfig?.matrix?.groupByChoices || []).length > 0);
const matrixOrderBy = computed(() => props.pivotConfig?.matrix?.orderBy || []);
const isSearchable = computed(() => resourceSchema.isSearchable(props.resourceKey));

// --- Filtres (architecture.md § 15.L) : domaine fixe du ui.json, et bouton « Filtrer » des listes,
// réutilisé tel quel (filtres prédéfinis, filtres personnalisés enregistrés). Une ressource virtuelle,
// que le serveur ne sait pas filtrer, n'a ni l'un ni l'autre.
const predefinedFilters = computed(() => props.pivotConfig?.predefinedFilters || []);
const filters = useListFilters({
  get title() { return props.resourceKey; },
  get listConfig() { return { predefinedFilters: predefinedFilters.value }; },
}, isSearchable);
const filterWidgetVisible = computed(() => props.pivotConfig?.showFilterWidget !== false && isSearchable.value);
const columnPickerVisible = computed(() => props.pivotConfig?.showColumnPicker !== false);
const toolbarVisible = computed(() => filterWidgetVisible.value || columnPickerVisible.value || groupByPickerVisible.value
  || (selectionEnabled.value && selectedRecordIds.value.length > 0));
// Domaine de toute lecture : le filtre fixe, puis les filtres cochés.
const activeDomain = computed<DomainNode>(() => (isSearchable.value
  ? andDomain(props.pivotConfig?.domain as DomainNode | undefined, filters.activeDomain.value)
  : []));
// Champs proposés par la fenêtre « Filtre personnalisé… » : ceux de la ressource (App.vue).
const resolveResourceFields = inject<ResolveResourceFields | null>('resolveResourceFields', null);
// Champs de la ressource, tels que la fenêtre de filtre personnalisé les attend (libellé et type lus).
const filterableFields = computed(() =>
  (resolveResourceFields?.(props.resourceKey) || []) as Array<RelatedFilterField & { label: string; type: string }>);
const currentUserId = ref<number | null>(null);
api.fetchWhoAmICached().then((who) => { currentUserId.value = who.id; }).catch(() => {});

// --- Colonnes affichées : masquées par l'utilisateur, vides, groupes pliés (pivot/pivotColumns.ts).
// Pas gardé d'une visite à l'autre, comme les colonnes d'une liste.
const hiddenValues = ref<Set<string>>(new Set());
const hideEmptyColumns = ref(props.pivotConfig?.hideEmptyColumns === true);
const hideEmptyRows = ref(props.pivotConfig?.hideEmptyRows === true);
// Groupes dont l'utilisateur a inversé l'état de départ (`matrix.groupsFolded`).
const toggledGroups = ref<Set<string>>(new Set());
const columnMeta = ref<PivotColumnMeta | null>(null);

function toggleHiddenValue(value: string) {
  const next = new Set(hiddenValues.value);
  if (next.has(value)) next.delete(value); else next.add(value);
  hiddenValues.value = next;
}

function toggleGroup(key: string) {
  const next = new Set(toggledGroups.value);
  if (next.has(key)) next.delete(key); else next.add(key);
  toggledGroups.value = next;
}

function fieldSchemaProp(field: string): SchemaProperty | undefined {
  return resourceSchema.property(props.resourceKey, field);
}

function fieldResource(field: string): string | null {
  return resourceSchema.relationOf(props.resourceKey, field) ?? null;
}

function fieldLabel(field: string): string {
  return fieldSchemaProp(field)?.title || field;
}

function dimHeaderLabel(dim: RowDim): string {
  return dim.label || fieldLabel(dim.field);
}

function nameOf(field: string, value: unknown): string {
  if (!fieldResource(field)) return String(value);
  return nameMaps.value[field]?.[String(value)] ?? fallbackRelationLabel(value);
}

function dimLabel(dim: RowDim, value: unknown): string {
  return nameOf(dim.field, value);
}

function colLabel(rawVal: string): string {
  return matrixField.value ? nameOf(matrixField.value, rawVal) : rawVal;
}

// Pivot purement informatif (cellules agrégées, ni sélection ni couleur) sur une ressource que le
// serveur sait regrouper : tout vient de `read_group` (audit SEP-5 temps 2), aucun enregistrement
// n'est téléchargé. Sinon, les seules colonnes utiles des lignes (`?fields=`) : il faut alors les
// identifiants de chaque croisement (sélection, couleur, fenêtre d'une cellule « liste »).
const useReadGroup = computed(() => matrixCell.value.type === 'aggregate' && !colorField.value
  && !selectionEnabled.value && resourceSchema.isSearchable(props.resourceKey));

function cartesian(arrays: unknown[][]): unknown[][] {
  return arrays.reduce<unknown[][]>((acc, curr) => acc.flatMap(a => curr.map(c => [...a, c])), [[]]);
}

const grouped = computed(() => {
  const rowRecordIds = new Map<string, Set<number>>();
  if (useReadGroup.value) {
    const rowLabelParts = new Map(groupedRows.value.map((row) => [row.key, row.combo]));
    for (const row of groupedRows.value) rowRecordIds.set(row.key, new Set());
    const colValuesSet = new Set<string>([...groupedCells.value.keys()].map((key) => key.split(' ').pop() as string));
    return { rowRecordIds, rowLabelParts, cellRecordIds: new Map<string, Set<number>>(), colValuesSet };
  }
  const rowLabelParts = new Map<string, unknown[]>();
  const cellRecordIds = new Map<string, Set<number>>();
  const colValuesSet = new Set<string>();

  for (const rec of records.value) {
    const dimValueSets = rowDims.value.map(dim => {
      if (dim.explode) {
        // Champ multiple éclaté (liste d'identifiants) : une ligne par valeur.
        const arr = (rec[dim.field] || []) as unknown[];
        return arr;
      }
      const v = rec[dim.field];
      return (v === undefined || v === null) ? [] : [v];
    });
    if (dimValueSets.some((s) => s.length === 0)) continue;
    const combos = cartesian(dimValueSets);

    const colVal = matrixField.value ? rec[matrixField.value] : null;
    const hasCol = colVal !== null && colVal !== undefined;
    if (hasCol) colValuesSet.add(String(colVal));

    for (const combo of combos) {
      const rowKey = combo.join(' ');
      if (!rowRecordIds.has(rowKey)) {
        rowRecordIds.set(rowKey, new Set());
        rowLabelParts.set(rowKey, combo);
      }
      rowRecordIds.get(rowKey)!.add(rec.id);

      if (hasCol) {
        const cellKey = rowKey + ' ' + colVal;
        if (!cellRecordIds.has(cellKey)) cellRecordIds.set(cellKey, new Set());
        cellRecordIds.get(cellKey)!.add(rec.id);
      }
    }
  }

  return { rowRecordIds, rowLabelParts, cellRecordIds, colValuesSet };
});

const recordsById = computed<Record<number, api.GenericRecord>>(() => Object.fromEntries(records.value.map(r => [r.id, r])));

// Valeurs de colonne présentes, dans l'ordre (`matrix.orderBy` du serveur, sinon par libellé).
const sortedColValues = computed(() => orderedValues(Array.from(grouped.value.colValuesSet), columnMeta.value, colLabel));

const pivotRows = computed(() => {
  const { rowRecordIds, rowLabelParts } = grouped.value;
  const rows = Array.from(rowRecordIds.keys()).map(rowKey => {
    const combo = rowLabelParts.get(rowKey)!;
    const labels = combo.map((v, i) => dimLabel(rowDims.value[i], v));
    return { key: rowKey, labels, recordIds: Array.from(rowRecordIds.get(rowKey)!) };
  });
  rows.sort((a, b) => (a.labels[0] || '').localeCompare(b.labels[0] || ''));
  return rows;
});

function cellRecordIdsFor(rowKey: string, colVal: string): number[] {
  return Array.from(grouped.value.cellRecordIds.get(rowKey + ' ' + colVal) || []);
}

function hasCellContent(rowKey: string, colVal: string): boolean {
  if (useReadGroup.value) return (groupedCells.value.get(rowKey + ' ' + colVal)?.count ?? 0) > 0;
  return cellRecordIdsFor(rowKey, colVal).length > 0;
}

function aggregateValue(recordIds: number[], field: string, agg?: string): number {
  const vals = recordIds.map(id => Number(recordsById.value[id]?.[field]) || 0);
  if (agg === 'sum' || !agg) return vals.reduce((a, b) => a + b, 0);
  return 0;
}

// Mesure d'une colonne fixe pour une ligne, et d'un croisement : calculées par `read_group`, ou
// sommées sur les lignes lues.
function rowMeasure(row: { key: string; recordIds: number[] }, col: { field: string; agg: string }): number {
  if (useReadGroup.value) return groupedRows.value.find((r) => r.key === row.key)?.measures[col.field] ?? 0;
  return aggregateValue(row.recordIds, col.field, col.agg);
}

function cellMeasure(rowKey: string, colVal: string): number {
  if (useReadGroup.value) return groupedCells.value.get(rowKey + ' ' + colVal)?.value ?? 0;
  return aggregateValue(cellRecordIdsFor(rowKey, colVal), matrixCell.value.field, matrixCell.value.agg);
}

// Une case est vide sans rien à lister (cellule « liste ») ou sans valeur (cellule agrégée : 0 h).
function isCellEmpty(rowKey: string, colVal: string): boolean {
  if (matrixCell.value.type === 'aggregate') return cellMeasure(rowKey, colVal) === 0;
  // Case « liste » : rien à lister (« — »), qu'elle n'ait aucun enregistrement ou seulement des
  // enregistrements sans valeur.
  const field = matrixCell.value.field;
  return cellRecordIdsFor(rowKey, colVal).every((id) => !(recordsById.value[id]?.[field] as unknown[] | undefined)?.length);
}

// Somme de plusieurs croisements (sous-total d'un groupe de colonnes) : chaque enregistrement n'a
// qu'une valeur de colonne, les croisements sont disjoints.
function cellsMeasure(rowKey: string, colVals: string[]): number {
  return colVals.reduce((sum, colVal) => sum + cellMeasure(rowKey, colVal), 0);
}

function isFolded(groupKey: string): boolean {
  return (props.pivotConfig?.matrix?.groupsFolded === true) !== toggledGroups.value.has(groupKey);
}

// Colonnes dessinées et ligne de sur-en-tête (pivot/pivotColumns.ts).
const columnLayout = computed(() => {
  const values = sortedColValues.value;
  const groupKeys = matrixGroupBy.value ? groupsOf(values, columnMeta.value).map((group) => group.key) : [];
  return buildColumns({
    values,
    meta: columnMeta.value,
    grouped: !!matrixGroupBy.value,
    labelOf: colLabel,
    hidden: hiddenValues.value,
    folded: new Set(groupKeys.filter(isFolded)),
    // Une case « liste » ne s'additionne pas : ni sous-total, ni groupe plié.
    subtotals: matrixCell.value.type === 'aggregate',
    isEmpty: (colVal) => pivotRows.value.every((row) => isCellEmpty(row.key, colVal)),
    hideEmpty: hideEmptyColumns.value,
  });
});
const displayColumns = computed(() => columnLayout.value.columns);
const headerGroups = computed(() => columnLayout.value.headerGroups);
const unfoldedColumns = computed(() => displayColumns.value.filter((col) => col.kind !== 'folded'));
// Deux lignes d'en-tête dès qu'un groupe est déplié ; tous pliés, une seule suffit.
const headerRowCount = computed(() => (headerGroups.value && unfoldedColumns.value.length > 0 ? 2 : 1));

// Lignes affichées : sans les lignes vides dans les colonnes dessinées (`hideEmptyRows`).
const visibleRows = computed(() => (hideEmptyRows.value
  ? pivotRows.value.filter((row) => displayColumns.value.some((col) => col.values.some((colVal) => !isCellEmpty(row.key, colVal))))
  : pivotRows.value));

// Choix du bouton « Colonnes » : toutes les valeurs présentes, rangées par groupe.
const columnOptions = computed<PivotColumnOption[]>(() => sortedColValues.value.map((value) => {
  const group = columnMeta.value?.groupOf.get(value) ?? NO_GROUP;
  return { value, label: colLabel(value), group, groupLabel: columnMeta.value?.groupLabels.get(group) ?? '—' };
}));

// Ligne de total (`showColumnTotals`) : chaque enregistrement compté UNE fois par colonne, même
// quand une dimension de ligne est explosée (`explode`) — un service à deux enseignants apparaît sur
// deux lignes, mais ses heures ne comptent qu'une fois dans le total, qui n'est donc pas toujours la
// somme des cases affichées au-dessus. Ne comptent que les enregistrements présents dans le tableau
// (toutes les dimensions de ligne renseignées). Mode `read_group` : une requête de plus, regroupée
// sur la seule colonne explosée (voir loadGrouped).
interface PivotTotals {
  fixed: Record<string, number>;
  matrix: Record<string, number>;
}
const columnTotals = computed<PivotTotals>(() => {
  if (useReadGroup.value) return groupedTotals.value;
  const { rowRecordIds, cellRecordIds } = grouped.value;
  const shownIds = [...new Set([...rowRecordIds.values()].flatMap((ids) => [...ids]))];
  const fixed = Object.fromEntries(fixedColumns.value.map((col) => [col.key, aggregateValue(shownIds, col.field, col.agg)]));
  const idsByColumn = new Map<string, Set<number>>();
  for (const [cellKey, ids] of cellRecordIds) {
    const colVal = cellKey.split(' ').pop() as string;
    if (!idsByColumn.has(colVal)) idsByColumn.set(colVal, new Set());
    for (const id of ids) idsByColumn.get(colVal)!.add(id);
  }
  const matrix = Object.fromEntries([...idsByColumn].map(([colVal, ids]) => [colVal,
    aggregateValue([...ids], matrixCell.value.field, matrixCell.value.agg)]));
  return { fixed, matrix };
});

function columnTotalOf(colVals: string[]): number {
  return colVals.reduce((sum, colVal) => sum + (columnTotals.value.matrix[colVal] ?? 0), 0);
}

// Colonnes figées à gauche (`frozenColumns`) : les en-têtes de ligne puis les mesures fixes, jamais
// les colonnes explosées. Même principe que `listConfig.frozenColumns` (list/useListColumns.ts),
// mais les largeurs ne sont pas déclarées ici : elles sont mesurées dans le tableau rendu.
const leadingColumnCount = computed(() => rowDims.value.length + fixedColumns.value.length);
const frozenColumnCount = computed(() => Math.min(Math.max(0, props.pivotConfig?.frozenColumns || 0), leadingColumnCount.value));
const tableEl = ref<HTMLTableElement | null>(null);
const frozenOffsets = ref<number[]>([]);
// Hauteur de la première ligne d'en-tête : la seconde (tableau regroupé) reste collée juste dessous.
const firstHeaderRowHeight = ref(0);
const secondHeaderStyle = computed(() => ({ top: `${firstHeaderRowHeight.value}px` }));

function measureFrozenOffsets() {
  const firstRow = tableEl.value?.querySelector<HTMLElement>('thead tr');
  const groupHeights = headerGroups.value && firstRow
    ? Array.from(firstRow.children).filter((th) => (th as HTMLTableCellElement).rowSpan === 1).map((th) => th.getBoundingClientRect().height)
    : [];
  firstHeaderRowHeight.value = groupHeights.length ? Math.min(...groupHeights) : 0;
  const count = frozenColumnCount.value;
  const headers = tableEl.value ? Array.from(tableEl.value.querySelectorAll<HTMLElement>('thead th')).slice(0, count) : [];
  let left = 0;
  frozenOffsets.value = headers.map((th) => {
    const offset = left;
    left += th.getBoundingClientRect().width;
    return offset;
  });
}

function frozenStyle(index: number): { position: 'sticky'; left: string } | undefined {
  if (index >= frozenColumnCount.value) return undefined;
  return { position: 'sticky', left: `${frozenOffsets.value[index] ?? 0}px` };
}

function frozenClass(index: number): Record<string, boolean> {
  return {
    'column-frozen': index < frozenColumnCount.value,
    'column-frozen-last': index === frozenColumnCount.value - 1,
  };
}

let resizeObserver: ResizeObserver | null = null;
watch(tableEl, (table) => {
  resizeObserver?.disconnect();
  if (!table || (frozenColumnCount.value === 0 && !headerGroups.value) || typeof ResizeObserver === 'undefined') return;
  resizeObserver = new ResizeObserver(measureFrozenOffsets);
  resizeObserver.observe(table);
});
watch([visibleRows, displayColumns, frozenColumnCount], () => nextTick(measureFrozenOffsets));
onBeforeUnmount(() => resizeObserver?.disconnect());

function isDurationField(field: string): boolean {
  return fieldSchemaProp(field)?.ui_type === 'duration';
}

// Le total agrégé (ex: somme de duration_minutes) reste calculé en minutes brutes (seule unité
// cohérente pour une somme) ; seul l'AFFICHAGE bascule en Xh/XhYY pour un champ de type duration —
// même principe que formatColumnTotal dans GenericList.vue.
function formatMeasure(total: number, field: string): string | number {
  return isDurationField(field) ? formatDuration(total) : formatNumber(total);
}

// Valeurs d'une cellule « liste » : leurs noms, chacun affiché en étiquette.
function listCellSummary(rowKey: string, colVal: string): { labels: string[]; childIds: number[] } {
  const svcIds = cellRecordIdsFor(rowKey, colVal);
  const childField = matrixCell.value.field;
  // Champ multiple de la ligne : les identifiants des enregistrements liés.
  const childIds = Array.from(new Set(svcIds.flatMap(id => (recordsById.value[id]?.[childField] || []) as number[])));
  return { labels: childIds.map(cid => nameOf(childField, cid)), childIds };
}

// Case « liste » d'un groupe de colonnes plié : les valeurs de ses cases, dans l'ordre, sans doublon.
function groupListLabels(rowKey: string, colVals: string[]): string[] {
  return [...new Set(colVals.flatMap((colVal) => listCellSummary(rowKey, colVal).labels))];
}

function cellColor(rowKey: string, colVal: string): string | null {
  const field = colorField.value;
  if (!field) return null;
  const svcIds = cellRecordIdsFor(rowKey, colVal);
  if (!svcIds.length) return null;
  const colors = new Set(svcIds.map(id => recordsById.value[id]?.[field]).filter(Boolean));
  if (colors.size === 0) return null;
  if (colors.size === 1) return Array.from(colors)[0] as string;
  return 'HATCHED';
}

function cellStyle(rowKey: string, colVal: string): Record<string, string> {
  const c = cellColor(rowKey, colVal);
  if (!c || c === 'HATCHED') return {};
  return { backgroundColor: `color-mix(in srgb, ${c} 25%, transparent)` };
}

function toggleCell(rowKey: string, colVal: string) {
  if (!selectionEnabled.value) return;
  const k = rowKey + ' ' + colVal;
  const next = new Set(selectedCells.value);
  if (next.has(k)) next.delete(k); else next.add(k);
  selectedCells.value = next;
}

function isCellSelected(rowKey: string, colVal: string): boolean {
  return selectedCells.value.has(rowKey + ' ' + colVal);
}

// Enregistrements de la ressource du pivot couverts par les cellules cochées (sans doublon).
const selectedRecordIds = computed(() => {
  const ids = new Set<number>();
  selectedCells.value.forEach(k => {
    // La clé peut contenir plusieurs ' ' (une par dimension de ligne) : le dernier segment
    // est toujours la valeur de colonne, tout le reste forme la rowKey d'origine.
    const parts = k.split(' ');
    const colVal = parts[parts.length - 1];
    const rowKey = parts.slice(0, -1).join(' ');
    cellRecordIdsFor(rowKey, colVal).forEach(id => ids.add(id));
  });
  return Array.from(ids);
});

const selectedRecords = computed(() => selectedRecordIds.value.map(id => recordsById.value[id]).filter(Boolean));

const selectionBadge = computed(() => {
  const count = selectedRecordIds.value.length;
  const label = props.pivotConfig?.selectionLabel;
  if (label) return label.replace(/%\{count\}/g, String(count));
  return $ngettext('%{count} ligne sélectionnée', '%{count} lignes sélectionnées', count, { count });
});

const availableActions = computed(() => {
  return genericActions.value.filter((a) => a.type === 'bulk_api').filter((a) => {
    // Condition déclarative sur la sélection (utils/fieldExpressions.ts — audit SEP-2).
    return selectionConditionMet(a.condition, selectedRecords.value);
  });
});

async function runAction(action: ModelAction) {
  actionError.value = null;
  actionLoading.value = true;
  try {
    // kwargs (pas args) : make_class_call_endpoint injecte toujours `db` en kwarg quand la
    // signature le porte, un appel positionnel entrerait donc en collision avec lui. `ids` est
    // le nom de paramètre générique attendu par toute action `bulk_api` (voir Service.align_bulk).
    await api.callClassMethod(props.resourceKey, String(action.id), { kwargs: { ids: selectedRecordIds.value } });
    selectedCells.value = new Set();
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: props.resourceKey } }));
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: 'alignments' } }));
    // Les lignes en cache viennent d'être invalidées (resource:mutated) : relues.
    await queryClient.invalidateQueries({ queryKey: ['genericList', props.resourceKey] });
    await loadRecords();
  } catch (e: unknown) {
    actionError.value = errorMessage(e, $gettext("Échec de l'action."));
  } finally {
    actionLoading.value = false;
  }
}

// Relit le tableau après une modification faite dans une fenêtre (crayon, fiche d'un service).
async function reloadAfterEdit() {
  await queryClient.invalidateQueries({ queryKey: ['genericList', props.resourceKey] });
  await loadRecords();
}

function closeCellPopin() {
  const wasDetail = !!matrixCell.value.detail;
  cellPopin.value = null;
  if (wasDetail) void reloadAfterEdit();
}

// Fenêtre du crayon réglée par l'écran (`matrix.cell.detail`, 2026-12-31) : titrée « ligne — colonne »,
// les colonnes déclarées (ce qui distingue les enregistrements de la case), sans ajout, suppression,
// regroupement ni filtre ; une case d'un seul enregistrement ouvre directement sa fiche, en grand.
async function openCellDetail(rowKey: string, columnTitle: string, recordIds: number[], extraColumns: Record<string, ColumnConfig> = {}) {
  const detail = matrixCell.value.detail!;
  if (recordIds.length === 1) {
    const saved = await getAppHost().openRecordForm(props.resourceKey, { id: recordIds[0], wide: true });
    if (saved) await reloadAfterEdit();
    return;
  }
  const rowLabels = pivotRows.value.find((row) => row.key === rowKey)?.labels || [];
  cellPopin.value = {
    resourceKey: props.resourceKey,
    ids: recordIds,
    title: `${rowLabels.join(' · ')} — ${columnTitle}`,
    readOnly: false,
    listConfig: {
      editableInline: false,
      disableAdd: true,
      disableDelete: true,
      showGroupByWidget: false,
      showFilterWidget: false,
      disablePagination: true,
      ...detail,
      ...(Object.keys(extraColumns).length ? { columns: { ...extraColumns, ...detail.columns } } : {}),
    },
  };
}

// Crayon d'une case, ou d'un groupe de colonnes plié (`colVals` : ses colonnes, `columnTitle` : son
// libellé) — ses enregistrements réunis ; la fenêtre montre alors aussi la colonne (ex. la classe),
// seule à distinguer des lignes venues de cases différentes.
function openCell(rowKey: string, colVals: string | string[], columnTitle?: string) {
  if (matrixCell.value.type !== 'list') return;
  const values = Array.isArray(colVals) ? colVals : [colVals];
  const svcIds = [...new Set(values.flatMap((colVal) => cellRecordIdsFor(rowKey, colVal)))];
  const matrixColumn = values.length > 1 && matrixField.value ? { [matrixField.value]: { visibleByDefault: true } } : {};
  if (matrixCell.value.detail) {
    void openCellDetail(rowKey, columnTitle ?? colLabel(values[0]), svcIds, matrixColumn);
    return;
  }
  cellPopin.value = {
    resourceKey: props.resourceKey,
    ids: svcIds,
    title: fieldLabel(matrixCell.value.field),
    readOnly: false,
    listConfig: {
      disableAdd: true,
      editableInline: true,
      columns: { ...matrixColumn, [matrixCell.value.field]: { visibleByDefault: true } },
    },
  };
}

// Cellules « liste » sur une relation possédée (one2many, ex. repartition_ids) : le serveur ne met pas
// leurs noms dans les lignes (`relation_names`) ; ceux qui manquent se lisent sur la ressource enfant,
// en une requête (2026-12-31 — sans quoi « Élément n° … », et le résumé « N valeur(s) »). Sans effet
// pour un tableau sans cellule « liste », ou dont tous les noms sont connus (many2many). Un échec garde
// l'affichage de repli.
async function completeListCellNames() {
  if (matrixCell.value.type !== 'list') return;
  const field = matrixCell.value.field;
  const resource = fieldResource(field);
  if (!resource) return;
  const known = nameMaps.value[field] || {};
  const missing = new Set<string>();
  for (const row of records.value) {
    const ids = row[field];
    if (!Array.isArray(ids)) continue;
    for (const id of ids) if (!(String(id) in known)) missing.add(String(id));
  }
  if (missing.size === 0) return;
  try {
    const names = await readChildRecordNames(resource, missing);
    nameMaps.value = { ...nameMaps.value, [field]: { ...known, ...names } };
  } catch {
    // Noms indisponibles : « Élément n° … » reste affiché.
  }
}

// Noms des liens lus dans les lignes (`relation_names`) : axes, colonnes, groupes de colonnes,
// cellules « liste ».
function collectNames(rows: Array<Record<string, unknown>>) {
  const fields = [...rowDims.value.map(d => d.field), matrixField.value, matrixGroupBy.value,
    matrixCell.value.type === 'list' ? matrixCell.value.field : null]
    .filter((field): field is string => !!field && !!fieldResource(field));
  const maps: Record<string, Record<string, string>> = {};
  for (const field of fields) {
    const map: Record<string, string> = (maps[field] = {});
    for (const row of rows) Object.assign(map, relationNamesOf(row, field));
  }
  nameMaps.value = maps;
}

// Colonnes lues sur chaque ligne (mode « lignes ») : axes, colonnes fixes, cellule, couleur, groupe
// et ordre des colonnes.
const neededFields = computed(() => [...new Set([
  'id',
  ...rowDims.value.map(d => d.field),
  ...fixedColumns.value.map(c => c.field),
  matrixField.value,
  matrixCell.value.field,
  colorField.value,
  matrixGroupBy.value,
].filter((field): field is string => !!field))].sort());

// Groupe de `read_group` : la valeur d'un regroupement (`[id, nom]` pour un lien), son nom retenu.
function groupValue(field: string, raw: unknown, names: Record<string, Record<string, string>>): unknown {
  if (Array.isArray(raw)) {
    (names[field] ||= {})[String(raw[0])] = String(raw[1]);
    return raw[0];
  }
  return raw;
}

// Lecture d'une entrée de cache : au serveur (`fetchQuery`, toujours relu : `staleTime` 0, décision
// n° 19), ou dans le cache seul — le tableau croisé revisité s'affiche d'abord avec ce que le cache
// garde, puis avec la réponse du serveur.
interface PivotRead<T> {
  queryKey: QueryKey;
  queryFn: (context: { signal?: AbortSignal }) => Promise<T>;
}
type Reader = <T>(read: PivotRead<T>) => Promise<T>;
const NOT_CACHED = Symbol('not cached');
const fromServer: Reader = (read) => queryClient.fetchQuery(read);
const fromCache: Reader = async <T,>(read: PivotRead<T>) => {
  const data = queryClient.getQueryData<T>(read.queryKey);
  if (data === undefined) throw NOT_CACHED;
  return data;
};

type ReadGroupResult = Awaited<ReturnType<typeof api.readGroup>>;

function readGroups(readWith: Reader, params: { groupby: string[]; aggregates: string[]; domain: DomainNode; orderby?: string }) {
  const { groupby, aggregates, domain, orderby } = params;
  return readWith<ReadGroupResult>({
    queryKey: ['genericList', props.resourceKey, { readGroup: { groupby, aggregates, domain, orderby: orderby ?? null, lazy: false } }],
    queryFn: ({ signal }) => api.readGroup(props.resourceKey, {
      groupby, aggregates, domain, ...(orderby ? { orderby } : {}), lazy: false, limit: 1000, signal,
    }),
  });
}

const cellAggregate = computed(() => `${matrixCell.value.field}:${matrixCell.value.agg || 'sum'}`);
const rowAggregates = computed(() => [...new Set(fixedColumns.value.map(c => `${c.field}:${c.agg || 'sum'}`))]);

// Colonnes vues du serveur, en une requête groupée sur la colonne explosée (avec son groupe et ses
// clés d'ordre, qui en dépendent) : leur ORDRE (`matrix.orderBy`, un lien suivant l'ordre déclaré de
// sa cible), leur GROUPE (`matrix.groupBy`) et, en mode `read_group`, les TOTAUX de la ligne de pied
// — chaque enregistrement compté une fois. Seuls comptent les enregistrements du tableau : toutes les
// dimensions de ligne renseignées, et le domaine actif.
const needsColumnQuery = computed(() => isSearchable.value
  && (!!matrixGroupBy.value || matrixOrderBy.value.length > 0 || (useReadGroup.value && showColumnTotals.value)));

async function loadColumnMeta(readWith: Reader, names: Record<string, Record<string, string>>) {
  const matrix = matrixField.value as string;
  const keys = [...new Set([matrixGroupBy.value, ...matrixOrderBy.value].filter((field): field is string => !!field && field !== matrix))];
  const withTotals = useReadGroup.value && showColumnTotals.value;
  const result = await readGroups(readWith, {
    groupby: [matrix, ...keys],
    aggregates: withTotals ? [...new Set([cellAggregate.value, ...rowAggregates.value])] : [],
    domain: andDomain(rowDims.value.map((dim) => [dim.field, '!=', false]) as DomainNode, activeDomain.value),
    orderby: [...keys, matrix].join(','),
  });
  const meta: PivotColumnMeta = { order: [], groupOf: new Map(), groupLabels: new Map() };
  const fixed: Record<string, number> = {};
  const totals: Record<string, number> = {};
  for (const group of result.groups) {
    for (const col of fixedColumns.value) {
      fixed[col.key] = (fixed[col.key] ?? 0) + (Number(group[`${col.field}:${col.agg || 'sum'}`]) || 0);
    }
    const colVal = groupValue(matrix, group[matrix], names);
    if (colVal === null || colVal === undefined || colVal === false) continue;
    const key = String(colVal);
    totals[key] = (totals[key] ?? 0) + (Number(group[cellAggregate.value]) || 0);
    if (!meta.groupOf.has(key)) meta.order.push(key);
    if (matrixGroupBy.value && !meta.groupOf.has(key)) {
      const raw = groupValue(matrixGroupBy.value, group[matrixGroupBy.value], names);
      const groupKey = raw === null || raw === undefined || raw === false ? NO_GROUP : String(raw);
      meta.groupOf.set(key, groupKey);
      meta.groupLabels.set(groupKey, groupKey === NO_GROUP ? '—' : nameOfIn(names, matrixGroupBy.value, groupKey));
    } else if (!meta.groupOf.has(key)) {
      meta.groupOf.set(key, NO_GROUP);
    }
  }
  if (withTotals) groupedTotals.value = { fixed, matrix: totals };
  // Sans ordre ni groupe demandé, la requête ne sert qu'aux totaux : les colonnes restent par libellé.
  if (!matrixGroupBy.value && matrixOrderBy.value.length === 0) meta.order = [];
  return meta;
}

function nameOfIn(names: Record<string, Record<string, string>>, field: string, value: string): string {
  return fieldResource(field) ? (names[field]?.[value] ?? fallbackRelationLabel(value)) : value;
}

// Sans le serveur (ressource virtuelle) : groupe de chaque colonne lu dans les lignes, ordre alphabétique.
function columnMetaFromRecords(): PivotColumnMeta | null {
  const groupField = matrixGroupBy.value;
  const matrix = matrixField.value;
  if (!groupField || !matrix) return null;
  const meta: PivotColumnMeta = { order: [], groupOf: new Map(), groupLabels: new Map() };
  for (const rec of records.value) {
    const colVal = rec[matrix];
    if (colVal === null || colVal === undefined || meta.groupOf.has(String(colVal))) continue;
    const raw = rec[groupField];
    const groupKey = raw === null || raw === undefined || raw === false ? NO_GROUP : String(raw);
    meta.groupOf.set(String(colVal), groupKey);
    meta.groupLabels.set(groupKey, groupKey === NO_GROUP ? '—' : nameOf(groupField, groupKey));
  }
  return meta;
}

// Mode `read_group` : les croisements (axes des lignes et colonne) et les lignes (axes seuls), avec
// leurs agrégats, en deux requêtes groupées ; les colonnes (ordre, groupe, totaux) en une troisième.
async function loadGrouped(readWith: Reader) {
  const rowFields = rowDims.value.map(d => d.field);
  const names: Record<string, Record<string, string>> = {};
  const [cells, rows, meta] = await Promise.all([
    readGroups(readWith, { groupby: [...rowFields, matrixField.value as string], aggregates: [cellAggregate.value], domain: activeDomain.value }),
    readGroups(readWith, { groupby: rowFields, aggregates: rowAggregates.value, domain: activeDomain.value }),
    needsColumnQuery.value ? loadColumnMeta(readWith, names) : Promise.resolve(null),
  ]);
  const cellMap = new Map<string, { count: number; value: number }>();
  for (const group of cells.groups) {
    const combo = rowFields.map(field => groupValue(field, group[field], names));
    const col = groupValue(matrixField.value as string, group[matrixField.value as string], names);
    if (combo.some(v => v === null || v === undefined) || col === null || col === undefined) continue;
    cellMap.set(`${combo.join(' ')} ${col}`, { count: group.__count, value: Number(group[cellAggregate.value]) || 0 });
  }
  groupedRows.value = rows.groups.flatMap((group) => {
    const combo = rowFields.map(field => groupValue(field, group[field], names));
    if (combo.some(v => v === null || v === undefined)) return [];
    const measures = Object.fromEntries(fixedColumns.value.map(c => [c.field, Number(group[`${c.field}:${c.agg || 'sum'}`]) || 0]));
    return [{ key: combo.join(' '), combo, measures }];
  });
  groupedCells.value = cellMap;
  columnMeta.value = meta;
  nameMaps.value = names;
}

// Mode « lignes » : les seules colonnes utiles, filtrées par le domaine actif (une ressource
// virtuelle, que le serveur ne sait ni projeter, ni filtrer, ni regrouper, est lue entière, comme
// avant).
async function loadRecords(readWith: Reader = fromServer) {
  if (useReadGroup.value) {
    await loadGrouped(readWith);
    return;
  }
  const names: Record<string, Record<string, string>> = {};
  const [res, meta] = await Promise.all([
    isSearchable.value
      ? readWith({
        queryKey: ['genericList', props.resourceKey, { fields: neededFields.value, domain: activeDomain.value }],
        queryFn: ({ signal }) => api.searchAllGenericList<api.GenericRecord>(props.resourceKey, { fields: neededFields.value, domain: activeDomain.value, signal }),
      })
      : readWith({
        queryKey: genericCacheKey(props.resourceKey),
        queryFn: ({ signal }) => api.fetchAllGenericItems(props.resourceKey, undefined, undefined, { signal }),
      }),
    needsColumnQuery.value ? loadColumnMeta(readWith, names) : Promise.resolve(null),
  ]);
  records.value = res.items || [];
  collectNames(records.value);
  for (const [field, map] of Object.entries(names)) nameMaps.value[field] = { ...map, ...nameMaps.value[field] };
  await completeListCellNames();
  columnMeta.value = meta ?? columnMetaFromRecords();
}

async function loadAll() {
  loading.value = true;
  error.value = null;
  try {
    // `read_group` ou lignes projetées : le schéma le dit (sinon, la ressource serait lue entière).
    await schemaReady();
    // Filtres personnalisés enregistrés, et ceux qui s'appliquent d'office, avant la première lecture.
    if (filterWidgetVisible.value) await filters.loadCustomFilters(props.resourceKey, false);
    // Ce que le cache garde, affiché aussitôt (tableau croisé revisité) ; puis la réponse du serveur.
    try {
      await loadRecords(fromCache);
      loading.value = false;
    } catch (cacheMiss) {
      if (cacheMiss !== NOT_CACHED) throw cacheMiss;
    }
    await loadRecords();
  } catch (e) {
    error.value = (e as Error).message || $gettext('Erreur lors du chargement du pivot.');
  } finally {
    loading.value = false;
    initialized = true;
  }
}

// Filtre changé : le tableau est relu, sans repasser par le sablier (il reste affiché pendant la lecture).
let initialized = false;
// Autre regroupement des colonnes : groupes de nouveau dans leur état de départ, colonnes relues
// (leur groupe vient du serveur).
watch(activeGroupBy, async () => {
  toggledGroups.value = new Set();
  if (!initialized) return;
  try {
    error.value = null;
    await loadRecords();
  } catch (e) {
    error.value = (e as Error).message || $gettext('Erreur lors du chargement du pivot.');
  }
});
watch(activeDomain, async () => {
  if (!initialized) return;
  try {
    error.value = null;
    await loadRecords();
  } catch (e) {
    error.value = (e as Error).message || $gettext('Erreur lors du chargement du pivot.');
  }
}, { deep: true });

onMounted(loadAll);
</script>

<style scoped>
.generic-pivot-container {
  display: flex;
  flex-direction: column;
  height: 100%;
  width: 100%;
  overflow: hidden;
}

.loader-container {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 40px;
}
.spinner {
  width: 32px;
  height: 32px;
  border: 3px solid var(--color-border);
  border-top-color: var(--color-accent);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}

.pivot-error {
  padding: 24px;
  color: var(--color-danger);
}

.pivot-toolbar {
  display: flex;
  align-items: center;
  flex-shrink: 0;
  gap: 8px;
  /* Même hauteur et mêmes marges que la barre d'actions des listes (list/ListToolbar.vue). */
  padding: 4px 12px;
  border-bottom: 1px solid var(--color-border);
  /* Fond blanc, comme la barre d\'actions des listes (pas de fond teinté). */
  background-color: var(--color-surface);
}
.selection-badge {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--color-text-secondary);
}
.pivot-action-error {
  font-size: var(--text-sm);
  color: var(--color-danger);
}

.table-wrapper {
  flex: 1;
  overflow: auto;
}

/* Bordures séparées (droite et bas de chaque case, haut et gauche du tableau) plutôt que fusionnées :
   une bordure fusionnée est peinte par le tableau et non par la case, et laisserait voir, entre deux
   colonnes figées, ce qui défile dessous. Même quadrillage à l'écran. */
.pivot-table {
  border-collapse: separate;
  border-spacing: 0;
  border-top: 1px solid var(--color-border);
  border-left: 1px solid var(--color-border);
  width: 100%;
  font-size: var(--text-sm);
}

.pivot-table th, .pivot-table td {
  border-right: 1px solid var(--color-border);
  border-bottom: 1px solid var(--color-border);
  padding: 8px 12px;
  text-align: left;
  white-space: nowrap;
}

.pivot-table th {
  position: sticky;
  top: 0;
  /* En-tête comme celui des listes (architecture.md § 30, « Listes ») : fond blanc, libellés à
     l'encre du module, filet plus marqué en bas. Le quadrillage des cellules reste : un tableau
     croisé se lit comme une matrice. */
  background-color: var(--color-surface);
  color: var(--hue-ink, var(--color-text-secondary));
  font-size: var(--text-xs);
  font-weight: 700;
  box-shadow: inset 0 -1px 0 0 var(--color-border-strong);
  z-index: 1;
}

.pivot-label-cell {
  font-weight: 500;
  color: var(--color-text);
}

/* Tableau regroupé (pivotConfig.matrix.groupBy) : en-tête de groupe centré, qui plie et déplie ;
   sous-totaux (Σ et groupes pliés) sur un fond à peine teinté, en gras. */
.pivot-table th.pivot-group-th {
  text-align: center;
  padding: 4px 6px;
}
.pivot-table th.pivot-group-th.is-folded {
  vertical-align: bottom;
}
.pivot-group-toggle {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: var(--target-min);
  padding: 2px 6px;
  background: none;
  border: none;
  border-radius: var(--radius-control);
  color: inherit;
  font: inherit;
  cursor: pointer;
  --icon-size: 14px;
}
.pivot-group-toggle:hover {
  background-color: var(--color-accent-subtle-hover);
}
.pivot-table .pivot-subtotal {
  background-color: var(--color-bg-subtle);
  font-weight: 600;
  color: var(--color-text);
}
.pivot-table td.pivot-subtotal {
  text-align: right;
}
.pivot-table td.pivot-subtotal.is-list {
  text-align: left;
}
.pivot-total-row td.pivot-subtotal {
  background-color: var(--color-bg-muted);
}

/* Colonnes figées à gauche (pivotConfig.frozenColumns ; `left` posé en ligne, voir frozenStyle) :
   opaques et au-dessus des cases qui défilent dessous, comme celles des listes. Leur bordure suit le
   défilement (box-shadow, une bordure de cellule `border-collapse` resterait en place) ; filet plus
   marqué sur la dernière. */
.pivot-table td.column-frozen {
  position: sticky;
  z-index: 2;
  background-color: var(--color-surface);
}
.pivot-table th.column-frozen {
  z-index: 3;
}
.pivot-table td.column-frozen-last {
  box-shadow: inset -1px 0 0 0 var(--color-border-strong);
}
.pivot-table th.column-frozen-last {
  box-shadow: inset -1px -1px 0 0 var(--color-border-strong);
}

/* Ligne de total (pivotConfig.showColumnTotals) : collée en bas de la zone qui défile, fond grisé
   comme le pied des listes. */
.pivot-total-row td {
  position: sticky;
  bottom: 0;
  z-index: 1;
  background-color: var(--color-bg-muted);
  font-weight: 600;
  color: var(--color-text);
  box-shadow: inset 0 1px 0 0 var(--color-border-strong);
}
.pivot-total-row td.column-frozen {
  z-index: 3;
  background-color: var(--color-bg-muted);
}
.pivot-total-row td.column-frozen-last {
  box-shadow: inset -1px 0 0 0 var(--color-border-strong), inset 0 1px 0 0 var(--color-border-strong);
}

.pivot-measure-cell {
  color: var(--color-text-secondary);
  text-align: right;
}

.pivot-cell {
  min-width: 90px;
}

.pivot-cell.is-selected {
  outline: 2px solid var(--color-accent);
  outline-offset: -2px;
}

.pivot-cell.is-hatched {
  background-image: repeating-linear-gradient(45deg, var(--color-hatch-dark), var(--color-hatch-dark) 6px, var(--color-hatch-light) 6px, var(--color-hatch-light) 12px);
}

.pivot-cell-inner {
  display: flex;
  align-items: center;
  gap: 6px;
}

.pivot-cell-checkbox {
  flex-shrink: 0;
  cursor: pointer;
}

.pivot-cell-value {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.pivot-cell-list-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 3px;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
}

/* Une valeur d'une cellule « liste » : un léger fond gris, sans bordure, comme les étiquettes des
   listes (variante C retenue le 2026-12-31, specs/archive/proposition_pivot_etiquettes/). */
.pivot-cell-tag {
  display: inline-flex;
  align-items: center;
  padding: 0 5px;
  border-radius: 4px;
  background-color: var(--color-bg-muted);
  color: var(--color-text);
  white-space: nowrap;
  line-height: 1.45;
}

.btn-edit-cell {
  flex-shrink: 0;
  background: none;
  border: none;
  cursor: pointer;
  font-size: var(--text-xs);
  padding: 2px 4px;
  border-radius: var(--radius-control);
  line-height: 1;
}
.btn-edit-cell:hover {
  background-color: var(--color-bg-subtle);
}

.pivot-empty {
  text-align: center;
  color: var(--color-text-muted);
  padding: 24px;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.btn-edit-cell { --icon-size: 14px; display: inline-grid; place-items: center; min-width: var(--target-min); min-height: var(--target-min); padding: 0; }
</style>
