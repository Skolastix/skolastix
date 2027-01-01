<template>
  <div class="image-field" role="group" :aria-labelledby="labelId" :aria-describedby="groupDescribedBy">
    <div class="image-field-body">
      <div class="image-field-frame">
        <template v-if="previewSrc">
          <!-- L'aperçu porte le ratio de l'image RÉELLEMENT stockée (voir onPreviewLoad) : une photo
               d'identité 35/45 s'affiche en 35/45, une image large en large. `object-fit: contain`
               en filet de sécurité — mieux vaut une bande vide qu'un visage rogné ou étiré.
               Le clic sur l'image est le raccourci souris ; le chemin clavier et lecteur d'écran est
               le bouton « Agrandir la photo » posé dans son coin (audit RGAA § 3.9). -->
          <img
            :src="previewSrc"
            class="image-field-preview"
            :style="previewStyle"
            :alt="photoAlt"
            @load="onPreviewLoad"
            @click="viewerOpen = true"
          />
          <button
            type="button"
            class="image-field-zoom"
            :title="$gettext('Agrandir la photo')"
            :aria-label="$gettext('Agrandir la photo')"
            @click.stop="viewerOpen = true"
          ><BaseIcon name="maximize" /></button>
        </template>
        <!-- Champ vide : une silhouette garde la place de la photo, pour que la fiche ne change pas
             de mise en page à l'ajout. Nommée pour un lecteur d'écran, qui sinon ne saurait pas
             qu'il n'y a pas de photo. -->
        <div
          v-else
          class="image-field-placeholder"
          :style="{ aspectRatio: String(ratio) }"
          role="img"
          :aria-label="$gettext('Aucune photo')"
        ><BaseIcon name="teacher" /></div>
      </div>

      <!-- Actions explicites, en toutes lettres (audit RGAA § 3.9) — rien en lecture seule : un champ
           non modifiable n'offre aucune action qui le modifierait (l'agrandissement reste permis). -->
      <div v-if="!disabled" class="image-field-actions">
        <BaseButton variant="secondary" size="sm" class="btn-webcam" @click.stop="captureOpen = true">
          <template #icon><BaseIcon name="camera" /></template>
          {{ $gettext('Prendre une photo') }}
        </BaseButton>
        <BaseButton
          variant="secondary"
          size="sm"
          class="btn-image-upload"
          :aria-describedby="sizeError ? errorId : undefined"
          @click.stop="browse"
        >
          <template #icon><BaseIcon name="upload" /></template>
          {{ hasValue ? $gettext('Remplacer…') : $gettext('Ajouter une photo…') }}
        </BaseButton>
        <BaseButton v-if="hasValue" variant="danger" size="sm" class="btn-image-remove" @click.stop="remove">
          <template #icon><BaseIcon name="trash" /></template>
          {{ $gettext('Supprimer') }}
        </BaseButton>
        <input ref="fileInput" type="file" accept="image/*" class="image-field-input" tabindex="-1" aria-hidden="true" @change="onFileChange" />
      </div>
    </div>

    <!-- Même traitement que BinaryFileField : l'erreur de taille s'affiche dans la page, annoncée. -->
    <p v-if="sizeError" :id="errorId" class="image-field-error" role="alert">
      <BaseIcon name="alert-triangle" />
      <span>{{ sizeError }}</span>
    </p>

    <!-- Visionneuse : la photo en grand, pour vérifier un visage sans l'ouvrir ailleurs. BaseModal
         apporte le dialogue nommé, le focus piégé, Échap et le retour du focus au bouton. -->
    <BaseModal v-model="viewerOpen" :title="photoAlt" maxWidth="720px">
      <div class="image-viewer">
        <img v-if="previewSrc" :src="previewSrc" class="image-viewer-img" :alt="photoAlt" />
      </div>
      <template #footer>
        <BaseButton variant="secondary" @click="download">
          <template #icon><BaseIcon name="download" /></template>
          {{ $gettext('Télécharger') }}
        </BaseButton>
      </template>
    </BaseModal>

    <WebcamCaptureModal
      v-if="!disabled"
      v-model="captureOpen"
      :ratio="ratio"
      :outputWidth="outputWidth"
      @capture="onCapture"
    />
  </div>
