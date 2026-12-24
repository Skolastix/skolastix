<template>
  <!-- Affichage « liste » du many2many (audit § 3.1 et 3.3, architecture.md § 31.E) : une ligne par
       valeur, colonnes facultatives, poignées de réordonnancement quand l'ordre est enregistré
       (widgetParams.orderColumn), ajout par l'autocomplétion commune. -->
  <div ref="rootRef" class="m2m-ordered-list-container" role="group" :aria-labelledby="labelId" :aria-describedby="describedBy">
    <table class="m2m-table">
      <thead>
        <tr>
          <th v-if="isOrderable" class="order-col"><span class="visually-hidden">{{ $gettext('Ordre') }}</span></th>
          <th v-for="col in columns" :key="col.key">{{ col.label }}</th>
          <th v-if="!disabled" class="actions-col"><span class="visually-hidden">{{ $gettext('Actions') }}</span></th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="(id, index) in localModel"
          :key="id + '-' + index"
          :class="{ 'm2m-row-link': !!openScreenId, 'is-grabbed': grabbedIndex === index, 'is-drop-target': dropIndex === index && dragIndex !== index }"
          :title="openScreenId ? $gettext('Ouvrir dans son écran') : undefined"
          @click="openScreenId && openRecords([id])"
          @dragover.prevent="onDragOver(index)"
          @drop.prevent="onDrop(index)"
        >
          <td v-if="isOrderable" class="order-col">
            <!-- Poignée (RGAA 7.3) : Espace saisit la ligne, les flèches la déplacent, Espace la
                 pose, Échap annule ; à la souris, on la fait glisser. -->
            <button
              type="button"
              class="drag-handle"
              draggable="true"
              :aria-label="$gettext('Déplacer « %{name} »', { name: rowLabel(id) })"
              :aria-pressed="grabbedIndex === index ? 'true' : 'false'"
              :title="$gettext('Glisser pour réordonner')"
              @click.stop
              @keydown="onHandleKeydown($event, index)"
              @blur="grabbedIndex === index && cancelGrab()"
              @dragstart="onDragStart($event, index)"
              @dragend="onDragEnd"
            ><BaseIcon name="grip-vertical" /></button>
          </td>
          <td v-for="(col, colIndex) in columns" :key="col.key">
            <SearchableSelect
              v-if="col.editable && isAssociationMode && isFkColumn(col)"
              class="cell-select"
              :modelValue="getRowData(id)[col.key] ?? null"
              :options="fkColumnOptions(col)"
              :disabled="disabled"
              :ariaLabel="`${col.label} — ${rowLabel(id)}`"
              @update:modelValue="(val) => onFkCellEdit(id, col, val)"
            />
            <select
              v-else-if="col.editable && isAssociationMode && columnKind(col) === 'select'"
              class="form-input cell-input"
              :aria-label="`${col.label} — ${rowLabel(id)}`"
              :disabled="disabled"
              :value="getRowData(id)[col.key] ?? ''"
              @click.stop
              @change="onCellEdit(id, col, $event)"
            >
              <option v-for="opt in columnSchema(col)?.options || []" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>
            <input
              v-else-if="col.editable && isAssociationMode && columnKind(col) === 'boolean'"
              type="checkbox"
              :aria-label="`${col.label} — ${rowLabel(id)}`"
              :disabled="disabled"
              :checked="!!getRowData(id)[col.key]"
              @click.stop
              @change="onCellEdit(id, col, $event)"
            />
            <input
              v-else-if="col.editable && isAssociationMode"
              :type="columnKind(col)"
              class="form-input cell-input"
              :aria-label="`${col.label} — ${rowLabel(id)}`"
              :disabled="disabled"
              :value="draftValues[id + '-' + col.key] ?? (columnKind(col) === 'number' ? getCellValue(id, col) : (getRowData(id)[col.key] ?? ''))"
              @click.stop
              @input="onCellInput(id, col, $event)"
              @change="onCellEdit(id, col, $event)"
            />
            <!-- Première colonne d'une liste qui ouvre son écran : un vrai lien, atteignable au clavier. -->
            <button
              v-else-if="openScreenId && colIndex === 0"
              type="button"
              class="m2m-row-open"
              @click.stop="openRecords([id])"
            >{{ getCellValue(id, col) }}</button>
            <template v-else>{{ getCellValue(id, col) }}</template>
          </td>
          <td v-if="!disabled" class="actions-col">
            <button
              type="button"
              class="delete-btn"
              :title="$gettext('Retirer')"
              :aria-label="$gettext('Retirer « %{name} »', { name: rowLabel(id) })"
              @click.stop="removeItem(index)"
            ><BaseIcon name="x" /></button>
          </td>
        </tr>
        <tr v-if="localModel.length === 0">
          <td :colspan="columns.length + (isOrderable ? 1 : 0) + (disabled ? 0 : 1)" class="empty-state">{{ $gettext('Aucun élément sélectionné.') }}</td>
        </tr>
      </tbody>
    </table>

    <!-- Annonce des déplacements au clavier (« Salle 101, position 1 sur 3 »). -->
    <div class="visually-hidden" aria-live="assertive" aria-atomic="true">{{ announcement }}</div>

    <!-- widgetParams.openScreen : une ligne ouvre l'écran qui gère ces enregistrements sur
         elle-même (ex. « Contraintes 2 à 2 » depuis la fiche d'une matière) ; ce lien ouvre
         l'écran tel quel, sans sélection. -->
    <button
      v-if="openScreenId"
      type="button"
      class="m2m-open-screen"
      @click.stop="openRecords([])"
    >{{ $gettext('Ouvrir dans son écran') }} <BaseIcon name="arrow-right" /></button>

    <!-- Ajout : l'autocomplétion commune des relations (recherche sans accents, « Rechercher
         plus… » avec sélection multiple, création selon les options du widget). -->
    <div class="add-container" v-if="!disabled">
      <SearchableSelect
        :key="addKey"
        :modelValue="null"
        :options="isAssociationMode ? availablePickOptions : availableOptions"
        :relation="addRelation"
        searchMoreMultiple
        :nullable="false"
        :placeholder="$gettext('Ajouter un élément…')"
        :ariaLabel="$gettext('Élément à ajouter')"
        @update:modelValue="(val) => addItems([val])"
        @select-many="addItems"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import BaseIcon from '../BaseIcon.vue';
