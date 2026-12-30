<template>
  <!-- Widget « many2many » : le many2many en liste (audit § 3.1 et 3.3, architecture.md § 31.E) :
       une ligne par valeur, colonnes facultatives, poignée de réordonnancement quand une colonne
       porte `widget: "handle"` (l'ordre est enregistré dans la table d'association), ajout par
       l'autocomplétion commune. -->
  <div ref="rootRef" class="m2m-ordered-list-container" role="group" :aria-labelledby="labelId" :aria-describedby="describedBy">
    <table class="m2m-table">
      <thead>
        <tr>
          <th v-if="isOrderable" class="order-col"><span class="visually-hidden">{{ $gettext('Ordre') }}</span></th>
          <th v-for="col in columns" :key="col.key">{{ col.label }}</th>
          <th v-if="canRemove" class="actions-col"><span class="visually-hidden">{{ $gettext('Actions') }}</span></th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="(id, index) in localModel"
          :key="id + '-' + index"
          :class="[rowDecorationClasses(widgetParams?.decorations, { model: getRowData(id), parent: parentRecord }), { 'm2m-row-link': !!openScreenId, 'is-grabbed': grabbedIndex === index, 'is-drop-target': dropIndex === index && dragIndex !== index }]"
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
              @blur="onHandleBlur(index)"
              @dragstart="onDragStart($event, index)"
              @dragend="onDragEnd"
            ><BaseIcon name="grip-vertical" /></button>
          </td>
          <td v-for="(col, colIndex) in columns" :key="col.key">
            <!-- Première colonne d'une liste qui ouvre son écran : un vrai lien, atteignable au clavier. -->
            <button
              v-if="openScreenId && colIndex === 0"
              type="button"
              class="m2m-row-open"
              @click.stop="openRecords([id])"
            >{{ getCellValue(id, col) }}</button>
            <template v-else>{{ getCellValue(id, col) }}</template>
          </td>
          <td v-if="canRemove" class="actions-col">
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
          <td :colspan="columns.length + (isOrderable ? 1 : 0) + (canRemove ? 1 : 0)" class="empty-state">{{ $gettext('Aucun élément sélectionné.') }}</td>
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
    <div class="add-container" v-if="canAdd">
      <SearchableSelect
        :key="addKey"
        :modelValue="null"
        :options="availableOptions"
        :relation="addRelation"
        searchMoreMultiple
        :nullable="false"
        :placeholder="widgetParams?.createText || $gettext('Ajouter un élément…')"
        :ariaLabel="$gettext('Élément à ajouter')"
        @update:modelValue="(val) => addItems([val])"
        @select-many="addItems"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import BaseIcon from '../BaseIcon.vue';
import { ref, computed, watch, inject } from 'vue';
import { useRowReorder } from '../../composables/useRowReorder';
import { relationColumns, handleColumn } from '../../utils/relationColumns';
import { contextDefaults, evalFlag, evaluateCondition, filterOptionsByDomain, resolveDomain, rowDecorationClasses } from '../../utils/fieldExpressions';
import { fetchAllGenericItems } from '../../services/api';
import { loadScreens, screenById, screenUrl } from '../../services/screens';
import { getAppHost } from '../../modules/registry';
import SearchableSelect from '../SearchableSelect.vue';
import { useNotificationStore } from '../../stores/notifications';
import { $gettext } from '../../i18n';
import { relationNameOf } from '../../utils/relationNames';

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

// Écran (feuille de menu, ex. "subjects_constraints_tab") qui gère les enregistrements listés : une
// ligne cliquée l'ouvre sur cet enregistrement — pour une liste en consultation dont l'édition se
// fait ailleurs. Sans effet si l'écran n'est pas accessible à l'utilisateur.
const openScreenId = computed<string | undefined>(() => props.widgetParams?.openScreen);

async function openRecords(ids: any[]) {
  if (!openScreenId.value) return;
  const screen = screenById(await loadScreens(), openScreenId.value);
  if (screen) getAppHost().navigate(screenUrl(screen, { ids }));
}

// Poignée seulement si l'ordre a un sens ET est enregistré : une colonne `widget: "handle"` nomme
// la colonne de la table d'association qui le porte (pendant côté modèle : `"ordered_by"` dans le
// dict `info` de la relation, voir architecture.md). Sans elle, réordonner ne ferait que changer
// l'ordre d'affichage local — trompeur (ex: les cours d'un groupe). `invisibleExpr` (domaine sur
// la fiche) la masque quand l'ordre ne compte pas : les cours d'une contrainte ne sont
// ordonnés que pour « Imposer un ordre ».
const handle = computed(() => handleColumn(props.widgetParams));
const isOrderable = computed(() => {
  if (!handle.value || props.disabled) return false;
  return !evaluateCondition(handle.value.invisibleExpr, { model: props.parentRecord || {} });
});

