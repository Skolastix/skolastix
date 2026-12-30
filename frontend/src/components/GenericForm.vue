<template>
  <!-- headless : rend uniquement la popin du wizard (BaseModal ci-dessous, hors de ce bloc), sans
       le formulaire/l'en-tête/les boutons — pour un déclenchement direct d'une action de menu (voir
       formConfig.autoOpenActionId) qui ne doit rien afficher tant que le wizard n'est pas ouvert. -->
  <div v-if="!headless" :class="inline ? 'inline-form-container' : 'modal-overlay'">
    <div
      ref="dialogRef"
      :class="inline ? 'generic-form-inline' : 'generic-form-modal glass-morphism'"
      :role="inline ? undefined : 'dialog'"
      :aria-modal="inline ? undefined : 'true'"
      :aria-labelledby="inline ? undefined : `${formId}-title`"
      :tabindex="inline ? undefined : -1"
    >
      <!-- En-tête (voir architecture.md § 15.AH) : titre à gauche ; à droite, quand les actions
           sont en haut (cas général — l'assistant, lui, garde son pied de page), le menu
           « Actions » (actions métier, impression, puis Supprimer en dernière entrée, à part),
           puis Annuler et Enregistrer en icônes seules. Enregistrer et Annuler n'apparaissent, dans le panneau, que s'il y a
           quelque chose à enregistrer ou à abandonner (saisie en cours, ou création). Barre
           compacte (useCompactToolbar, § 15.AG) : si la place manque, « Actions » perd son libellé
           puis le titre se tronque. -->
      <!-- Sans titre ni actions (étape d'assistant sans titre, dont la fenêtre porte déjà le nom),
           pas d'en-tête vide. -->
      <div
        v-if="headerTitle || actionsInHeader || !inline"
        class="form-header"
        :class="{ 'form-header--actions': actionsInHeader, 'is-compact': headerCompact }"
        ref="headerRef"
      >
        <h2 :id="`${formId}-title`" class="form-title" :title="headerTitle">{{ headerTitle }}</h2>
        <div v-if="actionsInHeader" class="form-header-actions">
          <DropdownMenuButton
            v-if="headerMenuItems.length"
            :items="headerMenuItems"
            :loading="headerMenuPending"
            :tooltip="$gettext('Actions')"
            @select="onHeaderMenuSelect"
          >
            <template #icon>
              <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M10.343 3.94c.09-.542.56-.94 1.11-.94h1.093c.55 0 1.02.398 1.11.94l.149.894c.07.424.384.764.78.93.398.164.855.142 1.205-.108l.737-.527a1.125 1.125 0 011.45.12l.773.774c.39.389.44 1.002.12 1.45l-.527.737c-.25.35-.272.806-.107 1.204.165.397.505.71.93.78l.893.15c.543.09.94.559.94 1.109v1.094c0 .55-.397 1.02-.94 1.11l-.894.149c-.424.07-.764.383-.929.78-.165.398-.143.854.107 1.204l.527.738c.32.447.269 1.06-.12 1.45l-.774.773a1.125 1.125 0 01-1.449.12l-.738-.527c-.35-.25-.806-.272-1.203-.107-.398.165-.71.505-.781.929l-.149.894c-.09.542-.56.94-1.11.94h-1.094c-.55 0-1.019-.398-1.11-.94l-.148-.894c-.071-.424-.384-.764-.781-.93-.398-.164-.854-.142-1.204.108l-.738.527c-.447.32-1.06.269-1.45-.12l-.773-.774a1.125 1.125 0 01-.12-1.45l.527-.737c.25-.35.272-.806.108-1.204-.165-.397-.506-.71-.93-.78l-.894-.15c-.542-.09-.94-.56-.94-1.109v-1.094c0-.55.398-1.02.94-1.11l.894-.149c.424-.07.765-.383.93-.78.165-.398.143-.854-.108-1.204l-.526-.738a1.125 1.125 0 01.12-1.45l.773-.773a1.125 1.125 0 011.45-.12l.737.527c.35.25.807.272 1.204.107.397-.165.71-.505.78-.929l.15-.894z" />
                <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
              </svg>
            </template>
            {{ $gettext('Actions') }}
          </DropdownMenuButton>
          <BaseButton
            v-if="showCancel"
            variant="secondary"
            iconOnly
            class="btn-cancel"
            :title="isDirty ? $gettext('Annuler les modifications') : $gettext('Annuler')"
            :aria-label="$gettext('Annuler')"
            @click="handleCancel"
          >
            <template #icon>
              <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </template>
          </BaseButton>
          <!-- Hors du <form> : `form` le rattache quand même, pour garder la validation native. -->
          <BaseButton
            v-if="showSave"
            type="submit"
            :form="formId"
            variant="primary"
            iconOnly
            class="btn-save"
            :loading="saving"
            :title="$gettext('Enregistrer (Ctrl+S)')"
            :aria-label="$gettext('Enregistrer')"
          >
            <template #icon>
              <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.4">
                <path stroke-linecap="round" stroke-linejoin="round" d="M4.5 12.75l6 6 9-13.5" />
              </svg>
            </template>
          </BaseButton>
        </div>
        <button v-else-if="!inline" type="button" class="btn-close" :title="$gettext('Fermer')" :aria-label="$gettext('Fermer')" @click="handleCancel"><BaseIcon name="x" /></button>
      </div>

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
            <FormLayoutGrid
              :elements="layoutTree"
              :localModel="localModel"
              :isEditableForm="isEditableForm"
              :inline="inline"
              :isMultiEdit="isMultiEdit"
              :initialModelValue="initialModelValue"
            />
          </div>
        </div>
        <FormLayoutGrid
          v-else
          :elements="layoutTree"
          :localModel="localModel"
          :isEditableForm="isEditableForm"
          :inline="inline"
          :isMultiEdit="isMultiEdit"
          :initialModelValue="initialModelValue"
        />

        <!-- Pied de page d'actions : seulement quand les actions ne sont pas dans l'en-tête
             (actionsPlacement="footer" — l'assistant, qui y met « Précédent / Suivant »). -->
        <div v-if="!actionsInHeader" class="form-actions">
          <!-- Point d'extension générique, tout à gauche de la ligne d'actions : GenericForm ne
               sait pas ce qui s'y trouve (ex: GenericWizard.vue y place son bouton "Précédent"),
               volontairement pour ne coupler ce composant à aucun besoin spécifique. -->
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
               (mono-enregistrement courant, ou tous les enregistrements sélectionnés en édition
               groupée) — resolveIds calcule les ids ciblés selon CE contexte, l'action elle-même
               n'a plus de scope. Absent tant qu'aucun rapport n'est disponible pour ce modèle. -->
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

  <!-- Largeur : `dialogWidth` de l'action (assistant court, à une colonne de réglages), sinon la
       grande fenêtre des assistants à tableaux. -->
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
import { ref, reactive, watch, computed, defineComponent, h, cloneVNode, nextTick, onMounted, onUnmounted, useId, provide, inject, defineAsyncComponent, type Ref } from 'vue';
import ColorSwatchPicker from './ColorSwatchPicker.vue';
import BaseIcon from './BaseIcon.vue';
import { DEFAULT_RECORD_COLOR } from '../utils/recordColors';
import { useDialogFocus } from '../composables/useDialogFocus';
import { setPageRecord } from '../composables/usePageTitle';
import DurationInput from './DurationInput.vue';
import BaseCheckbox from './BaseCheckbox.vue';
import JsonSummaryField from './JsonSummaryField.vue';
// Éditeur de texte mis en forme : TipTap n'est téléchargé que par une fiche qui en a besoin.
const RichTextField = defineAsyncComponent(() => import('./widgets/RichTextField.vue'));
import SearchableMultiSelect from './SearchableMultiSelect.vue';
import BaseTooltip from './BaseTooltip.vue';
import BaseToggle from './BaseToggle.vue';
import BaseButton from './BaseButton.vue';
import BaseModal from './BaseModal.vue';
import GenericWizard from './widgets/GenericWizard.vue';
import BinaryFileField from './widgets/BinaryFileField.vue';
import ReportPrintMenu from './widgets/ReportPrintMenu.vue';
import DropdownMenuButton, { type DropdownMenuItem } from './DropdownMenuButton.vue';
import ScreenView from './ScreenView.vue';
import { resolveWidget, widgetAlignsLabelTop } from './widgets/registry';
import { decorateHtmlIcons } from '../utils/htmlIcons';
import { useNotificationStore } from '../stores/notifications';
import * as api from '../services/api';
import { runReportAction } from '../services/reportPrint';
import { registerUnsavedChanges } from '../composables/useUnsavedChanges';
import { useCompactToolbar } from '../composables/useCompactToolbar';
import { useRevealInPanel } from '../composables/usePanelFocus';
import { $gettext, $ngettext } from '../i18n';
import { RELATION_NAMES_KEY, relationNameOf } from '../utils/relationNames';
import { conditionOf, evaluateCondition, selectionConditionMet, type UiCondition } from '../utils/fieldExpressions';

const showWizard = ref(false);
const modelActions = ref<any[]>([]);
const activeAction = ref<any | null>(null);
const activeActionTitle = ref<string>('');

// Table d'exception pour un wizard entièrement bespoke (déclare son propre component au lieu de
// steps) — GenericWizard.vue (générique, piloté par steps) reste le cas par défaut, voir le
// template ci-dessus. Vide aujourd'hui : le seul wizard du projet (décomposition de cours) est
// entièrement passé au mécanisme générique.
const componentsMap: Record<string, any> = {};

// Actions "métier" unitaires (wizard, api) rendues comme boutons individuels — les actions de
// type "report" sont exclues d'ici : elles vivent toutes derrière le bouton unique "Imprimer" (voir
// ReportPrintMenu et reportActions ci-dessous, architecture.md §22.D). Les actions groupées
// (`bulk_api`, `bulk_wizard`) portent sur une sélection : elles vivent dans le menu « Actions » de
// la liste (§ 15.AK), jamais ici. Avant ce filtre, elles n'étaient masquées que parce que leur
// `condition` lit `records`, absent ici (erreur d'évaluation = action cachée) ; une action groupée
// sans condition serait apparue dans la fiche, sans effet au clic.
const FORM_EXCLUDED_ACTION_TYPES = new Set(['report', 'bulk_api', 'bulk_wizard']);
const formActions = computed(() =>
  modelActions.value
    .filter((action: any) => !FORM_EXCLUDED_ACTION_TYPES.has(action.type))
    .filter((action: any) => evaluateActionCondition(action, localModel.value)),
);

// Rapports disponibles pour l'enregistrement affiché — un seul point d'entrée ("Imprimer"), quelle
// que soit la vue (voir GenericList.vue, même filtre). Les actions "report" n'ont plus de scope :
// c'est resolvePrintIds ci-dessous, propre à CE composant, qui décide des ids ciblés.
const reportActions = computed(() =>
  modelActions.value
    .filter((action: any) => action.type === 'report')
    .filter((action: any) => evaluateActionCondition(action, localModel.value)),
);

const canPrint = computed(() => {
  if (!reportActions.value.length) return false;
  if (isMultiEdit.value) return !!(props.selectedRecords && props.selectedRecords.length);
  return !!(localModel.value && localModel.value.id);
});

const actionsInHeader = computed(() => props.actionsPlacement !== 'footer');

// Menu « Actions » de l'en-tête : actions métier, puis les rapports sous l'intitulé « Imprimer ».
// Mêmes conditions d'affichage qu'avant pour chacune (bouton d'action : enregistrement existant,
// hors édition groupée ; impression : canPrint).
const headerMenuItems = computed<DropdownMenuItem[]>(() => {
  const items: DropdownMenuItem[] = [];
  if (localModel.value?.id && !isMultiEdit.value) {
    for (const action of formActions.value) {
      items.push({ id: `action:${action.id}`, label: action.label || action.name });
    }
  }
  if (canPrint.value) {
    for (const action of reportActions.value) {
      items.push({ id: `report:${action.id}`, label: action.label || action.name, section: $gettext('Imprimer') });
    }
  }
  // Dupliquer (architecture.md § 15.AM) : l'enregistrement affiché, ou toute la sélection en
  // édition groupée — juste avant Supprimer.
  if (canDuplicate.value) {
    const count = isMultiEdit.value ? (props.selectedRecords?.length ?? 0) : 1;
    items.push({
      id: 'duplicate',
      label: isMultiEdit.value
        ? $ngettext('Dupliquer l\'élément', 'Dupliquer les %{count} éléments', count, { count })
        : $gettext('Dupliquer'),
      separated: true,
    });
  }
  // Supprimer : dernière entrée, à part et en rouge — action destructrice, qu'on ne doit pas
  // déclencher par mégarde depuis une icône posée à côté d'Enregistrer. Mêmes conditions que
  // l'ancien bouton (canDelete) ; la confirmation reste celle de handleDelete.
  if (canDelete.value) {
    items.push({ id: 'delete', label: $gettext('Supprimer'), danger: true, separated: true });
  }
  // Édition groupée : supprimer tous les enregistrements sélectionnés (voir architecture.md
  // § 15.AJ), même place et même style ; la confirmation et la requête unique sont chez le parent.
  if (canDeleteSelection.value) {
    const count = props.selectedRecords?.length ?? 0;
    items.push({
      id: 'delete-many',
      label: $ngettext('Supprimer l\'élément', 'Supprimer les %{count} éléments', count, { count }),
      danger: true,
      separated: true,
    });
  }
  return items;
});
const headerMenuPending = ref(false);

async function onHeaderMenuSelect(item: DropdownMenuItem) {
  if (item.id === 'delete') {
    handleDelete();
    return;
  }
  if (item.id === 'delete-many') {
    emit('delete-many', [...(props.selectedRecords || [])]);
    return;
  }
  if (item.id === 'duplicate') {
    emit('duplicate', isMultiEdit.value ? [...(props.selectedRecords || [])] : [localModel.value]);
    return;
  }
  const [kind, id] = [item.id.slice(0, item.id.indexOf(':')), item.id.slice(item.id.indexOf(':') + 1)];
  if (kind === 'action') {
    const action = formActions.value.find((candidate: any) => String(candidate.id) === id);
    if (action) handleActionClick(action);
    return;
  }
  const report = reportActions.value.find((candidate: any) => String(candidate.id) === id);
  if (!report) return;
  headerMenuPending.value = true;
  try {
    await runReportAction(report, resolvePrintIds());
  } finally {
    headerMenuPending.value = false;
  }
}

// Enregistrement(s) COURANT(s) : celui affiché, ou tous ceux de l'édition groupée — jamais une
// portée plus large, contrairement à l'ancien bouton de portée "list" qui vivait sur GenericList.vue.
// Sert à l'impression et aux panneaux affichés dans le formulaire (nœud 'panel').
function resolvePrintIds(): number[] {
  if (isMultiEdit.value) {
    return (props.selectedRecords || []).map((record: any) => record.id).filter((id: any) => id != null);
  }
  return [localModel.value?.id].filter((id: any) => id != null);
}
const currentRecordIds = computed<number[]>(() => resolvePrintIds());

// Condition déclarative de l'action (utils/fieldExpressions.ts, audit SEP-2) : sur l'enregistrement
// affiché, vu comme une sélection d'un seul enregistrement.
function evaluateActionCondition(action: any, model: any) {
  return selectionConditionMet(action.condition, [model]);
}

function onWizardSuccess(payload: { startsBackgroundJob: boolean }) {
  showWizard.value = false;
  emit('wizard-success', payload);
}

function handleActionClick(action: any) {
  if (action.type === 'wizard') {
    activeAction.value = action;
    activeActionTitle.value = action.label || action.name || $gettext('Assistant');
    showWizard.value = true;
    return;
  }
  // Impression PDF (voir architecture.md §22) : plus traitée ici — voir ReportPrintMenu/
  // reportActions/resolvePrintIds ci-dessus, seul chemin désormais pour les actions "report".
}

interface FormField {
  key: string;
  label: string;
  // info={"label": None} côté modèle (voir generic.py::_apply_label), ou `label: null` sur un
  // champ d'étape de wizard : le champ ne porte AUCUN libellé dans la fiche, et son widget occupe
  // la colonne du label en plus de la sienne. À distinguer d'un libellé vide (`""` ou `" "`), qui
  // réserve la place sans rien écrire — un formulaire garde ainsi le moyen d'aligner un champ sous
  // les autres sans le nommer.
  labelHidden?: boolean;
  type: 'text' | 'number' | 'boolean' | 'date' | 'select' | 'color' | 'duration' | 'multiselect' | 'html' | 'richtext' | 'json' | 'binary';
  required?: boolean;
  // Conditions déclaratives (booléen ou domaine, utils/fieldExpressions.ts) ; une chaîne est une
  // ancienne expression JavaScript, plus évaluée.
  requiredExpr?: UiCondition;
  readOnly?: boolean;
  readOnlyExpr?: UiCondition;
  invisibleExpr?: UiCondition;
  widget?: string;
  widgetParams?: any;
  placeholder?: string;
  min?: number;
  max?: number;
  step?: string;
  // Champ `number` (`unitLabel`) : unité affichée dans le champ, à droite de la valeur (« min », « s »…), au
  // lieu d'être écrite dans le libellé. `unitFactor` : la valeur est stockée dans une unité plus
  // fine que celle affichée — ex. des secondes saisies en minutes, unitFactor 60. Saisie, min et max
  // sont convertis ; le modèle et le serveur ne voient que l'unité stockée.
  unitLabel?: string;
  unitFactor?: number;
  // Texte long (colonne `Text`, generic.py) : zone de saisie sur plusieurs lignes.
  multiline?: boolean;
  // Booléen : la case AVANT son libellé, sur toute la largeur, et l'aide en clair dessous plutôt
  // que derrière « ? ». Pour une case qui est une décision à lire, pas un réglage parmi d'autres.
  labelInline?: boolean;
  fullWidth?: boolean;
  options?: Array<{ value: any; label: string }>;
  help?: string;
  resource?: string;
  // Relation 1-à-N "possédée" (voir generic.py::parentField) — présent seulement sur un champ
  // resource dont les enregistrements ciblés n'existent pas indépendamment du record courant.
  parentField?: string;
  // Reflète Column.nullable côté backend (voir generic.py) — utilisé pour la validation requise.
  nullable?: boolean;
  // Pour un champ type: "duration" dont 0 minute est une valeur valide ("modalité non utilisée") —
  // voir DurationInput.vue::getDurationOptions.
  durationIncludeZero?: boolean;
  // info={"hidden": True} côté backend (voir architecture.md, section E) : un champ calculé qui
  // n'existe que pour nourrir le readOnlyExpr d'un AUTRE champ ne doit jamais devenir son propre
  // champ de formulaire — respecté ici même si l'appelant ne l'a pas déjà filtré en amont.
  hidden?: boolean;
  // Voir LayoutElement.dynamicOptionsFilter plus bas — déclaré ici aussi car un champ de wizard
  // (voir GenericWizard.vue) le porte directement sur le FormField, jamais sur un LayoutElement
  // explicite (les wizards ne passent pas de formConfig.fields).
  dynamicOptionsFilter?: { sourceField: string; filterQueryParam: string; recordIdQueryParam?: string };
}
interface LayoutElement {
  type: 'field' | 'group' | 'separator' | 'newline' | 'notebook' | 'page' | 'panel';
  // Nœud 'panel' : définition du panneau fourni par un module (component, gridConfig…, comme un
  // panneau d'écran de ui.json), affiché dans le formulaire — voir parseLayoutElement.
  panel?: any;
  // Groupe ou onglet : met en évidence ses champs « actifs » (valeur non neutre, voir
  // isActiveValue) et estompe les autres ; un onglet affiche en plus leur nombre. Hérité par les
  // groupes imbriqués.
  highlightActive?: boolean;
  // Groupe repliable (architecture.md, « Groupe repliable ») : une ligne-bouton portant le titre
  // du groupe (`string`) remplace le titre, et ses champs n'apparaissent qu'une fois déplié.
  // Replié à chaque ouverture du formulaire, sauf `folded: false`. `summary` : phrase affichée sur
  // la ligne repliée, où `{clé}` est remplacé par la valeur courante du champ, telle qu'il
  // l'affiche (unité comprise). `foldId` : identifiant généré, clé de foldOpen.
  foldable?: boolean;
  folded?: boolean;
  summary?: string;
  foldId?: string;
  // Booléen, voir FormField.labelInline (déclarable aussi sur la référence de champ du layout).
  labelInline?: boolean;
  key?: string;
  string?: string;
  col?: number;
  span?: number;
  children?: LayoutElement[];
  // Identifiant stable d'un noeud 'notebook' (voir notebookActiveIndex plus bas) — permet de
  // piloter son onglet actif depuis l'extérieur (ex: validateRequiredFields le bascule sur
  // l'onglet contenant un champ requis resté vide, y compris s'il n'est pas actif au moment de
  // la soumission).
  notebookId?: string;
  readOnly?: boolean;
  readOnlyExpr?: UiCondition;
  required?: boolean;
  requiredExpr?: UiCondition;
  invisibleExpr?: UiCondition;
  widget?: string;
  widgetParams?: any;
  // Surcharge du libellé déclaré sur le modèle. Trois états, et `undefined` n'est PAS `null` :
  // clé absente = pas de surcharge (on hérite du modèle) ; chaîne = libellé affiché tel quel,
  // y compris vide ; `null` = surcharge explicite « aucun libellé », qui masque le label et élargit
  // le widget de saisie d'autant. D'où les comparaisons à `undefined` plutôt qu'un `||` dans
  // parseLayoutElement, un `||` traitant `null` et `""` comme « absent ».
  overrideLabel?: string | null;
  label?: string | null;
  disabled?: boolean;
  originalField?: FormField;
  help?: string;
  // Filtrage générique et dynamique des options d'un champ FK par un champ frère du même
  // formulaire (ex: address_city_id filtré par address_zipcode, voir architecture.md §15.R) — à
  // la Odoo (attribut `domain`) : traduit en `dynamicSource` sur SearchableSelect/
  // SearchableMultiSelect (capacité standard des deux widgets), qui refont une requête serveur
  // filtrée à chaque changement du champ source plutôt que de précharger toute la ressource.
  // sourceField : champ dont on lit la valeur courante dans le modèle ; filterQueryParam :
  // paramètre de requête à passer à l'endpoint liste générique (déjà filtrable par n'importe
  // quelle colonne, voir generic.py::_apply_domain). recordIdQueryParam (optionnel) : ajoute un
  // second paramètre de requête statique portant l'id de l'enregistrement en cours d'édition
  // (widgetParams.recordId, injecté par GenericWizard.vue pour tout champ d'étape) — nécessaire
  // quand la ressource filtrée dépend à la fois d'un champ frère ET de l'enregistrement lui-même
  // (ex: composition_mode_options, qui a besoin du mapping ET du cours en cours de décomposition).
  dynamicOptionsFilter?: { sourceField: string; filterQueryParam: string; recordIdQueryParam?: string };
}
const markdownCache = new Map<string, string>();
function renderMarkdown(md: string | undefined): string {
  if (!md) return '';
  if (markdownCache.has(md)) return markdownCache.get(md)!;
  let html = md;
  html = html.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  
  // Echap HTML pour securite
  html = html
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');

  // Inline markdown
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/\*([^*]+)\*/g, '<em>$1</em>');
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  
  // Listes et retours ligne
  const lines = html.split('\n');
  let inList = false;
  const processedLines: string[] = [];
  
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();
    if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
      const content = trimmed.substring(2);
      if (!inList) {
        inList = true;
        processedLines.push('<ul><li>' + content + '</li>');
      } else {
        processedLines.push('<li>' + content + '</li>');
      }
    } else {
      if (inList) {
        inList = false;
        processedLines.push('</ul>');
      }
      processedLines.push(trimmed + (i < lines.length - 1 && trimmed ? '<br/>' : ''));
    }
  }
  if (inList) {
    processedLines.push('</ul>');
  }
  
  const result = processedLines.join('\n');
  markdownCache.set(md, result);
  return result;
}