import { ref, computed, watch, inject, nextTick } from 'vue';
import { fetchAllGenericItems, createGenericItem, updateGenericItem, deleteGenericItem } from '../../services/api';
import { loadScreens, screenById, screenUrl } from '../../services/screens';
import { getAppHost } from '../../modules/registry';
import SearchableSelect from '../SearchableSelect.vue';
import { useNotificationStore } from '../../stores/notifications';
import { $gettext } from '../../i18n';

const fkOptionsCache = inject<any>('fkOptionsCache', ref({}));
const openApiSpec = inject<any>('openApiSpec', ref(null));
const notificationStore = useNotificationStore();

const props = defineProps<{
  modelValue: any[];
  field: any;
  widgetParams?: any;
  disabled?: boolean;
  parentRecord?: any;
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31).
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: any[]): void;
}>();

const localModel = ref<any[]>(Array.isArray(props.modelValue) ? [...props.modelValue] : []);

watch(() => props.modelValue, (newVal) => {
  if (Array.isArray(newVal)) {
    localModel.value = [...newVal];
  } else {
    localModel.value = [];
  }
}, { deep: true });

// Remonte le champ d'ajout après chaque ajout (il redevient vide).
const addKey = ref(0);

// Flèches ▲▼ seulement si l'ordre a un sens ET est enregistré : `widgetParams.orderColumn` nomme la
// colonne de la table d'association qui le porte (pendant côté modèle : `"ordered_by"` dans le
// dict `info` de la relation, voir architecture.md). Sans elle, réordonner ne ferait que changer
// l'ordre d'affichage local — trompeur (ex: les cours d'un groupe, les MEF d'une classe).
// Écran (feuille de menu, ex. "subjects_constraints_tab") qui gère les enregistrements listés : une
// ligne cliquée l'ouvre sur cet enregistrement — pour une liste en consultation dont l'édition se
// fait ailleurs. Sans effet si l'écran n'est pas accessible à l'utilisateur.
const openScreenId = computed<string | undefined>(() => props.widgetParams?.openScreen);

async function openRecords(ids: any[]) {
  if (!openScreenId.value) return;
  const screen = screenById(await loadScreens(), openScreenId.value);
  if (screen) getAppHost().navigate(screenUrl(screen, { ids }));
}

