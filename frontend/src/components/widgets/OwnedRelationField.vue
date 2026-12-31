<template>
  <div class="owned-relation-field" :class="{ 'owned-relation-field--list': isEmbeddedList }">
    <!-- Widget « one2many » (prop `embedded`, voir widgets/registry.ts) : la liste éditable
         directement dans la fiche, sans fenêtre. C'est le widget list_preview (ListPreviewField, donc la liste
         générique) qui l'affiche, en brouillon : mêmes lignes en mémoire que la popin, même
         écrivain unique (le formulaire parent, à sa soumission). -->
    <div v-if="isEmbeddedList" ref="embeddedRef" class="owned-relation-embedded">
      <ListPreviewField
        :key="embeddedKey"
        :modelValue="embeddedRows"
        :widgetParams="embeddedWidgetParams"
        :disabled="disabled"
        @update:modelValue="onEmbeddedChange"
      >
        <!-- Colonne poignée (`widget: "handle"`, comme Odoo) : la position de la ligne écrit son
             rang (1, 2, 3…). Espace saisit la ligne, les flèches la déplacent, Espace la pose,
             Échap annule ; à la souris, on fait glisser la poignée sur une autre ligne. -->
        <template v-if="handle" #[handleSlot]="{ item }">
          <button
            v-if="!disabled"
            type="button"
            class="drag-handle"
            draggable="true"
            :class="{ 'is-grabbed': grabbedIndex === rowIndex(item), 'is-drop-target': dropIndex === rowIndex(item) && dragIndex !== rowIndex(item) }"
            :aria-label="$gettext('Déplacer « %{name} »', { name: rowLabel(item) })"
            :aria-pressed="grabbedIndex === rowIndex(item) ? 'true' : 'false'"
            :title="$gettext('Glisser pour réordonner')"
            @click.stop
            @keydown="onHandleKeydown($event, rowIndex(item))"
            @blur="onHandleBlur(rowIndex(item))"
            @dragstart="onDragStart($event, rowIndex(item))"
            @dragend="onDragEnd"
            @dragover.prevent="onDragOver(rowIndex(item))"
            @drop.prevent="onDrop(rowIndex(item))"
          ><BaseIcon name="grip-vertical" /><span class="drag-handle-rank">{{ item[handle.key] }}</span></button>
          <span v-else class="drag-handle-rank">{{ item[handle.key] }}</span>
        </template>
      </ListPreviewField>
      <div class="visually-hidden" aria-live="assertive" aria-atomic="true">{{ announcement }}</div>
    </div>
    <div v-else class="owned-relation-tags">
      <span
        v-for="tag in tags"
        :key="tag.key"
        class="tag-badge"
        :class="{ 'tag-badge-highlight': tag.highlighted, 'is-draggable': tag.dragValue != null }"
        :draggable="tag.dragValue != null ? 'true' : undefined"
        @dragstart="tag.dragValue != null && startResourceDrag($event, dragType!, tag.dragValue)"
      >
        <span class="tag-label">{{ tag.label }}</span>
      </span>
      <span v-if="tags.length === 0" class="owned-relation-empty">—</span>
    </div>
    <!-- Bouton réel (type="button" : dans le <form> de GenericForm, un bouton sans type
         soumettrait le formulaire), nommé par aria-label ; le libellé du champ le décrit. -->
    <button
      v-if="!isEmbeddedList"
      type="button"
      class="btn-edit-related"
      :title="disabled ? $gettext('Consulter') : $gettext('Modifier')"
      :aria-label="disabled ? $gettext('Consulter') : $gettext('Modifier')"
      :aria-describedby="labelId"
      @click.stop="showModal = true"
    ><BaseIcon :name="disabled ? 'eye' : 'edit'" /></button>

    <!-- Imbriqué ici plutôt qu'en racine soeur : une racine UNIQUE pour ce composant (au lieu
         d'un Fragment à deux racines) permet à Vue d'attribuer automatiquement les attributs de
         fallthrough (ex: le `style` de positionnement grille posé par FormLayoutGrid, voir
         GenericForm.vue) sans avertissement "Extraneous non-props attributes". Sans effet visuel :
         GenericListModal -> BaseModal est en position:fixed (.modal-overlay), sa profondeur dans
         l'arbre DOM ne change pas son rendu à l'écran. -->
    <GenericListModal
      v-if="showModal && !isEmbeddedList"
      :resourceKey="(field?.resource as string)"
      :filterField="field?.parentField"
      :filterValue="parentRecord?.id"
      :title="field?.label"
      :readOnly="disabled"
      :listConfig="popinListConfig"
      :draftItems="liveSync ? undefined : draftRows"
      @update:draftItems="onDraftChange"
      @close="showModal = false"
    />
  </div>
