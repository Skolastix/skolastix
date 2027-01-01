<template>
  <!-- Une case par choix (widget « many2many_checkboxes », comme Odoo), pour un petit ensemble
       d'enregistrements : périodes d'un cours, jours… Cases natives (clavier : Tab, Espace) dans
       un groupe nommé par le libellé du formulaire. -->
  <div
    :id="inputId"
    class="m2m-checkboxes"
    role="group"
    :aria-labelledby="labelId"
    :aria-label="labelId ? undefined : ariaLabel"
    :aria-describedby="describedBy"
    :aria-invalid="invalid ? 'true' : undefined"
  >
    <label v-for="option in options" :key="String(option.value)" class="m2m-checkbox">
      <input
        type="checkbox"
        class="m2m-checkbox-input"
        :checked="isChecked(option.value)"
        :disabled="disabled"
        @change="toggle(option.value, ($event.target as HTMLInputElement).checked)"
      />
      <span>{{ option.label }}</span>
    </label>
    <span v-if="options.length === 0" class="m2m-checkboxes-empty">{{ $gettext('Aucun choix possible.') }}</span>
  </div>
</template>

<script setup lang="ts">
// Les choix sont les options fournies du champ (`field.options`, avec l'enregistrement complet en
// rawData), limitées par son `domain` (utils/fieldExpressions.ts) ; sans options fournies (une
// relation : plus aucune ressource liée préchargée, audit FRONT-1), ils sont cherchés au serveur
// (`name_search`, `CHOICES_LIMIT` au plus — le widget sert aux petits ensembles), le domaine étant
// alors évalué par le serveur. Une valeur déjà choisie hors domaine reste affichée, cochée, pour
// pouvoir la retirer (son nom vient de la fiche, `relation_names`, ou d'une lecture par
// identifiant). Contrat commun des widgets de formulaire (registry.ts) : la valeur est la liste des
// identifiants.
import { computed, shallowRef, watch, watchEffect } from 'vue';
import { filterOptionsByDomain, resolveDomain } from '../../utils/fieldExpressions';
import { nameSearch, relatedRecord, requestRelatedRecords } from '../../services/relatedRecords';
import { relationNameOf } from '../../utils/relationNames';
import { $gettext } from '../../i18n';
import type { RelationWidgetParams } from '../../utils/relationColumns';
import type { WidgetField, WidgetOption as Option } from './fields/fieldWidget';

/** Choix cherchés au plus (un widget à cases à cocher montre un petit ensemble). */
const CHOICES_LIMIT = 200;

const props = defineProps<{
  modelValue?: unknown[];
  field?: WidgetField;
  // `domain` : domaine du ui.json, éventuellement écrit sans types précis (tableaux), résolu à
  // l'exécution (resolveDomain).
  widgetParams?: Omit<RelationWidgetParams, 'domain'> & { domain?: unknown };
  disabled?: boolean;
  parentRecord?: Record<string, unknown>;
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
  ariaLabel?: string;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: unknown[]): void;
}>();

const values = computed<unknown[]>(() => (Array.isArray(props.modelValue) ? props.modelValue : []));
const domain = computed(() => resolveDomain(props.widgetParams?.domain ?? props.field?.domain, { model: props.parentRecord, parent: props.field?.relationParent }));
const isRemote = computed(() => !!props.field?.resource && !(props.field?.options || []).length);

// Choix cherchés au serveur, relus quand le domaine résolu change (ex. le type de période du cours).
const searched = shallowRef<Option[]>([]);
watch(
  () => (isRemote.value ? JSON.stringify([props.field?.resource, domain.value]) : null),
  async (key) => {
    if (key === null) return;
    const resource = props.field!.resource!;
    try {
      const pairs = await nameSearch(resource, { domain: domain.value, limit: CHOICES_LIMIT });
      if (key === JSON.stringify([props.field?.resource, domain.value])) searched.value = pairs.map(([value, label]) => ({ value, label }));
    } catch (error) {
      console.error(`Choix de ${resource} illisibles`, error);
    }
  },
  { immediate: true },
);
// Valeurs cochées absentes des choix : leur nom (fiche, sinon lecture par identifiant).
watchEffect(() => {
  if (!isRemote.value) return;
  const missing = values.value.filter((v) => !searched.value.some((o) => String(o.value) === String(v))
    && !relationNameOf(props.parentRecord, props.field?.key, v));
  if (missing.length) requestRelatedRecords(props.field?.resource, missing);
});

const options = computed<Option[]>(() => {
  if (isRemote.value) {
    const kept = values.value.filter((v) => !searched.value.some((o) => String(o.value) === String(v))).map((v) => ({
      value: v,
      label: relationNameOf(props.parentRecord, props.field?.key, v) ?? relatedRecord(props.field?.resource, v)?.display_name ?? String(v),
    }));
    return [...searched.value, ...kept];
  }
  const all = props.field?.options || [];
  if (!domain.value) return all;
  const allowed = new Set(filterOptionsByDomain(all, domain.value).map((o) => String(o.value)));
  return all.filter((o) => allowed.has(String(o.value)) || isChecked(o.value));
});

function isChecked(value: unknown): boolean {
  return values.value.some((v) => String(v) === String(value));
}

function toggle(value: unknown, checked: boolean) {
  const others = values.value.filter((v) => String(v) !== String(value));
  emit('update:modelValue', checked ? [...others, value] : others);
}
</script>

<style scoped>
.m2m-checkboxes {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 16px;
  padding: 4px 0;
}
.m2m-checkbox {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: var(--target-min);
  cursor: pointer;
  color: var(--color-text);
}
.m2m-checkbox-input {
  margin: 0;
  accent-color: var(--color-accent);
}
.m2m-checkboxes-empty {
  color: var(--color-text-muted);
  font-style: italic;
  font-size: var(--text-sm);
}
</style>
