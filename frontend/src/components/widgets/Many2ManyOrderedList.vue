<template>
  <div class="m2m-ordered-list-container" role="group" :aria-labelledby="labelId" :aria-describedby="describedBy">
    <table class="m2m-table">
      <thead>
        <tr>
          <th v-if="isOrderable" class="order-col"></th>
          <th v-for="col in columns" :key="col.key">{{ col.label }}</th>
          <th v-if="!disabled" class="actions-col"></th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="(id, index) in localModel"
          :key="id + '-' + index"
          :class="{ 'm2m-row-link': !!openScreenId }"
          :title="openScreenId ? $gettext('Ouvrir dans son écran') : undefined"
          @click="openScreenId && openRecords([id])"
        >
          <td v-if="isOrderable" class="order-col">
            <button class="order-btn" @click.prevent="moveUp(index)" :disabled="index === 0" :title="$gettext('Monter')" :aria-label="$gettext('Monter')"><BaseIcon name="chevron-up" /></button>
            <button class="order-btn" @click.prevent="moveDown(index)" :disabled="index === localModel.length - 1" :title="$gettext('Descendre')" :aria-label="$gettext('Descendre')"><BaseIcon name="chevron-down" /></button>
          </td>
          <td v-for="col in columns" :key="col.key">
            <SearchableSelect
              v-if="col.editable && isAssociationMode && isFkColumn(col)"
              class="cell-select"
              :modelValue="getRowData(id)[col.key] ?? null"
              :options="fkColumnOptions(col)"
              :disabled="disabled"
              @update:modelValue="(val) => onFkCellEdit(id, col, val)"
            />
            <input
              v-else-if="col.editable && isAssociationMode"
              type="number"
              class="form-input cell-input"
              :aria-label="col.label"
              :disabled="disabled"
              :value="draftValues[id + '-' + col.key] ?? getCellValue(id, col)"
              @input="onCellInput(id, col, $event)"
              @change="onCellEdit(id, col, $event)"
            />
            <template v-else>{{ getCellValue(id, col) }}</template>
          </td>
          <td v-if="!disabled" class="actions-col">
            <button class="delete-btn" @click.prevent="removeItem(index)" :title="$gettext('Retirer')" :aria-label="$gettext('Retirer')"><BaseIcon name="x" /></button>
          </td>
        </tr>
        <tr v-if="localModel.length === 0">
          <td :colspan="columns.length + (isOrderable ? 1 : 0) + (disabled ? 0 : 1)" class="empty-state">{{ $gettext('Aucun élément sélectionné.') }}</td>
        </tr>
      </tbody>
    </table>

    <!-- widgetParams.openScreen : une ligne ouvre l'écran qui gère ces enregistrements sur
         elle-même (ex. « Contraintes 2 à 2 » depuis la fiche d'une matière) ; ce lien ouvre
         l'écran tel quel, sans sélection. -->
    <button
      v-if="openScreenId"
      type="button"
      class="m2m-open-screen"
      @click.prevent="openRecords([])"
    >{{ $gettext('Ouvrir dans son écran') }} <BaseIcon name="arrow-right" /></button>

    <div class="add-container" v-if="!disabled">
      <select v-model="selectedToAdd" class="add-select form-select" :aria-label="$gettext('Élément à ajouter')">
        <option :value="null" disabled>{{ $gettext('-- Ajouter un élément --') }}</option>
        <option v-for="opt in (isAssociationMode ? availablePickOptions : availableOptions)" :key="opt.value" :value="opt.value">
          {{ opt.label }}
        </option>
      </select>
      <button class="add-btn" @click.prevent="addItem" :disabled="!selectedToAdd">{{ $gettext('Ajouter') }}</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import BaseIcon from '../BaseIcon.vue';
import { ref, computed, watch, inject } from 'vue';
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

const selectedToAdd = ref<any>(null);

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

  if (!resourceName && props.field?.resource && openApiSpec.value?.components?.schemas) {
    const targetSchemaName = `${props.field.resource}_CreatePayload`;
    const targetSchema = openApiSpec.value.components.schemas[targetSchemaName];
    if (targetSchema && targetSchema.properties && targetSchema.properties[col.key]) {
      const propConfig = targetSchema.properties[col.key];
      resourceName = propConfig.resource;

      if (!resourceName && propConfig.anyOf) {
        const opt = propConfig.anyOf.find((o: any) => o.resource);
        if (opt) resourceName = opt.resource;
      }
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

  if (Array.isArray(val)) {
    return val.join(', ');
  }

  if (typeof val === 'boolean') return val ? $gettext('Oui') : $gettext('Non');

  return String(val);
}

function moveUp(index: number) {
  if (!isOrderable.value || index <= 0) return;
  const newArr = [...localModel.value];
  const temp = newArr[index];
  newArr[index] = newArr[index - 1];
  newArr[index - 1] = temp;
  localModel.value = newArr;
  emit('update:modelValue', localModel.value);
}

function moveDown(index: number) {
  if (!isOrderable.value || index >= localModel.value.length - 1) return;
  const newArr = [...localModel.value];
  const temp = newArr[index];
  newArr[index] = newArr[index + 1];
  newArr[index + 1] = temp;
  localModel.value = newArr;
  emit('update:modelValue', localModel.value);
}

// Le widget écrit directement sur props.field.resource (ex: "mef_services") en dehors du cycle
// enregistrer/soumettre du formulaire parent. Ce resource n'est donc jamais invalidé par le submit
// du formulaire (qui n'invalide que sa propre ressource, ex: "mefs") — sans ce signal, le cache
// d'options FK (fkOptionsCache / TanStack Query) reste périmé pour quiconque le consulte ensuite.
function notifyResourceMutated() {
  window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: props.field.resource } }));
}

