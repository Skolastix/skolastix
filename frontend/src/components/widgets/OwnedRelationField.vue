<template>
  <div class="owned-relation-field" :class="{ 'owned-relation-field--list': isListMode || isEmbeddedList }">
    <!-- Widget « one2many » (prop `embedded`, voir widgets/registry.ts) : la liste éditable
         directement dans la fiche, sans fenêtre. C'est le widget list_preview (ListPreviewField, donc la liste
         générique) qui l'affiche, en brouillon : mêmes lignes en mémoire que la popin, même
         écrivain unique (le formulaire parent, à sa soumission). -->
    <div v-if="isEmbeddedList" class="owned-relation-embedded">
      <ListPreviewField
        :key="embeddedKey"
        :modelValue="embeddedRows"
        :widgetParams="embeddedWidgetParams"
        :disabled="disabled"
        @update:modelValue="onEmbeddedChange"
      />
    </div>
    <!-- Tableau en lecture (widgetParams.columns, formulaire seulement) : une ligne par
         enregistrement lié, au lieu des tags. Ouvrir une ligne (clic, ou Entrée / Espace une fois
         la ligne atteinte au clavier) ouvre la même popin d'édition que le crayon : l'ajout, la
         modification et la suppression passent toujours par elle. -->
    <table v-else-if="isListMode" class="owned-relation-table">
      <thead>
        <tr>
          <th v-for="col in listColumns" :key="col.key" scope="col">{{ col.label }}</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="(row, idx) in draftRows"
          :key="row.id ?? `new_${idx}`"
          class="owned-relation-row"
          :class="{ 'owned-relation-row-new': typeof row.id !== 'number' }"
          tabindex="0"
          @click.stop="showModal = true"
          @keydown.enter.prevent.stop="showModal = true"
          @keydown.space.prevent.stop="showModal = true"
        >
          <td v-for="col in listColumns" :key="col.key">{{ cellValue(row, col) }}</td>
        </tr>
        <tr v-if="draftRows.length === 0">
          <td :colspan="listColumns.length" class="owned-relation-empty">{{ $gettext('Aucun élément.') }}</td>
        </tr>
      </tbody>
    </table>
    <div v-else class="owned-relation-tags">
      <span v-for="tag in tags" :key="tag.key" class="tag-badge" :class="{ 'tag-badge-highlight': tag.highlighted }">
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
      :class="{ 'btn-edit-related--list': isListMode }"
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
      :resourceKey="field?.resource"
      :filterField="field?.parentField"
      :filterValue="parentRecord?.id"
      :title="field?.label"
      :readOnly="disabled"
      :listConfig="widgetParams?.listConfig"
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
// Partagé entre GenericList.vue (colonne d'une liste) et GenericForm.vue/FormLayoutGrid (champ
// d'un formulaire) — déclenché automatiquement dès que field.resource ET field.parentField sont
// présents, PAS via une déclaration `widget` explicite (contrairement au registre de
// widgets/registry.ts) : c'est une détection structurelle du schéma, pas un choix de config.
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
// Affichage (architecture.md § 31.E) : par défaut, étiquettes + crayon ouvrant la popin ; avec la
// prop `embedded` (widget nommé `one2many`, voir widgets/registry.ts), liste éditable directement
// dans la fiche (mode formulaire seulement, voir isEmbeddedList). Sans `embedded`,
// `widgetParams.columns` garde son effet historique : un tableau en lecture à la place des
// étiquettes, la popin restant le seul chemin d'édition.
import { ref, computed, watch, inject, onMounted, onUnmounted } from 'vue';
import GenericListModal from '../GenericListModal.vue';
import ListPreviewField from './ListPreviewField.vue';
import * as api from '../../services/api';
import { $gettext } from '../../i18n';
import { formatDuration } from '../../utils/format';