</template>

<script setup lang="ts">
// Widget spécialisé sélectionné via info={"widget": "image"} sur un champ binaire générique (voir
// BinaryFileField.vue et architecture.md) : un aperçu agrandissable, la capture par webcam et des
// actions explicites (« Prendre une photo », « Remplacer… », « Supprimer »). La lecture du fichier,
// le contrôle de taille, le téléchargement et l'effacement annulable sont ceux de BinaryFileField,
// importés plutôt que dupliqués.
// Enregistré dans widgets/registry.ts, contexts: ['form'] uniquement — une liste (GenericList.vue)
// n'affiche jamais l'image elle-même, seulement un badge de présence.
//
// `widgetParams` (déclarables dans le dict `info` du modèle ou dans ui.json) :
// - `photoRatio` : largeur/hauteur de la photo capturée. Défaut 35/45, le format d'une photo
//   d'identité française et européenne.
// - `photoWidth` : largeur en pixels de l'image produite (défaut 350, soit 250 dpi en 35×45 mm).
import { computed, ref, useId } from 'vue';
import BaseIcon from '../BaseIcon.vue';
import BaseButton from '../BaseButton.vue';
import BaseModal from '../BaseModal.vue';
import {
  type BinaryValue, downloadBinary, fileSizeError, notifyUndoableClear, readFileAsBinary,
} from './BinaryFileField.vue';
import WebcamCaptureModal from './WebcamCaptureModal.vue';
import { ID_PHOTO_OUTPUT_WIDTH, ID_PHOTO_RATIO } from './photoCrop';
import { $gettext } from '../../i18n';
import type { RelationWidgetParams } from '../../utils/relationColumns';
import type { WidgetField } from './fields/fieldWidget';

const props = defineProps<{
  modelValue?: BinaryValue | null;
  field?: WidgetField;
  widgetParams?: RelationWidgetParams;
  disabled?: boolean;
  parentRecord?: Record<string, unknown>;
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31).
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: BinaryValue | null): void;
}>();

const captureOpen = ref(false);
const viewerOpen = ref(false);
const naturalRatio = ref<number | null>(null);
const fileInput = ref<HTMLInputElement | null>(null);
const sizeError = ref('');
const errorId = `${useId()}-error`;

const ratio = computed<number>(() => props.widgetParams?.photoRatio || ID_PHOTO_RATIO);
const outputWidth = computed<number>(() => props.widgetParams?.photoWidth || ID_PHOTO_OUTPUT_WIDTH);
const hasValue = computed(() => !!props.modelValue?.data_base64);

const groupDescribedBy = computed(() =>
  [props.describedBy, sizeError.value ? errorId : ''].filter(Boolean).join(' ') || undefined,
);

const previewSrc = computed(() => {
  if (!props.modelValue?.data_base64) return null;
  return `data:${props.modelValue.mime_type || 'image/png'};base64,${props.modelValue.data_base64}`;
});

// Ratio lu sur l'image chargée, pas déduit du format de capture : le champ peut très bien contenir
// une image choisie par « Remplacer… », qui n'a aucune raison d'être au format photo d'identité.
// Tant qu'elle n'est pas chargée, on retombe sur le ratio de capture — jamais sur un carré, qui
// ferait sauter l'aperçu de forme au premier rendu.
const previewStyle = computed(() => ({ aspectRatio: String(naturalRatio.value ?? ratio.value) }));

function onPreviewLoad(event: Event) {
  const img = event.target as HTMLImageElement;
  if (img.naturalWidth && img.naturalHeight) {
    naturalRatio.value = img.naturalWidth / img.naturalHeight;
  }
}

