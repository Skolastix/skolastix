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
// Les choix sont les options déjà chargées du champ (`field.options`, avec l'enregistrement
// complet en rawData), limitées par son `domain` (utils/fieldExpressions.ts) ; une valeur déjà
// choisie hors domaine reste affichée, cochée, pour pouvoir la retirer. Contrat commun des widgets
// de formulaire (registry.ts) : la valeur est la liste des identifiants.
import { computed } from 'vue';
import { filterOptionsByDomain, resolveDomain } from '../../utils/fieldExpressions';
import { $gettext } from '../../i18n';

interface Option { value: any; label: string; rawData?: any }

const props = defineProps<{
  modelValue?: any[];
  field?: { options?: Option[]; domain?: any; relationParent?: any };
  widgetParams?: any;
  disabled?: boolean;
  parentRecord?: any;
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
  ariaLabel?: string;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: any[]): void;
}>();

const values = computed<any[]>(() => (Array.isArray(props.modelValue) ? props.modelValue : []));

const options = computed<Option[]>(() => {
  const all = props.field?.options || [];
  const domain = resolveDomain(props.widgetParams?.domain ?? props.field?.domain, { model: props.parentRecord, parent: props.field?.relationParent });
  if (!domain) return all;
  const kept = new Set(filterOptionsByDomain(all, domain).map((o) => String(o.value)));
  return all.filter((o) => kept.has(String(o.value)) || isChecked(o.value));
});

function isChecked(value: any): boolean {
  return values.value.some((v) => String(v) === String(value));
}

function toggle(value: any, checked: boolean) {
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