interface FormConfig {
  editableForm?: boolean;
  deletable?: boolean;
  // false : pas de « Dupliquer » sur cet écran, même si le modèle est duplicable (§ 15.AM).
  duplicable?: boolean;
  fields?: any[];
  // Ouvre automatiquement ce wizard (id d'une entrée de __actions__) dès que l'enregistrement et
  // la liste des actions sont chargés — pour une feuille de menu "action" pure (ex: un wizard
  // TransientModel singleton) où l'écran intermédiaire du formulaire n'a pas d'intérêt propre :
  // voir autoOpenActionId ci-dessous.
  autoOpenActionId?: string;
  // Valeurs « neutres » en plus des valeurs vides (null, '', false, liste vide) : un champ qui en
  // porte une n'est pas « actif » pour la mise en évidence des réglages (voir highlightActive,
  // isActiveValue), ex. ["NONE", 0] pour une liste « Aucun » ou un nombre à zéro.
  neutralValues?: any[];
  // Sommaire des groupes titrés du premier niveau, à gauche de la fiche (page de réglages,
  // architecture.md § 28.I) : un clic fait défiler jusqu'au groupe ; chaque entrée compte les
  // champs modifiés non enregistrés.
  outline?: boolean;
  // Badge « Modifié » sur chaque champ dont la valeur diffère de celle chargée, comme en édition
  // groupée, jusqu'à l'enregistrement.
  showModifiedBadges?: boolean;
}

const props = defineProps<{
  title: string;
  fields: FormField[];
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
  // solver.md §5.x), sans que ce composant (générique, utilisé par bien d'autres wizards) n'ait
  // besoin de connaître ce cas particulier.
  rpcOverride?: (rpc: string, kwargs: Record<string, any>) => Promise<any>;
  // Où sont les boutons d'action (voir architecture.md § 15.AH) : dans l'en-tête (défaut — menu
  // « Actions », Supprimer, Annuler, Enregistrer en icônes) ou en pied de page (GenericWizard.vue,
  // qui y place « Précédent » et un bouton de soumission libellé selon l'étape).
  actionsPlacement?: 'header' | 'footer';
  // Enregistre lui-même la saisie et dit si cela a abouti — à la place de l'évènement `submit`,
  // dont l'émetteur ne peut pas connaître l'issue. Fourni par App.vue pour les fiches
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
  // Relayé tel quel depuis GenericWizard.vue (voir startsBackgroundJob) — App.vue l'écoute pour
  // démarrer le polling de progression (loading + checkStatus) quand le wizard soumis vient de
  // lancer une résolution asynchrone en arrière-plan.
  (e: 'wizard-success', payload: { startsBackgroundJob: boolean }): void;
}>();

const notificationStore = useNotificationStore();

// Panneaux empilés (téléphone, usePanelFocus.ts) : une fiche ouverte ou en création se montre.
useRevealInPanel(() => props.modelValue?.id ?? 'new');

// Ouverture automatique du wizard désigné par formConfig.autoOpenActionId (voir FormConfig) —
// déclenchée une seule fois par enregistrement chargé (identité de props.modelValue : App.vue
// assigne un nouvel objet à chaque visite de la feuille, ce qui permet de rouvrir le wizard si
// l'utilisateur revient sur cette feuille après l'avoir annulé/fermé).
let autoOpenedForModel: any = null;
watch(
  () => [props.formConfig?.autoOpenActionId, props.modelValue, modelActions.value] as const,
  ([actionId, model, actions]) => {
    if (!actionId || !model?.id || autoOpenedForModel === model) return;
    const action = (actions || []).find((a: any) => a.id === actionId);
    if (action) {
      autoOpenedForModel = model;
      handleActionClick(action);
    }
  },
  { immediate: true }
);

watch(() => props.resourceKey, async (newKey) => {
  if (newKey) {
    try {
      modelActions.value = await api.fetchGenericActions(newKey);
    } catch (e) {
      console.warn("Could not fetch actions for", newKey, e);
      modelActions.value = [];
    }
  } else {
    modelActions.value = [];
  }
}, { immediate: true });

const isEditableForm = computed(() => {
  return props.formConfig?.editableForm !== false;
});

const isDeletableForm = computed(() => {
  return props.formConfig?.deletable !== false;
});

// Onglet actif de chaque notebook (clé = LayoutElement.notebookId), piloté depuis l'extérieur des
// composants NotebookLayout eux-mêmes (contrairement à leur ancien ref() local) — nécessaire pour
// que handleSubmit() puisse basculer automatiquement sur l'onglet contenant un champ requis resté
// vide (voir validateRequiredFields), y compris s'il n'est pas l'onglet actif au moment de la
// soumission (un onglet non actif n'est pas rendu dans le DOM, voir NotebookLayout, donc aucune
// validation HTML5 native ne peut le couvrir).
const notebookActiveIndex = reactive<Record<string, number>>({});

// Remis à zéro au début de chaque (re)calcul de layoutTree ci-dessous — les ids générés restent
// stables pour la durée d'un calcul, seul repère dont notebookActiveIndex a besoin.
let notebookIdCounter = 0;

// Groupes repliables (LayoutElement.foldable) : ouvert ou non, par foldId. Ici et non dans le rendu
// du groupe, pour la même raison que notebookActiveIndex : validateRequiredFields et l'événement
// `invalid` doivent pouvoir rouvrir un groupe qui cache un champ en défaut.
const foldOpen = reactive<Record<string, boolean>>({});
let foldIdCounter = 0;

/**
 * Libellé effectif d'un champ : la surcharge du layout si elle est déclarée, sinon celui du modèle.
 *
 * `undefined` (clé absente) et `null` (surcharge explicite) sont deux choses différentes, d'où le
 * test sur `undefined` plutôt qu'un `||` : `overrideLabel: null` doit GAGNER contre le libellé du
 * modèle, là où `||` retomberait dessus. `null` en sortie signifie « aucun libellé » et fait
 * disparaître la colonne du label au profit du widget (voir FormLayoutGrid).
 */
