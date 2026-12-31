<!--
  Export avec choix des colonnes (menu « Importer / Exporter » de GenericList.vue, voir architecture.md § 29.K) :
  arbre des champs exportables, relations dépliables (chemins `classe/établissement/nom`, chargés à la
  demande), colonnes choisies et ordonnées, format, export compatible import, modèles d'export
  enregistrés (ressource générique `export_templates`, privés ou partagés).

  Seul composant propre au chantier : un téléchargement de fichier et un arbre chargé au fil des
  dépliages ne rentrent pas dans l'assistant générique (GenericWizard.vue ne sait que renvoyer du JSON
  d'étape en étape). L'export simple (colonnes visibles) et l'import, eux, n'ont pas de composant.
-->
<template>
  <BaseModal :model-value="true" :title="$gettext('Exporter : choisir les colonnes')" maxWidth="1000px" @update:model-value="emit('close')">
    <div class="export-dialog">
      <div class="export-row">
        <label class="export-label" for="export-template">{{ $gettext("Modèle d'export") }}</label>
        <select id="export-template" v-model="selectedTemplateId" class="form-input" @change="applyTemplate">
          <option :value="null">{{ $gettext('— Colonnes de la liste —') }}</option>
          <option v-for="template in templates" :key="template.id" :value="template.id">
            {{ template.name }}{{ template.is_shared ? ` (${$gettext('partagé')})` : '' }}
          </option>
        </select>
        <BaseButton v-if="selectedTemplate && selectedTemplate.user_id === currentUserId" variant="secondary" size="sm" @click="deleteTemplate">
          {{ $gettext('Supprimer ce modèle') }}
        </BaseButton>
      </div>
      <p v-if="missingPaths.length" class="export-notice">
        {{ $gettext("Colonnes du modèle qui n'existent plus, écartées : %{paths}", { paths: missingPaths.join(', ') }) }}
      </p>

      <div class="export-columns">
        <section class="export-panel">
          <h4>{{ $gettext('Champs disponibles') }}</h4>
          <ul class="export-tree">
            <template v-for="node in visibleNodes" :key="node.path">
              <li :style="{ paddingLeft: `${(node.depth - 1) * 18}px` }" class="export-node">
                <button v-if="node.expandable" type="button" class="export-toggle" :aria-expanded="expanded.has(node.path)" :aria-label="$gettext('Déplier ou replier')" @click="toggle(node)">
                  <BaseIcon :name="expanded.has(node.path) ? 'chevron-down' : 'chevron-right'" />
                </button>
                <span v-else class="export-toggle-placeholder"></span>
                <button type="button" class="export-field" :disabled="isSelected(node.path)" @click="addColumn(node)">
                  {{ node.field.label }}
                </button>
              </li>
            </template>
          </ul>
        </section>
        <section class="export-panel">
          <h4>{{ $gettext('Colonnes exportées (%{count})', { count: columns.length }) }}</h4>
          <ol class="export-selected">
            <li v-for="(column, index) in columns" :key="column.path">
              <span class="export-selected-label">{{ column.label }}</span>
              <button type="button" :disabled="index === 0" :title="$gettext('Monter')" :aria-label="$gettext('Monter')" @click="move(index, -1)"><BaseIcon name="chevron-up" /></button>
              <button type="button" :disabled="index === columns.length - 1" :title="$gettext('Descendre')" :aria-label="$gettext('Descendre')" @click="move(index, 1)"><BaseIcon name="chevron-down" /></button>
              <button type="button" :title="$gettext('Retirer')" :aria-label="$gettext('Retirer')" @click="columns.splice(index, 1)"><BaseIcon name="x" /></button>
            </li>
          </ol>
        </section>
      </div>

      <div class="export-row">
        <label class="export-label" for="export-format">{{ $gettext('Format') }}</label>
        <select id="export-format" v-model="format" class="form-input">
          <option value="xlsx">Excel (.xlsx)</option>
          <option value="ods">LibreOffice (.ods)</option>
          <option value="csv">CSV</option>
        </select>
        <label class="export-check">
          <input v-model="importCompatible" type="checkbox" />
          {{ $gettext('Compatible import (colonne « id », relations par identifiant)') }}
        </label>
      </div>

      <div class="export-row">
        <label class="export-label" for="export-template-name">{{ $gettext('Enregistrer comme modèle') }}</label>
        <input id="export-template-name" v-model="newTemplateName" class="form-input" :placeholder="$gettext('Nom du modèle')" />
        <label class="export-check">
          <input v-model="newTemplateShared" type="checkbox" />
          {{ $gettext('Partagé') }}
        </label>
        <BaseButton variant="secondary" size="sm" :disabled="!newTemplateName.trim() || !columns.length" @click="saveTemplate">
          {{ $gettext('Enregistrer') }}
        </BaseButton>
      </div>

      <p class="export-notice">
        {{ ids.length
          ? $gettext('%{count} ligne(s) exportée(s) : la sélection, ou toute la liste affichée.', { count: ids.length })
          : $gettext('Aucune ligne à exporter.') }}
      </p>

      <div class="export-actions">
        <BaseButton variant="secondary" @click="emit('close')">{{ $gettext('Annuler') }}</BaseButton>
        <BaseButton variant="primary" :loading="pending" :disabled="!columns.length || !ids.length" @click="doExport">
          {{ $gettext('Exporter') }}
        </BaseButton>
      </div>
    </div>
  </BaseModal>