</template>

<script setup lang="ts">
import BaseIcon from '../BaseIcon.vue';
// Widget "relation possédée" (voir generic.py::parentField, architecture.md) : un champ _ids dont
// les enregistrements ciblés n'existent pas indépendamment du parent (ex: ServiceRepartition d'un
// Service) ne doit jamais afficher un picker de sélection classique — ce serait choisir parmi TOUS
// les enregistrements de la ressource, tous parents confondus, et tenter d'en rattacher un
// échouerait côté serveur dès que le modèle interdit de réassigner sa FK parent (voir Partition,
// par exemple). Affiche à la place la liste des enregistrements liés sous forme de tags (même
// habillage visuel que SearchableMultiSelect, pour rester cohérent avec l'affichage des autres
// champs multi-valeurs) + un bouton crayon ouvrant GenericListModal, déjà réutilisé tel quel.
//
// Partagé entre GenericList.vue (colonne d'une liste) et GenericForm.vue/form/FormFieldCells.vue (champ
// d'un formulaire), par les widgets `one2many` et `one2many_tags` du registre
// (widgets/registry.ts) : défaut de toute relation possédée (field.resource ET field.parentField).
//
// Deux modes, sélectionnés par `liveSync` :
// - Formulaire (liveSync=false, défaut) : écrivain UNIQUE de la collection — aucun appel API
//   direct pour create/update/delete (c'était le rôle de GenericListModal jusqu'ici). Porte l'état
//   brouillon complet (`draftRows`) et le remonte via `update:modelValue` sous forme de
//   "commandes" à la Odoo (un dict par ligne : {id, ...champs} pour garder/modifier, {...champs}
//   sans id pour créer) — voir CRUDMixin._apply_owned_collection_commands (base.py). Rien n'est
//   persisté avant la soumission du formulaire parent : "Annuler" redevient une vraie annulation,
//   et une ligne peut être ajoutée avant même que le parent existe en base.
// - Liste (liveSync=true, GenericList.vue) : une ligne de liste existe déjà indépendamment de ce
//   widget (pas de "soumission" à différer) — comportement historique conservé, la popin persiste
//   chaque create/update/delete immédiatement (GenericListModal en mode direct/serveur), et ce
//   widget se contente de rafraîchir l'affichage des tags après chaque mutation.
//
// Affichage (architecture.md § 31.E) : étiquettes + crayon ouvrant la popin (`one2many_tags`) ;
// avec la prop `embedded` (`one2many`, défaut dans une fiche), liste éditable directement dans la
// fiche (mode formulaire seulement, voir isEmbeddedList). `widgetParams.columns` décrit les
// colonnes de l'une comme de l'autre (utils/relationColumns.ts).
import { ref, computed, watch, watchEffect, onMounted, onUnmounted } from 'vue';
import { relatedRecord, requestRelatedRecords } from '../../services/relatedRecords';
import { relationNameOf } from '../../utils/relationNames';
import { interfaceTypeOf, useResourceSchema } from '../../services/resourceSchema';
import GenericListModal from '../GenericListModal.vue';
import ListPreviewField from './ListPreviewField.vue';
import * as api from '../../services/api';
import { $gettext } from '../../i18n';
import {
  relationColumns, listConfigFromColumns, handleColumn, x2manyListConfig,
  type ListPreviewColumn, type ListPreviewParams, type RelationWidgetParams,
} from '../../utils/relationColumns';
import { contextDefaults, sortByOrder, type UiCondition } from '../../utils/fieldExpressions';
import { useRowReorder } from '../../composables/useRowReorder';
import { startResourceDrag } from '../../utils/resourceDrag';
import { isRecord } from '../../utils/records';
import type { ListRow } from '../../composables/listData';
import type { FieldDef, FieldType } from '../../types/ui';

