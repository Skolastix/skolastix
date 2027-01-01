<template>
  <BaseModal
    :model-value="true"
    :title="title || resourceKey"
    max-width="1000px"
    no-padding
    @update:model-value="$emit('close')"
  >
    <div class="generic-list-modal-content">
      <div v-if="loading" class="loader-container">
        <div class="spinner"></div>
      </div>
      <template v-else>
        <!-- Bandeau "lier un élément existant" (voir manageMembership) : choix cherchés au serveur
             (`name_search`), sans les éléments déjà liés ; jamais affiché si l'ajout est désactivé
             ou la popin en lecture seule. -->
        <div v-if="showAttachToolbar" class="attach-toolbar">
          <SearchableSelect
            :modelValue="null"
            :options="[]"
            :relation="attachRelation"
            :placeholder="$gettext('Lier un élément existant...')"
            :nullable="false"
            @update:modelValue="onAttachExisting"
          />
        </div>
        <!-- Mode sélection (« Rechercher plus… » d'un many2one / many2many, architecture.md
             § 31.E) : recherche préremplie avec la saisie du champ, casse et accents ignorés. -->
        <div v-if="selectMode" class="attach-toolbar">
          <input
            v-model="selectionSearch"
            type="search"
            class="form-input"
            :aria-label="$gettext('Rechercher')"
            :placeholder="$gettext('Rechercher…')"
          />
        </div>
        <div class="generic-list-modal-list-wrapper">
          <GenericList
            :title="resourceKey"
            :columns="columns"
            :fields="listFields"
            :items="displayedItems"
            :source="serverSource"
            :draft-rows="serverDrafts"
            :listConfig="effectiveListConfig"
            @rows-change="onRowsChange"
            @add="onAdd"
            @update-item="onUpdateItem"
            @delete="onDelete"
            @row-click="onRowClick"
            @selection-change="onSelectionChange"
          />
        </div>
      </template>
    </div>
    <template v-if="selectMode" #footer>
      <button v-if="allowCreate" type="button" class="btn btn-secondary selection-create" @click="$emit('create', selectionSearch)">{{ $gettext('Créer…') }}</button>
      <button type="button" class="btn btn-secondary" @click="$emit('close')">{{ $gettext('Annuler') }}</button>
      <button
        v-if="selectMode === 'multiple'"
        type="button"
        class="btn btn-primary"
        :disabled="selectedIds.length === 0"
        @click="emitSelect([...selectedIds])"
      >{{ $gettext('Ajouter (%{n})', { n: String(selectedIds.length) }) }}</button>
    </template>
    <!-- « Ouvrir dans l'écran » (architecture.md § 33.E, décision 5 de proposition_pre_rentree.md) :
         l'écran de la ressource, filtré sur les enregistrements de la fenêtre — pour les modifier
         là où ils se saisissent (le retour recharge l'écran d'où l'on vient). -->
    <template v-else-if="listedOpening && openScreenTitle" #footer>
      <button type="button" class="btn btn-secondary open-in-screen" @click="openInScreen">
        {{ $gettext('Ouvrir dans l\'écran « %{screen} »', { screen: openScreenTitle }) }}
      </button>
    </template>
  </BaseModal>
</template>

<script setup lang="ts">
// Popin CRUD générique pour éditer les enregistrements "possédés" par une ligne d'une autre
// liste (ex: les ServiceRepartition d'un Service) — déclenchée depuis GenericList.vue quand une
// colonne _ids expose un parentField (voir generic.py, make_pydantic_model). Ne réimplémente rien
// de neuf : réutilise BaseModal + GenericList + les fonctions génériques de services/api.ts, avec
// une dérivation de fields/columns à partir du schéma OpenAPI similaire à celle d'App.vue, mais
// volontairement minimale (pas de gestion des colonnes "time", tri, largeur dynamique... ) puisque
// ces popins affichent typiquement une poignée de lignes.
import { ref, shallowRef, computed, onMounted, onBeforeUnmount, watch } from 'vue';
import BaseModal from './BaseModal.vue';
import GenericList from './GenericList.vue';
import SearchableSelect from './SearchableSelect.vue';
import * as api from '../services/api';
import { useNotificationStore } from '../stores/notifications';
import { $gettext } from '../i18n';
import { normalizeForSearch } from '../utils/searchText';
import { evaluateDomain, type DomainCondition, type DomainNode } from '../utils/domain';
import { interfaceTypeOf, useResourceSchema, useSchemaReady, type SchemaProperty } from '../services/resourceSchema';
import { andDomain, type ListRow } from '../composables/listData';
import type { ServerListSource } from '../composables/useServerListData';
import type { InlineSaveFeedback } from './list/listTypes';
import type { RelationConfig } from '../composables/useRelationAutocomplete';
import { runOpening, screenTitleFor, type Opening } from '../services/openings';
import { isDraftRecord } from '../utils/draftRecords';
import type { FieldDef, FieldType, ListConfig } from '../types/ui';
import type { UiCondition } from '../utils/fieldExpressions';

/** Identifiant d'une ligne : un nombre en base, une chaîne « new_… » pour une ligne non enregistrée. */
type RowId = number | string;

const notificationStore = useNotificationStore();

const props = defineProps<{
  resourceKey: string;
  // Deux modes de filtrage mutuellement exclusifs :
  // - filterField/filterValue : popin "enfant possédé" (ex: repartition_ids) — sert uniquement à
  //   exclure la colonne FK parent de l'édition (voir `fields` ci-dessous) et de préremplissage
  //   pour `onAdd` ; le chargement lui-même passe par `draftItems` (voir plus bas), pas par un
  //   fetch serveur filtré, DÈS QUE `draftItems` est fourni.
  // - ids : liste d'IDs explicite, déjà résolue côté appelant (ex: GenericPivot — une cellule de
  //   pivot peut regrouper plusieurs Service, et ses axes ligne/colonne peuvent être des champs
  //   dérivés non filtrables en SQL comme division_id/mef_id, voir generic.py::related_field) —
  //   voir GenericPivot.vue et le paramètre `ids` de l'endpoint liste générique. Toujours en mode
  //   direct/serveur (jamais de draftItems pour ce mode).
  filterField?: string;
  filterValue?: unknown;
  ids?: number[];
  // Présence (même à []) => mode "brouillon" : aucun appel API (create/update/delete) n'est fait
  // ici, les lignes sont purement en mémoire, portées par l'appelant (OwnedRelationField.vue) et
  // remontées via `update:draftItems` à chaque ajout/modification/suppression. Utilisé par le
  // widget "relation possédée" d'un formulaire — voir architecture.md section 15.J : un seul
  // écrivain (le formulaire parent, à sa soumission), jamais cette popin en direct.
  draftItems?: ListRow[];
  title?: string;
  readOnly?: boolean;
  // listConfig complet (même structure que celui d'un panneau GenericList classique — columns,
  // editableInline, disableAdd, ...) déclaré dans ui.json sur la colonne _ids déclenchante et
  // transmis tel quel jusqu'ici — voir list/listTypes.ts::ColumnConfig.listConfig. Facultatif : sans
  // lui, la popin affiche par défaut tous les champs de la ressource enfant.
  listConfig?: ListConfig;
  // Widget "relation_browser" (voir widgets/RelationBrowserField.vue, architecture.md section
  // 15.X) : la popin gère elle-même l'appartenance à la relation (lier un enregistrement existant
  // / délier) plutôt que la création/suppression de l'enregistrement cible — n'a de sens qu'avec
  // draftItems (jamais avec ids/filterField en mode direct/serveur). "Supprimer" une ligne devient
  // un simple détachement local (comportement déjà celui de onDelete en mode draftItems, inchangé)
  // ; en revanche éditer un champ propre d'une ligne déjà liée persiste immédiatement (voir
  // onUpdateItem) puisque cet enregistrement existe indépendamment du parent.
  manageMembership?: boolean;
  // Mode sélection (« Rechercher plus… » des widgets de relation, architecture.md § 31.E) : liste
  // en lecture seule de TOUS les enregistrements de la ressource (cache des options, sinon
  // serveur), préfiltrée par `initialSearch`, sans `excludeIds`. `single` : un clic sur une ligne
  // la choisit ; `multiple` : cases à cocher et « Ajouter (n) ». Émet `select(ids)` ; « Créer… »
  // (si `allowCreate`) émet `create(saisie)`.
  selectMode?: 'single' | 'multiple';
  initialSearch?: string;
  excludeIds?: RowId[];
  allowCreate?: boolean;
  /** Mode sélection : domaine du champ (déjà résolu), évalué sur chaque enregistrement chargé. */
  domain?: DomainNode;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'update:draftItems', value: ListRow[]): void;
  // `records` : les lignes choisies, avec leur nom (`display_name`) — le libellé d'une valeur
  // absente des options du widget qui a ouvert la fenêtre.
  (e: 'select', ids: RowId[], records: ListRow[]): void;
  (e: 'create', search: string): void;
}>();

