<template>
  <!-- Fiche générique (architecture.md § 15.AX) : orchestrateur de l'en-tête (FormHeader), de la
       grille des champs (form/FormLayoutGrid.vue), de l'état de saisie (form/useFormState.ts) et
       des actions (form/useFormActions.ts). En panneau (`inline`) ou en fenêtre.
       headless : rend uniquement la popin du wizard (BaseModal ci-dessous, hors de ce bloc), sans
       le formulaire/l'en-tête/les boutons — pour un déclenchement direct d'une action de menu (voir
       formConfig.autoOpenActionId) qui ne doit rien afficher tant que le wizard n'est pas ouvert. -->
  <!-- En fenêtre, la fiche est placée en fin de page (comme BaseModal, même z-index) : ouverte depuis
       une fenêtre de liste (bouton « Détail », ouverture d'une relation), elle passe devant elle, la
       dernière ouverte au-dessus (2026-12-31 : elle s'ouvrait derrière). -->
  <Teleport to="body" :disabled="inline">
  <div v-if="!headless" :class="inline ? 'inline-form-container' : 'generic-form-overlay'">
    <div
      ref="dialogRef"
      :class="inline ? 'generic-form-inline' : ['generic-form-modal', 'glass-morphism', { 'generic-form-modal--wide': wide }]"
      :role="inline ? undefined : 'dialog'"
      :aria-modal="inline ? undefined : 'true'"
      :aria-labelledby="inline ? undefined : `${formId}-title`"
      :tabindex="inline ? undefined : -1"
    >
      <!-- Enregistrer et Annuler n'apparaissent, dans le panneau, que s'il y a quelque chose à
           enregistrer ou à abandonner (saisie en cours, ou création). Sans titre ni actions (étape
           d'assistant sans titre, dont la fenêtre porte déjà le nom), pas d'en-tête vide. -->
      <FormHeader
        v-if="headerTitle || actionsInHeader || !inline"
        :title="headerTitle"
        :formId="formId"
        :inline="inline"
        :actionsInHeader="actionsInHeader"
        :menuItems="headerMenuItems"
        :highlightedItems="highlightedActions.map((a) => ({ id: `action:${a.id}`, label: String(a.label || a.name || '') }))"
        :menuPending="headerMenuPending"
        :showCancel="showCancel"
        :showSave="showSave"
        :saving="saving"
        :isDirty="isDirty"
        @menu-select="onHeaderMenuSelect"
        @cancel="handleCancel"
      />

      <form :id="formId" ref="formRef" @submit.prevent="handleSubmit" @invalid.capture="onFormInvalid" class="form-body">
        <div v-if="isMultiEdit" class="multi-edit-banner">
          <BaseIcon name="edit" class="multi-edit-banner-icon" />
          <div class="multi-edit-banner-content">
            <div class="multi-edit-banner-title">{{ $ngettext('Modification groupée (%{count} éléments)', 'Modification groupée (%{count} éléments)', selectedRecords?.length ?? 0, { count: selectedRecords?.length ?? '' }) }}</div>
            <div class="multi-edit-banner-text">
              {{ $gettext('Seuls les champs marqués du badge') }} <span class="field-modified-badge-inline"><BaseIcon name="edit" /> {{ $gettext('Modifié') }}</span> {{ $gettext('seront enregistrés pour tous les éléments sélectionnés. Les autres resteront inchangés.') }}
            </div>
          </div>
        </div>

        <p v-if="isEditableForm && hasRequiredFields" class="form-required-legend">
          {{ $gettext('Les champs marqués d\'un astérisque (*) sont obligatoires.') }}
        </p>

        <!-- Sommaire des rubriques (formConfig.outline, architecture.md § 28.I) : les groupes titrés
             du premier niveau, à gauche ; un clic fait défiler jusqu'au groupe, et chaque entrée
             compte ses champs modifiés non enregistrés. -->
        <div v-if="outlineGroups.length > 1" class="form-outline-layout">
          <nav class="form-outline" :aria-label="$gettext('Rubriques')">
            <button
              v-for="(group, groupIndex) in outlineGroups"
              :key="group.id"
              type="button"
              class="form-outline-item"
              :class="{ 'is-active': activeOutlineId ? activeOutlineId === group.id : groupIndex === 0 }"
              :aria-current="(activeOutlineId ? activeOutlineId === group.id : groupIndex === 0) ? 'true' : undefined"
              @click="scrollToOutlineGroup(group)"
            >
              <span class="form-outline-label">{{ group.label }}</span>
              <span
                v-if="group.modified > 0"
                class="form-outline-count"
                :aria-label="$ngettext('%{count} réglage modifié', '%{count} réglages modifiés', group.modified, { count: group.modified })"
              >{{ group.modified }}</span>
            </button>
          </nav>
          <div ref="outlineContentRef" class="form-outline-content" @scroll.passive="onOutlineScroll">
            <FormLayoutGrid v-bind="gridProps" />
          </div>
        </div>
        <FormLayoutGrid v-else v-bind="gridProps" />

        <!-- Pied de page d'actions : seulement quand les actions ne sont pas dans l'en-tête
             (actionsPlacement="footer" — l'assistant, qui y met « Précédent / Suivant »). -->
        <div v-if="!actionsInHeader" class="form-actions">
          <!-- Point d'extension générique, tout à gauche de la ligne d'actions : GenericForm ne
               sait pas ce qui s'y trouve (ex: GenericWizard.vue y place son bouton "Précédent"). -->
          <slot name="actions-start"></slot>
          <BaseButton v-if="localModel && localModel.id && !isMultiEdit && isDeletableForm" type="button" variant="danger" class="btn-delete" @click="handleDelete">
            {{ $gettext('Supprimer') }}
          </BaseButton>

          <!-- Actions dynamiques métier du modèle -->
          <template v-if="localModel && localModel.id && !isMultiEdit">
            <BaseButton
              v-for="action in formActions"
              :key="action.id"
              type="button"
              variant="success"
              @click="handleActionClick(action)"
            >
              {{ action.label || action.name }}
            </BaseButton>
          </template>

          <!-- Impression (voir architecture.md §22) : bouton unique, quelle que soit la portée
               (enregistrement courant, ou sélection de l'édition groupée — resolvePrintIds). -->
          <ReportPrintMenu
            v-if="canPrint"
            :actions="reportActions"
            :resolve-ids="resolvePrintIds"
          />

          <BaseButton type="button" variant="secondary" @click="handleCancel">
            {{ $gettext('Annuler') }}
          </BaseButton>
          <BaseButton v-if="isEditableForm" type="submit" variant="primary">
            {{ props.submitLabel || $gettext('Enregistrer') }}
          </BaseButton>
        </div>
      </form>
    </div>
  </div>
  </Teleport>

  <!-- Largeur : `dialogWidth` de l'action (assistant court, à une colonne de réglages), sinon la
       grande fenêtre des assistants à tableaux. Un assistant entièrement à part déclarerait son
       `component` (table componentsMap, vide aujourd'hui) au lieu de `steps`. -->
  <BaseModal v-model="showWizard" :title="activeActionTitle" :maxWidth="activeAction?.dialogWidth || '1600px'">
    <component
      v-if="showWizard && activeAction"
      :is="activeAction.component ? componentsMap[activeAction.component] : GenericWizard"
      :recordId="localModel.id"
      :model="localModel"
      :resourceKey="resourceKey"
      :steps="activeAction.steps"
      :cancelRpc="activeAction.cancelRpc"
      :rpcOverride="props.rpcOverride"
      @cancel="showWizard = false"
      @success="onWizardSuccess"
    />
  </BaseModal>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, provide, reactive, ref, useId, watch, type Component } from 'vue';
import BaseIcon from './BaseIcon.vue';
import BaseButton from './BaseButton.vue';
import BaseModal from './BaseModal.vue';
import GenericWizard from './widgets/GenericWizard.vue';
import ReportPrintMenu from './widgets/ReportPrintMenu.vue';
import FormHeader from './form/FormHeader.vue';
import FormLayoutGrid from './form/FormLayoutGrid.vue';
import { FORM_CONTEXT } from './form/formContext';
import { buildLayoutTree, containsRequired, isFieldModified, layoutFieldKeys, type LayoutPathStep } from './form/formLayout';
import { useFormState } from './form/useFormState';
import { useFormActions } from './form/useFormActions';
import type { FormConfig, FieldDef, LayoutElement } from './form/formTypes';
import { useDialogFocus } from '../composables/useDialogFocus';
import { setPageRecord } from '../composables/usePageTitle';
import { registerUnsavedChanges } from '../composables/useUnsavedChanges';
import { useRevealInPanel } from '../composables/usePanelFocus';
import { $gettext, $ngettext } from '../i18n';
import { useNotificationStore } from '../stores/notifications';

const props = defineProps<{
  title: string;
  // Fenêtre large (fiche ouverte par le bouton « Détail » d'une liste) ; sans effet en panneau.
  wide?: boolean;
  fields: FieldDef[];
  modelValue: Record<string, any>;
  inline?: boolean;
  formConfig?: FormConfig;
  selectedRecords?: any[];
  resourceKey?: string;
  // Libellé du bouton de soumission (défaut "Enregistrer") — utilisé par GenericWizard.vue, qui
  // réutilise GenericForm tel quel pour rendre chaque étape, avec un libellé propre à l'étape
  // ("Suivant", "Générer l'aperçu", "Enregistrer définitivement"...).
  submitLabel?: string;
  // N'affiche ni le formulaire ni son en-tête/boutons — seule la popin du wizard (déclenchée par
  // formConfig.autoOpenActionId) reste visible. Pour une action de menu pure qui ne doit rien
  // changer à l'écran tant que le wizard n'est pas ouvert (voir App.vue, onTriggerAction).
  headless?: boolean;
  // Relayé tel quel à GenericWizard.vue (voir son commentaire) — seul hook générique permettant à
  // un appelant de remplacer le RPC réel d'une étape (mode client WASM, plan_migration_multi_
  // solver.md §5.x), sans que ce composant n'ait besoin de connaître ce cas particulier.
  rpcOverride?: (rpc: string, kwargs: Record<string, any>) => Promise<any>;
  // Où sont les boutons d'action (voir architecture.md § 15.AH) : dans l'en-tête (défaut — menu
  // « Actions », Supprimer, Annuler, Enregistrer en icônes) ou en pied de page (GenericWizard.vue,
  // qui y place « Précédent » et un bouton de soumission libellé selon l'étape).
  actionsPlacement?: 'header' | 'footer';
  // Enregistre lui-même la saisie et dit si cela a abouti — à la place de l'évènement `submit`,
  // dont l'émetteur ne peut pas connaître l'issue. Un refus du serveur est LEVÉ (pas affiché par le
  // parent) : la fiche l'affiche elle-même, champ par champ pour une erreur de validation
  // (`VALIDATION_ERROR`, `details.fields`), en notification sinon (voir submitForm). `false` : échec
  // déjà signalé par le parent. Fourni par l'écran pour les fiches
  // d'enregistrement : le formulaire peut alors savoir quand sa saisie est réellement enregistrée,
  // et s'inscrit à la garde des modifications non enregistrées (voir useUnsavedChanges.ts,
  // architecture.md § 15.AI), qui a besoin de pouvoir l'enregistrer depuis sa boîte de dialogue.
  saveHandler?: (value: Record<string, any>) => Promise<boolean>;
  // Le parent sait dupliquer (écoute `duplicate`) et le modèle le permet (schéma, droit de
  // création) : le menu « Actions » propose « Dupliquer » (voir architecture.md § 15.AM).
  duplicable?: boolean;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: Record<string, any>): void;
  (e: 'submit', value: Record<string, any>): void;
  (e: 'cancel'): void;
  (e: 'delete', value: Record<string, any>): void;
  // Édition groupée : supprimer tous les enregistrements sélectionnés (voir architecture.md § 15.AJ).
  (e: 'delete-many', records: Record<string, any>[]): void;
  // Dupliquer l'enregistrement affiché, ou ceux de l'édition groupée (architecture.md § 15.AM).
  (e: 'duplicate', records: Record<string, any>[]): void;
  // Relayé tel quel depuis GenericWizard.vue (voir startsBackgroundJob) — l'écran l'écoute pour
  // suivre un calcul lancé en arrière-plan par l'assistant soumis.
  (e: 'wizard-success', payload: { startsBackgroundJob: boolean }): void;
}>();

const formId = `generic-form-${useId()}`;
const notificationStore = useNotificationStore();

// Panneaux empilés (téléphone, usePanelFocus.ts) : une fiche ouverte ou en création se montre.
useRevealInPanel(() => props.modelValue?.id ?? 'new');

// --- État de saisie (brouillon, état enregistré, onchange, requis) ---
const {
  localModel, initialModelValue, pristineValues, isEditableForm, isMultiEdit, isDirty, isCreating,
  fieldErrors, resetPristine, validateRequiredFields, showServerFieldErrors, buildSubmitPayload, discardChanges,
} = useFormState(props, (value) => emit('update:modelValue', value));

// --- Actions (menu de l'en-tête, pied de page, assistant ouvert) ---
const {
  showWizard, activeAction, activeActionTitle, formActions, highlightedActions, reportActions, canPrint, actionsInHeader,
  isDeletableForm, headerMenuItems, headerMenuPending, onHeaderMenuSelect, handleActionClick, resolvePrintIds,
} = useFormActions(props, {
  localModel,
  isMultiEdit,
  onDelete: () => handleDelete(),
  onDeleteMany: (records) => emit('delete-many', records),
  onDuplicate: (records) => emit('duplicate', records),
});

// Assistant entièrement à part (déclare son propre `component` au lieu de `steps`) : vide
// aujourd'hui, GenericWizard.vue (piloté par `steps`) est le cas par défaut.
const componentsMap: Record<string, Component> = {};

function onWizardSuccess(payload: { startsBackgroundJob: boolean }) {
  showWizard.value = false;
  emit('wizard-success', payload);
}

// --- Mise en page (form/formLayout.ts) et contexte des composants de la grille ---
const layoutTree = computed<LayoutElement[]>(() => buildLayoutTree(props.fields, props.formConfig?.fields));
const hasRequiredFields = computed(() => !isMultiEdit.value && containsRequired(layoutTree.value));

// Onglet actif de chaque notebook et groupes repliables ouverts : tenus ici, pour que la validation
// rouvre le conteneur d'un champ en défaut (y compris un onglet non affiché).
const notebookActiveIndex = reactive<Record<string, number>>({});
const foldOpen = reactive<Record<string, boolean>>({});

/** Id DOM d'un champ du formulaire (unique dans la page, voir formId). */
function fieldDomId(key: string): string {
  return `${formId}-f-${key.replace(/[^A-Za-z0-9_-]/g, '_')}`;
}

/** Id DOM stable du titre d'un groupe (pour role="group" + aria-labelledby). */
const groupIds = new WeakMap<object, string>();
let groupCounter = 0;
function groupDomId(elem: object): string {
  let id = groupIds.get(elem);
  if (!id) { id = `${formId}-g-${++groupCounter}`; groupIds.set(elem, id); }
  return id;
}

provide(FORM_CONTEXT, {
  formId,
  resourceKey: () => props.resourceKey,
  currentRecordIds: () => resolvePrintIds(),
  neutralValues: () => props.formConfig?.neutralValues || [],
  modifiedReference: () => (props.formConfig?.showModifiedBadges === true ? pristineValues.value : null),
  setFieldValue: (key, value) => { localModel.value[key] = value; },
  fieldErrors,
  foldOpen,
  notebookActiveIndex,
  fieldDomId,
  groupDomId,
});

const gridProps = computed(() => ({
  elements: layoutTree.value,
  localModel: localModel.value,
  isEditableForm: isEditableForm.value,
  inline: props.inline,
  isMultiEdit: isMultiEdit.value,
  initialModelValue: initialModelValue.value,
}));

// --- Sommaire des rubriques (formConfig.outline) : groupes titrés du premier niveau, avec le
// nombre de leurs champs modifiés non enregistrés. Moins de deux groupes : pas de sommaire. ---
const outlineContentRef = ref<HTMLElement | null>(null);
const activeOutlineId = ref<string | null>(null);
const outlineGroups = computed(() => {
  if (props.formConfig?.outline !== true) return [];
  return layoutTree.value
    .filter((elem) => elem.type === 'group' && elem.label)
    .map((elem) => ({
      id: groupDomId(elem),
      label: elem.label as string,
      modified: layoutFieldKeys(elem.children).filter((key) => isFieldModified(localModel.value, pristineValues.value, key)).length,
    }));
});

// Défilement lancé par un clic dans le sommaire : la rubrique choisie reste active même si elle ne
// peut pas monter jusqu'en haut (dernières rubriques de la page).
let outlineScrollTimer: ReturnType<typeof setTimeout> | null = null;

function scrollToOutlineGroup(group: { id: string }) {
  activeOutlineId.value = group.id;
  if (outlineScrollTimer) clearTimeout(outlineScrollTimer);
  outlineScrollTimer = setTimeout(() => { outlineScrollTimer = null; }, 900);
  document.getElementById(group.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

// Entrée active : la dernière rubrique dont le titre est passé sous le haut de la zone défilante.
function onOutlineScroll() {
  const container = outlineContentRef.value;
  if (!container || outlineScrollTimer) return;
  const top = container.getBoundingClientRect().top + 24;
  let current: string | null = outlineGroups.value[0]?.id ?? null;
  for (const group of outlineGroups.value) {
    const title = document.getElementById(group.id);
    if (title && title.getBoundingClientRect().top <= top) current = group.id;
  }
  activeOutlineId.value = current;
}

// --- Validation ---
/** Ouvre les onglets et groupes repliables qui mènent à un champ (formLayout.ts::LayoutPathStep). */
function openLayoutPath(path: LayoutPathStep[]) {
  for (const step of path) {
    if ('foldId' in step) foldOpen[step.foldId] = true;
    else notebookActiveIndex[step.notebookId] = step.pageIndex;
  }
}

/** Donne le focus au champ `key` : son contrôle s'il en a un, sinon son premier élément focusable. */
function focusField(key: string) {
  const id = fieldDomId(key);
  const target = document.getElementById(id)
    || document.querySelector<HTMLElement>(`[aria-labelledby~="${id}-label"] input, [aria-labelledby~="${id}-label"] button`);
  target?.focus();
}

/**
 * Validation native : un champ invalide caché dans un pli fermé fait échouer l'envoi sans aucun
 * message (le navigateur ne peut pas lui donner le focus). L'événement `invalid`, capté sur le
 * formulaire (il ne remonte pas), rouvre le pli ; le message du navigateur est réaffiché une fois
 * le champ visible.
 */
function onFormInvalid(event: Event) {
  const body = (event.target as HTMLElement | null)?.closest?.('[data-fold-id]') as HTMLElement | null;
  const foldId = body?.dataset.foldId;
  if (!foldId || foldOpen[foldId] === true) return;
  foldOpen[foldId] = true;
  nextTick(() => (event.target as HTMLInputElement).reportValidity?.());
}

// --- En-tête : boutons et titre ---
const saving = ref(false);
// Dans le panneau, Enregistrer/Annuler n'apparaissent que s'il y a quelque chose à enregistrer ou à
// abandonner ; dans la popin, ils restent toujours visibles (Annuler est aussi le seul moyen de la
// fermer).
const showCancel = computed(() => !props.inline || isCreating.value || isDirty.value);
const showSave = computed(() => isEditableForm.value && (!props.inline || isCreating.value || isDirty.value));

// Titre : le nom de l'enregistrement affiché quand on en a un (ex. « Salle B12 »), plus parlant
// que « Modifier l'élément ». Lu sur props.modelValue : display_name n'est jamais un champ saisi.
const headerTitle = computed(() => {
  if (isMultiEdit.value) return $gettext('Modification groupée');
  const name = props.modelValue?.display_name;
  // Un modèle sans nom renvoie son id comme display_name (« 1 ») : le titre générique dit mieux.
  if (actionsInHeader.value && props.modelValue?.id && name && String(name) !== String(props.modelValue.id)) return String(name);
  return props.title;
});
// Titre de l'onglet : l'enregistrement ouvert dans le panneau (voir composables/usePageTitle.ts).
// Seule la fiche en panneau (inline) donne son nom au titre de l'onglet : une fiche en fenêtre
// (AppHost.openRecordForm, formulaire modal) ne doit pas effacer celui de la fiche en dessous.
watch(() => (props.inline && !props.headless ? (isMultiEdit.value ? '' : headerTitle.value || '') : null), (title) => {
  if (title !== null) setPageRecord(title);
}, { immediate: true });
onUnmounted(() => { if (props.inline) setPageRecord(''); });

// Formulaire en fenêtre modale : vrai dialogue (focus piégé, Échap = Annuler).
const dialogRef = ref<HTMLElement | null>(null);
useDialogFocus(dialogRef, computed(() => !props.inline && !props.headless), { onEscape: () => handleCancel() });

const formRef = ref<HTMLFormElement | null>(null);

// Garde de sortie : seulement pour une fiche qui sait s'enregistrer elle-même (saveHandler) et qui
// est réellement affichée — jamais pour une étape d'assistant ni l'instance invisible (headless).
let unregisterUnsaved: (() => void) | null = null;
onMounted(() => {
  if (props.saveHandler && !props.headless) {
    unregisterUnsaved = registerUnsavedChanges({
      isDirty: () => isDirty.value,
      save: submitForm,
      discard: discardChanges,
    });
  }
  window.addEventListener('keydown', onGlobalKeyDown);
});
onUnmounted(() => {
  unregisterUnsaved?.();
  window.removeEventListener('keydown', onGlobalKeyDown);
});

// Ctrl+S (Cmd+S) enregistre la fiche — seulement si le focus est dans ce formulaire ou nulle part
// (pas dans une popin d'assistant ouverte par-dessus, ni dans un autre panneau).
function onGlobalKeyDown(event: KeyboardEvent) {
  if (!(event.ctrlKey || event.metaKey) || (event.key !== 's' && event.key !== 'S')) return;
  if (!props.saveHandler || props.headless || !showSave.value || !formRef.value) return;
  const active = document.activeElement;
  const root = formRef.value.closest('.generic-form-inline, .generic-form-modal');
  if (active && active !== document.body && !root?.contains(active)) return;
  event.preventDefault();
  // requestSubmit (et non submitForm) : passe par la validation native des champs du formulaire.
  formRef.value.requestSubmit();
}

// --- Enregistrement ---
// Valide puis enregistre ; `true` si la saisie est enregistrée (ou confiée au parent par l'évènement
// `submit`, quand il n'y a pas de saveHandler). Appelé par le bouton Enregistrer et par la boîte
// « Modifications non enregistrées » (useUnsavedChanges.ts).
async function submitForm(): Promise<boolean> {
  const valid = validateRequiredFields(layoutTree.value, openLayoutPath, focusField);
  if (!valid) return false;
  // Contraintes natives (min, max, format…) des champs affichés — le bouton Enregistrer y passe
  // déjà (soumission du <form>), pas la boîte de dialogue.
  if (formRef.value && !formRef.value.checkValidity()) {
    formRef.value.reportValidity();
    return false;
  }
  const payload = buildSubmitPayload();
  if (!props.saveHandler) {
    emit('submit', payload);
    return true;
  }
  saving.value = true;
  try {
    const ok = await props.saveHandler(payload);
    if (ok) {
      // Le parent a remplacé l'enregistrement par la réponse du serveur : on attend qu'elle soit
      // redescendue (watch sur props.modelValue) avant d'en faire la nouvelle référence.
      await nextTick();
      resetPristine();
    }
    return ok;
  } catch (error) {
    // Refus du serveur : champ par champ si c'est une erreur de validation qui cite des champs de la
    // fiche (useFormState.ts::showServerFieldErrors), sinon une notification, avec le comportement
    // propre à son code (chevauchement, doublon, `@constrains`… : services/errorBehaviors.ts).
    if (!showServerFieldErrors(error, layoutTree.value, openLayoutPath, focusField)) {
      notificationStore.showError(error, $gettext('Impossible d\'enregistrer la ressource.'));
    }
    return false;
  } finally {
    saving.value = false;
  }
}

function handleSubmit() {
  void submitForm();
}

function handleCancel() {
  discardChanges();
  emit('cancel');
}

function handleDelete() {
  emit('delete', localModel.value);
}
</script>

<style scoped>
/* Fiche en fenêtre : voile et fenêtre (classe propre ; `.modal-overlay` est celle de BaseModal). */
.generic-form-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: var(--color-overlay);
  display: flex;
  align-items: center;
  justify-content: center;
  /* Celui de BaseModal : entre fenêtres, la dernière ouverte (placée après) passe devant. */
  z-index: 1000;
  animation: fadeIn var(--transition-fast);
}

.generic-form-modal {
  width: 580px;
  max-width: 95%;
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  overflow: visible;
  box-shadow: var(--shadow-lg);
  display: flex;
  flex-direction: column;
}

/* Fenêtre large (bouton « Détail » d'une liste) : 75 % de la largeur et 80 % de la hauteur de la
   fenêtre du navigateur (demande du 2026-12-31) ; c'est le corps de la fiche qui défile, sous le
   titre et au-dessus des boutons, qui restent en place. */
.generic-form-modal--wide {
  width: 75vw;
  height: 80vh;
  max-width: 95vw;
}
.generic-form-modal--wide .form-body {
  flex: 1 1 auto;
  min-height: 0;
  max-height: none;
}

.generic-form-modal:focus {
  outline: none; /* la fenêtre ne reçoit le focus qu'en dernier recours */
}

.form-body {
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 20px;
  max-height: 80vh;
  overflow-y: auto;
}

/* Actions */
.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  /* Colle les boutons en bas du panneau quand .form-body a plus de hauteur que son contenu (cas
     du panneau inline, flex:1) — sans effet quand le conteneur (ex: la modale) épouse déjà la
     hauteur du contenu, margin-top:auto n'ayant alors aucun espace où pousser. */
  margin-top: auto;
  border-top: 1px solid var(--color-border);
  padding-top: 16px;
}

/* Bouton Supprimer du pied de fiche, poussé à gauche. */
.form-actions .btn-delete {
  margin-right: auto;
}

/* Styles pour le mode inline (panneau latéral) */
.inline-form-container {
  width: 100%;
  height: 100%;
  background-color: var(--color-surface);
  display: flex;
  flex-direction: column;
}

.generic-form-inline {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
}

.generic-form-inline .form-body {
  padding: 10px;
  background-color: var(--color-surface);
  overflow-y: auto;
  flex: 1;
  /* La règle de base .form-body fixe max-height: 80vh pour la modale (dimensionnée par rapport à
     la fenêtre). En panneau latéral, .form-body doit occuper toute la hauteur réelle disponible
     de .generic-form-inline (flex: 1 ci-dessus) — sans ce reset, 80vh (relatif à la fenêtre, pas
     au panneau) tronque .form-body dès que le panneau dépasse 80% de la hauteur de la fenêtre,
     laissant un espace vide en bas du panneau sous lequel le contenu scrollé semble disparaître. */
  max-height: none;
}

/* Onglet occupé par un panneau de module (FormNotebook, `.form-notebook--panel-page`) : le panneau
   remplit tout l'espace sous la barre d'onglets, sans la marge intérieure du formulaire ni l'espace
   sous les onglets, et jusqu'en bas (c'est lui qui défile, pas le formulaire). */
.form-body:has(> .fields-layout-container > .form-notebook--panel-page) {
  padding: 0;
  gap: 0;
}
/* Les boutons du formulaire gardent les marges que leur donnait la marge intérieure retirée. */
.form-body:has(> .fields-layout-container > .form-notebook--panel-page) > .form-actions {
  padding: 16px 10px 10px;
}
.form-body:has(> .fields-layout-container > .form-notebook--panel-page) > .fields-layout-container {
  flex: 1 1 auto;
  min-height: 0;
  grid-template-rows: minmax(0, 1fr);
}
/* Un bandeau au-dessus des onglets (fiche Élève : prénom, nom, classe) garde sa hauteur : la place
   libre va à la rangée des onglets, pas à la première. Un ou deux blocs pleine largeur avant. */
.form-body > .fields-layout-container:has(> .form-notebook--panel-page:nth-child(2)) {
  grid-template-rows: auto minmax(0, 1fr);
}
.form-body > .fields-layout-container:has(> .form-notebook--panel-page:nth-child(3)) {
  grid-template-rows: auto auto minmax(0, 1fr);
}

/* Sommaire des rubriques (formConfig.outline) : colonne fixe à gauche, la fiche défile à droite. */
.form-outline-layout {
  display: grid;
  grid-template-columns: minmax(180px, 220px) 1fr;
  gap: var(--spacing-lg);
  min-height: 0;
  flex: 1;
}
.form-outline {
  display: flex;
  flex-direction: column;
  gap: 2px;
  align-self: start;
  position: sticky;
  top: 0;
  padding-right: var(--spacing-md);
  border-right: 1px solid var(--color-border);
}
.form-outline-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-height: var(--target-min);
  padding: 6px 10px;
  background: none;
  border: 0;
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.form-outline-item:hover { background: var(--color-hover); color: var(--color-text); }
.form-outline-item.is-active { background: var(--color-accent-subtle); color: var(--color-on-accent-subtle); font-weight: 600; }
.form-outline-label { flex: 1; min-width: 0; }
.form-outline-count {
  flex-shrink: 0;
  min-width: 18px;
  padding: 0 6px;
  border-radius: 99px;
  background: var(--color-accent);
  color: var(--color-text-on-accent);
  font-size: var(--text-xs, 11px);
  font-weight: 600;
  line-height: 18px;
  text-align: center;
}
.form-outline-content { min-width: 0; min-height: 0; overflow-y: auto; }
@media (max-width: 639px) {
  .form-outline-layout { grid-template-columns: 1fr; }
  .form-outline { display: none; }
}

/* Modification groupée */
.multi-edit-banner {
  display: flex;
  gap: 12px;
  background-color: var(--color-warning-bg);
  border: 1px solid var(--color-warning-border);
  border-radius: var(--radius-container);
  padding: 12px 16px;
  margin-bottom: 15px;
}
.multi-edit-banner-icon {
  font-size: var(--text-xl);
  align-self: flex-start;
  color: var(--color-warning);
  --icon-size: 18px;
}
.multi-edit-banner-content {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.multi-edit-banner-title {
  font-size: var(--text-md);
  font-weight: 700;
  color: var(--color-warning);
}
.multi-edit-banner-text {
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
  line-height: 1.4;
}
.field-modified-badge-inline {
  background-color: var(--color-warning-bg);
  color: var(--color-warning);
  border: 1px solid var(--color-warning-border);
  font-size: var(--text-xs);
  font-weight: 700;
  padding: 1px 4px;
  border-radius: var(--radius-control);
  --icon-size: 12px;
  gap: 4px;
}

/* Accessibilité des champs (RGAA 11.1, 11.10, 11.11 — architecture.md § 31) */
.form-required-legend {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  margin: 0 6px;
}
</style>