/** Valeur du champ : des identifiants (lecture serveur, mode liste) ou les lignes du brouillon
 *  (commandes du mode formulaire, voir plus bas). */
type OwnedValue = number | ListRow;

const props = withDefaults(defineProps<{
  modelValue: OwnedValue[];
  // Champ relationnel : complet dans une fiche ou une liste (registre), réduit à `resource`,
  // `parentField`, `label` et `options` quand un écran pose le widget lui-même (CoursePopin.vue).
  field?: Partial<FieldDef>;
  widgetParams?: RelationWidgetParams;
  disabled?: boolean;
  parentRecord?: ListRow;
  liveSync?: boolean;
  // Liste éditable dans la fiche au lieu des étiquettes : posée par le widget nommé `one2many`
  // (widgets/registry.ts), jamais par une option de widgetParams.
  embedded?: boolean;
  // Surlignage générique d'un sous-ensemble de lignes (ex: exigences de salle encore insuffisamment
  // ventilées, voir CoursePopin.vue/Course.underventilated_resource_ids) — teste
  // row[highlightField] contre highlightValues, PAS l'id de la ligne elle-même par défaut (une
  // ligne de groupe non résolue EST la ligne à surligner, voir plan salles §1.5 : sa quantity
  // restante est déjà la quantité manquante, pas besoin de la recalculer).
  highlightField?: string;
  highlightValues?: unknown[];
  // Étiquettes glissables vers une zone qui accepte ce type de ressource, comme dans
  // SearchableMultiSelect : la valeur glissée est `row[dragField]` (ex. la salle d'un besoin de
  // salle, glissée de la fiche T sur une grille par ressource), pas l'id de la ligne possédée.
  // Une ligne sans valeur (nouvelle, ou champ vide) ne se glisse pas.
  dragType?: string;
  dragField?: string;
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31).
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
}>(), {
  // Le reste du fichier tolérait déjà modelValue=undefined en interne (Array.isArray(...) ? ... :
  // [] aux deux points d'usage, voir plus bas) — mais la prop elle-même restait typée Array sans
  // défaut runtime, d'où l'avertissement Vue "Expected Array, got Undefined" sur un enregistrement
  // tout juste initialisé côté parent (avant que form/useFormState.ts::initializeModel() n'ait fini de
  // seeder ses propres défauts, ou pour tout futur appelant qui omettrait ce champ). Un vrai
  // défaut ici couvre le cas à la source, sans dépendre de la synchronisation exacte du parent.
  modelValue: () => [],
});

const emit = defineEmits<{
  // Identifiants en mode liste (number[], ce qu'attend CoursePopin.vue::onClassroomRequirementIdsUpdated),
  // lignes du brouillon (ListRow[]) en mode formulaire : l'union refuserait le gestionnaire du premier.
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- valeur propre au mode, voir ci-dessus
  (e: 'update:modelValue', value: any[]): void;
}>();

const showModal = ref(false);
const draftRows = ref<ListRow[]>([]);
// Colonne poignée (`widget: "handle"`), lue dès l'hydratation des lignes (watch immédiat plus
// bas) : voir « Poignée ».
const handle = computed(() => handleColumn(props.widgetParams));
const handleSlot = computed(() => `col-${handle.value?.key}`);

// --- Mode formulaire (liveSync=false) ---

// Retire du brouillon ce qui ne doit jamais repartir dans une commande vers le serveur : la FK
// parent (calculée côté serveur à partir de l'id du parent, jamais fournie par le client — voir
// _apply_owned_collection_commands) et display_name (propriété calculée en lecture seule ; la
// renvoyer ferait planter <Enfant>.update() sur un setattr sans setter).
function sanitizeRow(row: unknown): ListRow {
  const clean: ListRow = isRecord(row) ? { ...row } : {};
  delete clean.display_name;
  if (props.field?.parentField) delete clean[props.field.parentField];
  return clean;
}

