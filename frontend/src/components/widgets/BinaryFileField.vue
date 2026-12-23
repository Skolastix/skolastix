<template>
  <div class="binary-field" role="group" :aria-labelledby="labelId" :aria-describedby="describedBy">
    <!-- L'action d'ouverture vient EN PREMIER, et porte son nom en toutes lettres : c'est la seule
         action toujours disponible, et la seule qui ait un sens quand le champ est encore vide.
         Une icône seule, rejetée tout à droite par le nom de fichier extensible, se lisait mal. -->
    <button v-if="!disabled" type="button" class="btn-binary-browse" @click.stop="browse">{{ $gettext('Parcourir…') }}</button>
    <span class="binary-field-name" :title="modelValue?.filename || ''">
      {{ modelValue?.filename || $gettext('Aucun fichier') }}
    </span>
    <button v-if="hasValue" type="button" class="btn-binary-action" :title="$gettext('Télécharger')" :aria-label="$gettext('Télécharger')" @click.stop="download"><BaseIcon name="download" /></button>
    <button v-if="hasValue && !disabled" type="button" class="btn-binary-action" :title="$gettext('Effacer')" :aria-label="$gettext('Effacer')" @click.stop="clear"><BaseIcon name="trash" /></button>
    <input ref="fileInput" type="file" class="binary-field-input" @change="onFileChange" />
  </div>
</template>

<script setup lang="ts">
import BaseIcon from '../BaseIcon.vue';
// Widget par défaut de tout champ binaire générique (info={"type": "binary"}) : un fichier
// quelconque, stocké côté modèle sous la forme {filename, mime_type, data_base64} (voir
// architecture.md, champ binaire générique). Sert de base à ImageField.vue (widget="image"), qui
// se contente d'ajouter un aperçu au-dessus de ce même composant plutôt que de dupliquer la
// logique Télécharger/Effacer/Parcourir.
import { computed, ref } from 'vue';
import { getMaxUploadMb } from '../../services/api';
import { $gettext } from '../../i18n';

export interface BinaryValue {
  filename: string;
  mime_type: string;
  data_base64: string;
}

const props = defineProps<{
  modelValue?: BinaryValue | null;
  disabled?: boolean;
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31).
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: BinaryValue | null): void;
}>();

const fileInput = ref<HTMLInputElement | null>(null);
const hasValue = computed(() => !!props.modelValue?.data_base64);

function browse() {
  fileInput.value?.click();
}

function clear() {
  emit('update:modelValue', null);
}

function download() {
  if (!props.modelValue?.data_base64) return;
  const link = document.createElement('a');
  link.href = `data:${props.modelValue.mime_type || 'application/octet-stream'};base64,${props.modelValue.data_base64}`;
  link.download = props.modelValue.filename || $gettext('fichier');
  link.click();
}

function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  // Contrôle de CONFORT uniquement (voir backend/app/core/upload_limits.py) : la limite qui fait
  // foi est celle du serveur, qui refuse le corps en 413 avant même de le lire. L'intérêt ici est
  // de ne pas charger un fichier énorme en mémoire (readAsDataURL) pour rien, et de dire tout de
  // suite ce qui ne va pas. Limite inconnue (whoami pas encore répondu) : on laisse passer.
  const limitMb = getMaxUploadMb();
  if (limitMb !== null && file.size > limitMb * 1024 * 1024) {
    window.alert($gettext('« %{name} » dépasse la taille maximale autorisée (%{limit} Mo).', { name: file.name, limit: limitMb }));
    input.value = '';
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    const result = reader.result as string;
    const base64 = result.split(',')[1] || '';
    emit('update:modelValue', { filename: file.name, mime_type: file.type || 'application/octet-stream', data_base64: base64 });
  };
  reader.readAsDataURL(file);
  input.value = '';
}
</script>

<style scoped>
.binary-field {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  width: 100%;
}

.binary-field-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

/* Un vrai bouton, pas une icône : bordé et nommé, comme .btn-secondary du design system, mais
   compact — ce widget vit dans une cellule de formulaire, où la hauteur d'un .btn standard
   (padding 10px) déformerait la ligne. */
.btn-binary-browse {
  flex-shrink: 0;
  background: transparent;
  border: 1px solid var(--color-accent);
  color: var(--color-accent);
  cursor: pointer;
  font-family: var(--font-sans);
  font-size: var(--text-xs);
  font-weight: 600;
  padding: 3px 10px;
  border-radius: var(--radius-control);
  line-height: 1.4;
  transition: background-color var(--transition-fast);
}

.btn-binary-browse:hover {
  background-color: color-mix(in srgb, var(--color-accent) 8%, transparent);
}

.btn-binary-action {
  flex-shrink: 0;
  background: none;
  border: none;
  cursor: pointer;
  font-size: var(--text-sm);
  padding: 2px 4px;
  border-radius: var(--radius-control);
  line-height: 1;
}

.btn-binary-action:hover {
  background-color: var(--color-bg-subtle);
}

.binary-field-input {
  display: none;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.btn-binary-action { --icon-size: 15px; display: inline-grid; place-items: center; min-width: var(--target-min); min-height: var(--target-min); padding: 0; min-width: 30px; min-height: 30px; }
</style>
