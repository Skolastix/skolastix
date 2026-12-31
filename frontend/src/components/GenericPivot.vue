<template>
  <div class="generic-pivot-container">
    <div v-if="loading" class="loader-container">
      <div class="spinner"></div>
    </div>
    <div v-else-if="error" class="pivot-error">{{ error }}</div>
    <template v-else>
      <div v-if="selectionEnabled && selectedRecordIds.length > 0" class="pivot-toolbar">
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
      </div>

      <div class="table-wrapper">
        <table ref="tableEl" class="pivot-table">
          <thead>
            <tr>
              <th
                v-for="(dim, i) in rowDims"
                :key="'dim-' + i"
                :class="frozenClass(i)"
                :style="frozenStyle(i)"
              >{{ dimHeaderLabel(dim) }}</th>
              <th
                v-for="(col, j) in fixedColumns"
                :key="col.key"
                :class="frozenClass(rowDims.length + j)"
                :style="frozenStyle(rowDims.length + j)"
              >{{ col.label || fieldLabel(col.field) }}</th>
              <th v-for="colVal in sortedColValues" :key="colVal">{{ colLabel(colVal) }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in pivotRows" :key="row.key">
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
              <td
                v-for="colVal in sortedColValues"
                :key="colVal"
                class="pivot-cell"
                :class="{ 'is-selected': isCellSelected(row.key, colVal), 'is-hatched': cellColor(row.key, colVal) === 'HATCHED' }"
                :style="cellStyle(row.key, colVal)"
              >
                <div class="pivot-cell-inner">
                  <input
                    v-if="selectionEnabled && hasCellContent(row.key, colVal)"
                    type="checkbox"
                    class="pivot-cell-checkbox"
                    :checked="isCellSelected(row.key, colVal)"
                    @change="toggleCell(row.key, colVal)"
                  />
                  <template v-if="matrixCell.type === 'aggregate'">
                    <span class="pivot-cell-value">{{ formatMeasure(cellMeasure(row.key, colVal), matrixCell.field) }}</span>
                  </template>
                  <template v-else>
                    <span class="pivot-cell-value pivot-cell-list-summary">{{ listCellSummary(row.key, colVal).label }}</span>
                    <button
                      v-if="hasCellContent(row.key, colVal)"
                      class="btn-edit-cell"
                      :title="$gettext('Modifier')"
                      :aria-label="$gettext('Modifier')"
                      @click.stop="openCell(row.key, colVal)"
                    ><BaseIcon name="edit" /></button>
                  </template>
                </div>
              </td>
            </tr>
            <tr v-if="pivotRows.length === 0">
              <td :colspan="rowDims.length + fixedColumns.length + sortedColValues.length" class="pivot-empty">
                {{ $gettext('Aucune donnée.') }}
              </td>
            </tr>
          </tbody>
          <!-- Ligne de total (pivotConfig.showColumnTotals) : chaque enregistrement compté une fois
               par colonne, même quand une dimension de ligne est explosée (voir columnTotals). -->
          <tfoot v-if="showColumnTotals && pivotRows.length > 0">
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
              <td v-for="colVal in sortedColValues" :key="'total-' + colVal" class="pivot-measure-cell">
                <template v-if="matrixCell.type === 'aggregate'">{{ formatMeasure(columnTotals.matrix[colVal] ?? 0, matrixCell.field) }}</template>
              </td>
            </tr>
          </tfoot>
        </table>
      </div>
    </template>

    <GenericListModal
      v-if="cellPopin"
      :resourceKey="cellPopin.resourceKey"
      :ids="cellPopin.ids"
      :title="cellPopin.title"
      :readOnly="cellPopin.readOnly"
      :listConfig="cellPopin.listConfig"
      @close="cellPopin = null"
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
import { ref, computed, onMounted, onBeforeUnmount, watch, nextTick } from 'vue';
import { useResourceSchema, useSchemaReady } from '../services/resourceSchema';
import { useQueryClient, type QueryKey } from '@tanstack/vue-query';
import * as api from '../services/api';
import BaseButton from './BaseButton.vue';
import GenericListModal from './GenericListModal.vue';
import { genericCacheKey } from '../composables/useGenericCache';
import { useGenericActions } from '../services/genericActions';
import { formatDuration, formatNumber } from '../utils/format';
import { $gettext, $ngettext } from '../i18n';
import { selectionConditionMet } from '../utils/fieldExpressions';
import { fallbackRelationLabel, relationNamesOf } from '../utils/relationNames';
import { readChildRecordNames } from '../utils/childRecordNames';
import type { PivotConfig, PivotDimension } from '../types/ui';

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
const records = ref<any[]>([]);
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
const cellPopin = ref<{ resourceKey: string; ids: number[]; title: string; listConfig: any; readOnly: boolean } | null>(null);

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

function fieldSchemaProp(field: string): any {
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

function cartesian(arrays: any[][]): any[][] {
  return arrays.reduce((acc: any[][], curr: any[]) => acc.flatMap(a => curr.map(c => [...a, c])), [[]] as any[][]);
}

const grouped = computed(() => {
  const rowRecordIds = new Map<string, Set<number>>();
  if (useReadGroup.value) {
    const rowLabelParts = new Map(groupedRows.value.map((row) => [row.key, row.combo]));
    for (const row of groupedRows.value) rowRecordIds.set(row.key, new Set());
    const colValuesSet = new Set<string>([...groupedCells.value.keys()].map((key) => key.split(' ').pop() as string));
    return { rowRecordIds, rowLabelParts, cellRecordIds: new Map<string, Set<number>>(), colValuesSet };
  }
  const rowLabelParts = new Map<string, any[]>();
  const cellRecordIds = new Map<string, Set<number>>();
  const colValuesSet = new Set<string>();

  for (const rec of records.value) {
    const dimValueSets = rowDims.value.map(dim => {
      if (dim.explode) {
        const arr = rec[dim.field] || [];
        return arr;
      }
      const v = rec[dim.field];
      return (v === undefined || v === null) ? [] : [v];
    });
    if (dimValueSets.some((s: any[]) => s.length === 0)) continue;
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

const recordsById = computed<Record<number, any>>(() => Object.fromEntries(records.value.map(r => [r.id, r])));

const sortedColValues = computed(() => Array.from(grouped.value.colValuesSet).sort((a, b) => colLabel(a).localeCompare(colLabel(b))));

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

// Colonnes figées à gauche (`frozenColumns`) : les en-têtes de ligne puis les mesures fixes, jamais
// les colonnes explosées. Même principe que `listConfig.frozenColumns` (list/useListColumns.ts),
// mais les largeurs ne sont pas déclarées ici : elles sont mesurées dans le tableau rendu.
const leadingColumnCount = computed(() => rowDims.value.length + fixedColumns.value.length);
const frozenColumnCount = computed(() => Math.min(Math.max(0, props.pivotConfig?.frozenColumns || 0), leadingColumnCount.value));
const tableEl = ref<HTMLTableElement | null>(null);
const frozenOffsets = ref<number[]>([]);

function measureFrozenOffsets() {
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
  if (!table || frozenColumnCount.value === 0 || typeof ResizeObserver === 'undefined') return;
  resizeObserver = new ResizeObserver(measureFrozenOffsets);
  resizeObserver.observe(table);
});
watch([pivotRows, sortedColValues, frozenColumnCount], () => nextTick(measureFrozenOffsets));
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

function listCellSummary(rowKey: string, colVal: string): { label: string; childIds: number[] } {
  const svcIds = cellRecordIdsFor(rowKey, colVal);
  const childField = matrixCell.value.field;
  const childIds = Array.from(new Set(svcIds.flatMap(id => recordsById.value[id]?.[childField] || [])));
  const labels = childIds.map(cid => nameOf(childField, cid));
  const joined = labels.join(', ');
  const label = joined.length > 40 ? $ngettext('%{count} valeur(s)', '%{count} valeur(s)', labels.length, { count: labels.length }) : (joined || '—');
  return { label, childIds };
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
  return genericActions.value.filter((a: any) => a.type === 'bulk_api').filter((a: any) => {
    // Condition déclarative sur la sélection (utils/fieldExpressions.ts — audit SEP-2).
    return selectionConditionMet(a.condition, selectedRecords.value);
  });
});

async function runAction(action: any) {
  actionError.value = null;
  actionLoading.value = true;
  try {
    // kwargs (pas args) : make_class_call_endpoint injecte toujours `db` en kwarg quand la
    // signature le porte, un appel positionnel entrerait donc en collision avec lui. `ids` est
    // le nom de paramètre générique attendu par toute action `bulk_api` (voir Service.align_bulk).
    await api.callClassMethod(props.resourceKey, action.id, { kwargs: { ids: selectedRecordIds.value } });
    selectedCells.value = new Set();
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: props.resourceKey } }));
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: 'alignments' } }));
    // Les lignes en cache viennent d'être invalidées (resource:mutated) : relues.
    await queryClient.invalidateQueries({ queryKey: ['genericList', props.resourceKey] });
    await loadRecords();
  } catch (e: any) {
    actionError.value = e.message || $gettext("Échec de l'action.");
  } finally {
    actionLoading.value = false;
  }
}

