<template>
  <!-- Paramètre secret (declare_setting(..., secret=True), ex. une clé d'API) : le serveur n'en
       renvoie qu'un masque. Le champ reste vide, le masque sert d'indication, et ce que l'on tape
       remplace la valeur enregistrée. La valeur enregistrée n'est donc jamais affichable ; seule la
       saisie EN COURS peut être relue, par l'œil placé dans le même champ (audit § 3.11). -->
  <div v-if="isSecret" class="secret-setting">
    <span class="secret-input-wrapper">
      <input
        :id="inputId"
        :aria-describedby="describedBy"
        :aria-invalid="invalid ? 'true' : undefined"
        :aria-label="labelId ? undefined : ariaLabel"
        :type="revealed && typed ? 'text' : 'password'"
        autocomplete="new-password"
        :value="typed"
        class="form-input"
        :class="{ 'has-reveal': !!typed && !disabled }"
        :disabled="disabled"
        :placeholder="secretPlaceholder"
        @input="onSecretInput"
        @change="emitValue(typed)"
      />
      <!-- mousedown.prevent : le focus reste dans le champ, la saisie continue après le clic. -->
      <button
        v-if="typed && !disabled"
        type="button"
        class="secret-reveal"
        :aria-label="$gettext('Afficher la saisie')"
        :aria-pressed="revealed ? 'true' : 'false'"
        :title="revealed ? $gettext('Masquer la saisie') : $gettext('Afficher la saisie')"
        @mousedown.prevent
        @click="revealed = !revealed"
      >
        <BaseIcon :name="revealed ? 'eye-off' : 'eye'" />
      </button>
    </span>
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
  <!-- Booléen : même case à cocher que les champs booléens communs (audit § 3.6). -->
  <BaseCheckbox
    v-else-if="config.type === 'boolean'"
    :model-value="modelValue === 'true'"
    :disabled="disabled"
    :input-id="inputId"
    :label-id="labelId"
    :described-by="describedBy"
    :invalid="invalid"
    :aria-label="ariaLabel"
    @update:model-value="emitValue($event ? 'true' : 'false')"
  />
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
import BaseCheckbox from '../BaseCheckbox.vue';
import BaseIcon from '../BaseIcon.vue';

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
  // Nom accessible hors formulaire (cellule de liste : libellé de la colonne).
  ariaLabel?: string;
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
// Saisie en cours affichée en clair (œil). Retombe à faux dès que la saisie est vidée.
const revealed = ref(false);
let lastEmitted: string | null = null;
watch(() => props.modelValue, (value) => {
  if (value !== lastEmitted) typed.value = '';
});
watch(typed, (value) => {
  if (!value) revealed.value = false;
});

function onSecretInput(event: Event) {
  typed.value = (event.target as HTMLInputElement).value;
}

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

.secret-input-wrapper {
  position: relative;
  display: block;
  flex: 1;
  min-width: 0;
}

.secret-input-wrapper .form-input {
  width: 100%;
}

/* Place réservée à l'œil, pour que la saisie ne passe pas dessous. */
.secret-input-wrapper .form-input.has-reveal {
  padding-right: 36px;
}

.secret-reveal {
  position: absolute;
  top: 50%;
  right: 4px;
  transform: translateY(-50%);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: var(--target-min);
  min-height: var(--target-min);
  padding: 0;
  background: none;
  border: none;
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  cursor: pointer;
}

.secret-reveal:hover,
.secret-reveal[aria-pressed='true'] {
  color: var(--color-text);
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