const isDraftMode = computed(() => props.draftItems !== undefined);

const resourceSchema = useResourceSchema();

const fields = computed<FieldDef[]>(() => {
  const schema = resourceSchema.schema(props.resourceKey);
  if (!schema?.properties) return [];
  const requiredFields = schema.required || [];
  const result: FieldDef[] = [];
  // Le schéma de création ne porte pas les champs calculés (heures d'un enseignant…) : une colonne
  // déclarée sur l'un d'eux (`listConfig.columns`, ex. les loupes du TRMD) le prend dans le schéma
  // de lecture, en lecture seule. Seulement les colonnes déclarées : une fenêtre sans colonnes
  // garde les champs du schéma de création.
  const declared = Object.keys(props.listConfig?.columns || {});
  const readProperties: Record<string, SchemaProperty> = declared.length ? resourceSchema.listProperties(props.resourceKey) : {};
  const properties: Record<string, SchemaProperty> = { ...schema.properties };
  for (const key of declared) {
    if (!(key in properties) && key in readProperties) properties[key] = { ...readProperties[key], readOnly: true };
  }

  for (const [key, prop] of Object.entries(properties)) {
    // info={"hidden": True} (backend) : donnée de support pour une expression readOnlyExpr d'un
    // AUTRE champ (voir CourseClassroomRequirement.classroom_is_group) — jamais sa propre colonne,
    // marqueur générique plutôt qu'un nom de champ en dur ici.
    if (key === 'id' || key === 'display_name' || key === props.filterField || prop.hidden === true) continue;

    // Type d'interface lu par le service de schéma (services/resourceSchema.ts, audit GEN-2). Une
    // relation n'a pas d'options : ses choix sont cherchés au serveur (`name_search`, FRONT-1).
    const { type: fieldType, resource: resourceName } = interfaceTypeOf(prop);
    const options = resourceName ? undefined : (prop.options || undefined);

    result.push({
      key,
      label: prop.title || key,
      type: fieldType as FieldType,
      required: requiredFields.includes(key),
      readOnly: props.readOnly || prop.readOnly === true,
      // Même convention que composables/screenFields.ts::buildFormFields (formulaire principal) : GenericList.vue::
      // isColumnReadOnly l'évalue PAR LIGNE en repli, dès que la colonne n'a pas déjà son propre
      // override via listConfig.columns. Cette popin construit son propre `fields` séparément
      // d'App.vue (schéma volontairement minimal, voir commentaire de tête) — sans cette ligne,
      // seul le formulaire principal aurait vu le readOnlyExpr déclaré côté backend.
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

// Mode sélection sans listConfig d'écran (ressource sans écran à elle, ex. les parties de classe) :
// une seule colonne, le nom de l'enregistrement — toutes les colonnes du schéma noieraient le choix.
const selectionNameOnly = computed(() => !!props.selectMode && !props.listConfig?.columns);

const columns = computed(() => (selectionNameOnly.value
  ? [{ key: 'display_name', label: $gettext('Nom'), width: 420, visible: true }]
  : fields.value.map((f) => ({
    key: f.key,
    label: f.label,
    width: (f.type === 'number' || f.type === 'duration') ? 100 : 160,
    visible: true
  }))
));

const listFields = computed<FieldDef[]>(() => (selectionNameOnly.value
  ? [{ key: 'display_name', label: $gettext('Nom'), type: 'text', readOnly: true, sortable: true, filterable: true }]
  : fields.value));

// Valeur "brute" de disableAdd (avant la surcharge manageMembership ci-dessous) : sert à piloter
// l'affichage du bandeau "lier un élément existant" (showAttachToolbar) — le "+" natif de
// GenericList, lui, reste toujours masqué en mode manageMembership (remplacé par ce bandeau).
const rawDisableAdd = computed(() => props.readOnly ? true : !!props.listConfig?.disableAdd);

// Fusionne le listConfig externe (ui.json) avec les valeurs par défaut de la popin ; l'état
// readOnly calculé par le parent (colonne non éditable) prend toujours le dessus, même si le
// listConfig externe autorisait l'ajout/la suppression.
const effectiveListConfig = computed<ListConfig>(() => (props.selectMode ? {
  ...(props.listConfig || {}),
  allowMultiSelect: props.selectMode === 'multiple',
  editableInline: false,
  disableAdd: true,
  disableDelete: true,
} : {
  allowMultiSelect: false,
  ...(props.listConfig || {}),
  editableInline: props.readOnly ? false : (props.listConfig?.editableInline ?? true),
  disableAdd: props.manageMembership ? true : rawDisableAdd.value,
  disableDelete: props.readOnly ? true : !!props.listConfig?.disableDelete,
}));

// --- Liste servie par le serveur (audit SEP-5 temps 2, architecture.md § 15.AT) ---
// Hors brouillon, la popin montre des enregistrements en base : le serveur cherche, trie et pagine
// (filtre d'égalité, `ids` d'une cellule de pivot, domaine du champ et recherche du mode sélection).
// Ressource virtuelle : lignes lues en entier (loadItems), comme avant.
const useServer = computed(() => !isDraftMode.value && resourceSchema.isSearchable(props.resourceKey));

// Recherche du mode sélection, envoyée au serveur après une courte pause de frappe.
const SEARCH_DEBOUNCE_MS = 300;
const debouncedSearch = ref((props.initialSearch || '').trim());
let searchTimer: ReturnType<typeof setTimeout> | null = null;

const serverSource = computed<ServerListSource | null>(() => {
  if (!useServer.value) return null;
  if (!props.selectMode) {
    return {
      resource: props.resourceKey,
      filters: props.ids ? { ids: props.ids.join(',') } : { [props.filterField as string]: props.filterValue },
    };
  }
  const excluded = (props.excludeIds || []).filter((id) => typeof id === 'number');
  // Sans colonnes d'écran, seul le nom s'affiche : seul le nom est demandé.
  return {
    resource: props.resourceKey,
    domain: andDomain(
      props.domain,
      props.ids ? [['id', 'in', props.ids]] : null,
      excluded.length ? [['id', 'not in', excluded]] : null,
      debouncedSearch.value ? [['display_name', 'ilike', debouncedSearch.value]] : null,
    ),
    fields: selectionNameOnly.value ? ['display_name'] : null,
  };
});
// Lignes ajoutées et pas encore enregistrées (liste servie par le serveur) : en tête de la page.
const serverDrafts = shallowRef<ListRow[]>([]);
// Lignes déjà vues (toutes pages) : `select` rend les lignes choisies avec leur nom.
const seenRows = new Map<unknown, ListRow>();
function onRowsChange(rows: ListRow[]) {
  if (!useServer.value) return;
  for (const row of rows) seenRows.set(row.id, row);
  items.value = rows;
}

// --- Mode sélection ---
const selectionSearch = ref(props.initialSearch || '');
watch(selectionSearch, (value) => {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { debouncedSearch.value = value.trim(); }, SEARCH_DEBOUNCE_MS);
});
onBeforeUnmount(() => { if (searchTimer) clearTimeout(searchTimer); });
const selectedIds = ref<RowId[]>([]);
const displayedItems = computed(() => {
  if (useServer.value) return [];
  if (!props.selectMode) return items.value;
  const excluded = new Set((props.excludeIds || []).map(String));
  const q = normalizeForSearch(selectionSearch.value);
  return items.value.filter((item) => !excluded.has(String(item.id))
    && (!q || normalizeForSearch(item.display_name ?? item.name ?? '').includes(q)));
});

function emitSelect(ids: RowId[]) {
  const wanted = new Set(ids.map(String));
  const known = useServer.value ? [...seenRows.values()] : items.value;
  emit('select', ids, known.filter((item) => wanted.has(String(item.id))));
}

function onRowClick(item: ListRow) {
  // Ligne de la liste : son identifiant est celui d'un enregistrement (nombre) ou d'un brouillon.
  if (props.selectMode === 'single' && item?.id !== undefined) emitSelect([item.id as RowId]);
}

function onSelectionChange(ids: RowId[]) {
  if (props.selectMode === 'multiple') selectedIds.value = ids;
}

const showAttachToolbar = computed(() => !!props.manageMembership && !rawDisableAdd.value);

// Les enregistrements de la fenêtre, pour « Ouvrir dans l'écran » : ses lignes (brouillon d'un
// champ de relation), ses identifiants, ou le filtre de la relation. Rien en mode sélection.
const listedOpening = computed<Opening | null>(() => {
  if (props.selectMode || !props.resourceKey) return null;
  if (isDraftMode.value) {
    const ids = items.value.filter((item) => item?.id != null && !isDraftRecord(item)).map((item) => item.id as RowId);
    return ids.length ? { resource: props.resourceKey, ids } : null;
  }
  if (props.ids) return props.ids.length ? { resource: props.resourceKey, ids: props.ids } : null;
  if (props.filterField) {
    const condition: DomainCondition = [props.filterField, '=', props.filterValue];
    return { resource: props.resourceKey, domain: [condition] };
  }
  return null;
});
const openScreenTitle = ref<string | null>(null);
watch(() => props.resourceKey, async (resource) => {
  openScreenTitle.value = null;
  if (!resource || props.selectMode) return;
  try {
    openScreenTitle.value = await screenTitleFor(resource);
  } catch {
    openScreenTitle.value = null;
  }
}, { immediate: true });
async function openInScreen() {
  if (!listedOpening.value) return;
  emit('close');
  await runOpening(listedOpening.value);
}

// Choix du bandeau "lier un élément existant" : cherchés au serveur (`name_search`, audit
// FRONT-1), sans les éléments déjà liés ; ni création ni ouverture de fiche depuis ce bandeau.
const attachRelation = computed<RelationConfig>(() => {
  const linked = items.value.map((x) => x.id).filter((id): id is number => typeof id === 'number');
  return {
    resource: props.resourceKey,
    remote: true,
    domain: linked.length ? [['id', 'not in', linked]] : null,
    params: { noCreate: true, noOpen: true },
  };
});

const items = ref<ListRow[]>([]);
const loading = ref(false);

// En mode brouillon, `items` n'est qu'un miroir local de `props.draftItems` (source de vérité
// détenue par OwnedRelationField.vue) — jamais rechargé depuis le serveur.
watch(() => props.draftItems, (val) => {
  if (isDraftMode.value) items.value = val || [];
}, { immediate: true });

const schemaReady = useSchemaReady();

async function loadItems() {
  // Ressource cherchée au serveur ou non : le schéma le dit (sinon, elle serait lue entière).
  await schemaReady();
  if (isDraftMode.value || useServer.value) return;
  // En sélection, `ids` restreint les choix (liste d'options fournie par l'appelant, filtrée par le
  // domaine du champ) ; une liste vide ne propose rien.
  if (props.selectMode && props.ids && props.ids.length === 0) {
    items.value = [];
    return;
  }
  loading.value = true;
  try {
    // « Rechercher plus… » charge la ressource à la demande, sur un geste de l'utilisateur (plus
    // aucune liste de choix préchargée, audit FRONT-1) ; le domaine du champ s'évalue sur chaque
    // enregistrement, comme il s'évaluait sur les options (SEP-5 temps 2 : liste servie par pages).
    // Sans colonnes d'écran ni domaine, seul le nom s'affiche : seul le nom est demandé.
    const nameOnly = selectionNameOnly.value && !props.domain?.length ? { fields: 'display_name' } : {};
    const filters = props.selectMode
      ? { ...(props.ids ? { ids: props.ids.join(',') } : {}), ...nameOnly }
      : (props.ids ? { ids: props.ids.join(',') } : { [props.filterField as string]: props.filterValue });
    const res = await api.fetchAllGenericItems(props.resourceKey, undefined, filters);
    const loaded = res.items || [];
    items.value = props.selectMode && props.domain?.length
      ? loaded.filter((item: ListRow) => evaluateDomain(item, props.domain as DomainNode))
      : loaded;
  } finally {
    loading.value = false;
  }
}

onMounted(loadItems);

// Identifiant en base d'une ligne déjà enregistrée (hors brouillon « new_… ») : un nombre, celui que
// le serveur a rendu.
function savedId(item: ListRow): number {
  return item.id as number;
}

function notifyResourceMutated() {
  window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: props.resourceKey } }));
}