let lastEmittedJson = '';

function emitDraft() {
  lastEmittedJson = JSON.stringify(draftRows.value);
  emit('update:modelValue', draftRows.value);
}

// Source de vérité : props.modelValue. Deux formes possibles en entrée :
// - un tableau d'ids "à plat" (lecture serveur initiale, voir generic.py) : les lignes n'ont pas
//   encore leurs champs, il faut les récupérer une fois pour permettre l'édition en popin.
// - un tableau de dicts déjà "riches" : soit notre propre écho (ignoré via lastEmittedJson, pour
//   ne pas re-déclencher un cycle), soit une valeur remise par le formulaire parent (ex: Annuler,
//   qui restaure localModel depuis son instantané initial) — dans ce cas on resynchronise
//   directement le brouillon dessus, sans nouvel appel serveur.
watch(() => props.modelValue, async (val) => {
  if (props.liveSync) return;
  const json = JSON.stringify(val || []);
  if (json === lastEmittedJson) return;
  const arr = Array.isArray(val) ? val : [];
  if (arr.length > 0 && arr.every((x) => typeof x === 'number')) {
    if (!props.field?.resource || !props.field?.parentField || !props.parentRecord?.id) {
      draftRows.value = [];
    } else {
      const res = await api.fetchAllGenericItems(props.field.resource, undefined, {
        [props.field.parentField]: props.parentRecord.id,
      });
      draftRows.value = orderByHandle((res.items || []).map(sanitizeRow));
    }
  } else {
    draftRows.value = orderByHandle(arr.map(sanitizeRow));
  }
  emitDraft();
}, { immediate: true });

function onDraftChange(rows: ListRow[]) {
  if (props.liveSync) return;
  draftRows.value = rows.map(sanitizeRow);
  emitDraft();
}

// --- Mode liste (liveSync=true) ---

// La popin (GenericListModal, mode direct) persiste ses créations/modifications/suppressions
// immédiatement, sans jamais repasser par ce widget — ce listener est le seul moyen de garder les
// tags affichés ici à jour pendant que le formulaire reste ouvert.
async function onResourceMutated(e: Event) {
  if (!props.liveSync) return;
  const detail = (e as CustomEvent).detail;
  if (!detail || detail.resource_name !== props.field?.resource) return;
  if (!props.parentRecord?.id || !props.field?.parentField) return;
  const res = await api.fetchAllGenericItems(props.field.resource!, undefined, {
    [props.field.parentField]: props.parentRecord.id,
  });
  emit('update:modelValue', (res.items || []).map((item) => item.id));
}

onMounted(() => { if (props.liveSync) window.addEventListener('resource:mutated', onResourceMutated); });
onUnmounted(() => window.removeEventListener('resource:mutated', onResourceMutated));

// --- Colonnes (widgetParams.columns, une seule syntaxe : utils/relationColumns.ts) ---
// Liste intégrée : leur ordre, leurs libellés, `optional` (voir embeddedColumns). Fenêtre de liste
// (one2many_tags) : traduites en listConfig.columns pour la liste générique de la popin.
const listColumns = computed(() => relationColumns(props.widgetParams).filter((c) => c.widget !== 'handle'));
// Options de sous-liste d'Odoo (texte d'ajout, ordre, décorations, ajout / modification /
// suppression conditionnels, agrégats) : utils/relationColumns.ts::x2manyListConfig.
const x2manyConfig = computed(() => x2manyListConfig(props.widgetParams, props.parentRecord));
const popinListConfig = computed(() => {
  const base = listConfigFromColumns(props.widgetParams);
  return Object.keys(x2manyConfig.value).length ? { ...(base || {}), ...x2manyConfig.value } : base;
});

