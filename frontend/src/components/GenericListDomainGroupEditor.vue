<template>
  <div class="domain-group" :class="{ 'is-root': depth === 0 }">
    <div class="domain-group-header">
      <div class="domain-connector-toggle">
        <button
          type="button"
          class="domain-connector-btn"
          :class="{ 'is-active': node.connector === '&' }"
          @click="setConnector('&')"
        >{{ $gettext('ET') }}</button>
        <button
          type="button"
          class="domain-connector-btn"
          :class="{ 'is-active': node.connector === '|' }"
          @click="setConnector('|')"
        >{{ $gettext('OU') }}</button>
      </div>
      <div class="domain-group-actions">
        <button type="button" class="domain-add-btn" @click="addCondition">+ {{ $gettext('Condition') }}</button>
        <button type="button" class="domain-add-btn" @click="addGroup">+ {{ $gettext('Groupe') }}</button>
        <button v-if="depth > 0" type="button" class="domain-remove-group-btn" :title="$gettext('Supprimer ce groupe')" :aria-label="$gettext('Supprimer ce groupe')" @click="$emit('remove')"><BaseIcon name="x" /></button>
      </div>
    </div>

    <div v-if="node.children.length === 0" class="domain-empty">{{ $gettext('Aucune condition — ajoutez-en une.') }}</div>

    <div v-for="(child, index) in node.children" :key="index" class="domain-child-row">
      <GenericListDomainGroupEditor
        v-if="isDomainGroupNode(child)"
        :node="child"
        :fields="fields"
        :depth="depth + 1"
        :resolve-fields="resolveFields"
        @update:node="updateChild(index, $event)"
        @remove="removeChild(index)"
        @submit="$emit('submit')"
      />
      <template v-else>
      <div class="domain-condition-row">
        <select class="domain-select domain-field-select" :value="child.field" @change="updateConditionField(index, ($event.target as HTMLSelectElement).value)">
          <option v-for="f in fields" :key="f.key" :value="f.key">{{ f.label }}</option>
        </select>
        <select class="domain-select domain-operator-select" :value="child.operator" @change="updateConditionOperator(index, ($event.target as HTMLSelectElement).value as DomainOperator)">
          <option v-for="op in operatorsFor(child.field)" :key="op" :value="op">{{ operatorLabel(op, child.field) }}</option>
        </select>
        <!-- Liste multiple (architecture.md § 15.AO) : « est vide » / « n'est pas vide » sans
             valeur, « correspond à » avec un sous-filtre sous la ligne, « contient l'un de » /
             « ne contient aucun de » par choix des noms ; « contient le texte » : champ texte. -->
        <span v-if="isMultiselect(child.field) && (child.operator === '=' || child.operator === '!=' || child.operator === 'any')" class="domain-value-input domain-value-none"></span>
        <!-- Relation (simple ou multiple) : choix cherchés au serveur (`name_search`, audit
             FRONT-1), comme dans une fiche ; une liste de valeurs fixes garde ses options. -->
        <SearchableMultiSelect
          v-else-if="(isMultiselect(child.field) || relationOf(child.field)) && (child.operator === 'in' || child.operator === 'not in')"
          class="domain-value-input"
          :model-value="Array.isArray(child.value) ? child.value : []"
          :options="relationOf(child.field) ? [] : (fieldDef(child.field)?.options || [])"
          :relation="relationOf(child.field)"
          :aria-label="$gettext('Valeurs de « %{label} »', { label: fieldDef(child.field)?.label || child.field })"
          @update:model-value="updateConditionValue(index, $event)"
        />
        <SearchableSelect
          v-else-if="relationOf(child.field) && fieldDef(child.field)?.type === 'select'"
          class="domain-value-input"
          :model-value="child.value === '' ? null : child.value"
          :options="[]"
          :relation="relationOf(child.field)"
          :aria-label="$gettext('Valeur de « %{label} »', { label: fieldDef(child.field)?.label || child.field })"
          @update:model-value="updateConditionValue(index, $event)"
        />
        <select
          v-else-if="child.operator === 'in' || child.operator === 'not in'"
          class="domain-select domain-value-input"
          multiple
          :size="Math.min(4, Math.max(2, fieldDef(child.field)?.options?.length || 2))"
          @change="updateConditionValueFromEvent(index, $event, child.field, child.operator)"
          @keydown.enter.prevent="submitFromValue(index, $event, child.field, child.operator)"
        >
          <option
            v-for="opt in fieldDef(child.field)?.options || []"
            :key="String(opt.value)"
            :value="opt.value"
            :selected="Array.isArray(child.value) && child.value.includes(opt.value)"
          >{{ opt.label }}</option>
        </select>
        <select
          v-else-if="fieldDef(child.field)?.type === 'boolean'"
          class="domain-select domain-value-input"
          :value="String(child.value)"
          @change="updateConditionValueFromEvent(index, $event, child.field, child.operator)"
          @keydown.enter.prevent="submitFromValue(index, $event, child.field, child.operator)"
        >
          <option value="true">{{ $gettext('Oui') }}</option>
          <option value="false">{{ $gettext('Non') }}</option>
        </select>
        <select
          v-else-if="fieldDef(child.field)?.type === 'select'"
          class="domain-select domain-value-input"
          :value="child.value"
          @change="updateConditionValueFromEvent(index, $event, child.field, child.operator)"
          @keydown.enter.prevent="submitFromValue(index, $event, child.field, child.operator)"
        >
          <option v-for="opt in fieldDef(child.field)?.options || []" :key="String(opt.value)" :value="opt.value">{{ opt.label }}</option>
        </select>
        <input
          v-else
          class="domain-value-input"
          :type="fieldDef(child.field)?.type === 'date' ? 'date' : (fieldDef(child.field)?.type === 'number' || fieldDef(child.field)?.type === 'duration') ? 'number' : 'text'"
          :value="child.value ?? ''"
          @change="updateConditionValueFromEvent(index, $event, child.field, child.operator)"
          @keydown.enter.prevent="submitFromValue(index, $event, child.field, child.operator)"
        />
        <button type="button" class="domain-remove-condition-btn" :title="$gettext('Supprimer cette condition')" :aria-label="$gettext('Supprimer cette condition')" @click="removeChild(index)"><BaseIcon name="x" /></button>
      </div>
      <!-- Sous-filtre d'un « correspond à » : un groupe ET/OU sur les champs de la ressource liée. -->
      <div v-if="child.operator === 'any' && isDomainGroupNode(child.value)" class="domain-any-block">
        <GenericListDomainGroupEditor
          :node="child.value"
          :fields="subFieldsFor(child.field)"
          :depth="depth + 1"
          :resolve-fields="resolveFields"
          @update:node="updateConditionValue(index, $event)"
          @remove="removeChild(index)"
          @submit="$emit('submit')"
        />
      </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import BaseIcon from './BaseIcon.vue';