function onAdd() {
  const defaults: ListRow = props.filterField ? { [props.filterField]: props.filterValue } : {};
  fields.value.forEach((f) => {
    if (f.default !== undefined) defaults[f.key] = f.default;
  });
  const draft = { ...defaults, id: 'new_' + Date.now() };
  if (useServer.value) {
    serverDrafts.value = [draft, ...serverDrafts.value];
    return;
  }
  items.value.unshift(draft);
  if (isDraftMode.value) emit('update:draftItems', items.value);
}

// Lier un enregistrement EXISTANT (voir manageMembership) — distinct de onAdd (qui crée une ligne
// vierge, pour les enfants "possédés"). La ligne est lue sur le serveur (une requête, ses colonnes
// affichées en dépendent) ; à défaut, une ligne minimale.
async function onAttachExisting(id: unknown) {
  // Identifiant choisi dans la liste ; rien (null) : pas d'ajout.
  if (typeof id !== 'number' && typeof id !== 'string') return;
  if (items.value.some((x) => x.id === id)) return;
  let row: ListRow = { id, display_name: String(id) };
  try {
    const res = await api.fetchGenericList(props.resourceKey, 0, 1, undefined, { ids: String(id) });
    if (res.items?.[0]) row = res.items[0];
  } catch {
    // Ligne minimale.
  }
  if (items.value.some((x) => x.id === id)) return;
  items.value = [row, ...items.value];
  emit('update:draftItems', items.value);
}

