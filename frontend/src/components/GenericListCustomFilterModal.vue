<template>
  <BaseModal
    :model-value="modelValue"
    :title="$gettext('Filtre personnalisé')"
    max-width="640px"
    :initial-focus="appendField ? APPENDED_VALUE_SELECTOR : undefined"
    @update:model-value="$emit('update:modelValue', $event)"
  >
    <div class="custom-filter-modal-body">
      <GenericListDomainGroupEditor
        :node="tree"
        :fields="filterableFields"
        :depth="0"
        :resolve-fields="resolveFields"
        @update:node="tree = $event"
        @submit="apply"
      />

      <div class="save-block">
        <label class="save-toggle">
          <input type="checkbox" v-model="wantsToSave" />
          {{ $gettext('Enregistrer ce filtre') }}
        </label>
        <div v-if="wantsToSave" class="save-fields">
          <input
            type="text"
            class="save-name-input"
            :placeholder="$gettext('Nom du filtre')"
            v-model="filterName"
          />
          <label class="save-checkbox">
            <input type="checkbox" v-model="isShared" />
            {{ $gettext('Partagé') }}
          </label>
          <label class="save-checkbox">
            <input type="checkbox" v-model="isAutoApply" />
            {{ $gettext('Application automatique') }}
          </label>
        </div>
      </div>

      <p v-if="errorMessage" class="error-message">{{ errorMessage }}</p>
    </div>

    <template #footer>
      <BaseButton variant="secondary" @click="$emit('update:modelValue', false)">{{ $gettext('Annuler') }}</BaseButton>
      <BaseButton variant="primary" :disabled="tree.children.length === 0 || saving" @click="apply">
        {{ saving ? $gettext('Application...') : $gettext('Appliquer') }}
      </BaseButton>
    </template>
  </BaseModal>
</template>

<script setup lang="ts">
// Popin de construction d'un filtre personnalisé (arbre ET/OU) — voir GenericListFilterPicker.vue
// (bouton "Filtre personnalisé" qui l'ouvre) et utils/domain.ts (format du domaine). "Appliquer"
// applique immédiatement le domaine construit (sans le persister) ; la case "Enregistrer ce filtre"
// persiste en plus un CustomFilter via le CRUD générique (voir models/custom_filter.py côté
// backend, aucune route dédiée nécessaire). Entrée dans un champ de valeur vaut « Appliquer ».
// Ouverte depuis l'entonnoir d'un en-tête de colonne (appendField), elle ajoute une condition sur
// cette colonne en ET à la fin du filtre et place le curseur dans sa valeur (architecture.md
// § 15.AO).
import { ref, computed, watch } from 'vue';
import BaseModal from './BaseModal.vue';
import BaseButton from './BaseButton.vue';
import GenericListDomainGroupEditor from './GenericListDomainGroupEditor.vue';
import * as api from '../services/api';
import { $gettext } from '../i18n';
import {
  domainTreeToPrefix, prefixToDomainTree, isFieldFilterableInDomain, asFilterField, appendConditionWithAnd, operatorsForFieldType,
  isDomainGroupNode, type DomainGroupNode, type DomainNode, type DomainConditionNode,
} from '../utils/domain';
import type { ResolveResourceFields } from '../utils/domainContext';

interface FilterableField {
  key: string;
  label: string;
  type: string;
  options?: Array<{ value: any; label: string }>;
  resource?: string;
  parentField?: string;
}

const props = defineProps<{
  modelValue: boolean;
  resource: string;
  fields: FilterableField[];
  // Domaine de départ (édition d'un filtre déjà appliqué) — vide pour un nouveau filtre.
  initialDomain?: DomainNode;
  // Clé de la colonne dont l'entonnoir a ouvert la popin : une condition sur ce champ est ajoutée
  // en ET à la fin du filtre, et reçoit le focus.
  appendField?: string | null;
  // Champs d'une autre ressource, pour le sous-filtre d'un « correspond à » (App.vue).
  resolveFields?: ResolveResourceFields | null;
  // Charge les options des relations d'une ressource (listes déroulantes du sous-filtre).
  ensureResourceOptions?: ((resource: string) => void) | null;
}>();

// Champ de valeur de la dernière condition de la racine : celle que appendConditionWithAnd ajoute.
const APPENDED_VALUE_SELECTOR = '.domain-group.is-root > .domain-child-row:last-child .domain-value-input';