function resolveLabel(override: any, inherited: string | null | undefined): string | null | undefined {
  return override !== undefined ? override : inherited;
}

/** Libellé du modèle, `null` si le backend l'a explicitement supprimé (info={"label": None}). */
function fieldLabel(field: FormField | undefined): string | null | undefined {
  if (!field) return undefined;
  return field.labelHidden ? null : field.label;
}

/**
 * Types de `type` qui désignent une STRUCTURE de layout, et non un widget de saisie.
 *
 * Le piège que cet ensemble ferme : `type` porte deux vocabulaires distincts selon l'endroit où on
 * l'écrit. Sur un élément de layout c'est la nature du nœud (`group`, `separator`…), sur un champ
 * d'étape de wizard c'est le type du widget (`boolean`, `text`, `html`…). Un
 * `{key, label, type: "boolean"}` posé dans les enfants d'un groupe est donc bien une référence de
 * champ — le tester par `!elem.type` le rejetait en silence, et le champ disparaissait du
 * formulaire sans le moindre message.
 */
const LAYOUT_NODE_TYPES = new Set(['field', 'group', 'separator', 'newline', 'notebook', 'page', 'panel']);

function parseLayoutElement(elem: any): LayoutElement | null {
  if (!elem) return null;

  if (typeof elem === 'string') {
    const original = props.fields.find(f => f.key === elem);
    if (original && !original.hidden) {
      return {
        type: 'field',
        key: elem,
        label: fieldLabel(original),
        required: original.required === true,
        requiredExpr: original.requiredExpr,
        disabled: original.readOnly === true,
        readOnlyExpr: original.readOnlyExpr,
        invisibleExpr: original.invisibleExpr,
        widget: original.widget,
        widgetParams: original.widgetParams,
        originalField: original,
        help: original.help
      };
    }
    return null;
  }

  // Objet portant une `key` sans désigner une structure de layout : c'est une référence de champ.
  // Son `type` éventuel est alors un type de widget (voir LAYOUT_NODE_TYPES), pas un nœud.
  if (elem.key && !LAYOUT_NODE_TYPES.has(elem.type)) {
    const original = props.fields.find(f => f.key === elem.key);
    if (original && !original.hidden) {
      return {
        type: 'field',
        key: elem.key,
        label: resolveLabel(elem.overrideLabel !== undefined ? elem.overrideLabel : elem.label, fieldLabel(original)),
        required: elem.required === true || original.required === true,
        requiredExpr: conditionOf(elem.required) ?? conditionOf(elem.requiredExpr) ?? original.requiredExpr,
        // `original.readOnly` : readOnly STATIQUE déclaré côté backend (info={"readOnly": True},
        // ex. les champs d'audit de models/base.py) — jusqu'ici le formulaire ne regardait que le
        // readOnly posé par la vue, alors que la liste, elle, retombait déjà sur celui du champ
        // (voir GenericList.vue::isColumnReadOnly). Les deux vues se comportent désormais pareil.
        disabled: elem.readOnly === true || original.readOnly === true,
        readOnlyExpr: conditionOf(elem.readOnly) ?? conditionOf(elem.readOnlyExpr) ?? original.readOnlyExpr,
        invisibleExpr: elem.invisible ?? conditionOf(elem.invisibleExpr) ?? original.invisibleExpr,
        widget: elem.widget || original.widget,
        widgetParams: elem.widgetParams || original.widgetParams,
        originalField: original,
        help: elem.help || original.help,
        labelInline: elem.labelInline ?? original.labelInline,
        dynamicOptionsFilter: elem.dynamicOptionsFilter
      };
    }
  }

  if (elem.type === 'field') {
    const original = props.fields.find(f => f.key === elem.key);
    if (original && !original.hidden) {
      return {
        type: 'field',
        key: elem.key,
        label: resolveLabel(elem.overrideLabel !== undefined ? elem.overrideLabel : elem.label, fieldLabel(original)),
        required: elem.required === true || original.required === true,
        requiredExpr: conditionOf(elem.required) ?? conditionOf(elem.requiredExpr) ?? original.requiredExpr,
        // `original.readOnly` : readOnly STATIQUE déclaré côté backend (info={"readOnly": True},
        // ex. les champs d'audit de models/base.py) — jusqu'ici le formulaire ne regardait que le
        // readOnly posé par la vue, alors que la liste, elle, retombait déjà sur celui du champ
        // (voir GenericList.vue::isColumnReadOnly). Les deux vues se comportent désormais pareil.
        disabled: elem.readOnly === true || original.readOnly === true,
        readOnlyExpr: conditionOf(elem.readOnly) ?? conditionOf(elem.readOnlyExpr) ?? original.readOnlyExpr,
        invisibleExpr: elem.invisible ?? conditionOf(elem.invisibleExpr) ?? original.invisibleExpr,
        widget: elem.widget || original.widget,
        widgetParams: elem.widgetParams || original.widgetParams,
        originalField: original,
        help: elem.help || original.help,
        labelInline: elem.labelInline ?? original.labelInline,
        dynamicOptionsFilter: elem.dynamicOptionsFilter
      };
    }
  }

  if (elem.type === 'group') {
    const children: LayoutElement[] = [];
    if (Array.isArray(elem.children)) {
      elem.children.forEach((child: any) => {
        const parsed = parseLayoutElement(child);
        if (parsed) children.push(parsed);
      });
    }
    return {
      type: 'group',
      string: elem.string,
      col: elem.col || 2,
      span: elem.span,
      highlightActive: elem.highlightActive === true,
      ...(elem.foldable === true ? {
        foldable: true,
        folded: elem.folded !== false,
        summary: typeof elem.summary === 'string' ? elem.summary : undefined,
        foldId: `fold-${foldIdCounter++}`,
      } : {}),
      children
    };
  }

  if (elem.type === 'separator') {
    return {
      type: 'separator',
      string: elem.string
    };
  }

  if (elem.type === 'newline') {
    return {
      type: 'newline'
    };
  }

  // Layout à onglets façon Odoo (voir architecture.md) : un 'notebook' contient une liste de
  // 'page', chacune pouvant elle-même contenir n'importe quel autre élément de layout (field,
  // group, notebook imbriqué...) — même récursion générique que 'group' ci-dessus, donc
  // l'imbrication (un groupe dans un onglet, un onglet dans un groupe) fonctionne nativement
  // sans code supplémentaire.
  if (elem.type === 'notebook') {
    const children: LayoutElement[] = [];
    if (Array.isArray(elem.children)) {
      elem.children.forEach((child: any) => {
        const parsed = parseLayoutElement(child);
        if (parsed) children.push(parsed);
      });
    }
    return {
      type: 'notebook',
      notebookId: `nb-${notebookIdCounter++}`,
      children
    };
  }

  // Panneau fourni par un module (ex. la grille de vœux de timetable_base), affiché DANS le
  // formulaire, typiquement seul dans un onglet : il n'est adossé à aucun champ, il suit
  // l'enregistrement ouvert (voir currentRecordIds et le rendu dans FormLayoutGrid). Même
  // définition qu'un panneau d'écran de ui.json (`component`, `gridConfig`…), plus un
  // `placeholderText` facultatif, affiché tant qu'il n'y a pas d'enregistrement à suivre.
  if (elem.type === 'panel') {
    if (!elem.component) return null;
    return { type: 'panel', panel: elem };
  }

  if (elem.type === 'page') {
    const children: LayoutElement[] = [];
    if (Array.isArray(elem.children)) {
      elem.children.forEach((child: any) => {
        const parsed = parseLayoutElement(child);
        if (parsed) children.push(parsed);
      });
    }
    return {
      type: 'page',
      string: elem.string,
      highlightActive: elem.highlightActive === true,
      children
    };
  }

  return null;
}


const layoutTree = computed<LayoutElement[]>(() => {
  notebookIdCounter = 0;
  foldIdCounter = 0;
  if (props.formConfig?.fields && props.formConfig.fields.length > 0) {
    const parsed: LayoutElement[] = [];
    props.formConfig.fields.forEach((item: any) => {
      const parsedItem = parseLayoutElement(item);
      if (parsedItem) parsed.push(parsedItem);
    });
    return parsed;
  }

  // Fallback par défaut : tous les champs dans un layout plat — hidden exclu, symétrique avec
  // GenericList.vue/App.vue/GenericListModal.vue (voir architecture.md, section E) : un champ
  // calculé qui n'existe que pour nourrir le readOnlyExpr d'un AUTRE champ ne doit jamais devenir
  // son propre champ de formulaire, qu'il ait été filtré en amont par l'appelant ou non — ce
  // composant ne doit pas dépendre de la discipline de CHAQUE appelant pour rester correct.
  // Les champs techniques (audit, `technical` : composables/useListFormScreen.ts::getFormFieldsConfig) sont des champs du
  // modèle, pas des saisies : une fiche ne les montre que si sa mise en page les nomme.
  return props.fields.filter(f => !f.hidden && !(f as any).technical).map(f => ({
    type: 'field',
    key: f.key,
    label: fieldLabel(f),
    required: f.required === true,
    requiredExpr: f.requiredExpr,
    // readOnly statique du champ (info={"readOnly": True}), comme parseLayoutElement ci-dessus :
    // une fiche sans mise en page déclarée laissait jusqu'ici modifiables ses champs calculés.
    disabled: f.readOnly === true,
    readOnlyExpr: f.readOnlyExpr,
    invisibleExpr: f.invisibleExpr,
    widget: f.widget,
    widgetParams: f.widgetParams,
    originalField: f,
    help: f.help,
    // Absent jusqu'ici de ce fallback (contrairement à parseLayoutElement ci-dessus) : un champ FK
    // à dynamicOptionsFilter déclaré directement sur le field (cas de tout wizard, voir
    // GenericWizard.vue qui ne passe jamais de formConfig.fields explicite) atterrissait toujours
    // ici sans jamais activer le filtre dynamique.
    dynamicOptionsFilter: f.dynamicOptionsFilter
  }));
});

// Déclarer localement le composant récursif de rendu avec h() pour éviter les limitations du compilateur de template
// Mise en évidence des réglages actifs (option `highlightActive` d'un groupe ou d'un onglet) : un
// champ est « actif » si sa valeur n'est pas neutre — vide, null, false, liste vide, ou l'une des
// formConfig.neutralValues. Évalué sur le modèle en cours d'édition : suit la saisie en direct.
function isActiveValue(value: any): boolean {
  if (value === null || value === undefined || value === '' || value === false) return false;
  if (Array.isArray(value)) return value.length > 0;
  return !(props.formConfig?.neutralValues || []).some((neutral: any) => neutral === value);
}

// Nombre de champs actifs dans les groupes mis en évidence d'un onglet (badge de l'onglet).
function countActiveFields(elements: LayoutElement[], model: Record<string, any>, highlighted = false): number {
  return elements.reduce((count, elem) => {
    if (elem.type === 'field' && elem.key) return count + (highlighted && isActiveValue(model[elem.key]) ? 1 : 0);
    if (elem.children) return count + countActiveFields(elem.children, model, highlighted || !!elem.highlightActive);
    return count;
  }, 0);
}

// Badge « Modifié » d'une fiche ordinaire (formConfig.showModifiedBadges) : fourni par GenericForm à
// ses FormLayoutGrid, groupes et onglets imbriqués compris, sans passer par chaque niveau.
const SHOW_MODIFIED_BADGES = Symbol('showModifiedBadges');

/** Champ dont la valeur diffère de celle chargée (comparaison de valeur : objets JSON, listes). */
function isFieldModified(model: Record<string, any>, initial: Record<string, any>, key: string): boolean {
  const normalize = (value: any) => JSON.stringify(value === undefined ? null : value);
  return normalize(model?.[key]) !== normalize(initial?.[key]);
}

/** Clés des champs sous ces éléments de mise en page (groupes, onglets traversés). */
function layoutFieldKeys(elements: LayoutElement[] | undefined, into: string[] = []): string[] {
  for (const elem of elements || []) {
    if (elem.type === 'field' && elem.key) into.push(elem.key);
    if (elem.children) layoutFieldKeys(elem.children, into);
  }
  return into;
}