// --- Poignée (colonne `widget: "handle"`, liste intégrée seulement) ---
// La position de chaque ligne est son rang : les lignes sont rangées par ce champ, une ligne
// ajoutée prend le rang suivant, et un déplacement renumérote toutes les lignes (1, 2, 3…).

/** Rang d'une ligne (valeur numérique de la colonne poignée), sinon `fallback`. */
function rankOf(row: ListRow, key: string, fallback: number): number {
  const value = row[key];
  return typeof value === 'number' ? value : fallback;
}

function orderByHandle(rows: ListRow[]): ListRow[] {
  const key = handle.value?.key;
  // Sans poignée, l'ordre par défaut déclaré (`defaultOrder`) range les lignes à leur chargement.
  if (!key) return sortByOrder(rows, props.widgetParams?.defaultOrder);
  const rank = (row: ListRow) => rankOf(row, key, Number.POSITIVE_INFINITY);
  return rows.map((row, index) => ({ row, index }))
    .sort((a, b) => rank(a.row) - rank(b.row) || a.index - b.index)
    .map(({ row }) => row);
}

function withHandleValues(rows: ListRow[]): ListRow[] {
  const key = handle.value?.key;
  if (!key) return rows;
  let max = Math.max(0, ...rows.map((row) => rankOf(row, key, 0)));
  return rows.map((row) => (typeof row[key] === 'number' ? row : { ...row, [key]: ++max }));
}

const embeddedRef = ref<HTMLElement | null>(null);

function rowIndex(item: ListRow): number {
  return embeddedRows.value.findIndex((row) => String(row.id) === String(item.id));
}

/** Libellé d'une ligne (première colonne affichée), pour nommer sa poignée et l'annoncer. */
function rowLabel(item: ListRow | undefined): string {
  const column = embeddedColumns.value.find((c) => c.key !== handle.value?.key);
  if (!column) return String(item?.id ?? '');
  const value = item?.[column.key];
  const option = (column.options || []).find((o) => String(o.value) === String(value));
  return option ? option.label : String(value ?? '');
}

const {
  announcement, grabbedIndex, dragIndex, dropIndex,
  onHandleKeydown, onHandleBlur, onDragStart, onDragOver, onDrop, onDragEnd,
} = useRowReorder({
  items: draftRows,
  labelOf: rowLabel,
  commit: (rows) => {
    const key = handle.value!.key;
    draftRows.value = rows.map((row, index) => ({ ...row, [key]: index + 1 }));
    emitDraft();
  },
  root: embeddedRef,
});

// --- Widget « one2many » : liste éditable dans la fiche (prop `embedded`) ---
// Mode formulaire seulement : en cellule de liste (liveSync), la ligne parente existe déjà et la
// popin persiste en direct, une liste dans la cellule n'aurait pas de sens — on garde les tags.
// La liste est celle du widget list_preview (ListPreviewField), alimentée par draftRows : chaque
// ajout, modification ou suppression revient par onEmbeddedChange, exactement comme
// `update:draftItems` de la popin (onDraftChange) — rien n'est persisté avant la soumission du
// formulaire parent.
const isEmbeddedList = computed(() => !props.liveSync && props.embedded === true);

const resourceSchema = useResourceSchema();