import SearchableMultiSelect from './SearchableMultiSelect.vue';
import SearchableSelect from './SearchableSelect.vue';
import type { RelationConfig } from '../composables/useRelationAutocomplete';
// Éditeur récursif d'arbre de domaine ET/OU (voir utils/domain.ts, DomainGroupNode) — un groupe =
// connecteur + enfants (condition ou sous-groupe imbriqué), édité en place via v-model (update:node)
// façon composant de formulaire standard. Monté depuis GenericListCustomFilterModal.vue.
import {
  type DomainGroupNode, type DomainConditionNode, type DomainOperator,
  isDomainGroupNode, operatorsForFieldType, isFieldFilterableInDomain, asFilterField,
} from '../utils/domain';
import type { ResolveResourceFields } from '../utils/domain';
import { $gettext } from '../i18n';

interface FilterableField {
  key: string;
  label: string;
  type: string;
  options?: Array<{ value: unknown; label: string }>;
  resource?: string;
  parentField?: string;
}

const props = defineProps<{
  node: DomainGroupNode;
  fields: FilterableField[];
  depth: number;
  // Champs d'une autre ressource (sous-filtre d'un « correspond à ») ; absent : opérateur masqué.
  resolveFields?: ResolveResourceFields | null;
}>();

const emit = defineEmits<{
  (e: 'update:node', value: DomainGroupNode): void;
  (e: 'remove'): void;
  // Entrée dans un champ de valeur : la popin applique le filtre (voir GenericListCustomFilterModal).
  (e: 'submit'): void;
}>();

function fieldDef(key: string): FilterableField | undefined {
  return props.fields.find(f => f.key === key);
}

function isMultiselect(fieldKey: string): boolean {
  return fieldDef(fieldKey)?.type === 'multiselect';
}