const FormLayoutGrid: any = defineComponent({
  name: 'FormLayoutGrid',
  props: {
    elements: {
      type: Array as () => LayoutElement[],
      required: true
    },
    localModel: {
      type: Object as () => Record<string, any>,
      required: true
    },
    isEditableForm: {
      type: Boolean,
      required: true
    },
    inline: {
      type: Boolean,
      default: false
    },
    isNested: {
      type: Boolean,
      default: false
    },
    isMultiEdit: {
      type: Boolean,
      default: false
    },
    initialModelValue: {
      type: Object as () => Record<string, any>,
      default: () => ({})
    },
    // Hérité d'un groupe ou d'un onglet `highlightActive` (voir isActiveValue).
    highlightActive: {
      type: Boolean,
      default: false
    }
  },
  setup(gridProps) {
    // Badge « Modifié » hors édition groupée (formConfig.showModifiedBadges, voir GenericForm) :
    // l'état enregistré de la fiche, ou null si l'option est absente.
    const modifiedReference = inject<Ref<Record<string, any> | null>>(SHOW_MODIFIED_BADGES, ref(null));
    return () => {
      // Si inline : max-content 1fr
      // Si non inline : max-content 1fr max-content 1fr
      const gridTemplate = gridProps.inline
        ? 'max-content 1fr'
        : 'max-content 1fr max-content 1fr';

      const isDivergent = (key: string) => {
        return gridProps.isMultiEdit && gridProps.initialModelValue[key] === undefined;
      };

      const isModified = (key: string) => {
        if (!gridProps.isMultiEdit) {
          return !!modifiedReference.value && isFieldModified(gridProps.localModel, modifiedReference.value, key);
        }
        const current = gridProps.localModel[key];
        const initial = gridProps.initialModelValue[key];
        if (current === undefined && initial === undefined) return false;
        return current !== initial;
      };

      return h('div', {
        class: 'fields-layout-container',
        style: gridProps.isNested ? {
          display: 'contents'
        } : {
          display: 'grid',
          gridTemplateColumns: gridTemplate,
          gap: '10px',
          alignItems: 'center',
          width: '100%'
        }
      },
        gridProps.elements.flatMap(elem => {
          if (elem.type === 'newline') {
            return [ h('div', {
              class: 'form-layout-newline',
              style: {
                gridColumn: '1 / -1',
                height: '0',
                width: '100%',
                margin: '0',
                padding: '0'
              }
            }) ];
          }

          if (elem.type === 'separator') {
            return [
              h('div', {
                class: 'form-layout-separator',
                style: {
                  gridColumn: '1 / -1',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '12px',
                  margin: '0',
                  width: '100%'
                }
              }, [
                elem.string ? h('span', { class: 'separator-title' }, elem.string) : null,
                h('hr', { class: 'separator-hr' })
              ])
            ];
          }

          if (elem.type === 'group') {
            const cols = elem.col || (gridProps.inline ? 1 : 2);
            const groupGridTemplate = Array(cols).fill('max-content 1fr').join(' ');
            let gridCol = '1 / -1';
            if (elem.span) {
              gridCol = `span ${elem.span * 2}`;
            }
            if (elem.foldable && elem.foldId) {
              return renderFoldableGroup(elem, gridProps, gridCol, groupGridTemplate);
            }
            return [
              h('div', {
                class: 'form-layout-group',
                role: elem.string ? 'group' : undefined,
                'aria-labelledby': elem.string ? groupDomId(elem) : undefined,
                style: {
                  display: 'grid',
                  gridTemplateColumns: groupGridTemplate,
                  gap: '10px',
                  gridColumn: gridCol,
                  alignItems: 'center',
                  margin: '0'
                }
              }, [
                elem.string ? groupTitle(elem) : null,
                h(FormLayoutGrid, {
                  elements: elem.children || [],
                  localModel: gridProps.localModel,
                  isEditableForm: gridProps.isEditableForm,
                  inline: gridProps.inline,
                  isNested: true,
                  isMultiEdit: gridProps.isMultiEdit,
                  initialModelValue: gridProps.initialModelValue,
                  highlightActive: gridProps.highlightActive || !!elem.highlightActive
                })
              ])
            ];
          }

          if (elem.type === 'panel') {
            // Contexte explicite plutôt que la sélection de l'écran : le formulaire peut être
            // ouvert ailleurs que dans un écran liste + formulaire (popin, assistant), où la
            // ligne sélectionnée n'est pas l'enregistrement affiché.
            const recordIds = currentRecordIds.value;
            const content = recordIds.length
              ? h(ScreenView, { panel: { ...elem.panel, context: { resourceKey: props.resourceKey, recordIds } } })
              : h('div', { class: 'form-panel-placeholder' },
                  elem.panel.placeholderText || $gettext("Enregistrez d'abord l'élément pour accéder à ce panneau."));
            return [ h('div', { class: 'form-layout-panel', style: { gridColumn: '1 / -1', minWidth: '0' } }, [content]) ];
          }

          if (elem.type === 'notebook') {
            return [
              h(NotebookLayout, {
                notebookId: elem.notebookId,
                pages: elem.children || [],
                localModel: gridProps.localModel,
                isEditableForm: gridProps.isEditableForm,
                inline: gridProps.inline,
                isMultiEdit: gridProps.isMultiEdit,
                initialModelValue: gridProps.initialModelValue
              })
            ];
          }

          if (elem.type === 'field' && elem.originalField) {
            const field = elem.originalField;
            const key = elem.key!;

            // Conditions déclaratives (domaines, utils/fieldExpressions.ts — audit SEP-2).
            if (evaluateCondition(elem.invisibleExpr, { model: gridProps.localModel })) {
              return [];
            }
            const required = (elem.required === true) || evaluateCondition(elem.requiredExpr, { model: gridProps.localModel });

            // Accessibilité (RGAA 11.1, 11.10, 11.11 — architecture.md § 31) : chaque champ a un id
            // unique, relié à son libellé (for/id), à son message d'erreur et à son aide
            // (aria-describedby). Les widgets reçoivent les mêmes informations par le contrat
            // commun inputId / labelId / describedBy / invalid.
            const fieldId = fieldDomId(key);
            const labelId = `${fieldId}-label`;
            const errorId = `${fieldId}-error`;
            const helpId = elem.help ? `${fieldId}-help` : undefined;
            const fieldError = fieldErrors[key];
            const describedBy = [fieldError ? errorId : null, helpId].filter(Boolean).join(' ') || undefined;
            const a11yProps = { inputId: fieldId, labelId, describedBy, invalid: !!fieldError };

            const evaluatedDisabled = evaluateCondition(elem.readOnlyExpr, { model: gridProps.localModel });
            const disabled = gridProps.isEditableForm === false || elem.disabled === true || evaluatedDisabled;
            // `elem.label` est déjà résolu par parseLayoutElement (surcharge du layout, sinon
            // libellé du modèle) ; le repli ne sert qu'aux éléments construits en dehors.
            const label = resolveLabel(elem.label, fieldLabel(field));
            // Libellé explicitement nul : le champ n'en affiche aucun. Une chaîne vide, elle,
            // reste un libellé — elle réserve sa colonne sans rien y écrire.
            const hideLabel = label === null;

            const isFull = field.fullWidth === true;
            // Sans libellé, le widget prend AUSSI la colonne du label : c'est un cumul de largeur
            // et non un simple masquage, rien ne doit rester en blanc à sa gauche. La grille
            // compte quatre colonnes hors mode inline (deux paires label/widget), deux en inline.
            const inputStyle = {
              gridColumn: (isFull && !gridProps.inline)
                ? (hideLabel ? 'span 4' : 'span 3')
                : (hideLabel ? 'span 2' : 'auto')
            };

            let inputElement: any = null;

            // Capacité standard des widgets many2one/many2many (SearchableSelect/
            // SearchableMultiSelect, voir architecture.md §15.R) — options recherchées côté
            // serveur plutôt que préchargées, dès qu'un champ FK déclare dynamicOptionsFilter
            // dans ui.json. undefined pour tout champ FK qui n'en déclare pas : comportement
            // strictement inchangé.
            const dynamicSource = elem.dynamicOptionsFilter ? {
              resource: field.resource!,
              filterQueryParam: elem.dynamicOptionsFilter.filterQueryParam,
              filterValue: gridProps.localModel[elem.dynamicOptionsFilter.sourceField],
              // recordIdQueryParam : second filtre statique (l'enregistrement en cours d'édition
              // lui-même, pas un champ frère) — voir LayoutElement.dynamicOptionsFilter plus haut.
              // widgetParams.recordId est injecté par GenericWizard.vue pour tout champ d'étape ;
              // absent hors contexte wizard, où recordIdQueryParam n'est de toute façon jamais
              // déclaré aujourd'hui.
              ...(elem.dynamicOptionsFilter.recordIdQueryParam ? {
                recordIdQueryParam: elem.dynamicOptionsFilter.recordIdQueryParam,
                recordId: elem.widgetParams?.recordId,
              } : {}),
            } : undefined;

            // Widget du champ (widgets/registry.ts::resolveWidget) : le widget déclaré (vue, sinon
            // modèle) s'il accepte la nature du champ, sinon le défaut de sa nature relationnelle —
            // many2one, many2many_tags, one2many (liste intégrée, comme Odoo). Un champ qui n'est ni
            // une relation ni doté d'un widget est rendu plus bas, d'après son type.
            const resolvedWidget = resolveWidget(elem.widget, field, 'form');
            if (resolvedWidget) {
              // Liste déroulante et étiquettes (many2one, many2many_tags) : options, source filtrée,
              // texte d'attente et caractère obligatoire, propres à la fiche. Un champ auto-référent
              // (ex: Classroom.parent_classroom_id, Course.parent_id) n'a jamais lui-même parmi ses
              // options — exclu plutôt que laissé au seul rejet serveur tardif (@constrains, voir
              // classroom.py::_validate_and_sync_classroom_tree) ; un cycle indirect via un
              // descendant reste seulement rejeté côté serveur (plan salles §5, risque #7).
              const isSingle = resolvedWidget.name === 'many2one' || resolvedWidget.name === 'many2one_avatar';
              const isSelectWidget = isSingle || resolvedWidget.name === 'many2many_tags' || resolvedWidget.name === 'many2many_tags_avatar';
              const selfReference = isSingle && field.resource === props.resourceKey && gridProps.localModel.id != null;
              const selectProps = isSelectWidget ? {
                options: selfReference
                  ? (field.options || []).filter((o: any) => String(o.value) !== String(gridProps.localModel.id))
                  : (field.options || []),
                // Choix cherchés au serveur (widgets/registry.ts) : la fiche en est exclue là-bas.
                excludeValues: selfReference ? [gridProps.localModel.id] : undefined,
                dynamicSource: dynamicSource,
                placeholder: isDivergent(key) && !isModified(key) ? $gettext('Valeurs différentes') : field.placeholder,
                required: required && !gridProps.isMultiEdit,
              } : {};
              // Contrat commun à tout widget du registre (voir widgets/registry.ts) : la forme de
              // modelValue dépend du widget (liste d'IDs pour un many2many, objet composite pour un
              // widget de wizard...) — chaque widget est responsable de sa propre valeur par défaut,
              // pas de coercion générique ici.
              inputElement = h(resolvedWidget.component, {
                modelValue: gridProps.localModel[key],
                field: field,
                widgetParams: elem.widgetParams,
                disabled: disabled,
                parentRecord: gridProps.localModel,
                // Ressource de la fiche : un widget qui appelle une méthode de l'enregistrement de
                // la fiche (actions par ligne d'une liste intégrée, ListPreviewField.vue).
                parentResource: props.resourceKey,
                ...selectProps,
                style: inputStyle,
                'onUpdate:modelValue': (val: any) => {
                  gridProps.localModel[key] = val;
                }
              });
            } else if (field.type === 'multiselect') {
              // Choix multiple parmi des valeurs fixes (sans ressource ; un many2many passe par le
              // widget many2many_tags ci-dessus).
              inputElement = h(SearchableMultiSelect, {
                modelValue: Array.isArray(gridProps.localModel[key]) ? gridProps.localModel[key] : (gridProps.localModel[key] ? [gridProps.localModel[key]] : []),
                options: field.options || [],
                dynamicSource: dynamicSource,
                disabled: disabled,
                placeholder: isDivergent(key) && !isModified(key) ? $gettext('Valeurs différentes') : field.placeholder,
                required: required && !gridProps.isMultiEdit,
                style: inputStyle,
                'onUpdate:modelValue': (val: any) => {
                  gridProps.localModel[key] = val;
                },
                onChange: (val: any) => {
                  gridProps.localModel[key] = val;
                }
              });
            } else if (field.type === 'richtext') {
              // Texte mis en forme (colonne RichText, generic.py) : éditeur à barre fixe, chargé à la
              // demande (RichTextField.vue) ; HTML nettoyé en lecture seule.
              inputElement = h(RichTextField, {
                modelValue: gridProps.localModel[key],
                field: field,
                disabled: disabled,
                style: inputStyle,
                'onUpdate:modelValue': (val: any) => {
                  gridProps.localModel[key] = val;
                }
              });
            } else if (field.type === 'text') {
              // Texte long (field.multiline, colonne `Text`) : zone sur plusieurs lignes, qui
              // s'agrandit avec son contenu (CSS `field-sizing`, voir .form-textarea) ; texte court :
              // une ligne.
              inputElement = h(field.multiline ? 'textarea' : 'input', {
                ...(field.multiline ? { rows: 3 } : { type: 'text' }),
                class: [
                  'form-input',
                  field.multiline ? 'form-textarea' : '',
                  isDivergent(key) && !isModified(key) ? 'form-input-divergent' : '',
                  isModified(key) ? 'form-input-modified' : ''
                ],
                style: inputStyle,
                value: gridProps.localModel[key] !== undefined && gridProps.localModel[key] !== null ? gridProps.localModel[key] : '',
                required: required && !gridProps.isMultiEdit,
                disabled: disabled,
                placeholder: isDivergent(key) && !isModified(key)
                  ? $gettext('(Valeurs multiples - Saisir pour modifier)')
                  : (field.placeholder || ''),
                onInput: (e: Event) => {
                  gridProps.localModel[key] = (e.target as HTMLInputElement).value;
                }
              });
            } else if (field.type === 'number') {
              const unitFactor = field.unitFactor || 1;
              inputElement = h('input', {
                type: 'number',
                class: [
                  'form-input',
                  isDivergent(key) && !isModified(key) ? 'form-input-divergent' : '',
                  isModified(key) ? 'form-input-modified' : ''
                ],
                style: field.unitLabel ? undefined : inputStyle,
                value: gridProps.localModel[key] !== undefined && gridProps.localModel[key] !== null ? displayedNumber(field, gridProps.localModel[key]) : '',
                required: required && !gridProps.isMultiEdit,
                disabled: disabled,
                // Bornes converties dans l'unité affichée, arrondies vers l'intérieur : le pas
                // (1 par défaut) part de `min`, une borne fractionnaire rendrait 60 invalide.
                min: field.min !== undefined && unitFactor !== 1 ? Math.ceil(field.min / unitFactor) : field.min,
                max: field.max !== undefined && unitFactor !== 1 ? Math.floor(field.max / unitFactor) : field.max,
                step: field.step || '1',
                placeholder: isDivergent(key) && !isModified(key) ? $gettext('Valeurs différentes') : '',
                onInput: (e: Event) => {
                  const val = (e.target as HTMLInputElement).value;
                  gridProps.localModel[key] = val !== '' ? Math.round(Number(val) * unitFactor * 1000) / 1000 : null;
                }
              });
            } else if (field.type === 'date') {
              inputElement = h('input', {
                type: 'date',
                class: [
                  'form-input',
                  isDivergent(key) && !isModified(key) ? 'form-input-divergent' : '',
                  isModified(key) ? 'form-input-modified' : ''
                ],
                style: inputStyle,
                value: gridProps.localModel[key] || '',
                required: required && !gridProps.isMultiEdit,
                disabled: disabled,
                onInput: (e: Event) => {
                  gridProps.localModel[key] = (e.target as HTMLInputElement).value;
                }
              });
            } else if (field.type === 'boolean') {
              // Case à cocher par défaut (audit § 3.6, comme Odoo) ; l'interrupteur est réservé aux
              // réglages à effet immédiat, par `widget: "boolean_toggle"`.
              const useToggle = elem.widget === 'boolean_toggle';
              inputElement = h('div', {
                class: 'toggle-wrapper',
                style: inputStyle
              }, [
                h(useToggle ? BaseToggle : BaseCheckbox, {
                  ...a11yProps,
                  modelValue: !!gridProps.localModel[key],
                  disabled: disabled,
                  isDivergent: isDivergent(key) && !isModified(key),
                  isModified: isModified(key),
                  'onUpdate:modelValue': (val: boolean) => {
                    gridProps.localModel[key] = val;
                  }
                }),
                h('span', {
                  'aria-hidden': 'true',
                  class: [
                    'toggle-status',
                    isDivergent(key) && !isModified(key) ? 'status-divergent' : ''
                  ]
                }, gridProps.localModel[key] === undefined ? $gettext('Divergent (cliquez pour cocher)') : (useToggle ? (gridProps.localModel[key] ? $gettext('Oui') : $gettext('Non')) : ''))
              ]);
            } else if (field.type === 'select') {
              inputElement = h('select', {
                class: [
                  'select-custom form-select',
                  isDivergent(key) && !isModified(key) ? 'form-select-divergent' : '',
                  isModified(key) ? 'form-select-modified' : ''
                ],
                style: inputStyle,
                value: gridProps.localModel[key] !== undefined && gridProps.localModel[key] !== null ? gridProps.localModel[key] : '',
                required: required && !gridProps.isMultiEdit,
                disabled: disabled,
                onChange: (e: Event) => {
                  const val = (e.target as HTMLSelectElement).value;
                  if (val === '') {
                    gridProps.localModel[key] = null;
                  } else {
                    const num = Number(val);
                    gridProps.localModel[key] = isNaN(num) ? val : num;
                  }
                }
              }, [
                // Pas d'option vide pour un champ non-nullable (voir SearchableSelect.vue) : la
                // choisir enverrait null, silencieusement ignoré par clean_payload côté backend
                // — seule une vraie option (déjà présente dans field.options, ex: "Aucune") l'est.
                field.nullable !== false
                  ? h('option', { value: '' }, isDivergent(key) && !isModified(key) ? $gettext('-- Divergent (Modifier) --') : $gettext('-- Choisir --'))
                  : null,
                ...(field.options || []).map(opt =>
                  h('option', { value: opt.value }, opt.label)
                )
              ]);
            } else if (field.type === 'color') {
              inputElement = h('div', {
                class: [
                  'form-color-swatch-wrapper',
                  disabled ? 'readonly-swatch' : '',
                  isDivergent(key) && !isModified(key) ? 'color-swatch-divergent' : '',
                  isModified(key) ? 'color-swatch-modified' : ''
                ],
                style: inputStyle
              }, [
                h(ColorSwatchPicker, {
                  ...a11yProps,
                  disabled: disabled,
                  modelValue: gridProps.localModel[key] !== undefined ? gridProps.localModel[key] : '',
                  onChange: (val: string) => {
                    gridProps.localModel[key] = val;
                  }
                }),
                isDivergent(key) && !isModified(key)
                  ? h('span', { class: 'color-divergent-text' }, $gettext('Divergent (cliquez pour choisir)'))
                  : null
              ]);
            } else if (field.type === 'duration') {
              inputElement = h(DurationInput, {
                modelValue: gridProps.localModel[key] !== undefined ? gridProps.localModel[key] : null,
                disabled: disabled,
                includeZero: (field as any).durationIncludeZero,
                // Durée plus longue qu'un cours (ex. heures hebdomadaires notifiées) : `max` du
                // champ (info={"max": …}, en minutes), à défaut la durée maximale d'un cours.
                max: field.max,
                style: inputStyle,
                onChange: (val: number | null) => {
                  gridProps.localModel[key] = val;
                }
              });
            } else if (field.type === 'html') {
              // Contenu HTML formaté en lecture seule (ex: message d'info/de confirmation d'un
              // wizard) — jamais un input, aucune valeur remontée dans localModel.
              //
              // ⚠️ `innerHTML` : ce contenu s'EXÉCUTE. Le contrat est que seul le serveur produit
              // un champ `type: 'html'`, et qu'il y échappe toute valeur interpolée (voir
              // backend/app/core/html_text.py::esc, et tests/test_wizard_html_escaping.py qui le
              // vérifie de bout en bout). Ne jamais alimenter un champ de ce type depuis une
              // saisie utilisateur côté client, où cette garantie n'existe pas.
              // `data-icon` : icône du jeu commun posée en tête de l'élément (utils/htmlIcons.ts).
              inputElement = h('div', {
                class: 'form-html-content',
                style: inputStyle,
                innerHTML: decorateHtmlIcons(gridProps.localModel[key] || '')
              });
            } else if (field.type === 'json') {
              // Champ objet calculé côté serveur (ex: Course.underventilated_resource_ids) :
              // jamais un input texte brut sur un objet JS — juste un résumé compact en lecture
              // seule, le détail derrière un bouton (JsonSummaryField). Toujours read-only (pas de widget d'édition
              // générique sensé pour un JSON arbitraire).
              inputElement = h(JsonSummaryField, {
                value: gridProps.localModel[key],
                label: field.label,
                unitLabel: field.unitLabel,
                style: inputStyle,
              });
            } else if (field.type === 'binary') {
              // Widget par défaut de tout champ binaire (n'importe quel fichier) sans widget
              // explicite déclaré — voir BinaryFileField.vue. Un champ binaire avec
              // info={"widget": "image"} ne passe jamais ici : il est intercepté plus haut par
              // resolveWidget (registry.ts), qui rend ImageField à la place.
              inputElement = h(BinaryFileField, {
                modelValue: gridProps.localModel[key],
                disabled: disabled,
                style: inputStyle,
                'onUpdate:modelValue': (val: any) => {
                  gridProps.localModel[key] = val;
                }
              });
            }

            // Aucun libellé : on n'émet pas la cellule du tout plutôt qu'un label vide, sans quoi
            // la colonne resterait réservée et le widget ne pourrait pas s'y étendre.
            // Contrepartie assumée : l'astérisque de champ requis, l'infobulle d'aide et le badge
            // « Modifié » du multi-édition vivent dans ce label et disparaissent avec lui — ce
            // choix ne convient donc qu'aux champs qui se passent des trois.
            if (inputElement) {
              const tag = inputElement.type;
              if (tag === 'input' || tag === 'select' || tag === 'textarea') {
                inputElement = cloneVNode(inputElement, {
                  id: fieldId,
                  'aria-required': required && !gridProps.isMultiEdit ? 'true' : undefined,
                  'aria-invalid': fieldError ? 'true' : undefined,
                  'aria-describedby': describedBy,
                  ...(hideLabel ? { 'aria-label': fieldLabel(field) || key } : {}),
                });
              } else if (typeof tag === 'object' || typeof tag === 'function') {
                // Composant (objet) ou composant fonctionnel (fonction : les enveloppes many2one,
                // many2many_tags… de widgets/registry.ts, qui transmettent le contrat au champ).
                // Libellé masqué (overrideLabel: null) : pas de libellé à désigner, le nom passe par
                // ariaLabel, comme pour un champ natif ci-dessus.
                inputElement = cloneVNode(inputElement, hideLabel
                  ? { ...a11yProps, labelId: undefined, ariaLabel: fieldLabel(field) || key }
                  : a11yProps);
              }
              // Unité dans le champ (FormField.unitLabel) : posée après l'id et les attributs ARIA, qui
              // doivent rester sur l'<input> lui-même. Annoncée avec le champ (aria-describedby).
              if (field.type === 'number' && field.unitLabel && tag === 'input') {
                const unitId = `${fieldId}-unit`;
                inputElement = cloneVNode(inputElement, {
                  'aria-describedby': [unitId, describedBy].filter(Boolean).join(' '),
                });
                inputElement = h('span', { class: 'form-input-unit-wrap', style: inputStyle }, [
                  inputElement,
                  h('span', { id: unitId, class: 'form-input-unit' }, field.unitLabel),
                ]);
              }
              if (fieldError) {
                inputElement = h('div', { class: 'form-field-error-wrap', style: inputStyle }, [
                  inputElement,
                  h('p', { id: errorId, class: 'form-field-error' }, [h(BaseIcon, { name: 'alert-triangle' }), fieldError]),
                ]);
              }
            }

            if (hideLabel) {
              return [ inputElement ];
            }

            // Case en ligne (labelInline) : la case, puis son libellé et son aide en clair, sur
            // toute la largeur. Même contrat d'accessibilité qu'un booléen ordinaire : label for/id,
            // aide reliée par aria-describedby (id `-help`), erreur dessous.
            if (field.type === 'boolean' && (elem.labelInline ?? field.labelInline) && !gridProps.isMultiEdit) {
              return [
                h('div', { class: 'form-check-inline', style: { gridColumn: '1 / -1' } }, [
                  h(BaseCheckbox, {
                    ...a11yProps,
                    modelValue: !!gridProps.localModel[key],
                    disabled,
                    'onUpdate:modelValue': (val: boolean) => { gridProps.localModel[key] = val; },
                  }),
                  h('div', { class: 'form-check-text' }, [
                    h('label', { class: 'form-check-label', for: fieldId, id: labelId }, [
                      label,
                      required ? h('span', { class: 'required-indicator', 'aria-hidden': 'true' }, ' *') : null,
                    ]),
                    elem.help ? h('div', { id: helpId, class: 'form-check-help', innerHTML: renderMarkdown(elem.help) }) : null,
                    fieldError ? h('p', { id: errorId, class: 'form-field-error' }, [h(BaseIcon, { name: 'alert-triangle' }), fieldError]) : null,
                  ]),
                ]),
              ];
            }

            // Cellule du libellé : le <label> ne contient que le texte (et l'astérisque, masqué aux
            // lecteurs d'écran qui annoncent déjà « obligatoire » grâce à aria-required) ; l'aide et
            // le badge « Modifié » sont à côté, hors du nom accessible du champ.
            const labelElement = h('div', {
              class: 'form-label-cell',
              style: {
                gridColumn: 'auto',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'flex-start',
                gap: '2px',
                // Widget sur plusieurs lignes (registre, labelAlignTop) : le libellé suit la première.
                ...(widgetAlignsLabelTop(elem.widget) || field.type === 'richtext' ? { alignSelf: 'start', paddingTop: '4px' } : {}),
              }
            }, [
              h('span', {
                style: {
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '4px'
                }
              }, [
                h('label', { class: 'form-label', for: fieldId, id: labelId }, [
                  label,
                  required ? h('span', { class: 'required-indicator', 'aria-hidden': 'true' }, ' *') : null,
                ]),
                elem.help ? h(BaseTooltip, { htmlContent: renderMarkdown(elem.help), id: helpId, label: label || undefined }) : null
              ]),
              isModified(key) ? h('span', { class: 'field-modified-badge', style: { marginLeft: '0px', marginTop: '4px' } }, [h(BaseIcon, { name: 'edit' }), ` ${$gettext('Modifié')}`]) : null
            ]);

            if (gridProps.highlightActive) {
              const stateClass = isActiveValue(gridProps.localModel[key]) ? 'form-field--active' : 'form-field--inactive';
              return [ cloneVNode(labelElement, { class: stateClass }), cloneVNode(inputElement, { class: stateClass }) ];
            }
            return [ labelElement, inputElement ];
          }

          return [];
        })
      );
    };
  }
});

