<template>
  <!-- Boutons radio natifs (clavier : flèches ; lecteurs d'écran : « groupe de boutons radio »). Le
       groupe porte l'id du champ et son nom vient du libellé du formulaire (aria-labelledby). -->
  <div
    :id="inputId"
    class="radio-group-field"
    :class="{ 'radio-group-field--cards': cards }"
    :style="cards ? { gridTemplateColumns: `repeat(${optionColumns}, minmax(0, 1fr))` } : undefined"
    role="radiogroup"
    :aria-labelledby="labelId"
    :aria-label="labelId ? undefined : ariaLabel"
    :aria-describedby="describedBy"
    :aria-invalid="invalid ? 'true' : undefined"
  >
    <label
      v-for="option in options"
      :key="String(option.value)"
      class="radio-group-option"
      :class="{ 'is-checked': option.value === modelValue }"
    >
      <input
        type="radio"
        class="radio-group-input"
        :name="name"
        :value="String(option.value)"
        :checked="option.value === modelValue"
        :disabled="disabled"
        @change="emit('update:modelValue', option.value)"
      />
      <!-- Pictogramme décoratif (le libellé dit tout) : alt vide. -->
      <img v-if="option.image" class="radio-group-image" :src="option.image" alt="" />
      <span class="radio-group-text">
        <span class="radio-group-label">{{ option.label }}</span>
        <span v-if="option.help" class="radio-group-help">{{ option.help }}</span>
      </span>
    </label>
    <p v-if="options.length === 0 && emptyText" class="radio-group-empty">{{ emptyText }}</p>
  </div>
</template>

<script setup lang="ts">
// Widget générique « boutons radio » (`widget: "radio"`) pour un champ à options (`select`), quand
// les options sont peu nombreuses : toutes visibles, au lieu d'une liste déroulante qui en cache la
// plupart. Mêmes options que la liste (`field.options`, {value, label}), plus, par option, une aide
// (`help`, en clair sous le libellé) et un pictogramme (`image`, une URL ou une image intégrée).
//
// Choix lus dans une ressource et filtrés par un champ frère (`dynamicOptionsFilter`, comme la liste
// déroulante, useSearchableDropdown.ts) : `id`, `name`, et `help` / `image` s'ils existent — ex.
// les organisations de l'assistant « Décomposer le cours » (composition_mode_options).
// `widgetParams.emptyText` : ce que le champ affiche tant qu'il n'a aucun choix (dire quoi faire
// pour en avoir) ; `widgetParams.optionColumns` : les choix en cartes, sur ce nombre de colonnes.
import { computed, onMounted, ref, useId, watch } from 'vue';
import { filterOptionsByDomain, resolveDomain } from '../../utils/fieldExpressions';
import { fetchGenericList } from '../../services/api';
import type { RelationWidgetParams } from '../../utils/relationColumns';
import type { DynamicSource, WidgetField, WidgetOption } from './fields/fieldWidget';

interface RadioOption extends WidgetOption { help?: string; image?: string }

const props = defineProps<{
  // Valeur d'une liste de choix ou identifiant d'un many2one : celle de l'option choisie.
  modelValue?: unknown;
  field?: Omit<WidgetField, 'options'> & { options?: RadioOption[] };
  widgetParams?: RelationWidgetParams;
  disabled?: boolean;
  // Fiche qui porte le champ : un many2one en boutons radio y lit son `domain` (comme le widget
  // many2one, utils/fieldExpressions.ts).
  parentRecord?: Record<string, unknown>;
  // Choix filtrés par un champ frère (état de saisie du registre, `fieldState`).
  dynamicSource?: DynamicSource;
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31).
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
  ariaLabel?: string;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: unknown): void;
}>();

// Un nom propre au groupe : deux formulaires ouverts ne partagent pas leurs boutons.
const name = `radio-${useId()}`;
const emptyText = computed<string>(() => props.widgetParams?.emptyText || '');
const optionColumns = computed<number>(() => Number(props.widgetParams?.optionColumns) || 0);
const cards = computed(() => optionColumns.value > 0);

// --- Choix lus dans une ressource, filtrés par un champ frère ---
const dynamicOptions = ref<RadioOption[]>([]);
let debounce: ReturnType<typeof setTimeout> | null = null;

async function refreshDynamicOptions() {
  const source = props.dynamicSource;
  if (!source?.resource) return;
  const { resource, filterQueryParam, filterValue, recordIdQueryParam, recordId } = source;
  if (filterValue === undefined || filterValue === null || filterValue === '') {
    dynamicOptions.value = [];
    return;
  }
  const filters: Record<string, unknown> = { [filterQueryParam]: filterValue };
  if (recordIdQueryParam && recordId !== undefined && recordId !== null) filters[recordIdQueryParam] = recordId;
  try {
    const res = await fetchGenericList(resource, 0, 50, undefined, filters);
    dynamicOptions.value = (res.items || []).map((item: Record<string, unknown>) => ({
      value: item.id,
      label: String(item.display_name || item.name || item.code || item.id),
      help: typeof item.help === 'string' && item.help ? item.help : undefined,
      image: typeof item.image === 'string' && item.image ? item.image : undefined,
    }));
  } catch (e) {
    console.error(`Échec du chargement filtré de ${resource}`, e);
    dynamicOptions.value = [];
  }
}

// La valeur du champ frère est souvent une liste de lignes (le brouillon de l'assistant) : comparée
// par son contenu, pas par sa référence.
watch(() => JSON.stringify(props.dynamicSource?.filterValue ?? null), () => {
  if (!props.dynamicSource) return;
  if (debounce) clearTimeout(debounce);
  debounce = setTimeout(refreshDynamicOptions, 300);
});

onMounted(() => {
  if (props.dynamicSource) refreshDynamicOptions();
});

// Choix fixes du champ, ou enregistrements d'un many2one (options déjà chargées par la fiche),
// limités par son `domain` ; la valeur choisie reste proposée même hors domaine.
const options = computed<RadioOption[]>(() => {
  const all = props.dynamicSource ? dynamicOptions.value : (props.field?.options || []);
  const domain = resolveDomain(props.widgetParams?.domain ?? props.field?.domain, { model: props.parentRecord, parent: props.field?.relationParent });
  if (!domain) return all;
  const kept = new Set(filterOptionsByDomain(all, domain).map((o) => String(o.value)));
  return all.filter((o) => kept.has(String(o.value)) || o.value === props.modelValue);
});
</script>

<style scoped>
.radio-group-field {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 4px 0;
}
.radio-group-field--cards {
  display: grid;
  gap: 8px;
}
.radio-group-option {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  cursor: pointer;
  color: var(--color-text);
}
.radio-group-field--cards .radio-group-option {
  border: 1px solid var(--color-border-strong, var(--color-border));
  border-radius: 8px;
  padding: 7px 8px;
}
.radio-group-field--cards .radio-group-option.is-checked {
  border-color: var(--color-accent);
  background: var(--color-accent-subtle, var(--color-bg-subtle));
}
.radio-group-input {
  margin: 3px 0 0;
  accent-color: var(--color-accent);
  flex: none;
}
.radio-group-image {
  width: 46px;
  height: 34px;
  flex: none;
}
.radio-group-text {
  display: flex;
  flex-direction: column;
  gap: 1px;
}
.radio-group-label {
  font-weight: 500;
}
.radio-group-help {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}
.radio-group-empty {
  margin: 0;
  padding: 8px 10px;
  border: 1px dashed var(--color-border-strong, var(--color-border));
  border-radius: 8px;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
  grid-column: 1 / -1;
}
</style>