// `feedback` (list/listTypes.ts::InlineSaveFeedback) : la liste montre elle-même un refus de
// validation champ par champ (erreur dans la cellule, saisie gardée dans son brouillon).
async function onUpdateItem(item: ListRow, feedback?: InlineSaveFeedback) {
  // Liste servie par le serveur : écriture, puis la page se recharge (resource:mutated) ; un
  // brouillon créé disparaît, la ligne créée arrive avec la page.
  if (useServer.value) {
    const isDraft = String(item.id).startsWith('new_');
    try {
      if (isDraft) {
        const payload = { ...item };
        delete payload.id;
        await api.createGenericItem(props.resourceKey, payload);
        serverDrafts.value = serverDrafts.value.filter((x) => x.id !== item.id);
      } else {
        await api.updateGenericItem(props.resourceKey, savedId(item), item);
      }
      notifyResourceMutated();
    } catch (err) {
      if (!feedback?.rejected(err)) notificationStore.showError(err, $gettext('Échec de l\'enregistrement.'));
    }
    return;
  }
  const idx = items.value.findIndex((x) => x.id === item.id);

  if (isDraftMode.value && !props.manageMembership) {
    if (idx !== -1) items.value[idx] = item;
    emit('update:draftItems', items.value);
    return;
  }

  const oldItem = idx !== -1 ? { ...items.value[idx] } : null;
  if (idx !== -1) items.value[idx] = item;

  try {
    if (String(item.id).startsWith('new_')) {
      const payload = { ...item };
      delete payload.id;
      const created = await api.createGenericItem(props.resourceKey, payload);
      if (idx !== -1) items.value[idx] = created;
    } else {
      await api.updateGenericItem(props.resourceKey, savedId(item), item);
    }
    notifyResourceMutated();
    // manageMembership : le composant appelant (RelationBrowserField.vue) tient sa propre copie
    // hydratée (draftRows) — sans ce report, une édition de champ propre resterait visible
    // uniquement le temps que cette popin reste ouverte, perdue à la fermeture/réouverture.
    if (props.manageMembership) emit('update:draftItems', items.value);
  } catch (err) {
    // Refus montré dans les cellules : une nouvelle ligne reste, avec la saisie à corriger.
    const shownInCells = !!feedback?.rejected(err);
    if (idx !== -1 && oldItem && !String(item.id).startsWith('new_')) {
      items.value[idx] = oldItem;
    } else if (idx !== -1 && !shownInCells) {
      items.value.splice(idx, 1);
    }
    if (!shownInCells) notificationStore.showError(err, $gettext('Échec de l\'enregistrement.'));
  }
}