// Valeur d'une relation : choisie par la recherche au serveur, sans création ni ouverture de fiche.
function relationOf(fieldKey: string): RelationConfig | undefined {
  const field = fieldDef(fieldKey);
  if (!field?.resource || field.options?.length) return undefined;
  return { resource: field.resource, remote: true, label: field.label, params: { noCreate: true, noOpen: true } };
}

// Champs filtrables de la ressource liée à une liste multiple (sous-filtre d'un « correspond à »).
function subFieldsFor(fieldKey: string): FilterableField[] {
  const resource = fieldDef(fieldKey)?.resource;
  if (!resource || !props.resolveFields) return [];
  return ((props.resolveFields(resource) || []) as FilterableField[]).filter(isFieldFilterableInDomain).map(asFilterField);
}

function operatorsFor(fieldKey: string): DomainOperator[] {
  const ops = operatorsForFieldType(fieldDef(fieldKey)?.type || 'text');
  // « correspond à » : seulement si la ressource liée et ses champs sont connus.
  if (ops.includes('any') && subFieldsFor(fieldKey).length === 0) return ops.filter(op => op !== 'any');
  return ops;
}

const OPERATOR_LABELS: Record<DomainOperator, string> = {
  '=': $gettext('est égal à'), '!=': $gettext('est différent de'), '>': '>', '<': '<', '>=': '≥', '<=': '≤',
  in: $gettext('fait partie de'), 'not in': $gettext('ne fait pas partie de'), like: $gettext('contient'), ilike: $gettext('contient (insensible à la casse)'),
  any: $gettext('correspond à'),
};
// Liste multiple : mêmes opérateurs, lus du point de vue de la liste (architecture.md § 15.AO).
const MULTISELECT_OPERATOR_LABELS: Partial<Record<DomainOperator, string>> = {
  in: $gettext("contient l'un de"), 'not in': $gettext('ne contient aucun de'), ilike: $gettext('contient le texte'),
  any: $gettext('correspond à'), '=': $gettext('est vide'), '!=': $gettext("n'est pas vide"),
};
function operatorLabel(op: DomainOperator, fieldKey: string): string {
  if (isMultiselect(fieldKey)) return MULTISELECT_OPERATOR_LABELS[op] || op;
  return OPERATOR_LABELS[op] || op;
}

function defaultValueFor(field: FilterableField | undefined, operator: DomainOperator): unknown {
  if (!field) return '';
  if (field.type === 'multiselect') {
    if (operator === 'in' || operator === 'not in') return [];
    if (operator === '=' || operator === '!=') return false; // « est vide » / « n'est pas vide »
    if (operator === 'any') {
      const sub = subFieldsFor(field.key)[0];
      const subOperator = operatorsForFieldType(sub?.type || 'text')[0];
      return { connector: '&', children: sub ? [{ field: sub.key, operator: subOperator, value: '' }] : [] } as DomainGroupNode;
    }
    return '';
  }
  if (operator === 'in' || operator === 'not in') return [];
  if (field.type === 'boolean') return true;
  if (field.type === 'select') return field.resource ? null : (field.options?.[0]?.value ?? '');
  if (field.type === 'number' || field.type === 'duration') return 0;
  return '';
}

function defaultCondition(): DomainConditionNode {
  const field = props.fields[0];
  const operator = operatorsForFieldType(field?.type || 'text')[0];
  return { field: field?.key || '', operator, value: defaultValueFor(field, operator) };
}

function setConnector(connector: '&' | '|') {
  emit('update:node', { ...props.node, connector });
}

function addCondition() {
  emit('update:node', { ...props.node, children: [...props.node.children, defaultCondition()] });
}

function addGroup() {
  const group: DomainGroupNode = { connector: '&', children: [defaultCondition()] };
  emit('update:node', { ...props.node, children: [...props.node.children, group] });
}

function updateChild(index: number, child: DomainGroupNode) {
  const children = [...props.node.children];
  children[index] = child;
  emit('update:node', { ...props.node, children });
}

function removeChild(index: number) {
  const children = [...props.node.children];
  children.splice(index, 1);
  emit('update:node', { ...props.node, children });
}

function updateConditionField(index: number, fieldKey: string) {
  const operator = operatorsFor(fieldKey)[0];
  const children = [...props.node.children];
  children[index] = { field: fieldKey, operator, value: defaultValueFor(fieldDef(fieldKey), operator) };
  emit('update:node', { ...props.node, children });
}