function openCell(rowKey: string, colVal: string) {
  if (matrixCell.value.type !== 'list') return;
  const svcIds = cellRecordIdsFor(rowKey, colVal);
  cellPopin.value = {
    resourceKey: props.resourceKey,
    ids: svcIds,
    title: fieldLabel(matrixCell.value.field),
    readOnly: false,
    listConfig: {
      disableAdd: true,
      editableInline: true,
      columns: { [matrixCell.value.field]: { visibleByDefault: true } },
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

// Noms des liens lus dans les lignes (`relation_names`) : axes, colonnes, cellules « liste ».
function collectNames(rows: Array<Record<string, unknown>>) {
  const fields = [...rowDims.value.map(d => d.field), matrixField.value, matrixCell.value.type === 'list' ? matrixCell.value.field : null]
    .filter((field): field is string => !!field && !!fieldResource(field));
  const maps: Record<string, Record<string, string>> = {};
  for (const field of fields) {
    const map: Record<string, string> = (maps[field] = {});
    for (const row of rows) Object.assign(map, relationNamesOf(row, field));
  }
  nameMaps.value = maps;
}

// Colonnes lues sur chaque ligne (mode « lignes ») : axes, colonnes fixes, cellule, couleur.
const neededFields = computed(() => [...new Set([
  'id',
  ...rowDims.value.map(d => d.field),
  ...fixedColumns.value.map(c => c.field),
  matrixField.value,
  matrixCell.value.field,
  colorField.value,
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

// Mode `read_group` : les croisements (axes des lignes et colonne) et les lignes (axes seuls), avec
// leurs agrégats, en deux requêtes groupées.
async function loadGrouped(readWith: Reader) {
  const rowFields = rowDims.value.map(d => d.field);
  const cell = matrixCell.value;
  const fetchGroups = (groupby: string[], aggregates: string[]) => readWith({
    queryKey: ['genericList', props.resourceKey, { readGroup: { groupby, aggregates, lazy: false } }],
    queryFn: ({ signal }) => api.readGroup(props.resourceKey, { groupby, aggregates, lazy: false, limit: 1000, signal }),
  });
  const cellAggregate = `${cell.field}:${cell.agg || 'sum'}`;
  const rowAggregates = [...new Set(fixedColumns.value.map(c => `${c.field}:${c.agg || 'sum'}`))];
  // Totaux : regroupés sur la seule colonne explosée, parmi les enregistrements dont toutes les
  // dimensions de ligne sont renseignées (ceux du tableau), chacun compté une fois (voir columnTotals).
  const totalsDomain = rowFields.map((field) => [field, '!=', false]);
  const fetchTotals = () => readWith({
    queryKey: ['genericList', props.resourceKey, { readGroup: { groupby: [matrixField.value], aggregates: [cellAggregate, ...rowAggregates], domain: totalsDomain, lazy: false } }],
    queryFn: ({ signal }) => api.readGroup(props.resourceKey, {
      groupby: [matrixField.value as string], aggregates: [...new Set([cellAggregate, ...rowAggregates])],
      domain: totalsDomain, lazy: false, limit: 1000, signal,
    }),
  });
  const [cells, rows, totals] = await Promise.all([
    fetchGroups([...rowFields, matrixField.value as string], [cellAggregate]),
    fetchGroups(rowFields, rowAggregates),
    showColumnTotals.value ? fetchTotals() : Promise.resolve(null),
  ]);
  const names: Record<string, Record<string, string>> = {};
  const cellMap = new Map<string, { count: number; value: number }>();
  for (const group of cells.groups) {
    const combo = rowFields.map(field => groupValue(field, group[field], names));
    const col = groupValue(matrixField.value as string, group[matrixField.value as string], names);
    if (combo.some(v => v === null || v === undefined) || col === null || col === undefined) continue;
    cellMap.set(`${combo.join(' ')} ${col}`, { count: group.__count, value: Number(group[cellAggregate]) || 0 });
  }
  groupedRows.value = rows.groups.flatMap((group) => {
    const combo = rowFields.map(field => groupValue(field, group[field], names));
    if (combo.some(v => v === null || v === undefined)) return [];
    const measures = Object.fromEntries(fixedColumns.value.map(c => [c.field, Number(group[`${c.field}:${c.agg || 'sum'}`]) || 0]));
    return [{ key: combo.join(' '), combo, measures }];
  });
  groupedCells.value = cellMap;
  if (totals) {
    const fixed: Record<string, number> = {};
    const matrix: Record<string, number> = {};
    for (const group of totals.groups) {
      for (const col of fixedColumns.value) {
        fixed[col.key] = (fixed[col.key] ?? 0) + (Number(group[`${col.field}:${col.agg || 'sum'}`]) || 0);
      }
      const colVal = groupValue(matrixField.value as string, group[matrixField.value as string], names);
      if (colVal !== null && colVal !== undefined) matrix[String(colVal)] = Number(group[cellAggregate]) || 0;
    }
    groupedTotals.value = { fixed, matrix };
  }
  nameMaps.value = names;
}

// Mode « lignes » : les seules colonnes utiles (une ressource virtuelle, que le serveur ne sait pas
// projeter ni regrouper, est lue entière, comme avant).
async function loadRecords(readWith: Reader = fromServer) {
  if (useReadGroup.value) {
    await loadGrouped(readWith);
    return;
  }
  const searchable = resourceSchema.isSearchable(props.resourceKey);
  const res = searchable
    ? await readWith({
      queryKey: ['genericList', props.resourceKey, { fields: neededFields.value }],
      queryFn: ({ signal }) => api.searchAllGenericList(props.resourceKey, { fields: neededFields.value, signal }),
    })
    : await readWith({
      queryKey: genericCacheKey(props.resourceKey),
      queryFn: ({ signal }) => api.fetchAllGenericItems(props.resourceKey, undefined, undefined, { signal }),
    });
  records.value = res.items || [];
  collectNames(records.value);
  await completeListCellNames();
}

async function loadAll() {
  loading.value = true;
  error.value = null;
  try {
    // `read_group` ou lignes projetées : le schéma le dit (sinon, la ressource serait lue entière).
    await schemaReady();
    // Ce que le cache garde, affiché aussitôt (tableau croisé revisité) ; puis la réponse du serveur.
    try {
      await loadRecords(fromCache);
      loading.value = false;
    } catch (cacheMiss) {
      if (cacheMiss !== NOT_CACHED) throw cacheMiss;
    }
    await loadRecords();
  } catch (e: any) {
    error.value = e.message || $gettext('Erreur lors du chargement du pivot.');
  } finally {
    loading.value = false;
  }
}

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
  gap: 12px;
  padding: 10px 16px;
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
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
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