const isOrderable = computed(() => !!props.widgetParams?.orderColumn && !props.disabled);

const columns = computed(() => {
  return props.widgetParams?.columns || [{ key: 'label', label: $gettext('Élément') }];
});

// --- Mode association : la relation pointe vers un objet de liaison "possédé" (ex: MefDivision)
// qu'il faut créer/supprimer directement, plutôt que rattacher/détacher une ligne déjà existante.
const isAssociationMode = computed(() => !!props.widgetParams?.pickResource);

// Options du sélecteur "pick" (ex: la liste des Mef) — chargées séparément de field.options
// (qui référence les lignes de la relation elle-même, ex: mef_divisions, pas les Mef).
const pickOptions = ref<any[]>([]);

// Données fraîchement créées/éditées, en attendant que le cache global (fkOptionsCache /
// field.options, peuplé une seule fois au montage du formulaire) soit rechargé.
const localRowData = ref<Record<number, any>>({});

async function loadPickOptions() {
  if (!isAssociationMode.value) return;
  const resourceName = props.widgetParams.pickResource;
  const schoolId = props.parentRecord?.school_id;
  const res = await fetchAllGenericItems(resourceName, schoolId);
  pickOptions.value = res.items;
}

// fkOptionsCache (injecté) n'est peuplé qu'à partir du schéma du formulaire ACTIF (ex: "mefs"),
// jamais de celui de la ressource cible du widget (ex: "mef_services") — donc les colonnes qui
// résolvent une autre ressource (ex: discipline_id -> disciplines) doivent charger leurs propres
// options, sur le même principe que pickOptions.
const columnOptionsCache = ref<Record<string, any[]>>({});

async function loadColumnResourceOptions() {
  const resourceNames = new Set<string>(
    (props.widgetParams?.columns || [])
      .map((c: any) => c.resource)
      .filter((r: string | undefined) => !!r)
  );
  await Promise.all(Array.from(resourceNames).map(async (resourceName) => {
    const res = await fetchAllGenericItems(resourceName);
    columnOptionsCache.value = { ...columnOptionsCache.value, [resourceName]: res.items };
  }));
}

watch(() => [props.widgetParams?.pickResource, props.parentRecord?.school_id], loadPickOptions, { immediate: true });
watch(() => props.widgetParams?.columns, loadColumnResourceOptions, { immediate: true });

function getRowData(id: any): any {
  if (localRowData.value[id]) return localRowData.value[id];
  const options = props.field?.options || [];
  const opt = options.find((o: any) => o.value === id);
  return opt?.rawData || {};
}

const availableOptions = computed(() => {
  const options = props.field?.options || [];
  return options.filter((o: any) => !localModel.value.includes(o.value));
});

const availablePickOptions = computed(() => {
  if (!isAssociationMode.value) return [];
  const pickField = props.widgetParams.pickField || 'id';
  const usedValues = new Set(localModel.value.map(id => getRowData(id)[pickField]));
  return pickOptions.value
    .filter((o: any) => !usedValues.has(o.id))
    .map((o: any) => ({ value: o.id, label: o.display_name || o.name || `#${o.id}` }));
});

