<template>
  <div
    class="binary-field"
    role="group"
    :aria-labelledby="labelId"
    :aria-describedby="groupDescribedBy"
  >
    <!-- Zone de dépôt (audit RGAA § 3.10) : la ligne entière accepte un fichier glissé depuis le
         bureau. C'est un raccourci pour la souris, pas le seul chemin : « Parcourir… » reste le
         bouton atteignable au clavier, et le seul annoncé aux lecteurs d'écran. -->
    <div
      class="binary-field-row"
      :class="{ 'is-droppable': !disabled, 'is-drag-over': dragOver }"
      @dragenter.prevent="onDragEnter"
      @dragover.prevent="onDragOver"
      @dragleave="onDragLeave"
      @drop.prevent="onDrop"
    >
      <!-- L'action d'ouverture vient EN PREMIER, et porte son nom en toutes lettres : c'est la seule
           action toujours disponible, et la seule qui ait un sens quand le champ est encore vide.
           Une icône seule, rejetée tout à droite par le nom de fichier extensible, se lisait mal. -->
      <button
        v-if="!disabled"
        type="button"
        class="btn-binary-browse"
        :aria-describedby="sizeError ? errorId : undefined"
        @click.stop="browse"
      >{{ $gettext('Parcourir…') }}</button>
      <span class="binary-field-name" :class="{ 'is-empty': !modelValue?.filename }" :title="modelValue?.filename || ''">
        <template v-if="modelValue?.filename">{{ modelValue.filename }}</template>
        <template v-else-if="disabled">{{ $gettext('Aucun fichier') }}</template>
        <!-- Champ vide et modifiable : on dit qu'on peut déposer, et jusqu'à quelle taille — le
             visiteur l'apprend avant de choisir, plutôt qu'après un refus. -->
        <template v-else>
          {{ $gettext('Déposez un fichier ici') }}
          <span v-if="limitMb !== null" class="binary-field-limit">{{ $gettext('(%{limit} Mo au plus)', { limit: limitMb }) }}</span>
        </template>
      </span>
      <button
        v-if="hasValue"
        type="button"
        class="btn-binary-action"
        :title="downloadLabel"
        :aria-label="downloadLabel"
        @click.stop="download"
      ><BaseIcon name="download" /></button>
      <button
        v-if="hasValue && !disabled"
        type="button"
        class="btn-binary-action"
        :title="clearLabel"
        :aria-label="clearLabel"
        @click.stop="clear"
      ><BaseIcon name="trash" /></button>
      <input ref="fileInput" type="file" class="binary-field-input" tabindex="-1" aria-hidden="true" @change="onFileChange" />
    </div>

    <!-- Erreur DANS la page, plus de window.alert (incohérent avec les notifications, et bloquant) :
         annoncée (`role="alert"`) et reliée au champ par aria-describedby. -->
    <p v-if="sizeError" :id="errorId" class="binary-field-error" role="alert">
      <BaseIcon name="alert-triangle" />
      <span>{{ sizeError }}</span>
    </p>
  </div>
</template>

<script lang="ts">
// Briques partagées avec ImageField.vue (widget="image") : lecture d'un fichier, contrôle de taille
// et téléchargement — une seule implémentation pour les deux widgets.
import { getMaxUploadMb } from '../../services/api';
import { $gettext } from '../../i18n';
import { useNotificationStore } from '../../stores/notifications';

export interface BinaryValue {
  filename: string;
  mime_type: string;
  data_base64: string;
}

/**
 * Message d'erreur si le fichier dépasse la limite d'envoi, sinon null.
 *
 * Contrôle de CONFORT uniquement (voir backend/app/core/upload_limits.py) : la limite qui fait foi
 * est celle du serveur, qui refuse le corps en 413 avant même de le lire. L'intérêt ici est de ne
 * pas charger un fichier énorme en mémoire (readAsDataURL) pour rien, et de dire tout de suite ce
 * qui ne va pas. Limite inconnue (whoami pas encore répondu) : on laisse passer.
 */
export function fileSizeError(file: File): string | null {
  const limitMb = getMaxUploadMb();
  if (limitMb !== null && file.size > limitMb * 1024 * 1024) {
    return $gettext('« %{name} » dépasse la taille maximale autorisée (%{limit} Mo).', { name: file.name, limit: limitMb });
  }
  return null;
}

/** Lit un fichier choisi ou déposé sous la forme stockée par le modèle ({filename, mime_type, data_base64}). */
export function readFileAsBinary(file: File): Promise<BinaryValue> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result as string;
      resolve({
        filename: file.name,
        mime_type: file.type || 'application/octet-stream',
        data_base64: result.split(',')[1] || '',
      });
    };
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

/** Fait télécharger la valeur au navigateur, sous son nom de fichier. */
export function downloadBinary(value: BinaryValue | null | undefined): void {
  if (!value?.data_base64) return;
  const link = document.createElement('a');
  link.href = `data:${value.mime_type || 'application/octet-stream'};base64,${value.data_base64}`;
  link.download = value.filename || $gettext('fichier');
  link.click();
}

/**
 * Effacement annulable (audit RGAA § 3.10) : plutôt qu'une confirmation préalable, qui ralentit
 * l'utilisateur aguerri à chaque fois, l'effacement est immédiat et une notification propose
 * « Annuler » pendant quelques secondes, qui remet la valeur précédente.
 *
 * Le store est appelé ici, au moment de l'effacement, et non à la création du composant : le widget
 * reste montable sans Pinia (tests, aperçus), et l'application en a toujours un actif.
 */