const columns = computed(() => {
  const declared = relationColumns(props.widgetParams).filter((column: any) => column.widget !== 'handle');
  return declared.length ? declared : [{ key: 'label', label: $gettext('Élément') }];
});

// fkOptionsCache (injecté) n'est peuplé qu'à partir du schéma du formulaire ACTIF, jamais de celui
// de la ressource cible du widget — donc les colonnes qui résolvent une autre ressource (ex:
// division_ids -> divisions) chargent leurs propres options.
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

watch(() => props.widgetParams?.columns, loadColumnResourceOptions, { immediate: true });

function getRowData(id: any): any {
  const options = props.field?.options || [];
  const opt = options.find((o: any) => o.value === id);
  return opt?.rawData || {};
}

// Options de sous-liste d'Odoo (utils/fieldExpressions.ts) : `domain` limite les choix proposés à
// l'ajout, `context` préremplit une création, `create` / `delete` (booléen ou expression sur la
// fiche, `model`) retirent l'ajout ou le retrait, `createText` remplace le texte du champ d'ajout,
// `decorations` colore les lignes (`model` : l'enregistrement lié, `parent` : la fiche).
const scope = computed(() => ({ model: props.parentRecord }));
const domain = computed(() => resolveDomain(props.widgetParams?.domain ?? props.field?.domain, scope.value));
const canAdd = computed(() => !props.disabled && evalFlag(props.widgetParams?.create, scope.value, true));
const canRemove = computed(() => !props.disabled && evalFlag(props.widgetParams?.delete, scope.value, true));

const availableOptions = computed(() => {
  const options: any[] = filterOptionsByDomain<any>(props.field?.options || [], domain.value);
  return options.filter((o: any) => !localModel.value.includes(o.value));
});

function getCellValue(id: any, col: any): string {
  const raw = getRowData(id);

  if (col.key === 'label') {
    const options = props.field?.options || [];
    const opt = options.find((o: any) => o.value === id);
    // Hors des options : le nom lu dans la fiche (`relation_names`, utils/relationNames.ts).
    return opt?.label || relationNameOf(props.parentRecord, props.field?.key, id) || String(id);
  }

  const val = raw[col.key];
  // `emptyText` (colonne) : ce qu'une valeur vide veut dire, quand ce n'est pas « rien » (ex. une
  // contrainte sans classe désignée s'applique à toutes les classes : « Toutes »).
  if (val === undefined || val === null || (Array.isArray(val) && val.length === 0)) return col.emptyText || '';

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

// --- Réordonnancement (poignées, composables/useRowReorder.ts) ---
const rootRef = ref<HTMLElement | null>(null);
const {
  announcement, grabbedIndex, dragIndex, dropIndex,
  onHandleKeydown, onHandleBlur, onDragStart, onDragOver, onDrop, onDragEnd,
} = useRowReorder({
  items: localModel,
  labelOf: rowLabel,
  commit: (ids) => emit('update:modelValue', ids),
  root: rootRef,
});

// Retrait annulable (§ 3.3) : la notification propose « Annuler », qui remet la ligne à sa place.
function removeItem(index: number) {
  if (!canRemove.value) return;
  const id = localModel.value[index];
  const label = rowLabel(id);

  const newArr = [...localModel.value];
  newArr.splice(index, 1);
  localModel.value = newArr;
  emit('update:modelValue', localModel.value);

  notificationStore.showNotification('info', $gettext('« %{name} » retiré.', { name: label }), {
    action: { label: $gettext('Annuler'), handler: () => undoRemove(id, index) },
  });
}

function undoRemove(id: any, index: number) {
  const next = [...localModel.value];
  next.splice(Math.min(index, next.length), 0, id);
  localModel.value = next;
  emit('update:modelValue', localModel.value);
}

// Ressource proposée à l'ajout : la relation elle-même, avec les options du widget (création,
// masquage…).
const addRelation = computed(() => ({
  resource: props.field?.resource,
  params: props.widgetParams,
  label: props.field?.label,
  defaults: contextDefaults(props.widgetParams?.context ?? props.field?.context, scope.value),
  ...(domain.value ? { allowedIds: filterOptionsByDomain(props.field?.options || [], domain.value).map((o: any) => o.value) } : {}),
}));

function addItems(values: any[]) {
  addKey.value++;
  const toAdd = values.filter((v) => v !== null && v !== undefined);
  if (props.disabled || !toAdd.length) return;

  const existing = new Set(localModel.value.map(String));
  localModel.value = [...localModel.value, ...toAdd.filter((v) => !existing.has(String(v)))];
  emit('update:modelValue', localModel.value);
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