function updateConditionOperator(index: number, operator: DomainOperator) {
  const child = props.node.children[index] as DomainConditionNode;
  const children = [...props.node.children];
  const wasMulti = child.operator === 'in' || child.operator === 'not in';
  const isMulti = operator === 'in' || operator === 'not in';
  // Liste multiple : la valeur change de nature avec l'opérateur (liste, texte, false, sous-filtre),
  // elle n'est gardée qu'entre « contient l'un de » et « ne contient aucun de ».
  const keep = isMultiselect(child.field) ? wasMulti && isMulti : wasMulti === isMulti;
  const value = keep ? child.value : defaultValueFor(fieldDef(child.field), operator);
  children[index] = { ...child, operator, value };
  emit('update:node', { ...props.node, children });
}

function updateConditionValue(index: number, value: unknown) {
  const child = props.node.children[index] as DomainConditionNode;
  const children = [...props.node.children];
  children[index] = { ...child, value };
  emit('update:node', { ...props.node, children });
}

// La valeur tapée n'est pas encore passée par `change` (émis au blur) : elle est prise en compte
// avant de demander l'application, l'arbre du parent étant mis à jour de façon synchrone.
function submitFromValue(index: number, event: Event, fieldKey: string, operator: DomainOperator) {
  updateConditionValueFromEvent(index, event, fieldKey, operator);
  emit('submit');
}

function updateConditionValueFromEvent(index: number, event: Event, fieldKey: string, operator: DomainOperator) {
  const target = event.target as HTMLInputElement | HTMLSelectElement;
  const field = fieldDef(fieldKey);
  if (operator === 'in' || operator === 'not in') {
    const selected = Array.from((target as HTMLSelectElement).selectedOptions).map(o => o.value);
    updateConditionValue(index, field?.type === 'number' ? selected.map(Number) : selected);
    return;
  }
  if (field?.type === 'boolean') {
    updateConditionValue(index, target.value === 'true');
    return;
  }
  if (field?.type === 'number' || field?.type === 'duration') {
    updateConditionValue(index, target.value === '' ? null : Number(target.value));
    return;
  }
  updateConditionValue(index, target.value);
}
</script>

<style scoped>
.domain-group {
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-control);
  padding: 8px;
  margin: 4px 0;
}
.domain-group.is-root {
  border: none;
  padding: 0;
  margin: 0;
}
.domain-group-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}
.domain-connector-toggle {
  display: flex;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  overflow: hidden;
}
.domain-connector-btn {
  padding: 2px 10px;
  font-size: var(--text-xs);
  font-weight: 700;
  background: transparent;
  border: none;
  color: var(--color-text-secondary);
  cursor: pointer;
}
.domain-connector-btn.is-active {
  background-color: var(--color-accent);
  color: var(--color-text-on-accent);
}
.domain-group-actions {
  display: flex;
  gap: 4px;
}
.domain-add-btn {
  font-size: var(--text-xs);
  padding: 2px 8px;
  border-radius: var(--radius-control);
  border: 1px solid var(--color-border);
  background: transparent;
  color: var(--color-text-secondary);
  cursor: pointer;
}
.domain-add-btn:hover {
  background-color: var(--color-bg-subtle);
}
.domain-remove-group-btn, .domain-remove-condition-btn {
  background: none;
  border: none;
  cursor: pointer;
  color: var(--color-danger);
  font-size: var(--text-xs);
  padding: 2px 6px;
}
.domain-empty {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  font-style: italic;
  padding: 4px 0;
}
.domain-child-row {
  margin: 4px 0;
}
/* Sous-filtre d'un « correspond à », en retrait sous sa condition. */
.domain-any-block {
  margin: 4px 0 0 16px;
}
/* Place de la valeur quand l'opérateur n'en demande pas (est vide, correspond à). */
.domain-value-none {
  border-color: transparent;
  background: transparent;
}
.domain-condition-row {
  display: flex;
  align-items: center;
  gap: 6px;
}
.domain-select, .domain-value-input {
  font-size: var(--text-xs);
  padding: 3px 6px;
  border-radius: var(--radius-control);
  border: 1px solid var(--color-border);
  background-color: var(--color-surface);
  color: var(--color-text);
}
.domain-field-select {
  flex: 1.2;
  min-width: 0;
}
.domain-operator-select {
  flex: 1;
  min-width: 0;
}
.domain-value-input {
  flex: 1.2;
  min-width: 0;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.domain-remove-group-btn, .domain-remove-condition-btn { --icon-size: 14px; display: inline-grid; place-items: center; min-width: var(--target-min); min-height: var(--target-min); padding: 0; }
</style>