</template>

<script setup lang="ts">
import BaseIcon from './BaseIcon.vue';
import { computed, onMounted, reactive, ref } from 'vue';
import BaseModal from './BaseModal.vue';
import BaseButton from './BaseButton.vue';
import * as api from '../services/api';
import { errorMessage } from '../services/apiError';
import { useNotificationStore } from '../stores/notifications';
import { $gettext } from '../i18n';
import {
  childLabel, childPath, exportableFields, isExpandable, templateColumns, type ExportColumn,
} from '../utils/dataExchange';

const props = defineProps<{
  resource: string;
  ids: number[];
  defaultColumns: ExportColumn[];
  currentUserId: number | null;
}>();
const emit = defineEmits<{ (e: 'close'): void }>();

interface TreeNode {
  path: string;
  label: string;
  depth: number;
  field: api.ExchangeField;
  expandable: boolean;
  parentPath: string | null;
}

const notificationStore = useNotificationStore();
const fieldsByResource = reactive(new Map<string, api.ExchangeField[]>());
const childrenByPath = reactive(new Map<string | null, TreeNode[]>());
const expanded = reactive(new Set<string>());
const columns = ref<ExportColumn[]>([...props.defaultColumns]);
const format = ref<api.ExportFormat>('xlsx');
const importCompatible = ref(false);
const pending = ref(false);
// Modèle d'export enregistré (ressource générique `export_templates`).
interface ExportTemplate {
  id: number;
  name: string;
  is_shared?: boolean;
  user_id?: number | null;
  field_paths?: string | null;
  import_compatible?: boolean;
}

const templates = ref<ExportTemplate[]>([]);
const selectedTemplateId = ref<number | null>(null);
const missingPaths = ref<string[]>([]);
const newTemplateName = ref('');
const newTemplateShared = ref(false);

const selectedTemplate = computed(() => templates.value.find((template) => template.id === selectedTemplateId.value) || null);

async function fieldsOf(resource: string): Promise<api.ExchangeField[]> {
  if (!fieldsByResource.has(resource)) {
    fieldsByResource.set(resource, exportableFields(await api.fetchExchangeFields(resource)));
  }
  return fieldsByResource.get(resource)!;
}

async function loadChildren(parent: TreeNode | null) {
  const parentPath = parent ? parent.path : null;
  if (childrenByPath.has(parentPath)) return;
  const resource = parent ? parent.field.resource! : props.resource;
  const fields = await fieldsOf(resource);
  childrenByPath.set(parentPath, fields.map((field) => ({
    path: childPath(parentPath, field.name),
    label: childLabel(parent ? parent.label : null, field.label),
    depth: parent ? parent.depth + 1 : 1,
    field,
    expandable: isExpandable(field, parentPath),
    parentPath,
  })));
}

// Arbre aplati dans l'ordre d'affichage : chaque nœud déplié suivi de ses enfants.
const visibleNodes = computed<TreeNode[]>(() => {
  const result: TreeNode[] = [];
  const walk = (parentPath: string | null) => {
    for (const node of childrenByPath.get(parentPath) || []) {
      result.push(node);
      if (expanded.has(node.path)) walk(node.path);
    }
  };
  walk(null);
  return result;
});

async function toggle(node: TreeNode) {
  if (expanded.has(node.path)) {
    expanded.delete(node.path);
    return;
  }
  try {
    await loadChildren(node);
    expanded.add(node.path);
  } catch (error: unknown) {
    notificationStore.showNotification('error', errorMessage(error, $gettext('Erreur lors de la récupération des champs.')));
  }
}

function isSelected(path: string): boolean {
  return columns.value.some((column) => column.path === path);
}

function addColumn(node: TreeNode) {
  if (!isSelected(node.path)) columns.value.push({ path: node.path, label: node.label });
}

function move(index: number, delta: number) {
  const [column] = columns.value.splice(index, 1);
  columns.value.splice(index + delta, 0, column);
}

// Libellé d'un chemin enregistré : les champs des relations traversées sont chargés au besoin.
async function labelOf(path: string): Promise<string | null> {
  let resource: string | null = props.resource;
  const labels: string[] = [];
  for (const segment of path.split('/')) {
    if (!resource) return null;
    const field: api.ExchangeField | undefined = (await fieldsOf(resource)).find((candidate) => candidate.name === segment);
    if (!field) return null;
    labels.push(field.label);
    resource = field.resource;
  }
  return labels.join(' / ');
}

