<template>
  <!-- Paramètre secret (declare_setting(..., secret=True), ex. une clé d'API) : le serveur n'en
       renvoie qu'un masque. Le champ reste vide, le masque sert d'indication, et ce que l'on tape
       remplace la valeur enregistrée. -->
  <div v-if="isSecret" class="secret-setting">
    <input
      :id="inputId"
      :aria-describedby="describedBy"
      type="password"
      autocomplete="new-password"
      :value="typed"
      class="form-input"
      :disabled="disabled"
      :placeholder="secretPlaceholder"
      @input="typed = ($event.target as HTMLInputElement).value"
      @change="emitValue(typed)"
    />
    <button
      v-if="modelValue && !typed && !disabled"
      type="button"
      class="secret-clear"
      :title="$gettext('Effacer la valeur enregistrée')"
      @click="emitValue('')"
    >{{ $gettext('Effacer') }}</button>
  </div>
  <select v-else-if="config.type === 'select'" :id="inputId" :aria-describedby="describedBy" :value="modelValue" class="form-select" :disabled="disabled" @change="emitValue(($event.target as HTMLSelectElement).value)">
    <option v-for="opt in config.options" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
  </select>
  <input v-else-if="config.type === 'boolean'" :id="inputId" :aria-describedby="describedBy" type="checkbox" :checked="modelValue === 'true'" :disabled="disabled" @change="emitValue(($event.target as HTMLInputElement).checked ? 'true' : 'false')" />
  <input v-else-if="config.type === 'number'" :id="inputId" :aria-describedby="describedBy" type="number" :value="modelValue" class="form-input" :disabled="disabled" @change="emitValue(($event.target as HTMLInputElement).value)" />
  <input v-else :id="inputId" :aria-describedby="describedBy" type="text" :value="modelValue" class="form-input" :disabled="disabled" @change="emitValue(($event.target as HTMLInputElement).value)" />
</template>

<script setup lang="ts">
// Champ "Valeur" des paramètres système (SystemSetting.value) — un unique champ texte en base,
// dont le contrôle de saisie varie selon le paramètre choisi (SystemSetting.key). Pas de nouvel
// aller-retour serveur : la correspondance clé -> type de contrôle est une pure question d'affichage,
// tenue ici. Au-delà de cette liste (ex: les séparateurs), on retombe sur un simple champ texte.
// Les clés secrètes, elles, sont publiées par le serveur (widgetParams.secretKeys, voir
// models/system_setting.py) : c'est lui qui décide de ne jamais renvoyer leur valeur.
import { computed, ref, watch } from 'vue';
import { $gettext } from '../../i18n';

const NUMBER_FORMAT_OPTIONS = [
  { value: 'numerique', label: $gettext('Numérique') },
  { value: 'alphabetique', label: $gettext('Alphabétique') },
];

const SETTING_FIELD_TYPES: Record<string, { type: string; options?: typeof NUMBER_FORMAT_OPTIONS }> = {
  STANDARD_TIMESLOT_DURATION: { type: 'number' },
  DIVISION_PART_NAME_HAS_DIV_CODE: { type: 'boolean' },
  DIVISION_PART_NAME_HAS_SUBJECT_CODE: { type: 'boolean' },
  DIVISION_PART_NAME_NUMBER_FORMAT: { type: 'select', options: NUMBER_FORMAT_OPTIONS },
  GROUP_NAME_HAS_DIV_CODE: { type: 'boolean' },
  GROUP_NAME_HAS_SUBJECT_CODE: { type: 'boolean' },
  GROUP_NAME_NUMBER_FORMAT: { type: 'select', options: NUMBER_FORMAT_OPTIONS },
  MUTUALIZE_REDUCED_GROUPS_WITHOUT_ALIGNMENT: { type: 'boolean' },
};

const props = defineProps<{
  modelValue: string;
  field?: any;
  widgetParams?: { secretKeys?: string[] };
  disabled?: boolean;
  parentRecord?: { key?: string };
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31).
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void;
}>();

const config = computed(() => SETTING_FIELD_TYPES[props.parentRecord?.key || ''] || { type: 'text' });

const isSecret = computed(() => !!props.parentRecord?.key && (props.widgetParams?.secretKeys || []).includes(props.parentRecord.key));

// Saisie en cours d'un secret. Remise à vide dès que la valeur reçue n'est plus celle que l'on vient
// d'envoyer (enregistrement relu : le serveur renvoie le masque), pour ne jamais garder un secret à
// l'écran plus longtemps que nécessaire.
const typed = ref('');
let lastEmitted: string | null = null;
watch(() => props.modelValue, (value) => {
  if (value !== lastEmitted) typed.value = '';
});

const secretPlaceholder = computed(() => {
  // Tant que le champ porte la saisie non encore enregistrée, modelValue est en clair : on ne
  // l'affiche pas (typed n'est alors pas vide, et le placeholder reste caché).
  if (!props.modelValue || props.modelValue === lastEmitted) return $gettext('Aucune valeur enregistrée');
  return $gettext('Enregistrée (%{mask}) : saisir pour remplacer', { mask: props.modelValue });
});

function emitValue(value: string) {
  if (isSecret.value) lastEmitted = value;
  emit('update:modelValue', value);
}
</script>

<style scoped>
.secret-setting {
  display: flex;
  align-items: center;
  gap: 8px;
}

.secret-clear {
  flex-shrink: 0;
  background: none;
  border: none;
  padding: 0;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  text-decoration: underline;
  cursor: pointer;
}

.secret-clear:hover {
  color: var(--color-text);
}
</style>