const props = withDefaults(defineProps<{
  modelValue: any[];
  field?: any;
  widgetParams?: any;
  disabled?: boolean;
  parentRecord?: any;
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
  highlightValues?: any[];
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31).
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
}>(), {
  // Le reste du fichier tolérait déjà modelValue=undefined en interne (Array.isArray(...) ? ... :
  // [] aux deux points d'usage, voir plus bas) — mais la prop elle-même restait typée Array sans
  // défaut runtime, d'où l'avertissement Vue "Expected Array, got Undefined" sur un enregistrement
  // tout juste initialisé côté parent (avant que GenericForm.vue::initializeModel() n'ait fini de
  // seeder ses propres défauts, ou pour tout futur appelant qui omettrait ce champ). Un vrai
  // défaut ici couvre le cas à la source, sans dépendre de la synchronisation exacte du parent.
  modelValue: () => [],
});

const emit = defineEmits<{
  (e: 'update:modelValue', value: any[]): void;
}>();

const showModal = ref(false);
const draftRows = ref<any[]>([]);

// --- Mode formulaire (liveSync=false) ---

// Retire du brouillon ce qui ne doit jamais repartir dans une commande vers le serveur : la FK
// parent (calculée côté serveur à partir de l'id du parent, jamais fournie par le client — voir
// _apply_owned_collection_commands) et display_name (propriété calculée en lecture seule ; la
// renvoyer ferait planter <Enfant>.update() sur un setattr sans setter).
function sanitizeRow(row: any) {
  const clean = { ...row };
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
  if (arr.length > 0 && arr.every((x: any) => typeof x === 'number')) {
    if (!props.field?.resource || !props.field?.parentField || !props.parentRecord?.id) {
      draftRows.value = [];
    } else {
      const res = await api.fetchAllGenericItems(props.field.resource, undefined, {
        [props.field.parentField]: props.parentRecord.id,
      });
      draftRows.value = (res.items || []).map(sanitizeRow);
    }
  } else {
    draftRows.value = arr.map(sanitizeRow);
  }
  emitDraft();
}, { immediate: true });

function onDraftChange(rows: any[]) {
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
  const res = await api.fetchAllGenericItems(props.field.resource, undefined, {
    [props.field.parentField]: props.parentRecord.id,
  });
  emit('update:modelValue', (res.items || []).map((item: any) => item.id));
}

onMounted(() => { if (props.liveSync) window.addEventListener('resource:mutated', onResourceMutated); });
onUnmounted(() => window.removeEventListener('resource:mutated', onResourceMutated));

// --- Affichage en liste (widgetParams.columns, mode formulaire uniquement) ---
// En mode formulaire, draftRows porte déjà toutes les colonnes de chaque ligne : il n'y a qu'à les
// afficher. Une colonne clé étrangère (`resource`) charge les libellés de sa ressource, comme le
// widget many2many_ordered_list (voir Many2ManyOrderedList.vue::loadColumnResourceOptions).
const listColumns = computed<any[]>(() => props.widgetParams?.columns || []);
const isListMode = computed(() => (
  !props.liveSync && !isEmbeddedList.value && listColumns.value.length > 0
));
const columnOptions = ref<Record<string, any[]>>({});

watch(listColumns, async (columns) => {
  const resources = new Set<string>(columns.map((c: any) => c.resource).filter((r: any) => !!r));
  await Promise.all(Array.from(resources).map(async (resource) => {
    const res = await api.fetchAllGenericItems(resource);
    columnOptions.value = { ...columnOptions.value, [resource]: res.items || [] };
  }));
}, { immediate: true });

function cellValue(row: any, col: any): string {
  const value = row[col.key];
  if (value === null || value === undefined || value === '') return '';
  const label = (id: any) => {
    if (!col.resource) return String(id);
    const item = (columnOptions.value[col.resource] || []).find((i: any) => String(i.id) === String(id));
    return item ? (item.display_name || item.name || String(id)) : String(id);
  };
  if (Array.isArray(value)) return value.map(label).join(', ');
  if (typeof value === 'boolean') return value ? $gettext('Oui') : $gettext('Non');
  // Colonne de durée en minutes (`"type": "duration"`) : « 3h », « 1h30 », jamais « 180 ».
  if (col.type === 'duration' && typeof value === 'number') return formatDuration(value);
  return label(value);
}