// Champs de la ressource enfant, tirés du schéma publié (`<ressource>_CreatePayload`, service de
// schéma, audit GEN-2) : même dérivation que GenericListModal.vue::fields, pour que la liste
// intégrée montre les mêmes colonnes, avec les mêmes éditeurs, que la popin. La FK parent
// (parentField) n'est jamais une colonne : elle est posée par le serveur (voir sanitizeRow). Une
// clé étrangère n'a pas d'options : ses choix sont cherchés au serveur à l'édition (`name_search`,
// audit FRONT-1), son nom vient de la ligne (`relation_names`) ou d'une lecture par identifiant.
const childFields = computed<FieldDef[]>(() => {
  const resource = props.field?.resource;
  const schema = resourceSchema.schema(resource);
  if (!resource || !schema?.properties) return [];
  const requiredFields: string[] = schema.required || [];
  const result: FieldDef[] = [];
  for (const [key, prop] of Object.entries(schema.properties)) {
    if (key === 'id' || key === 'display_name' || key === props.field?.parentField || prop.hidden === true) continue;
    const { type: fieldType, resource: resourceName } = interfaceTypeOf(prop);
    const options = resourceName ? undefined : (prop.options || undefined);
    result.push({
      key,
      label: prop.title || key,
      type: fieldType as FieldType,
      required: requiredFields.includes(key),
      readOnly: prop.readOnly === true,
      // Valeurs publiées par generic.py (propriétés libres du schéma, `SchemaProperty`).
      readOnlyExpr: prop.readOnlyExpr as UiCondition | undefined,
      min: prop.min as number | undefined,
      max: prop.max as number | undefined,
      step: prop.step as string | undefined,
      options,
      resource: resourceName,
      default: prop.default,
      durationIncludeZero: prop.durationIncludeZero === true,
      // Texte long (colonne `Text`, generic.py) : zone sur plusieurs lignes.
      multiline: prop.multiline === true,
      // Capacités publiées par le modèle (generic.py::_publish_capabilities).
      sortable: prop.sortable !== false,
      filterable: prop.filterable !== false,
      groupable: prop.groupable !== false,
    });
  }
  return result;
});

// Colonnes de la liste intégrée : `widgetParams.columns` s'il est déclaré (ordre et libellés
// choisis, complétés par le schéma ; une colonne absente du schéma de création — un champ
// calculé — reste en lecture seule), sinon tous les champs de la ressource enfant, comme la popin.
// Dans ce second cas, les relations multiples de l'enfant (one2many, many2many : les cours d'une
// matière…) sont proposées dans le choix des colonnes mais masquées au départ (`optional: "hide"`) :
// éditées dans la cellule, elles déroulent toute leur liste et chaque ligne fait des centaines de
// pixels de haut — la liste intégrée paraissait vide, les vraies valeurs hors de vue.
const embeddedColumns = computed<ListPreviewColumn[]>(() => {
  const byKey = new Map(childFields.value.map((f) => [f.key, f]));
  const base: ListPreviewColumn[] = listColumns.value.length > 0
    ? listColumns.value.map((col) => {
      const schemaField = byKey.get(col.key);
      return schemaField ? { ...schemaField, ...col } : { type: 'text', ...col, readOnly: true };
    })
    : childFields.value.map((f) => (f.type === 'multiselect' ? { ...f, optional: 'hide' as const } : f));
  // `optional` (comme l'attribut d'une colonne de liste chez Odoo) : `hide`, colonne proposée dans
  // le choix des colonnes mais masquée au départ ; `show`, affichée et retirable.
  const hasAggregates = base.some((c) => c.aggregator);
  const columns = base.map(({ optional, ...c }) => ({
    width: (c.type === 'number' || c.type === 'duration') ? 100 : 160,
    visible: optional !== 'hide',
    ...c,
    // Fiche qui contient la liste : le `parent` du domaine et du contexte d'une cellule
    // (widgets/registry.ts, utils/fieldExpressions.ts).
    relationParent: props.parentRecord,
    ...(hasAggregates && !c.aggregator ? { hideTotal: true } : {}),
    // Avec une poignée, l'ordre affiché est l'ordre enregistré : pas de tri par colonne.
    ...(handle.value ? { sortable: false } : {}),
  }));
  if (!handle.value) return columns;
  const schemaField: Partial<FieldDef> = byKey.get(handle.value.key) || {};
  return [{
    ...schemaField,
    key: handle.value.key,
    label: handle.value.label ?? schemaField.label ?? $gettext('Ordre'),
    width: 72,
    visible: true,
    readOnly: true,
    sortable: false,
    filterable: false,
  }, ...columns];
});