// Layout à onglets (voir architecture.md, layout notebook/page) : contrairement à 'group', qui
// délègue directement à une instance imbriquée de FormLayoutGrid, un notebook a besoin d'un état
// local réactif (l'onglet actif) — impossible à porter dans FormLayoutGrid elle-même, qui rend
// D'UN SEUL COUP tous les éléments de son tableau `elements` dans une seule fonction de rendu
// partagée (pas d'instance de composant séparée par élément). D'où ce composant dédié, avec son
// propre setup()/ref() — même mécanisme que 'group' pour le rendu de la page active (délégation à
// FormLayoutGrid), simplement précédé d'une barre d'onglets qui pilote quelle page est affichée.
const NotebookLayout: any = defineComponent({
  name: 'NotebookLayout',
  props: {
    notebookId: {
      type: String,
      default: ''
    },
    pages: {
      type: Array as () => LayoutElement[],
      required: true
    },
    localModel: {
      type: Object as () => Record<string, any>,
      required: true
    },
    isEditableForm: {
      type: Boolean,
      required: true
    },
    inline: {
      type: Boolean,
      default: false
    },
    isMultiEdit: {
      type: Boolean,
      default: false
    },
    initialModelValue: {
      type: Object as () => Record<string, any>,
      default: () => ({})
    }
  },
  setup(notebookProps) {
    // Contrôlé via le registre partagé notebookActiveIndex (clé = notebookId) plutôt qu'un ref()
    // local — permet à handleSubmit() de basculer l'onglet actif depuis l'extérieur de ce
    // composant (voir déclaration de notebookActiveIndex plus haut).
    const activeIndex = computed({
      get: () => notebookActiveIndex[notebookProps.notebookId] ?? 0,
      set: (v: number) => { notebookActiveIndex[notebookProps.notebookId] = v; }
    });
    // Onglets à réglages mis en évidence (highlightActive) : à l'ouverture d'un autre
    // enregistrement, afficher le premier onglet qui porte un réglage actif plutôt que de rester
    // sur l'onglet précédent, peut-être vide pour celui-ci. Sans effet sur les autres notebooks.
    watch(() => notebookProps.localModel?.id, () => {
      const pages = notebookProps.pages || [];
      if (!pages.some((page: LayoutElement) => page.highlightActive)) return;
      const first = pages.findIndex((page: LayoutElement) =>
        countActiveFields(page.children || [], notebookProps.localModel, !!page.highlightActive) > 0);
      if (first >= 0) activeIndex.value = first;
    }, { immediate: true });
    const tabUid = `${formId}-nb-${useId()}`;
    return () => {
      const pages = notebookProps.pages || [];
      if (activeIndex.value >= pages.length) activeIndex.value = 0;
      const activePage = pages[activeIndex.value];
      // Onglet occupé uniquement par un (ou des) panneau(x) de module (nœud 'panel') : le panneau
      // prend toute la place de l'onglet, sans marge (voir .form-notebook--panel-page).
      const isPanelPage = !!activePage?.children?.length
        && activePage.children.every((child: LayoutElement) => child.type === 'panel');

      return h('div', {
        class: ['form-notebook', isPanelPage ? 'form-notebook--panel-page' : ''],
        style: { gridColumn: '1 / -1', width: '100%' }
      }, [
        // Motif « onglets » de WAI-ARIA (RGAA 7.1) : un seul arrêt de tabulation (l'onglet actif),
        // les flèches, Début et Fin changent d'onglet ; l'onglet actif est annoncé « sélectionné ».
        h('div', {
          class: 'form-notebook-tabs',
          role: 'tablist',
          onKeydown: (e: KeyboardEvent) => {
            const moves: Record<string, number> = { ArrowRight: 1, ArrowLeft: -1 };
            let next = -1;
            if (e.key in moves) next = (activeIndex.value + moves[e.key] + pages.length) % pages.length;
            else if (e.key === 'Home') next = 0;
            else if (e.key === 'End') next = pages.length - 1;
            if (next < 0) return;
            e.preventDefault();
            activeIndex.value = next;
            nextTick(() => document.getElementById(`${tabUid}-tab-${next}`)?.focus());
          }
        }, pages.map((page, i) =>
          h('button', {
            type: 'button',
            role: 'tab',
            id: `${tabUid}-tab-${i}`,
            'aria-selected': i === activeIndex.value ? 'true' : 'false',
            'aria-controls': `${tabUid}-panel`,
            tabindex: i === activeIndex.value ? 0 : -1,
            class: ['form-notebook-tab', i === activeIndex.value ? 'form-notebook-tab-active' : ''],
            onClick: (e: Event) => {
              e.preventDefault();
              activeIndex.value = i;
            }
          }, [
            page.string || $gettext('Onglet %{number}', { number: i + 1 }),
            // Réglages actifs de l'onglet (groupes `highlightActive`) : on voit, sans l'ouvrir, quel
            // onglet porte effectivement quelque chose.
            ...(() => {
              const count = countActiveFields(page.children || [], notebookProps.localModel, !!page.highlightActive);
              return count > 0 ? [h('span', { class: 'form-notebook-tab-count', 'aria-label': $ngettext('%{count} réglage actif', '%{count} réglages actifs', count, { count }) }, String(count))] : [];
            })()
          ])
        )),
        h('div', {
          class: 'form-notebook-page',
          role: 'tabpanel',
          id: `${tabUid}-panel`,
          'aria-labelledby': `${tabUid}-tab-${activeIndex.value}`,
          style: isPanelPage ? { display: 'flex', flexDirection: 'column', width: '100%' } : {
            display: 'grid',
            gridTemplateColumns: notebookProps.inline ? 'max-content 1fr' : 'max-content 1fr max-content 1fr',
            gap: '10px',
            alignItems: 'center',
            width: '100%'
          }
        }, activePage ? [
          h(FormLayoutGrid, {
            elements: activePage.children || [],
            localModel: notebookProps.localModel,
            isEditableForm: notebookProps.isEditableForm,
            inline: notebookProps.inline,
            isNested: true,
            isMultiEdit: notebookProps.isMultiEdit,
            initialModelValue: notebookProps.initialModelValue,
            highlightActive: !!activePage.highlightActive
          })
        ] : [])
      ]);
    };
  }
});