function getCellValue(id: any, col: any): string {
  const raw = getRowData(id);

  if (col.key === 'label') {
    const options = props.field?.options || [];
    const opt = options.find((o: any) => o.value === id);
    return opt?.label || String(id);
  }

  const val = raw[col.key];
  // `emptyText` (colonne) : ce qu'une valeur vide veut dire, quand ce n'est pas « rien » (ex. une
  // contrainte sans classe désignée s'applique à toutes les classes : « Toutes »).
  if (val === undefined || val === null || (Array.isArray(val) && val.length === 0)) return col.emptyText || '';

  // En mode association, le champ "pick" (ex: mef_id) se résout via les pickOptions déjà chargées.
  if (isAssociationMode.value && col.key === props.widgetParams.pickField) {
    const found = pickOptions.value.find((o: any) => o.id === val);
    return found ? (found.display_name || found.name || String(val)) : String(val);
  }

  let resourceName = col.resource;
  // Définition de la colonne dans le schéma publié du modèle cible (relation, liste de choix…).
  let propConfig: any = null;

  if (props.field?.resource && openApiSpec.value?.components?.schemas) {
    const targetSchemaName = `${props.field.resource}_CreatePayload`;
    const targetSchema = openApiSpec.value.components.schemas[targetSchemaName];
    propConfig = targetSchema?.properties?.[col.key] ?? null;
  }

  if (!resourceName && propConfig) {
    resourceName = propConfig.resource;
    if (!resourceName && propConfig.anyOf) {
      const opt = propConfig.anyOf.find((o: any) => o.resource);
      if (opt) resourceName = opt.resource;
    }
  }

  if (resourceName) {
    const localItems = columnOptionsCache.value[resourceName];
    if (localItems) {
      const resolveLabel = (vId: any) => {
        const found = localItems.find((item: any) => item.id === vId);
        return found ? (found.display_name || found.name || String(vId)) : String(vId);
      };
      return Array.isArray(val) ? val.map(resolveLabel).join(', ') : resolveLabel(val);
    }

    const cache = fkOptionsCache.value[resourceName];
    if (cache && cache.items) {
      if (Array.isArray(val)) {
        return val.map((vId: any) => {
          const found = cache.items.find((item: any) => item.value === vId);
          return found ? found.label : String(vId);
        }).join(', ');
      } else {
        const found = cache.items.find((item: any) => item.value === val);
        return found ? found.label : String(val);
      }
    }
  }

  // Champ à liste de choix (`options` du schéma, ex. le type d'une contrainte) : son libellé, pas
  // sa valeur technique.
  const choices: any[] | undefined = propConfig?.options;
  if (Array.isArray(choices) && choices.length) {
    const choiceLabel = (choice: any) => choices.find((option: any) => option.value === choice)?.label ?? String(choice);
    return Array.isArray(val) ? val.map(choiceLabel).join(', ') : choiceLabel(val);
  }

  if (Array.isArray(val)) {
    return val.join(', ');
  }

  if (typeof val === 'boolean') return val ? $gettext('Oui') : $gettext('Non');

  return String(val);
}

/** Libellé d'une ligne, pour nommer ses boutons et annoncer ses déplacements. */
function rowLabel(id: any): string {
  const first = columns.value[0];
  return first ? getCellValue(id, first) || String(id) : String(id);
}

// --- Réordonnancement (poignées) ---
const announcement = ref('');
const grabbedIndex = ref<number | null>(null);
let orderBeforeGrab: any[] | null = null;

function moveItem(from: number, to: number): void {
  if (from === to || to < 0 || to >= localModel.value.length) return;
  const next = [...localModel.value];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  localModel.value = next;
}

function announcePosition(index: number) {
  announcement.value = $gettext('%{name}, position %{position} sur %{total}', {
    name: rowLabel(localModel.value[index]),
    position: String(index + 1),
    total: String(localModel.value.length),
  });
}

const rootRef = ref<HTMLElement | null>(null);

async function focusHandle(index: number) {
  await nextTick();
  rootRef.value?.querySelectorAll<HTMLButtonElement>('.drag-handle')[index]?.focus();
}

function cancelGrab() {
  if (orderBeforeGrab) localModel.value = orderBeforeGrab;
  orderBeforeGrab = null;
  grabbedIndex.value = null;
  announcement.value = $gettext('Déplacement annulé.');
}

function onHandleKeydown(event: KeyboardEvent, index: number) {
  if (event.key === ' ' || event.key === 'Enter') {
    event.preventDefault();
    if (grabbedIndex.value === null) {
      grabbedIndex.value = index;
      orderBeforeGrab = [...localModel.value];
      announcement.value = $gettext('%{name} saisi, position %{position} sur %{total}. Flèches pour déplacer, Espace pour poser, Échap pour annuler.', {
        name: rowLabel(localModel.value[index]),
        position: String(index + 1),
        total: String(localModel.value.length),
      });
    } else {
      const placed = grabbedIndex.value;
      grabbedIndex.value = null;
      orderBeforeGrab = null;
      emit('update:modelValue', localModel.value);
      announcement.value = $gettext('%{name} posé, position %{position} sur %{total}.', {
        name: rowLabel(localModel.value[placed]),
        position: String(placed + 1),
        total: String(localModel.value.length),
      });
    }
  } else if (grabbedIndex.value !== null && (event.key === 'ArrowUp' || event.key === 'ArrowDown')) {
    event.preventDefault();
    const target = grabbedIndex.value + (event.key === 'ArrowUp' ? -1 : 1);
    if (target < 0 || target >= localModel.value.length) return;
    moveItem(grabbedIndex.value, target);
    grabbedIndex.value = target;
    announcePosition(target);
    focusHandle(target);
  } else if (event.key === 'Escape' && grabbedIndex.value !== null) {
    // Échap ne doit pas fermer la fenêtre qui contient la fiche.
    event.preventDefault();
    event.stopPropagation();
    const index0 = orderBeforeGrab?.indexOf(localModel.value[grabbedIndex.value]) ?? 0;
    cancelGrab();
    focusHandle(index0);
  }
}