const embeddedWidgetParams = computed<ListPreviewParams>(() => ({
  columns: embeddedColumns.value,
  listConfig: {
    ...(props.widgetParams?.listConfig || {}),
    // Édition dans les cellules par défaut, comme la popin (GenericListModal::effectiveListConfig).
    editableInline: props.widgetParams?.listConfig?.editableInline ?? true,
    ...x2manyConfig.value,
    // L'ordre affiché est celui du brouillon (rangé à son chargement par `defaultOrder`, voir
    // orderByHandle) : une ligne ajoutée reste en bas, comme chez Odoo, au lieu de sauter à sa
    // place de tri.
    defaultOrder: undefined,
    // Une liste intégrée à une fiche n'a ni regroupement ni filtres (sous-liste d'Odoo).
    showGroupByWidget: false,
    showFilterWidget: false,
    // Jamais de cases à cocher : dans ListPreviewField, décocher une ligne la RETIRE de la valeur
    // (sélection « à garder » d'un wizard) — ici, cela supprimerait l'enregistrement enfant.
    allowMultiSelect: false,
  },
}));

// ListPreviewField résout les options de ses colonnes clé étrangère une seule fois, à sa création :
// la recréer quand le jeu de colonnes change (schéma ou cache des options arrivés après coup).
const embeddedKey = computed(() => embeddedColumns.value
  .map((c) => `${c.key}:${c.options ? 'o' : ''}`)
  .join('|'));

// GenericList suit chaque ligne par son `id` : une ligne sans id (valeur remise par le parent)
// reçoit un id provisoire « new_… », la convention de la popin pour une ligne à créer.
const embeddedRows = computed(() => draftRows.value.map((row, idx) => (
  row.id === null || row.id === undefined ? { ...row, id: `new_${idx}` } : row
)));

let newRowSeq = 0;

// Retour de la liste intégrée. Une ligne dont l'id n'était pas dans la liste transmise vient
// d'être ajoutée : ListPreviewField la numérote en continuant les ids numériques, qu'un
// enregistrement réel pourrait porter (le serveur rattacherait alors CET enregistrement au lieu
// d'en créer un). Elle reçoit donc un id « new_… » (création côté serveur) et les valeurs par
// défaut du schéma, comme une ligne ajoutée dans la popin (GenericListModal::onAdd).
function onEmbeddedChange(rows: ListRow[]) {
  const known = new Set(embeddedRows.value.map((r) => String(r.id)));
  const next = rows.map((row) => {
    if (known.has(String(row.id))) return row;
    // Valeurs par défaut de la ligne : `context` du champ (`default_<champ>`, évalué sur la fiche),
    // puis celles du modèle.
    const created: ListRow = { ...row };
    for (const [key, value] of Object.entries(contextDefaults(props.widgetParams?.context, { model: props.parentRecord }))) {
      if (created[key] === null || created[key] === undefined) created[key] = value;
    }
    for (const f of childFields.value) {
      if (f.default !== undefined && (created[f.key] === null || created[f.key] === undefined)) {
        created[f.key] = f.default;
      }
    }
    newRowSeq += 1;
    created.id = `new_${Date.now()}_${newRowSeq}`;
    return created;
  });
  draftRows.value = orderByHandle(withHandleValues(next.map(sanitizeRow)));
  emitDraft();
}

// --- Affichage (tags), commun aux deux modes ---

// isHighlighted : teste obj[highlightField] contre highlightValues. En mode liveSync, `obj` est
// l'option (pas la ligne brute, jamais chargée ici) — le champ à tester doit donc être embarqué
// par l'appelant directement dans field.options (ex: {value, label, classroom_id}, voir
// CoursePopin.vue), pas seulement value/label. En mode formulaire, `obj` est la ligne brute
// (draftRows), qui porte déjà tous ses champs.
function isHighlighted(obj: unknown): boolean {
  if (!props.highlightField || !props.highlightValues?.length || !isRecord(obj)) return false;
  return props.highlightValues.some((v) => String(v) === String(obj[props.highlightField!]));
}

// Valeur glissée d'une étiquette (voir la prop dragType) : null quand rien ne se glisse.
function dragValueOf(obj: unknown): unknown {
  if (!props.dragType || !props.dragField || !isRecord(obj)) return null;
  return obj[props.dragField] ?? null;
}