// --- Widget « one2many » : liste éditable dans la fiche (prop `embedded`) ---
// Mode formulaire seulement : en cellule de liste (liveSync), la ligne parente existe déjà et la
// popin persiste en direct, une liste dans la cellule n'aurait pas de sens — on garde les tags.
// La liste est celle du widget list_preview (ListPreviewField), alimentée par draftRows : chaque
// ajout, modification ou suppression revient par onEmbeddedChange, exactement comme
// `update:draftItems` de la popin (onDraftChange) — rien n'est persisté avant la soumission du
// formulaire parent.
const isEmbeddedList = computed(() => !props.liveSync && props.embedded === true);

const openApiSpec = inject<any>('openApiSpec', ref(null));
const fkOptionsCache = inject<any>('fkOptionsCache', ref({}));

// Champs de la ressource enfant, tirés du schéma OpenAPI (`<ressource>_CreatePayload`) : même
// dérivation que GenericListModal.vue::fields, pour que la liste intégrée montre les mêmes
// colonnes, avec les mêmes éditeurs, que la popin. La FK parent (parentField) n'est jamais une
// colonne : elle est posée par le serveur (voir sanitizeRow). Les options d'une clé étrangère
// viennent du cache déjà chargé (fkOptionsCache) ; absent, la colonne garde seulement `resource`
// et ListPreviewField charge elle-même les libellés.
const childFields = computed<any[]>(() => {
  const resource = props.field?.resource;
  const schema = openApiSpec.value?.components?.schemas?.[`${resource}_CreatePayload`];
  if (!resource || !schema?.properties) return [];
  const requiredFields: string[] = schema.required || [];
  const result: any[] = [];
  for (const [key, prop] of Object.entries<any>(schema.properties)) {
    if (key === 'id' || key === 'display_name' || key === props.field?.parentField || prop.hidden === true) continue;
    let baseType = prop.type;
    let resourceName = prop.resource;
    if (!baseType && prop.anyOf) {
      const validOption = prop.anyOf.find((o: any) => o.type && o.type !== 'null');
      if (validOption) baseType = validOption.type;
      const opt = prop.anyOf.find((o: any) => o.resource);
      if (opt) resourceName = opt.resource;
    }
    let fieldType = prop.ui_type || baseType || 'text';
    if (fieldType === 'string') fieldType = 'text';
    else if (fieldType === 'integer' || fieldType === 'number') fieldType = 'number';
    let options = prop.options || undefined;
    if (resourceName) {
      fieldType = (fieldType === 'array' || fieldType === 'multiselect') ? 'multiselect' : 'select';
      const cached = fkOptionsCache.value?.[resourceName]?.items;
      options = Array.isArray(cached) && cached.length > 0 ? cached : undefined;
    } else if (options) {
      fieldType = 'select';
    }
    result.push({
      key,
      label: prop.title || key,
      type: fieldType,
      required: requiredFields.includes(key),
      readOnly: prop.readOnly === true,
      readOnlyExpr: prop.readOnlyExpr,
      min: prop.min,
      max: prop.max,
      step: prop.step,
      options,
      resource: resourceName,
      default: prop.default,
      durationIncludeZero: prop.durationIncludeZero === true,
    });
  }
  return result;
});

// Colonnes de la liste intégrée : `widgetParams.columns` s'il est déclaré (ordre et libellés
// choisis, complétés par le schéma ; une colonne absente du schéma de création — un champ
// calculé — reste en lecture seule), sinon tous les champs de la ressource enfant, comme la popin.
const embeddedColumns = computed<any[]>(() => {
  const byKey = new Map(childFields.value.map((f: any) => [f.key, f]));
  const base = listColumns.value.length > 0
    ? listColumns.value.map((col: any) => {
      const schemaField = byKey.get(col.key);
      return schemaField ? { ...schemaField, ...col } : { type: 'text', ...col, readOnly: true };
    })
    : childFields.value;
  // `optional` (comme l'attribut d'une colonne de liste chez Odoo) : `hide`, colonne proposée dans
  // le choix des colonnes mais masquée au départ ; `show`, affichée et retirable.
  return base.map(({ optional, ...c }: any) => ({
    width: (c.type === 'number' || c.type === 'duration') ? 100 : 160,
    visible: optional !== 'hide',
    ...c,
  }));
});