// Copie locale réactive pour éviter de modifier directement le modèle parent avant soumission
const localModel = ref<Record<string, any>>({});
const initialModelValue = ref<Record<string, any>>({});

// État enregistré, réactif (pristineModel ne l'est pas) : référence du badge « Modifié » et du
// compteur du sommaire. initialModelValue ne convient pas hors édition groupée : en fiche reliée
// par v-model, il suit la saisie.
const pristineValues = ref<Record<string, any>>({});
provide(SHOW_MODIFIED_BADGES, computed(() => (props.formConfig?.showModifiedBadges === true ? pristineValues.value : null)));

// Sommaire des rubriques (formConfig.outline) : groupes titrés du premier niveau, avec le nombre de
// leurs champs modifiés non enregistrés. Moins de deux groupes : pas de sommaire.
const outlineContentRef = ref<HTMLElement | null>(null);
const activeOutlineId = ref<string | null>(null);
const outlineGroups = computed(() => {
  if (props.formConfig?.outline !== true) return [];
  return layoutTree.value
    .filter((elem) => elem.type === 'group' && elem.string)
    .map((elem) => ({
      id: groupDomId(elem),
      label: elem.string as string,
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
// État enregistré, référence de la détection de saisie non enregistrée (voir resetPristine, plus
// bas) — déclaré ici, avant le watch immédiat sur props.modelValue qui le pose dès le montage.
const pristineSnapshot = ref('');
let pristineModel: Record<string, any> = {};

const isMultiEdit = computed(() => {
  return props.selectedRecords && props.selectedRecords.length > 1;
});

// Validation générique des champs requis (required=true ou requiredExpr, voir LayoutElement) au
// moment de la soumission — nécessaire en plus de la validation HTML5 native des <input required>
// (GenericForm.vue plus bas) car un widget en collection (OwnedRelationField, "au moins une ligne
// requise" — voir Teacher.discipline_lines) ne porte aucun <input> natif à valider, et un champ
// placé sur un onglet notebook non actif n'est même pas rendu dans le DOM (voir NotebookLayout) :
// la validation native ne peut couvrir ni l'un ni l'autre cas. L'erreur est signalée via le store
// de notification partagé (déjà utilisé pour toute erreur de sauvegarde, voir App.vue/
// GenericListModal.vue/Many2ManyOrderedList.vue) plutôt qu'une bannière dédiée à ce formulaire.

function isValueEmpty(value: any): boolean {
  if (Array.isArray(value)) return value.length === 0;
  return value === null || value === undefined || value === '';
}

function evaluateRequired(elem: LayoutElement, model: Record<string, any>): boolean {
  if (elem.required) return true;
  return evaluateCondition(elem.requiredExpr, { model });
}

// Conteneur à ouvrir pour montrer un champ : un onglet de notebook, ou un groupe repliable.
type NotebookTabRef = { notebookId: string; pageIndex: number } | { foldId: string };

// Parcourt TOUTES les pages de TOUS les notebooks (pas seulement l'onglet actif) puisqu'un champ
// requis peut être caché sur un onglet non consulté par l'utilisateur — accumule le chemin des
// onglets ancêtres traversés pour pouvoir les rendre actifs d'un coup si ce champ est en défaut.
function findFirstInvalidRequiredField(
  elements: LayoutElement[],
  model: Record<string, any>,
  path: NotebookTabRef[] = []
): { key: string; label: string; path: NotebookTabRef[] } | null {
  for (const elem of elements) {
    if (elem.type === 'field' && elem.key) {
      if (evaluateRequired(elem, model) && isValueEmpty(model[elem.key])) {
        return { key: elem.key, label: elem.label || elem.key, path };
      }
    } else if (elem.type === 'group' && elem.children) {
      const groupPath = elem.foldId ? [...path, { foldId: elem.foldId }] : path;
      const found = findFirstInvalidRequiredField(elem.children, model, groupPath);
      if (found) return found;
    } else if (elem.type === 'notebook' && elem.children) {
      for (let pageIndex = 0; pageIndex < elem.children.length; pageIndex++) {
        const page = elem.children[pageIndex];
        const found = findFirstInvalidRequiredField(page.children || [], model, [...path, { notebookId: elem.notebookId || '', pageIndex }]);
        if (found) return found;
      }
    }
  }
  return null;
}

// Retourne false et bascule sur l'onglet en défaut si un champ requis est vide — appelé en tête de
// handleSubmit(). Ignoré en édition groupée (isMultiEdit) : seuls les champs explicitement
// modifiés y sont soumis (payload partiel), un champ requis peut légitimement rester non touché
// pour la plupart des enregistrements sélectionnés.
function validateRequiredFields(): boolean {
  if (isMultiEdit.value) return true;
  const invalid = findFirstInvalidRequiredField(layoutTree.value, localModel.value);
  if (!invalid) return true;
  for (const ref of invalid.path) {
    if ('foldId' in ref) foldOpen[ref.foldId] = true;
    else notebookActiveIndex[ref.notebookId] = ref.pageIndex;
  }
  const message = $gettext('Le champ « %{label} » est obligatoire.', { label: invalid.label });
  // Erreur affichée sous le champ (aria-invalid + aria-describedby) et focus envoyé dessus
  // (RGAA 11.10, 11.11) ; la notification, annoncée par les lecteurs d'écran, est gardée.
  fieldErrors[invalid.key] = message;
  notificationStore.showNotification('error', message);
  nextTick(() => focusField(invalid.key));
  return false;
}

/** Id DOM stable du titre d'un groupe (pour role="group" + aria-labelledby). */
const groupIds = new WeakMap<object, string>();
let groupCounter = 0;
function groupDomId(elem: object): string {
  let id = groupIds.get(elem);
  if (!id) { id = `${formId}-g-${++groupCounter}`; groupIds.set(elem, id); }
  return id;
}

/**
 * Titre d'un groupe. Un groupe titré dont le seul élément est un champ sans libellé
 * (`overrideLabel: null`, typiquement une liste pleine largeur) fait de son titre le libellé du
 * champ : l'aide « ? » du champ, qui n'a plus de libellé où s'afficher, passe à côté du titre — hors
 * du <h3>, pour ne pas entrer dans le nom accessible du groupe. Même id que l'aide d'un champ
 * libellé : l'aria-describedby du champ la retrouve.
 */
function groupTitle(elem: LayoutElement) {
  const heading = h('h3', { class: 'group-title', id: groupDomId(elem) }, elem.string);
  const only = elem.children?.length === 1 ? elem.children[0] : undefined;
  if (!only || only.type !== 'field' || only.label !== null || !only.help || !only.key) return heading;
  return h('div', { class: 'group-title-row' }, [
    heading,
    h(BaseTooltip, { htmlContent: renderMarkdown(only.help), id: `${fieldDomId(only.key)}-help`, label: elem.string || undefined }),
  ]);
}

/** Évalue la condition `invisibleExpr` d'un élément ; une condition invalide laisse l'élément visible. */
function isElementInvisible(elem: LayoutElement, model: Record<string, any>): boolean {
  return evaluateCondition(elem.invisibleExpr, { model });
}

/** Au moins un champ visible sous ces éléments ? (un pli sans champ visible n'est pas rendu) */
function hasVisibleField(elements: LayoutElement[], model: Record<string, any>): boolean {
  return elements.some((e) => {
    if (e.type === 'field') return !isElementInvisible(e, model);
    return !!e.children && hasVisibleField(e.children, model);
  });
}

/** Champ `field` de ces éléments, groupes traversés (pour le résumé d'un pli). */
function findLayoutField(elements: LayoutElement[], key: string): LayoutElement | undefined {
  for (const e of elements) {
    if (e.type === 'field' && e.key === key) return e;
    const found = e.children ? findLayoutField(e.children, key) : undefined;
    if (found) return found;
  }
  return undefined;
}

/** Valeur d'un nombre telle que son champ l'affiche : convertie par `unitFactor`, arrondie au centième. */
function displayedNumber(field: FormField | undefined, value: any): any {
  if (value === null || value === undefined || value === '') return value;
  const factor = field?.unitFactor || 1;
  return factor === 1 ? value : Math.round((Number(value) / factor) * 100) / 100;
}

/** Valeur d'un champ en texte, comme le formulaire l'affiche (unité, libellé d'option, Oui/Non). */
function formatFieldValue(elem: LayoutElement | undefined, value: any): string {
  const field = elem?.originalField;
  if (value === null || value === undefined || value === '') return '—';
  if (field?.type === 'boolean') return value ? $gettext('Oui') : $gettext('Non');
  const option = field?.options?.find((o) => o.value === value);
  if (option) return option.label;
  // Relation : le nom porté par la fiche (`relation_names`), plus aucune option préchargée.
  if (field?.resource) {
    const nameOf = (id: unknown) => relationNameOf(localModel.value, field.key, id) ?? String(id);
    return Array.isArray(value) ? value.map(nameOf).join(', ') : nameOf(value);
  }
  if (field?.type === 'number') {
    const shown = displayedNumber(field, value);
    return field.unitLabel ? `${shown} ${field.unitLabel}` : String(shown);
  }
  return String(value);
}

/**
 * Phrase d'un pli replié : chaque `{clé}` devient la valeur courante du champ, telle qu'il
 * l'affiche. Une clé inconnue reste telle quelle, pour se voir au lieu de disparaître.
 */
function foldSummary(elem: LayoutElement, model: Record<string, any>): string {
  return (elem.summary || '').replace(/\{(\w+)\}/g, (whole, key: string) => {
    const field = findLayoutField(elem.children || [], key);
    return field ? formatFieldValue(field, model[key]) : whole;
  });
}

/**
 * Groupe repliable : une ligne-bouton (titre, chevron, résumé quand il est replié), puis le corps.
 * Le corps est toujours rendu, seulement masqué : un champ non rendu échapperait à fieldErrors et à
 * la validation, et un champ invalide masqué doit pouvoir rouvrir son pli (onFormInvalid).
 */
function renderFoldableGroup(elem: LayoutElement, gridProps: any, gridCol: string, gridTemplate: string) {
  if (!hasVisibleField(elem.children || [], gridProps.localModel)) return [];
  const foldId = elem.foldId!;
  const open = foldOpen[foldId] ?? !elem.folded;
  const bodyId = `${formId}-${foldId}`;
  const summary = !open && elem.summary ? foldSummary(elem, gridProps.localModel) : '';
  return [
    h('div', { class: ['form-fold', { 'is-open': open }], style: { gridColumn: gridCol } }, [
      h('button', {
        type: 'button',
        class: 'form-fold-toggle',
        'aria-expanded': open ? 'true' : 'false',
        'aria-controls': bodyId,
        onClick: () => { foldOpen[foldId] = !open; },
      }, [
        h(BaseIcon, { name: 'chevron-right', class: 'form-fold-chevron' }),
        h('span', { class: 'form-fold-title' }, elem.string),
        summary ? h('span', { class: 'form-fold-summary' }, `— ${summary}`) : null,
      ]),
      h('div', {
        id: bodyId,
        class: 'form-fold-body',
        'data-fold-id': foldId,
        style: { display: open ? 'grid' : 'none', gridTemplateColumns: gridTemplate },
      }, [
        h(FormLayoutGrid, {
          elements: elem.children || [],
          localModel: gridProps.localModel,
          isEditableForm: gridProps.isEditableForm,
          inline: gridProps.inline,
          isNested: true,
          isMultiEdit: gridProps.isMultiEdit,
          initialModelValue: gridProps.initialModelValue,
          highlightActive: gridProps.highlightActive || !!elem.highlightActive,
        }),
      ]),
    ]),
  ];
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

/** Le formulaire porte-t-il au moins un champ obligatoire ? (légende de l'astérisque) */
function containsRequired(elements: LayoutElement[]): boolean {
  return elements.some((e) => (e.type === 'field' && (e.required || !!e.requiredExpr))
    || ((e.type === 'group' || e.type === 'notebook' || e.type === 'page') && containsRequired(e.children || [])));
}
const hasRequiredFields = computed(() => !isMultiEdit.value && containsRequired(layoutTree.value));

// Formulaire en fenêtre modale : vrai dialogue (focus piégé, Échap = Annuler).
const dialogRef = ref<HTMLElement | null>(null);
useDialogFocus(dialogRef, computed(() => !props.inline && !props.headless), { onEscape: () => handleCancel() });

/** Messages d'erreur affichés sous les champs, par clé de champ. */
const fieldErrors = reactive<Record<string, string>>({});

/** Id DOM d'un champ du formulaire (unique dans la page, voir formId). */
function fieldDomId(key: string): string {
  return `${formId}-f-${key.replace(/[^A-Za-z0-9_-]/g, '_')}`;
}

/** Donne le focus au champ `key` : son contrôle s'il en a un, sinon son premier élément focusable. */
function focusField(key: string) {
  const id = fieldDomId(key);
  const target = document.getElementById(id)
    || document.querySelector<HTMLElement>(`[aria-labelledby~="${id}-label"] input, [aria-labelledby~="${id}-label"] button`);
  target?.focus();
}

// Une erreur disparaît dès que le champ est renseigné.
watch(() => localModel.value, (model) => {
  for (const key of Object.keys(fieldErrors)) {
    if (!isValueEmpty(model?.[key])) delete fieldErrors[key];
  }
}, { deep: true });

let oldLocalModelStr = '';
let onchangeTimeout: ReturnType<typeof setTimeout> | null = null;

function initializeModel() {
  for (const key of Object.keys(fieldErrors)) delete fieldErrors[key];
  if (isMultiEdit.value) {
    const model: Record<string, any> = {};
    props.fields.forEach(field => {
      const key = field.key;
      if (!props.selectedRecords || props.selectedRecords.length === 0) return;
      const firstVal = props.selectedRecords[0][key];
      const isIdentical = props.selectedRecords.every(rec => rec[key] === firstVal);
      if (isIdentical) {
        model[key] = firstVal;
      } else {
        model[key] = undefined;
      }
    });
    // Nom des valeurs communes (utils/relationNames.ts) : celui de la première fiche, la paire
    // [id, nom] ne servant que pour la valeur qu'elle désigne.
    const names = props.selectedRecords?.[0]?.[RELATION_NAMES_KEY];
    if (names) model[RELATION_NAMES_KEY] = names;
    localModel.value = model;
    initialModelValue.value = JSON.parse(JSON.stringify(model));
  } else {
    const cleanNewVal = props.modelValue ? { ...props.modelValue } : {};
    
    localModel.value = cleanNewVal;
    initialModelValue.value = JSON.parse(JSON.stringify(cleanNewVal));
    
    props.fields.forEach(field => {
      if (field.type === 'boolean' && localModel.value[field.key] === undefined) {
        const defaultVal = (field as any).default !== undefined ? (field as any).default : false;
        localModel.value[field.key] = defaultVal;
        initialModelValue.value[field.key] = defaultVal;
      }
      if (field.type === 'color' && !localModel.value[field.key]) {
        const defaultVal = (field as any).default || DEFAULT_RECORD_COLOR;
        localModel.value[field.key] = defaultVal;
        initialModelValue.value[field.key] = defaultVal;
      }
      if (field.type === 'select' && localModel.value[field.key] === undefined) {
        const defaultVal = (field as any).default !== undefined ? (field as any).default : null;
        localModel.value[field.key] = defaultVal;
        initialModelValue.value[field.key] = defaultVal;
      }
      // Tous les champs duration existants sont non-nullables avec une valeur par défaut réelle
      // côté backend (voir backend/app/core/models/*.py) — pas de placeholder "-- Choisir --" dans
      // DurationInput.vue, donc toujours seeder une valeur concrète ici (même motif que select
      // ci-dessus), pour ne jamais laisser localModel[key] undefined le temps qu'un nouvel
      // enregistrement soit soumis.
      if (field.type === 'duration' && localModel.value[field.key] === undefined) {
        const defaultVal = (field as any).default !== undefined ? (field as any).default : 0;
        localModel.value[field.key] = defaultVal;
        initialModelValue.value[field.key] = defaultVal;
      }
      // Un champ multiselect (relation possédée via OwnedRelationField, ou multiselect classique
      // via SearchableMultiSelect, voir FormLayoutGrid) attend toujours un tableau — jamais
      // undefined. Sur un NOUVEL enregistrement (props.modelValue vide), la clé n'existe pas
      // encore dans localModel : sans ce défaut, OwnedRelationField/SearchableMultiSelect
      // reçoivent modelValue=undefined et Vue avertit ("Expected Array, got Undefined"). Même
      // motif que les défauts boolean/color/select/duration ci-dessus.
      if (field.type === 'multiselect' && localModel.value[field.key] === undefined) {
        localModel.value[field.key] = [];
        initialModelValue.value[field.key] = [];
      }
    });
    oldLocalModelStr = JSON.stringify(localModel.value);
  }
}

// Watch props.modelValue et props.selectedRecords pour mettre à jour la copie locale
watch([() => props.modelValue, () => props.selectedRecords], () => {
  // Écho de notre propre saisie : chaque frappe remonte au parent (update:modelValue, voir le watch
  // sur localModel ci-dessous), qui nous la renvoie aussitôt en props. Ce n'est pas un nouvel
  // enregistrement : la référence « enregistrée » (pristine) ne doit pas bouger, sinon la saisie
  // ne serait jamais vue comme modifiée.
  const isEcho = !isMultiEdit.value && oldLocalModelStr !== '' && JSON.stringify(props.modelValue) === oldLocalModelStr;
  initializeModel();
  if (!isEcho) resetPristine();
}, { immediate: true, deep: true });

// Synchroniser les saisies locales en temps réel avec le parent pour forcer la réactivité du bouton d'ajout (uniquement hors modification groupée)
watch(localModel, (newVal) => {
  if (isMultiEdit.value) return;
  const newStr = JSON.stringify(newVal);
  if (newStr === JSON.stringify(props.modelValue)) return;
  
  // Identifier le champ qui a changé
  let changedKey: string | null = null;
  const oldObj = oldLocalModelStr ? JSON.parse(oldLocalModelStr) : {};
  for (const k in newVal) {
    if (JSON.stringify(newVal[k]) !== JSON.stringify(oldObj[k])) {
      changedKey = k;
      break;
    }
  }
  
  oldLocalModelStr = newStr;
  emit('update:modelValue', { ...newVal });
  
  // Appel onchange serveur si on connaît le champ modifié
  if (changedKey && props.resourceKey) {
    if (onchangeTimeout) clearTimeout(onchangeTimeout);
    onchangeTimeout = setTimeout(async () => {
      try {
        const response = await api.apiFetch(`/api/generic/${props.resourceKey}/onchange`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            values: localModel.value,
            field_changed: changedKey
          })
        });
        const data = await response.json();
        if (data.status === 'success' && data.diff) {
          let hasChanges = false;
          for (const k in data.diff) {
            if (localModel.value[k] !== data.diff[k]) {
              localModel.value[k] = data.diff[k];
              hasChanges = true;
            }
          }
          if (hasChanges) {
             oldLocalModelStr = JSON.stringify(localModel.value);
             emit('update:modelValue', { ...localModel.value });
          }
        }
      } catch (e) {
        console.error("Erreur lors de l'appel onchange:", e);
      }
    }, 250);
  }
}, { deep: true });

// ==========================================
// SAISIE NON ENREGISTRÉE (voir architecture.md § 15.AI)
// ==========================================
// `pristine` : l'état enregistré des champs du formulaire, posé quand un enregistrement est chargé
// (pas sur l'écho de notre propre saisie, voir le watch sur props.modelValue) et après chaque
// enregistrement réussi. Distinct d'initialModelValue, qui suit la saisie à chaque écho et sert aux
// badges « Modifié » de l'édition groupée.
//
// Comparaison normalisée : un widget peut écrire au montage une valeur « vide » d'une autre forme
// que celle reçue (null, '', undefined, []) — ce n'est pas une saisie de l'utilisateur.
function normalizeForDirtyCheck(value: any): any {
  if (value === undefined || value === null || value === '') return null;
  if (Array.isArray(value) && value.length === 0) return null;
  return value;
}

function trackedSnapshot(model: Record<string, any>): string {
  const out: Record<string, any> = {};
  for (const field of props.fields) out[field.key] = normalizeForDirtyCheck(model?.[field.key]);
  return JSON.stringify(out);
}

function resetPristine() {
  pristineModel = JSON.parse(JSON.stringify(localModel.value || {}));
  pristineValues.value = pristineModel;
  pristineSnapshot.value = trackedSnapshot(localModel.value);
}

// Une relation possédée (OwnedRelationField) reçoit du serveur une liste d'ids, qu'elle remplace
// dès son montage par les lignes complètes chargées pour l'édition (mêmes ids). Ce n'est pas une
// saisie : on adopte ces lignes comme état enregistré du champ, pour que les modifications faites
// ENSUITE dans ces lignes soient bien vues. Watch « pre » : passe avant le rendu, Enregistrer
// n'apparaît pas même un instant.
function isIdList(value: any): boolean {
  return Array.isArray(value) && value.length > 0 && value.every(item => typeof item === 'number');
}
function rowIds(value: any): number[] | null {
  if (!Array.isArray(value) || !value.every(item => item && typeof item === 'object' && item.id != null)) return null;
  return value.map(item => item.id);
}
watch(localModel, (model) => {
  let upgraded = false;
  for (const field of props.fields) {
    const before = pristineModel[field.key];
    if (!isIdList(before)) continue;
    const ids = rowIds(model?.[field.key]);
    if (!ids || ids.length !== before.length || !before.every((id: number) => ids.includes(id))) continue;
    pristineModel[field.key] = JSON.parse(JSON.stringify(model[field.key]));
    upgraded = true;
  }
  if (upgraded) {
    pristineSnapshot.value = trackedSnapshot(pristineModel);
    pristineValues.value = { ...pristineModel };
  }
}, { deep: true });

// ==========================================
// CHAMPS BINAIRES DE LA FICHE (architecture.md § 15.AR)
// ==========================================
// Une ligne de liste ne porte jamais les colonnes binaires (photo…) : ouverte depuis une liste, la
// fiche les lit sur l'enregistrement (`GET /api/generic/{ressource}/{id}`), et les pose comme état
// enregistré — ce n'est pas une saisie (ni onchange, ni badge « Modifié », ni bouton Enregistrer).
// Seulement une clé ABSENTE : `null` est une vraie valeur (pas de photo), et une valeur déjà saisie
// n'est jamais écrasée. Tant qu'elle manque, elle n'est pas envoyée à l'enregistrement
// (buildSubmitPayload ne reprend que les clés présentes) : la photo n'est jamais effacée par
// mégarde.
const binaryFieldKeys = computed(() => props.fields.filter(field => field.type === 'binary').map(field => field.key));
watch(
  [() => props.resourceKey, () => localModel.value?.id, isMultiEdit, () => binaryFieldKeys.value.join(',')],
  async ([resource, id, multiEdit]) => {
    if (multiEdit || !resource || typeof id !== 'number') return;
    const missing = binaryFieldKeys.value.filter(key => !(key in localModel.value));
    if (!missing.length) return;
    let record: Record<string, unknown>;
    try {
      record = await api.fetchGenericItem(resource, id);
    } catch {
      return;
    }
    if (!record || localModel.value?.id !== id) return;
    const loaded = missing.filter(key => !(key in localModel.value) && key in record);
    if (!loaded.length) return;
    for (const key of loaded) {
      localModel.value[key] = record[key];
      initialModelValue.value[key] = JSON.parse(JSON.stringify(record[key]));
      pristineModel[key] = JSON.parse(JSON.stringify(record[key]));
    }
    oldLocalModelStr = JSON.stringify(localModel.value);
    pristineValues.value = { ...pristineModel };
    pristineSnapshot.value = trackedSnapshot(pristineModel);
  },
  { immediate: true },
);

const isDirty = computed(() => isEditableForm.value && trackedSnapshot(localModel.value) !== pristineSnapshot.value);
const isCreating = computed(() => !isMultiEdit.value && !localModel.value?.id);
const saving = ref(false);

// Boutons de l'en-tête. Dans le panneau, Enregistrer/Annuler n'apparaissent que s'il y a quelque
// chose à enregistrer ou à abandonner ; dans la popin, ils restent toujours visibles (Annuler est
// aussi le seul moyen de la fermer).
const canDelete = computed(() => !!localModel.value?.id && !isMultiEdit.value && isDeletableForm.value);
// Dupliquer : un enregistrement existant (ou une édition groupée), menu dans l'en-tête, parent
// qui sait le faire, et pas exclu par l'écran (formConfig.duplicable: false).
const canDuplicate = computed(() =>
  !!props.duplicable && props.formConfig?.duplicable !== false && actionsInHeader.value
  && (isMultiEdit.value ? !!props.selectedRecords?.length : !!localModel.value?.id)
);
const canDeleteSelection = computed(() => !!isMultiEdit.value && isDeletableForm.value && actionsInHeader.value);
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



const formId = `generic-form-${useId()}`;
const formRef = ref<HTMLFormElement | null>(null);
const headerRef = ref<HTMLElement | null>(null);
const { compact: headerCompact } = useCompactToolbar(headerRef);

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

// Construit ce qui est envoyé (et, hors édition groupée, fait de la saisie le nouvel état local —
// comportement historique de la soumission).
function buildSubmitPayload(): Record<string, any> {
  if (isMultiEdit.value) {
    const submitPayload: Record<string, any> = {};
    props.fields.forEach(field => {
      if (field.resource && field.parentField) return;
      const key = field.key;
      const current = localModel.value[key];
      const initial = initialModelValue.value[key];
      const isFieldModified = (current !== undefined || initial !== undefined) && current !== initial;
      if (isFieldModified) {
        submitPayload[key] = current;
      }
    });
    return submitPayload;
  } else {
    initialModelValue.value = JSON.parse(JSON.stringify(localModel.value));
    emit('update:modelValue', localModel.value);
    // Les relations 1-N "possédées" (OwnedRelationField, ex: discipline_line_ids) sont désormais
    // soumises ici avec le reste du formulaire, sous forme de "commandes" à la Odoo (un dict par
    // ligne : {id, ...champs} pour garder/modifier, {...champs} sans id pour créer — tout id
    // rattaché mais absent de la liste est supprimé) plutôt qu'une simple liste d'ids : voir
    // OwnedRelationField.vue (seul écrivain de sa collection, plus aucun appel API direct depuis
    // la popin) et CRUDMixin._apply_owned_collection_commands (base.py, architecture.md 15.J).
    //
    // Restreint à props.fields (+ id) plutôt que localModel.value tel quel : localModel a été
    // initialisé par simple copie du GET (voir le watch sur props.modelValue plus haut), qui
    // inclut aussi les champs calculés en lecture seule (@exposed sans setter, ex: student_ids,
    // weighted_duration_minutes) — jamais déclarés comme champs de CE formulaire. Les réémettre
    // tels quels dans le PATCH n'a jamais de raison d'être (ce ne sont pas des champs éditables
    // ici), et pour un champ sans setter côté backend, ça fait planter CRUDMixin.update() avec une
    // AttributeError brute plutôt qu'une erreur métier claire (bug constaté avec student_ids).
    const submitPayload: Record<string, any> = { id: localModel.value.id };
    props.fields.forEach(field => {
      const key = field.key;
      if (key in localModel.value) {
        submitPayload[key] = localModel.value[key];
      }
    });
    return submitPayload;
  }
}

// Valide puis enregistre ; `true` si la saisie est enregistrée (ou confiée au parent par l'évènement
// `submit`, quand il n'y a pas de saveHandler). Appelé par le bouton Enregistrer et par la boîte
// « Modifications non enregistrées » (useUnsavedChanges.ts).
async function submitForm(): Promise<boolean> {
  if (!validateRequiredFields()) return false;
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
  } finally {
    saving.value = false;
  }
}

function handleSubmit() {
  void submitForm();
}

// Revient à l'état enregistré (la saisie redescend au parent par le watch sur localModel).
function discardChanges() {
  localModel.value = JSON.parse(JSON.stringify(pristineModel));
}

function handleCancel() {
  discardChanges();
  emit('cancel');
}

function handleDelete() {
  emit('delete', localModel.value);
}
</script>

<style>
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: var(--color-overlay);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 200;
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

.form-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  border-bottom: 1px solid var(--color-border);
  background-color: var(--color-bg-subtle);
}

.form-title {
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--color-text);
}