// Glisser-déposer à la souris, depuis la poignée.
const dragIndex = ref<number | null>(null);
const dropIndex = ref<number | null>(null);

function onDragStart(event: DragEvent, index: number) {
  dragIndex.value = index;
  event.dataTransfer?.setData('text/plain', String(index));
  if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move';
}

function onDragOver(index: number) {
  if (dragIndex.value !== null) dropIndex.value = index;
}

function onDrop(index: number) {
  if (dragIndex.value === null) return;
  moveItem(dragIndex.value, index);
  emit('update:modelValue', localModel.value);
  announcePosition(index);
  onDragEnd();
}

function onDragEnd() {
  dragIndex.value = null;
  dropIndex.value = null;
}

// Le widget écrit directement sur props.field.resource (ex: "mef_services") en dehors du cycle
// enregistrer/soumettre du formulaire parent. Ce resource n'est donc jamais invalidé par le submit
// du formulaire (qui n'invalide que sa propre ressource, ex: "mefs") — sans ce signal, le cache
// d'options FK (fkOptionsCache / TanStack Query) reste périmé pour quiconque le consulte ensuite.
function notifyResourceMutated() {
  window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: props.field.resource } }));
}

// Retrait annulable (§ 3.3) : la notification propose « Annuler », qui remet la ligne à sa place.
// En mode association, la ligne de liaison est supprimée au serveur ; l'annulation la recrée avec
// les mêmes valeurs (enregistrement choisi et colonnes éditables).
async function removeItem(index: number) {
  if (props.disabled) return;
  const id = localModel.value[index];
  const label = rowLabel(id);
  const rowData = { ...getRowData(id) };

  if (isAssociationMode.value) {
    try {
      await deleteGenericItem(props.field.resource, id);
      notifyResourceMutated();
    } catch (err: any) {
      notificationStore.showNotification('error', err.message || $gettext('Échec de la suppression.'));
      return;
    }
  }

  const newArr = [...localModel.value];
  newArr.splice(index, 1);
  localModel.value = newArr;
  emit('update:modelValue', localModel.value);

  notificationStore.showNotification('info', $gettext('« %{name} » retiré.', { name: label }), {
    action: { label: $gettext('Annuler'), handler: () => { void undoRemove(id, index, rowData); } },
  });
}

async function undoRemove(id: any, index: number, rowData: Record<string, any>) {
  let restoredId = id;
  if (isAssociationMode.value) {
    const payload: Record<string, any> = {
      [props.widgetParams.parentField]: props.parentRecord?.id,
      [props.widgetParams.pickField]: rowData[props.widgetParams.pickField],
    };
    for (const col of columns.value) {
      if (col.editable && rowData[col.key] !== undefined) payload[col.key] = rowData[col.key];
    }
    try {
      const created = await createGenericItem(props.field.resource, payload);
      notifyResourceMutated();
      localRowData.value = { ...localRowData.value, [created.id]: created };
      restoredId = created.id;
    } catch (err: any) {
      notificationStore.showNotification('error', err.message || $gettext("Échec de l'enregistrement."));
      return;
    }
  }
  const next = [...localModel.value];
  next.splice(Math.min(index, next.length), 0, restoredId);
  localModel.value = next;
  emit('update:modelValue', localModel.value);
}

// Ressource proposée à l'ajout : la relation elle-même, ou en mode association la ressource
// « choisie » (pickResource, ex. les MEF), avec les options du widget (création, masquage…).
const addRelation = computed(() => ({
  resource: isAssociationMode.value ? props.widgetParams.pickResource : props.field?.resource,
  params: props.widgetParams,
  label: props.field?.label,
}));

