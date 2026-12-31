<template>
  <!-- Champ secret générique (widget « secret », ex. une clé d'API déclarée secret=True) : le serveur
       n'en renvoie qu'un masque. Le champ reste vide, le masque sert d'indication, et ce que l'on
       tape remplace la valeur enregistrée. La valeur enregistrée n'est donc jamais affichable ;
       seule la saisie EN COURS peut être relue, par l'œil placé dans le même champ (audit § 3.11). -->
  <div class="secret-setting">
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
</template>

<script setup lang="ts">
// Widget « secret » du registre (widgets/registry.ts) : saisie masquée d'une valeur que le serveur
// ne renvoie jamais en clair (masque `••••abcd`, voir SystemSetting._api_masked_values). Renvoyer
// le masque tel quel ne change rien côté serveur ; « Effacer » vide la valeur enregistrée.
import { computed, ref, watch } from 'vue';
import { $gettext } from '../../i18n';
import BaseIcon from '../BaseIcon.vue';
import type { RelationWidgetParams } from '../../utils/relationColumns';
import type { WidgetField } from './fields/fieldWidget';

const props = defineProps<{
  modelValue?: string | null;
  field?: WidgetField;
  widgetParams?: RelationWidgetParams;
  disabled?: boolean;
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31).
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
  ariaLabel?: string;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void;
}>();

// Saisie en cours. Remise à vide dès que la valeur reçue n'est plus celle que l'on vient d'envoyer
// (enregistrement relu : le serveur renvoie le masque), pour ne jamais garder un secret à l'écran
// plus longtemps que nécessaire.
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
  lastEmitted = value;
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