// Texte alternatif de la photo (RGAA 1.2) : c'est une information (le visage de la personne), pas
// une décoration — « Photo de Léa Martin » quand l'enregistrement est nommé. Sert aussi de titre à
// la visionneuse.
const photoAlt = computed(() => {
  const record = props.parentRecord || {};
  const name = record.display_name || [record.first_name, record.last_name].filter(Boolean).join(' ') || record.name;
  return name ? $gettext('Photo de %{name}', { name: String(name) }) : $gettext('Photo');
});

function setValue(value: BinaryValue | null) {
  sizeError.value = '';
  // Une nouvelle image a son propre ratio : l'ancien ne doit pas s'appliquer avant son chargement.
  naturalRatio.value = null;
  emit('update:modelValue', value);
}

function browse() {
  fileInput.value?.click();
}

async function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = '';
  if (!file) return;
  const error = fileSizeError(file);
  if (error) {
    sizeError.value = error;
    return;
  }
  setValue(await readFileAsBinary(file));
}

function onCapture(value: BinaryValue) {
  setValue(value);
}

// Suppression immédiate, annulable depuis la notification (« Annuler » remet la photo).
function remove() {
  const previous = props.modelValue;
  setValue(null);
  if (previous) notifyUndoableClear($gettext('Photo supprimée.'), () => setValue(previous));
}

function download() {
  downloadBinary(props.modelValue);
}
</script>

<style scoped>
.image-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  width: 100%;
}

.image-field-body {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
}

/* Cadre ajusté à l'image : il porte le bouton d'agrandissement dans son coin. */
.image-field-frame {
  position: relative;
  flex-shrink: 0;
  max-width: 60%;
  line-height: 0;
}

.image-field-preview {
  /* Deux PLAFONDS, aucune dimension imposée : l'image prend sa taille naturelle, réduite si elle
     dépasse la hauteur d'aperçu ou la largeur disponible — dans les deux cas proportionnellement,
     la largeur se déduisant du ratio réel de l'image (voir previewStyle). Une `height` fixe
     convenait à une photo d'identité (plus haute que large) et donnait, pour une image
     panoramique, une boîte 285×140 au ratio 2,03 pour une image au ratio 4. */
  display: block;
  max-height: 140px;
  max-width: 100%;
  height: auto;
  width: auto;
  object-fit: contain;
  border-radius: var(--radius-control);
  border: 1px solid var(--color-border);
  background: var(--color-bg-subtle);
  cursor: zoom-in;
}

.image-field-zoom {
  --icon-size: 14px;
  position: absolute;
  right: 4px;
  bottom: 4px;
  display: inline-grid;
  place-items: center;
  min-width: var(--target-min);
  min-height: var(--target-min);
  padding: 2px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  color: var(--color-text);
  cursor: pointer;
  box-shadow: var(--shadow-sm);
}

.image-field-zoom:hover {
  background: var(--color-hover);
}

.image-field-placeholder {
  --icon-size: 40px;
  display: grid;
  place-items: center;
  height: 140px;
  border-radius: var(--radius-control);
  border: 1px solid var(--color-border);
  background: var(--color-bg-subtle);
  color: var(--color-text-muted);
}

.image-field-actions {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 6px;
  min-width: 0;
}

.image-field-actions :deep(.btn) {
  justify-content: flex-start;
}

.image-field-input {
  display: none;
}

.image-field-error {
  --icon-size: 14px;
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 0;
  font-size: var(--text-sm);
  color: var(--color-danger);
}

.image-field-error :deep(svg) {
  flex-shrink: 0;
  margin-top: 2px;
}

.image-viewer {
  display: flex;
  justify-content: center;
}

.image-viewer-img {
  display: block;
  max-width: 100%;
  max-height: 70vh;
  object-fit: contain;
  border-radius: var(--radius-control);
}
</style>