async function removeItem(index: number) {
  if (props.disabled) return;
  const id = localModel.value[index];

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
}

async function addItem() {
  if (props.disabled || !selectedToAdd.value) return;

  if (isAssociationMode.value) {
    if (!props.parentRecord?.id) return;
    const parentField = props.widgetParams.parentField;
    const pickField = props.widgetParams.pickField;
    let created;
    try {
      created = await createGenericItem(props.field.resource, {
        [parentField]: props.parentRecord.id,
        [pickField]: selectedToAdd.value
      });
    } catch (err: any) {
      notificationStore.showNotification('error', err.message || $gettext('Échec de l\'ajout.'));
      return;
    }
    notifyResourceMutated();
    localRowData.value = { ...localRowData.value, [created.id]: created };
    localModel.value = [...localModel.value, created.id];
    emit('update:modelValue', localModel.value);
    selectedToAdd.value = null;
    return;
  }

  const newArr = [...localModel.value, selectedToAdd.value];
  localModel.value = newArr;
  emit('update:modelValue', localModel.value);
  selectedToAdd.value = null;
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

async function onCellEdit(id: number, col: any, event: Event) {
  const value = Number((event.target as HTMLInputElement).value) || 0;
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
  background: var(--color-bg-muted);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  padding: 12px;
}

.m2m-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
}

.m2m-table th {
  text-align: left;
  padding: 8px;
  border-bottom: 2px solid var(--color-border);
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

.order-btn {
  background: none;
  border: none;
  color: var(--color-text-secondary);
  cursor: pointer;
  padding: 2px 4px;
  font-size: var(--text-xs);
}

.order-btn:hover:not(:disabled) {
  color: var(--color-accent);
}

.order-btn:disabled {
  opacity: 0.2;
  cursor: default;
}

.delete-btn {
  background: var(--color-danger-bg);
  border: 1px solid var(--color-danger-border);
  color: var(--color-danger);
  border-radius: var(--radius-control);
  cursor: pointer;
  padding: 2px 6px;
  font-size: var(--text-xs);
  font-weight: bold;
}

.delete-btn:hover {
  background: var(--color-danger-bg);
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
  margin-top: 4px;
}

.add-select {
  flex: 1;
}

.add-btn {
  padding: 0 16px;
  background-color: var(--color-accent);
  color: var(--color-text-on-accent);
  border: none;
  border-radius: var(--radius-control);
  cursor: pointer;
  font-weight: 500;
  font-size: var(--text-sm);
}

.add-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.order-btn, .delete-btn { --icon-size: 14px; display: inline-grid; place-items: center; min-width: var(--target-min); min-height: var(--target-min); padding: 0; }
</style>