// Condition proposée par l'entonnoir : « contient (insensible à la casse) » pour un texte, valeur à
// taper ; sinon le premier opérateur du type et la première option d'une liste.
function conditionForField(field: FilterableField): DomainConditionNode {
  // Texte et liste multiple : « contient » un bout de texte (nom d'usage pour une liste multiple).
  const operator = field.type === 'text' || field.type === 'multiselect' ? 'ilike' : operatorsForFieldType(field.type)[0];
  let value: any = '';
  if (field.type === 'boolean') value = true;
  else if (field.type === 'select') value = field.options?.[0]?.value ?? '';
  else if (field.type === 'number' || field.type === 'duration') value = null;
  return { field: field.key, operator, value };
}

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void;
  (e: 'apply', domain: DomainNode): void;
  (e: 'saved', record: any): void;
}>();

const filterableFields = computed(() => props.fields.filter(isFieldFilterableInDomain).map(asFilterField));

const tree = ref<DomainGroupNode>({ connector: '&', children: [] });
const wantsToSave = ref(false);
const filterName = ref('');
const isShared = ref(false);
const isAutoApply = ref(false);
const saving = ref(false);
const errorMessage = ref('');

watch(() => props.modelValue, (open) => {
  if (!open) return;
  try {
    tree.value = prefixToDomainTree(props.initialDomain);
  } catch {
    tree.value = { connector: '&', children: [] };
  }
  const appended = props.appendField ? filterableFields.value.find(f => f.key === props.appendField) : undefined;
  if (appended) {
    tree.value = appendConditionWithAnd(tree.value, conditionForField(appended));
  } else if (tree.value.children.length === 0) {
    tree.value = { connector: '&', children: [{ field: filterableFields.value[0]?.key || '', operator: '=', value: '' }] };
  }
  wantsToSave.value = false;
  filterName.value = '';
  isShared.value = false;
  isAutoApply.value = false;
  errorMessage.value = '';
});

// Sous-filtres « correspond à » présents : leurs listes déroulantes ont besoin des options des
// relations de la ressource liée (chargées une seule fois par App.vue).
function anyResources(node: DomainGroupNode, fields: FilterableField[], found: Set<string>) {
  for (const child of node.children) {
    if (isDomainGroupNode(child)) {
      anyResources(child, fields, found);
    } else if (child.operator === 'any') {
      const resource = fields.find(f => f.key === child.field)?.resource;
      if (resource) {
        found.add(resource);
        if (isDomainGroupNode(child.value)) anyResources(child.value, (props.resolveFields?.(resource) || []) as FilterableField[], found);
      }
    }
  }
}
// À l'ouverture : les listes déroulantes des relations de la ressource elle-même, dont celles que la
// liste n'a pas chargées (« Créé par » : les utilisateurs).
watch(() => props.modelValue, (open) => {
  if (open && props.resource) props.ensureResourceOptions?.(props.resource);
}, { immediate: true });
watch(tree, (value) => {
  if (!props.ensureResourceOptions) return;
  const found = new Set<string>();
  anyResources(value, filterableFields.value, found);
  found.forEach(resource => props.ensureResourceOptions?.(resource));
});

async function apply() {
  const domain = domainTreeToPrefix(tree.value);
  errorMessage.value = '';

  if (wantsToSave.value) {
    if (!filterName.value.trim()) {
      errorMessage.value = $gettext('Le nom du filtre est requis pour l\'enregistrer.');
      return;
    }
    saving.value = true;
    try {
      const record = await api.createGenericItem('custom_filters', {
        name: filterName.value.trim(),
        resource: props.resource,
        domain: JSON.stringify(domain),
        is_shared: isShared.value,
        is_auto_apply: isAutoApply.value,
      });
      // Le parent (GenericList.vue::onCustomFilterSaved) coche déjà ce nouveau filtre nommé pour
      // représenter EXACTEMENT ce même domaine — émettre 'apply' en plus dupliquerait l'état en un
      // second indicateur redondant ("filtre personnalisé actif (non enregistré)") à côté du
      // premier, pour un seul et même domaine.
      emit('saved', record);
      saving.value = false;
      emit('update:modelValue', false);
      return;
    } catch (e: any) {
      errorMessage.value = e?.message || $gettext('Échec de l\'enregistrement du filtre.');
      saving.value = false;
      return;
    }
  }

  emit('apply', domain);
  emit('update:modelValue', false);
}
</script>

<style scoped>
.custom-filter-modal-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: 120px;
}
.save-block {
  border-top: 1px solid var(--color-border);
  padding-top: 12px;
}
.save-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--color-text);
  cursor: pointer;
}
.save-fields {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 10px;
  flex-wrap: wrap;
}
.save-name-input {
  flex: 1;
  min-width: 160px;
  font-size: var(--text-sm);
  padding: 6px 8px;
  border-radius: var(--radius-control);
  border: 1px solid var(--color-border);
  background-color: var(--color-surface);
  color: var(--color-text);
}
.save-checkbox {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
  cursor: pointer;
  white-space: nowrap;
}
.error-message {
  color: var(--color-danger);
  font-size: var(--text-xs);
  margin: 0;
}
</style>