async function addItems(values: any[]) {
  addKey.value++;
  const toAdd = values.filter((v) => v !== null && v !== undefined);
  if (props.disabled || !toAdd.length) return;

  if (isAssociationMode.value) {
    if (!props.parentRecord?.id) return;
    const parentField = props.widgetParams.parentField;
    const pickField = props.widgetParams.pickField;
    const createdIds: any[] = [];
    for (const value of toAdd) {
      try {
        const created = await createGenericItem(props.field.resource, {
          [parentField]: props.parentRecord.id,
          [pickField]: value,
        });
        localRowData.value = { ...localRowData.value, [created.id]: created };
        createdIds.push(created.id);
      } catch (err: any) {
        notificationStore.showNotification('error', err.message || $gettext('Échec de l\'ajout.'));
      }
    }
    if (createdIds.length) notifyResourceMutated();
    localModel.value = [...localModel.value, ...createdIds];
    emit('update:modelValue', localModel.value);
    return;
  }

  const existing = new Set(localModel.value.map(String));
  localModel.value = [...localModel.value, ...toAdd.filter((v) => !existing.has(String(v)))];
  emit('update:modelValue', localModel.value);
}

// Brouillon de saisie en cours, indexé par "id-colKey" : tant qu'une case est en cours d'édition,
// le binding :value la lit ici plutôt que via getCellValue(), pour ne jamais se faire écraser par
// un re-render externe (ex: l'appel /onchange débounce de GenericForm, déclenché par la saisie
// d'un AUTRE champ du formulaire) survenant avant le blur — sans quoi Vue réinitialiserait le champ
// à son ancienne valeur pendant que l'utilisateur tape encore, et le blur/@change enverrait alors
// cette ancienne valeur au lieu de la saisie réelle.
const draftValues = ref<Record<string, string>>({});

function onCellInput(id: number, col: any, event: Event) {
  draftValues.value = { ...draftValues.value, [id + '-' + col.key]: (event.target as HTMLInputElement).value };
}

// Définition publiée d'une colonne (schéma de création du modèle des lignes) : son type de saisie.
function columnSchema(col: any): any {
  if (!props.field?.resource) return null;
  return openApiSpec.value?.components?.schemas?.[`${props.field.resource}_CreatePayload`]?.properties?.[col.key] ?? null;
}

// Type de la cellule modifiable d'une colonne qui n'est pas une relation : date, liste de choix
// (énumération), case à cocher, texte ou nombre — d'après le schéma publié du modèle des lignes.
// Toutes ces colonnes étaient jusqu'ici des champs numériques (les dates des projets
// d'accompagnement ou des parties de classe d'un élève s'y affichaient vides).
function columnKind(col: any): 'date' | 'select' | 'boolean' | 'text' | 'number' {
  const prop = columnSchema(col);
  if (!prop) return 'number';
  const variants = [prop, ...(prop.anyOf || [])];
  if (variants.some((v: any) => v.ui_type === 'date' || v.format === 'date')) return 'date';
  if (Array.isArray(prop.options) && prop.options.length) return 'select';
  if (variants.some((v: any) => v.ui_type === 'boolean' || v.type === 'boolean')) return 'boolean';
  if (variants.some((v: any) => v.type === 'string')) return 'text';
  return 'number';
}

function cellValue(col: any, target: HTMLInputElement): any {
  switch (columnKind(col)) {
    case 'boolean': return target.checked;
    case 'date':
    case 'text':
    case 'select': return target.value === '' ? null : target.value;
    default: return Number(target.value) || 0;
  }
}

async function onCellEdit(id: number, col: any, event: Event) {
  const value = cellValue(col, event.target as HTMLInputElement);
  try {
    const updated = await updateGenericItem(props.field.resource, id, { [col.key]: value });
    notifyResourceMutated();
    localRowData.value = { ...localRowData.value, [id]: updated };
  } catch (err: any) {
    notificationStore.showNotification('error', err.message || $gettext('Échec de l\'enregistrement.'));
  }
  // Dans les deux cas, la saisie en brouillon n'a plus lieu d'être affichée : succès -> getCellValue
  // reflète déjà la nouvelle valeur ; échec -> on revient à la valeur serveur (rejeter la saisie).
  const { [id + '-' + col.key]: _discard, ...rest } = draftValues.value;
  draftValues.value = rest;
}