const embeddedWidgetParams = computed(() => ({
  columns: embeddedColumns.value,
  listConfig: {
    ...(props.widgetParams?.listConfig || {}),
    // Édition dans les cellules par défaut, comme la popin (GenericListModal::effectiveListConfig).
    editableInline: props.widgetParams?.listConfig?.editableInline ?? true,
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
  .map((c: any) => `${c.key}:${c.options ? 'o' : ''}`)
  .join('|'));

// GenericList suit chaque ligne par son `id` : une ligne sans id (valeur remise par le parent)
// reçoit un id provisoire « new_… », la convention de la popin pour une ligne à créer.
const embeddedRows = computed(() => draftRows.value.map((row: any, idx: number) => (
  row.id === null || row.id === undefined ? { ...row, id: `new_${idx}` } : row
)));

let newRowSeq = 0;

// Retour de la liste intégrée. Une ligne dont l'id n'était pas dans la liste transmise vient
// d'être ajoutée : ListPreviewField la numérote en continuant les ids numériques, qu'un
// enregistrement réel pourrait porter (le serveur rattacherait alors CET enregistrement au lieu
// d'en créer un). Elle reçoit donc un id « new_… » (création côté serveur) et les valeurs par
// défaut du schéma, comme une ligne ajoutée dans la popin (GenericListModal::onAdd).
function onEmbeddedChange(rows: any[]) {
  const known = new Set(embeddedRows.value.map((r: any) => String(r.id)));
  const next = rows.map((row: any) => {
    if (known.has(String(row.id))) return row;
    const created: Record<string, any> = { ...row };
    for (const f of childFields.value) {
      if (f.default !== undefined && (created[f.key] === null || created[f.key] === undefined)) {
        created[f.key] = f.default;
      }
    }
    newRowSeq += 1;
    created.id = `new_${Date.now()}_${newRowSeq}`;
    return created;
  });
  draftRows.value = next.map(sanitizeRow);
  emitDraft();
}

// --- Affichage (tags), commun aux deux modes ---

// isHighlighted : teste obj[highlightField] contre highlightValues. En mode liveSync, `obj` est
// l'option (pas la ligne brute, jamais chargée ici) — le champ à tester doit donc être embarqué
// par l'appelant directement dans field.options (ex: {value, label, classroom_id}, voir
// CoursePopin.vue), pas seulement value/label. En mode formulaire, `obj` est la ligne brute
// (draftRows), qui porte déjà tous ses champs.
function isHighlighted(obj: any): boolean {
  if (!props.highlightField || !props.highlightValues?.length || !obj) return false;
  return props.highlightValues.some((v: any) => String(v) === String(obj[props.highlightField!]));
}

const tags = computed(() => {
  const options = props.field?.options || [];
  if (props.liveSync) {
    const ids = Array.isArray(props.modelValue) ? props.modelValue : [];
    return ids.map((id: any) => {
      const opt = options.find((o: any) => String(o.value) === String(id));
      return { key: id, label: opt ? opt.label : String(id), highlighted: isHighlighted(opt) };
    });
  }
  return draftRows.value.map((row: any, idx: number) => {
    if (typeof row.id === 'number') {
      const opt = options.find((o: any) => String(o.value) === String(row.id));
      return { key: row.id, label: opt ? opt.label : String(row.id), highlighted: isHighlighted(row) };
    }
    return { key: `new_${idx}`, label: $gettext('Nouveau'), highlighted: false };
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

.owned-relation-table {
  flex: 1;
  min-width: 0;
  border-collapse: collapse;
  font-size: var(--text-sm);
}

.owned-relation-table th {
  text-align: left;
  font-weight: 600;
  color: var(--color-text-secondary);
  padding: 4px 8px;
  border-bottom: 1px solid var(--color-border);
}

.owned-relation-table td {
  padding: 4px 8px;
  border-bottom: 1px solid var(--color-border);
}

.owned-relation-row {
  cursor: pointer;
}

.owned-relation-row:hover {
  background-color: var(--color-bg-subtle);
}

.owned-relation-row-new {
  font-style: italic;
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