export function notifyUndoableClear(message: string, restore: () => void): void {
  useNotificationStore().showNotification('info', message, {
    action: { label: $gettext('Annuler'), handler: restore },
  });
}
</script>

<script setup lang="ts">
import BaseIcon from '../BaseIcon.vue';
// Widget par défaut de tout champ binaire générique (info={"type": "binary"}) : un fichier
// quelconque, stocké côté modèle sous la forme {filename, mime_type, data_base64} (voir
// architecture.md, champ binaire générique). ImageField.vue (widget="image") réutilise ses
// briques exportées ci-dessus (lecture, taille, téléchargement, effacement annulable).
import { computed, ref, useId } from 'vue';
import type { FieldWidgetProps } from './fields/fieldWidget';

// Éditeur du type `binary` du registre (widgets/fields/fieldWidget.ts) : contrat commun des types
// simples, dont l'accessibilité (inputId, labelId, describedBy, invalid — architecture.md § 31).
const props = defineProps<Omit<FieldWidgetProps, 'modelValue'> & { modelValue?: BinaryValue | null }>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: BinaryValue | null): void;
}>();

const fileInput = ref<HTMLInputElement | null>(null);
const sizeError = ref('');
const dragOver = ref(false);
const errorId = `${useId()}-error`;
const hasValue = computed(() => !!props.modelValue?.data_base64);
// Lue à chaque rendu : la limite arrive avec whoami, éventuellement après le premier affichage.
const limitMb = computed(() => getMaxUploadMb());

const groupDescribedBy = computed(() =>
  [props.describedBy, sizeError.value ? errorId : ''].filter(Boolean).join(' ') || undefined,
);

// Noms des boutons-icônes complétés du nom du fichier (« Télécharger rapport.pdf ») : hors de leur
// contexte visuel (liste des boutons d'un lecteur d'écran), « Télécharger » seul ne dit pas quoi.
const downloadLabel = computed(() => props.modelValue?.filename
  ? $gettext('Télécharger %{name}', { name: props.modelValue.filename })
  : $gettext('Télécharger'));
const clearLabel = computed(() => props.modelValue?.filename
  ? $gettext('Effacer %{name}', { name: props.modelValue.filename })
  : $gettext('Effacer'));

function browse() {
  fileInput.value?.click();
}

function clear() {
  const previous = props.modelValue;
  sizeError.value = '';
  emit('update:modelValue', null);
  if (!previous) return;
  notifyUndoableClear(
    previous.filename
      ? $gettext('%{name} effacé.', { name: previous.filename })
      : $gettext('Fichier effacé.'),
    () => emit('update:modelValue', previous),
  );
}

function download() {
  downloadBinary(props.modelValue);
}

async function setFile(file: File) {
  const error = fileSizeError(file);
  if (error) {
    sizeError.value = error;
    return;
  }
  sizeError.value = '';
  emit('update:modelValue', await readFileAsBinary(file));
}

function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = '';
  if (file) setFile(file);
}

// Glisser-déposer. Le compteur évite le clignotement du survol : `dragleave` part aussi quand le
// pointeur passe d'un enfant de la zone à un autre, pas seulement quand il la quitte.
let dragDepth = 0;

function onDragEnter() {
  if (props.disabled) return;
  dragDepth++;
  dragOver.value = true;
}

function onDragOver(e: DragEvent) {
  if (e.dataTransfer) e.dataTransfer.dropEffect = props.disabled ? 'none' : 'copy';
}

function onDragLeave() {
  if (props.disabled) return;
  dragDepth = Math.max(0, dragDepth - 1);
  if (dragDepth === 0) dragOver.value = false;
}

function onDrop(e: DragEvent) {
  dragDepth = 0;
  dragOver.value = false;
  if (props.disabled) return;
  const file = e.dataTransfer?.files?.[0];
  if (file) setFile(file);
}
</script>

<style scoped>
.binary-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  width: 100%;
}

.binary-field-row {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  width: 100%;
  border: 1px dashed transparent;
  border-radius: var(--radius-control);
  transition: border-color var(--transition-fast), background-color var(--transition-fast);
}

/* Le pointillé n'apparaît que pendant le survol d'un glisser : affiché en permanence, il
   alourdirait chaque champ fichier du formulaire pour un usage occasionnel. */
.binary-field-row.is-drag-over {
  border-color: var(--color-accent);
  background-color: var(--color-accent-subtle);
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

.binary-field-name.is-empty {
  color: var(--color-text-muted);
}

.binary-field-limit {
  font-size: var(--text-xs);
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

/* Icônes du jeu commun (BaseIcon, R5) et cibles d'au moins 24 px (R6) */
.btn-binary-action {
  --icon-size: 15px;
  flex-shrink: 0;
  display: inline-grid;
  place-items: center;
  min-width: 30px;
  min-height: 30px;
  padding: 0;
  background: none;
  border: none;
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  cursor: pointer;
  line-height: 1;
}

.btn-binary-action:hover {
  background-color: var(--color-bg-subtle);
  color: var(--color-text);
}

.binary-field-input {
  display: none;
}

.binary-field-error {
  --icon-size: 14px;
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 0;
  font-size: var(--text-sm);
  color: var(--color-danger);
}

.binary-field-error :deep(svg) {
  flex-shrink: 0;
  margin-top: 2px;
}
</style>