/* En-tête portant les actions (voir architecture.md § 15.AH) : même hauteur que la barre d'actions
   des listes (padding 4px 12px, boutons compacts), pour que les deux panneaux côte à côte aient
   des barres alignées. Barre compacte (useCompactToolbar, § 15.AG) : le titre ne rétrécit pas tant
   que la barre n'est pas compacte — c'est son débordement qui la fait passer en compact ; ensuite
   seulement il se tronque avec des points de suspension. */
.form-header.form-header--actions,
.generic-form-inline .form-header.form-header--actions {
  gap: 8px;
  padding: 4px 12px;
  min-height: 36px;
  box-sizing: border-box;
  white-space: nowrap;
  overflow: hidden;
}
.form-header--actions .form-title {
  flex-shrink: 0;
}
.form-header--actions.is-compact .form-title {
  flex-shrink: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}
.form-header-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  margin-left: auto;
}
.form-header-actions .btn {
  padding: 4px 10px;
  font-size: var(--text-xs);
}
.form-header-actions .btn-icon-only {
  padding: 5px 7px;
}
.form-header--actions.is-compact .btn-text {
  display: none;
}

.btn-close {
  background: transparent;
  border: none;
  color: var(--color-text-muted);
  width: 32px;
  height: 32px;
  display: inline-grid;
  place-items: center;
  border-radius: var(--radius-control);
  cursor: pointer;
  --icon-size: 18px;
  transition: color var(--transition-fast), background-color var(--transition-fast);
}