// Une colonne est un many2one éditable si elle référence une ressource (col.resource, ex:
// discipline_id -> disciplines) ou si c'est le champ "pick" lui-même (ex: subject_id).
function isFkColumn(col: any): boolean {
  return !!col.resource || (isAssociationMode.value && col.key === props.widgetParams.pickField);
}

function fkColumnOptions(col: any): { value: any; label: string }[] {
  const isPickField = isAssociationMode.value && col.key === props.widgetParams.pickField;
  const items = isPickField ? pickOptions.value : (columnOptionsCache.value[col.resource] || []);
  return items.map((o: any) => ({ value: o.id, label: o.display_name || o.name || `#${o.id}` }));
}

async function onFkCellEdit(id: number, col: any, value: any) {
  try {
    const updated = await updateGenericItem(props.field.resource, id, { [col.key]: value });
    notifyResourceMutated();
    localRowData.value = { ...localRowData.value, [id]: updated };
  } catch (err: any) {
    notificationStore.showNotification('error', err.message || $gettext('Échec de l\'enregistrement.'));
  }
}
</script>

<style scoped>
.m2m-row-link {
  cursor: pointer;
}

.m2m-row-link:hover {
  background-color: var(--color-bg-subtle);
}

.m2m-open-screen {
  align-self: flex-start;
  margin-top: 6px;
  background: none;
  border: none;
  padding: 2px 0;
  color: var(--color-accent);
  font-size: var(--text-sm);
  font-weight: 600;
  cursor: pointer;
}

.m2m-open-screen:hover {
  text-decoration: underline;
}

.m2m-ordered-list-container {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

/* Une seule bordure : celle du tableau (auparavant une boîte bordée dans une boîte). */
.m2m-table {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  border-collapse: separate;
  border-spacing: 0;
  overflow: hidden;
}

.m2m-row-open {
  background: none;
  border: none;
  padding: 0;
  font: inherit;
  color: var(--color-accent);
  cursor: pointer;
  text-align: left;
}
.m2m-row-open:hover {
  text-decoration: underline;
}

.drag-handle {
  background: none;
  border: none;
  color: var(--color-text-muted);
  cursor: grab;
  border-radius: var(--radius-control);
  --icon-size: 16px;
  display: inline-grid;
  place-items: center;
  min-width: var(--target-min);
  min-height: var(--target-min);
  padding: 0;
}
.drag-handle:hover,
.drag-handle[aria-pressed='true'] {
  color: var(--color-accent);
  background: var(--color-accent-subtle);
}
tr.is-grabbed td {
  background: var(--color-accent-subtle);
}
tr.is-drop-target td {
  box-shadow: inset 0 2px 0 var(--color-accent);
}

.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}

.m2m-table {
  width: 100%;
  font-size: var(--text-sm);
}

.m2m-table th {
  text-align: left;
  padding: 8px;
  background: var(--color-bg-subtle);
  border-bottom: 1px solid var(--color-border);
  color: var(--color-text-secondary);
  font-weight: 600;
}

.m2m-table td {
  padding: 6px 8px;
  border-bottom: 1px solid var(--color-border);
  vertical-align: middle;
}

.m2m-table tr:last-child td {
  border-bottom: none;
}

.order-col {
  width: 50px;
  text-align: center;
}

.actions-col {
  width: 40px;
  text-align: right;
}

.cell-input {
  width: 90px;
  padding: 2px 6px;
  font-size: var(--text-sm);
}

.cell-select {
  min-width: 150px;
}

.delete-btn {
  background: none;
  border: none;
  color: var(--color-text-muted);
  border-radius: var(--radius-control);
  cursor: pointer;
}

.delete-btn:hover {
  background: var(--color-danger-bg);
  color: var(--color-danger);
}

.empty-state {
  text-align: center;
  color: var(--color-text-muted);
  font-style: italic;
  padding: 16px !important;
}

.add-container {
  display: flex;
  gap: 8px;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.delete-btn { --icon-size: 14px; display: inline-grid; place-items: center; min-width: var(--target-min); min-height: var(--target-min); padding: 0; }
</style>