async function onDelete(item: ListRow) {
  if (String(item?.id).startsWith('new_') && serverDrafts.value.some((x) => x.id === item.id)) {
    serverDrafts.value = serverDrafts.value.filter((x) => x.id !== item.id);
    return;
  }
  if (isDraftMode.value) {
    items.value = items.value.filter((x) => x.id !== item.id);
    emit('update:draftItems', items.value);
    return;
  }

  try {
    await api.deleteGenericItem(props.resourceKey, savedId(item));
    items.value = items.value.filter((x) => x.id !== item.id);
    notifyResourceMutated();
  } catch (err) {
    // La ligne reste affichée : rien à faire côté état local, l'échec est déjà silencieux là —
    // mais l'utilisateur doit être prévenu (voir onUpdateItem, même correctif). Une confirmation
    // d'impact refusée (409 `confirmation_required`, services/api.ts) n'est pas un échec.
    if (err instanceof api.ConfirmationCancelledError) return;
    notificationStore.showNotification('error', (err as Error).message || $gettext('Échec de la suppression.'));
  }
}
</script>

<style scoped>
/* Hauteur FIXE (pas min-height) pour qu'une liste avec peu de lignes (ex: 2-3
   ServiceRepartition) laisse quand même assez de place à un dropdown ouvert depuis une
   cellule (SearchableSelect, ~220-240px) ou au sélecteur de colonnes de GenericList — sans
   quoi ces dropdowns, en position:absolute, se retrouvent tronqués par l'overflow de la
   popin. GenericList.vue s'appuie sur .generic-list-container { height: 100% } pour que son
   .table-wrapper (flex: 1) s'étire ; une résolution de pourcentage exige une hauteur *définie*
   sur le parent direct, ce qu'un min-height seul (sur un bloc display:block) ne garantit pas
   de façon fiable — d'où le fait que le min-height précédent n'agrandissait que le wrapper,
   pas la liste elle-même. Une `height` fixe résout ce problème ; les lignes en surnombre
   restent gérées par le scroll interne déjà présent sur .table-wrapper (voir architecture.md
   section 15.K).
   */
.generic-list-modal-content {
  height: 420px;
  display: flex;
  flex-direction: column;
}

.selection-create {
  margin-right: auto;
}

.attach-toolbar {
  flex-shrink: 0;
  padding: 10px 16px;
  border-bottom: 1px solid var(--color-border);
}

/* GenericList.vue s'appuie sur .generic-list-container { height: 100% } (voir commentaire ci-dessus)
   — nécessite un parent direct à hauteur définie. Sans le bandeau "lier" (showAttachToolbar), ce
   wrapper reste le seul enfant et se comporte comme avant (100% de .generic-list-modal-content) ;
   avec le bandeau, flex:1 lui donne la hauteur restante une fois le bandeau soustrait. */
.generic-list-modal-list-wrapper {
  flex: 1;
  min-height: 0;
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
</style>