async function applyTemplate() {
  missingPaths.value = [];
  if (!selectedTemplate.value) {
    columns.value = [...props.defaultColumns];
    importCompatible.value = false;
    return;
  }
  let paths: string[];
  try {
    paths = JSON.parse(selectedTemplate.value.field_paths || '[]');
  } catch {
    paths = [];
  }
  const known = new Map<string, string>();
  for (const path of paths) {
    const label = await labelOf(path).catch(() => null);
    if (label) known.set(path, label);
  }
  const { columns: resolved, missing } = templateColumns(paths, known);
  columns.value = resolved;
  missingPaths.value = missing;
  importCompatible.value = !!selectedTemplate.value.import_compatible;
}

async function loadTemplates() {
  try {
    const { items } = await api.fetchAllGenericItems<ExportTemplate>('export_templates', undefined, { resource: props.resource });
    templates.value = items;
  } catch {
    templates.value = [];
  }
}

async function saveTemplate() {
  try {
    const created = await api.createGenericItem('export_templates', {
      name: newTemplateName.value.trim(),
      resource: props.resource,
      field_paths: JSON.stringify(columns.value.map((column) => column.path)),
      import_compatible: importCompatible.value,
      is_shared: newTemplateShared.value,
    });
    newTemplateName.value = '';
    await loadTemplates();
    selectedTemplateId.value = created?.id ?? null;
    notificationStore.showNotification('success', $gettext("Modèle d'export enregistré."));
  } catch (error: unknown) {
    notificationStore.showNotification('error', errorMessage(error, $gettext("Impossible d'enregistrer le modèle d'export.")));
  }
}

async function deleteTemplate() {
  if (!selectedTemplate.value) return;
  try {
    await api.deleteGenericItem('export_templates', selectedTemplate.value.id);
    selectedTemplateId.value = null;
    await loadTemplates();
    await applyTemplate();
  } catch (error: unknown) {
    notificationStore.showNotification('error', errorMessage(error, $gettext('Impossible de supprimer le modèle.')));
  }
}

async function doExport() {
  pending.value = true;
  try {
    await api.downloadExport(props.resource, {
      format: format.value,
      fields: columns.value.map((column) => column.path),
      labels: Object.fromEntries(columns.value.map((column) => [column.path, column.label])),
      ids: props.ids,
      ...(importCompatible.value ? { import_compatible: true } : {}),
    });
    emit('close');
  } catch (error: unknown) {
    notificationStore.showNotification('error', errorMessage(error, $gettext("Erreur lors de l'export.")));
  } finally {
    pending.value = false;
  }
}

onMounted(async () => {
  try {
    await Promise.all([loadChildren(null), loadTemplates()]);
  } catch (error: unknown) {
    notificationStore.showNotification('error', errorMessage(error, $gettext('Erreur lors de la récupération des champs.')));
  }
});
</script>

<style scoped>
.export-dialog { display: flex; flex-direction: column; gap: 12px; }
.export-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.export-label { font-weight: 600; font-size: var(--text-sm); min-width: 170px; }
.export-row .form-input { min-width: 220px; }
.export-check { display: inline-flex; align-items: center; gap: 6px; font-size: var(--text-sm); }
.export-columns { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.export-panel { border: 1px solid var(--color-border); border-radius: var(--radius-control); padding: 8px; min-height: 280px; max-height: 360px; overflow: auto; }
.export-panel h4 { margin: 0 0 6px; font-size: var(--text-sm); }
.export-tree, .export-selected { list-style: none; margin: 0; padding: 0; }
.export-node { display: flex; align-items: center; gap: 4px; }
.export-toggle, .export-toggle-placeholder { width: 18px; flex: none; }
.export-toggle, .export-field, .export-selected button {
  border: none; background: transparent; cursor: pointer; font-family: inherit; font-size: var(--text-sm);
  color: var(--color-text); padding: 3px 4px; border-radius: var(--radius-control, 4px); text-align: left;
}
.export-field:hover:not(:disabled), .export-selected button:hover:not(:disabled) { background: var(--color-hover); }
.export-field:disabled { color: var(--color-text-secondary); cursor: default; }
.export-selected li { display: flex; align-items: center; gap: 4px; padding: 2px 0; }
.export-selected-label { flex: 1; font-size: var(--text-sm); }
.export-notice { margin: 0; font-size: var(--text-xs); color: var(--color-text-secondary); }
.export-actions { display: flex; justify-content: flex-end; gap: 8px; }

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.export-toggle, .export-selected button { --icon-size: 14px; display: inline-grid; place-items: center; min-width: var(--target-min); min-height: var(--target-min); padding: 0; }
</style>