.btn-close:hover {
  color: var(--color-text);
  background-color: var(--color-hover);
}

.form-body {
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 20px;
  max-height: 80vh;
  overflow-y: auto;
}



.form-label {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-text-secondary);
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.required-indicator {
  color: var(--color-danger);
  margin-left: 2px;
}

/* Style de base .form-input/.form-select : voir main.css (déplacé pour être garanti disponible
   avant même que GenericForm.vue ait été monté une première fois — SearchableSelect.vue en
   dépend). */
.form-select {
  width: 100%;
}

/* Switch toggle style */
.toggle-wrapper {
  display: flex;
  align-items: center;
  gap: 12px;
  height: 42px;
}


.toggle-status {
  font-size: var(--text-sm);
  color: var(--color-text);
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

/* Bouton Supprimer du pied de fiche, poussé à gauche. Limité à .form-actions : cette feuille de
   style n'est pas « scoped », et la règle seule décentrait la poubelle de la colonne d'actions des
   listes (.btn-action.btn-delete, GenericListRow.vue). */
.form-actions .btn-delete {
  margin-right: auto;
}

.glass-morphism {
  background: var(--color-surface);
}

/* Sélecteur de couleur formulaire — identique à la vue liste */
.form-color-swatch-wrapper {
  width: 100%;
}

.form-html-content {
  width: 100%;
  line-height: 1.5;
  color: var(--color-text);
}

.form-html-content :deep(p) {
  margin: 0 0 8px 0;
}

.form-html-content :deep(p:last-child) {
  margin-bottom: 0;
}

/* Encart dans un champ html produit par le serveur (architecture.md, « Encart ») : un cadre titré
   de lignes courtes, dont les avertissements. Classes partagées, pour que le serveur n'écrive ni
   style ni icône dans son HTML. */
.form-html-content .form-callout {
  border: 1px solid var(--color-border);
  background: var(--color-bg-subtle);
  border-radius: var(--radius-container);
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.form-html-content .form-callout-title {
  margin: 0 0 2px;
  font-size: var(--text-xs);
  font-weight: 600;
  letter-spacing: .05em;
  text-transform: uppercase;
  color: var(--color-text-muted);
}
.form-html-content .form-callout p {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}
.form-html-content .form-callout .is-warning {
  color: var(--color-warning);
}
/* Ligne marquée `data-icon` (utils/htmlIcons.ts) : l'icône en retrait, alignée sur la première ligne
   du texte ; elle prend la couleur de la ligne (avertissement en orange). */
.form-html-content [data-icon] {
  position: relative;
  padding-left: 22px;
}
.form-html-content .form-html-icon {
  position: absolute;
  left: 0;
  top: 0.2em;
  --icon-size: 14px;
  width: 14px;
  height: 14px;
}
.form-html-content [data-icon]:not(.is-warning) .form-html-icon {
  color: var(--color-text-muted);
}
.form-html-content .form-callout a {
  color: var(--color-accent);
}
/* Encadré sémantique d'un assistant (backend/app/core/html_text.py::callout_html) : le serveur dit
   ce que c'est (`sk-callout is-info | is-warning | is-danger | is-success`), l'interface en décide
   l'apparence avec les jetons de la charte, thème sombre compris. `sk-danger-text` : une phrase
   d'alerte, sans cadre. Aucune couleur n'est écrite dans le HTML du serveur. */
.form-html-content .sk-callout {
  border-left: 4px solid var(--color-border-strong);
  background: var(--color-bg-subtle);
  border-radius: var(--radius-control);
  padding: 12px 16px;
  margin: 0 0 16px 0;
}
.form-html-content .sk-callout:last-child {
  margin-bottom: 0;
}
.form-html-content .sk-callout > :last-child {
  margin-bottom: 0;
}
.form-html-content .sk-callout ul {
  margin: 4px 0 0 0;
  padding-left: 20px;
}
.form-html-content .sk-callout.is-info {
  border-left-color: var(--color-info);
  background: var(--color-info-bg);
}
.form-html-content .sk-callout.is-warning {
  border-left-color: var(--color-warning);
  background: var(--color-warning-bg);
}
.form-html-content .sk-callout.is-danger {
  border-left-color: var(--color-danger);
  background: var(--color-danger-bg);
}
.form-html-content .sk-callout.is-success {
  border-left-color: var(--color-success);
  background: var(--color-success-bg);
}
.form-html-content .sk-danger-text {
  color: var(--color-danger);
}

/* Groupe repliable (LayoutElement.foldable) : un filet au-dessus, la ligne-bouton, le corps. */
.form-fold {
  border-top: 1px solid var(--color-border);
  padding-top: 10px;
  min-width: 0;
}
.form-fold-toggle {
  display: flex;
  align-items: baseline;
  gap: 8px;
  width: 100%;
  padding: 4px 0;
  border: 0;
  background: none;
  cursor: pointer;
  text-align: left;
  font: inherit;
  color: var(--color-text-secondary);
}
.form-fold-toggle:focus-visible {
  outline: 2px solid var(--color-focus-ring);
  outline-offset: 2px;
  border-radius: var(--radius-control);
}
.form-fold-chevron {
  align-self: center;
  color: var(--color-text-muted);
  transition: transform .15s ease;
}
.form-fold.is-open .form-fold-chevron {
  transform: rotate(90deg);
}
.form-fold-title {
  font-weight: 600;
}
.form-fold-summary {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}
.form-fold-body {
  gap: 10px;
  align-items: center;
  padding: 10px 0 0 24px;
}

/* Champ nombre avec unité (FormField.unitLabel) : l'unité dans le cadre, à droite de la valeur. */
.form-input-unit-wrap {
  position: relative;
  display: block;
  max-width: 180px;
}
.form-input-unit-wrap > .form-input {
  width: 100%;
  padding-right: 44px;
}
.form-input-unit {
  position: absolute;
  right: 12px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  pointer-events: none;
}

/* Case en ligne (FormField.labelInline) : case, libellé, aide en clair dessous. */
.form-check-inline {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.form-check-inline .base-checkbox {
  margin-top: 2px;
}
.form-check-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.form-check-label {
  color: var(--color-text);
  cursor: pointer;
}
.form-check-help {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}
.form-check-help p {
  margin: 0;
}

.readonly-swatch {
  pointer-events: none;
  opacity: 0.6;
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

.generic-form-inline .form-header {
  background-color: var(--color-surface);
  border-bottom: 1px solid var(--color-border);
  padding: 14px 20px;
}

/* Titre de la fiche : il nomme l'enregistrement, il doit se voir (audit § 5, piste A). */
.generic-form-inline .form-title {
  color: var(--color-text);
  font-size: var(--text-lg);
  font-weight: 700;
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

.generic-form-inline .form-label {
  color: var(--color-text-secondary);
}

/* Champ en lecture seule (audit § 3.12) : lisible — texte secondaire sur fond atténué, sans
   opacité réduite qui faisait tomber le contraste sous 4,5:1. */
.form-input:disabled, .form-select:disabled, .select-custom:disabled {
  background-color: var(--color-bg-muted) !important;
  border-color: var(--color-border) !important;
  color: var(--color-text-secondary) !important;
  -webkit-text-fill-color: var(--color-text-secondary);
  cursor: not-allowed;
  pointer-events: none;
  opacity: 1;
  box-shadow: none !important;
}

.disabled-switch {
  cursor: not-allowed !important;
  opacity: 0.6;
  pointer-events: none;
}

/* Groupe du formulaire (R3) : plus de carte grise, une simple section — un titre, et un filet qui
   la sépare de la précédente. */
.form-layout-group {
  margin: 0;
  padding: 4px 6px 8px;
}
.form-layout-group + .form-layout-group {
  border-top: 1px solid var(--color-border);
  padding-top: 14px;
}

/* Nœud 'panel' : panneau de module dans le formulaire (ex. grille de vœux dans un onglet). */
.form-panel-placeholder {
  padding: 24px;
  text-align: center;
  color: var(--color-text-secondary);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-container);
}

.group-title-row {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  gap: 4px;
  margin: 0 0 2px;
}

.group-title-row > .group-title {
  margin: 0;
}

.group-title {
  grid-column: 1 / -1;
  font-size: var(--text-md);
  font-weight: 600;
  color: var(--color-text);
  margin: 0 0 2px;
}

.form-layout-separator {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 0;
  width: 100%;
}

.separator-title {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--color-text-secondary);
  white-space: nowrap;
}

.form-notebook {
  display: flex;
  flex-direction: column;
  gap: 0;
}

.form-notebook-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
  border-bottom: 1px solid var(--color-border);
  margin-bottom: 12px;
}

/* Onglet occupé par un panneau de module (nœud 'panel') : le panneau remplit tout l'espace sous la
   barre d'onglets, sans la marge intérieure du formulaire ni l'espace sous les onglets, et jusqu'en
   bas (c'est lui qui défile, pas le formulaire). La barre d'onglets garde sa propre marge. */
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
.form-notebook--panel-page {
  align-self: stretch;
  min-height: 0;
}
.form-notebook--panel-page > .form-notebook-tabs {
  margin-bottom: 0;
  padding: 10px 10px 0;
}
.form-notebook--panel-page > .form-notebook-page {
  flex: 1 1 auto;
  min-height: 0;
}
.form-notebook--panel-page .form-layout-panel {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.form-notebook--panel-page .form-layout-panel > * {
  flex: 1 1 auto;
  min-height: 0;
}

.form-notebook-tab {
  background: none;
  border: none;
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
  padding: 8px 12px;
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-text-muted);
  cursor: pointer;
  white-space: nowrap;
}

.form-notebook-tab:hover {
  color: var(--color-text);
}

.form-notebook-tab-count {
  display: inline-block;
  margin-left: 6px;
  min-width: 18px;
  padding: 0 5px;
  border-radius: var(--radius-pill);
  background-color: var(--color-bg-muted);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  font-variant-numeric: tabular-nums;
  line-height: 18px;
  text-align: center;
}

/* Mise en évidence des réglages actifs (groupes/onglets `highlightActive`) : le champ qui porte une
   valeur ressort, les autres s'estompent sans être désactivés. */
.form-field--active > span > .form-label {
  color: var(--color-accent);
  font-weight: 700;
  border-left: 3px solid var(--color-accent);
  padding-left: 6px;
}

.form-field--inactive {
  opacity: 0.55;
  transition: opacity 0.15s ease;
}

.form-field--inactive:hover,
.form-field--inactive:focus-within {
  opacity: 1;
}

.form-notebook-tab-active {
  color: var(--color-text);
  font-weight: 600;
  /* Teinte du module de l'écran (audit § 5, piste D) ; l'accent dans une fenêtre hors de la zone
     principale. */
  border-bottom-color: var(--hue, var(--color-accent));
}

.separator-hr {
  flex: 1;
  border: none;
  border-top: 1px solid var(--color-border);
  margin: 0;
}

.form-layout-newline {
  grid-column: 1 / -1;
  height: 0;
  width: 100%;
  margin: 0;
  padding: 0;
}

/* Bulle d'aide (tooltip help) */
/* L'aide « ? » est stylée dans BaseTooltip.vue (anciennes règles .help-tooltip* retirées). */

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
.field-modified-badge {
  background-color: var(--color-warning-bg);
  color: var(--color-warning);
  border: 1px solid var(--color-warning-border);
  font-size: var(--text-xs);
  font-weight: 700;
  padding: 2px 6px;
  border-radius: var(--radius-control);
  margin-left: 8px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  display: inline-flex;
  align-items: center;
  gap: 2px;
}
.field-modified-badge-inline {
  background-color: var(--color-warning-bg);
  color: var(--color-warning);
  border: 1px solid var(--color-warning-border);
  font-size: var(--text-xs);
  font-weight: 700;
  padding: 1px 4px;
  border-radius: var(--radius-control);
}
.form-input-divergent, .form-select-divergent {
  background-color: var(--color-bg-muted) !important;
  border-style: dashed !important;
  border-color: var(--color-border) !important;
  color: var(--color-text-muted) !important;
}
.form-input-modified, .form-select-modified {
  border-color: var(--color-warning) !important;
  box-shadow: 0 0 0 3px var(--color-warning-border) !important;
}
.switch-divergent {
  opacity: 0.6;
}
.switch-modified {
  box-shadow: 0 0 0 3px var(--color-warning-border);
  border-radius: var(--radius-pill);
}
.status-divergent {
  color: var(--color-text-muted) !important;
  font-style: italic;
}
.color-swatch-divergent {
  opacity: 0.6;
  border: 1px dashed var(--color-text-muted);
}
.color-swatch-modified {
  border: 2px solid var(--color-success);
}
.color-divergent-text {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  font-style: italic;
  margin-left: 8px;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.field-modified-badge, .field-modified-badge-inline { --icon-size: 12px; gap: 4px; }
.multi-edit-banner-icon { --icon-size: 18px; }

/* Accessibilité des champs (RGAA 11.1, 11.10, 11.11 — architecture.md § 31) */
.form-required-legend {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  margin: 0 6px;
}
.form-field-error-wrap {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.form-field-error-wrap > .form-input,
.form-field-error-wrap > .form-select {
  border-color: var(--color-danger);
}
.form-field-error {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: var(--text-xs);
  color: var(--color-danger);
  --icon-size: 14px;
}
.generic-form-modal:focus {
  outline: none; /* la fenêtre ne reçoit le focus qu'en dernier recours */
}

/* Durée, heure, créneau : sans bordure dans une cellule de liste (grille dense), mais de vrais
   champs bordés dans un formulaire (R3, audit § 3.7). */
.form-body :deep(.duration-select),
.form-body :deep(.clock-time-input),
.form-body :deep(.timeslot-picker-select) {
  background-color: var(--color-surface);
  border-color: var(--color-border-control);
  min-height: 36px;
}

</style>