// Nom d'une étiquette : l'option fournie par l'appelant, sinon le nom porté par la fiche
// (`relation_names`), sinon celui de l'enregistrement lu par identifiant — en lot pour toute une page
// de liste (services/relatedRecords.ts ; plus de ressource enfant chargée en entier, audit FRONT-1).
function tagLabel(id: unknown, opt: { label?: string } | undefined): string {
  return opt?.label ?? relationNameOf(props.parentRecord, props.field?.key, id)
    ?? relatedRecord(props.field?.resource, id)?.display_name ?? String(id);
}
const tagIds = computed<number[]>(() => (props.liveSync
  ? (Array.isArray(props.modelValue) ? props.modelValue : [])
  : draftRows.value.map((row: { id?: unknown }) => row.id)).filter((id): id is number => typeof id === 'number'));
watchEffect(() => {
  const options = props.field?.options || [];
  const unnamed = tagIds.value.filter((id) => !options.some((o: { value: unknown }) => String(o.value) === String(id))
    && !relationNameOf(props.parentRecord, props.field?.key, id));
  if (unnamed.length) requestRelatedRecords(props.field?.resource, unnamed);
});

const tags = computed(() => {
  const options = props.field?.options || [];
  if (props.liveSync) {
    // Mode liste : la valeur ne porte que des identifiants (lecture serveur, voir onResourceMutated).
    const ids = (Array.isArray(props.modelValue) ? props.modelValue : []) as number[];
    return ids.map((id) => {
      const opt = options.find((o) => String(o.value) === String(id));
      return { key: id, label: tagLabel(id, opt), highlighted: isHighlighted(opt), dragValue: dragValueOf(opt) };
    });
  }
  return draftRows.value.map((row, idx) => {
    const id = row.id;
    if (typeof id === 'number') {
      const opt = options.find((o) => String(o.value) === String(id));
      return { key: id, label: tagLabel(id, opt), highlighted: isHighlighted(row), dragValue: dragValueOf(row) };
    }
    return { key: `new_${idx}`, label: $gettext('Nouveau'), highlighted: false, dragValue: null };
  });
});
</script>

<style scoped>
.owned-relation-field {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  width: 100%;
}

.owned-relation-field--list {
  align-items: flex-start;
}

.owned-relation-embedded {
  flex: 1;
  min-width: 0;
}

.drag-handle {
  --icon-size: 16px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: var(--target-min);
  background: none;
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  cursor: grab;
  padding: 2px 4px;
}

.drag-handle:hover,
.drag-handle[aria-pressed='true'] {
  border-color: var(--color-border);
  color: var(--color-text);
}

.drag-handle:focus-visible {
  outline: 2px solid var(--color-focus-ring);
  outline-offset: 1px;
}

.drag-handle.is-drop-target {
  border-color: var(--color-accent);
}

.drag-handle-rank {
  font-variant-numeric: tabular-nums;
  color: var(--color-text);
}

.owned-relation-tags {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.tag-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background-color: var(--color-accent-subtle);
  border: 1px solid var(--color-accent-border);
  color: var(--color-accent);
  padding: 2px 8px;
  border-radius: var(--radius-control);
  font-size: var(--text-sm);
  font-weight: 500;
  user-select: none;
}

.tag-badge.is-draggable { cursor: grab; }

/* Même habillage que SearchableMultiSelect.vue::.tag-badge-highlight, pour rester cohérent avec
   le surlignage des ressources insuffisamment ventilées ailleurs dans la Fiche T. */
.tag-badge-highlight {
  background-color: var(--color-danger-bg);
  border-color: var(--color-danger-border);
  color: var(--color-danger);
}

.owned-relation-empty {
  color: var(--color-text-muted);
  font-style: italic;
  font-size: var(--text-sm);
}

.btn-edit-related {
  flex-shrink: 0;
  background: none;
  border: none;
  cursor: pointer;
  font-size: var(--text-sm);
  padding: 2px 4px;
  border-radius: var(--radius-control);
  line-height: 1;
}

.btn-edit-related:hover {
  background-color: var(--color-bg-subtle);
}
</style>
