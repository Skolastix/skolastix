<template>
  <!-- Un champ de la fiche (architecture.md § 15.AX) : deux cellules de la grille de FormLayoutGrid,
       le libellé puis le widget — celui du registre (widgets/registry.ts::resolveWidget : widget
       déclaré, sinon celui de la nature relationnelle, sinon celui du type), plus aucun rendu par
       type ici. Accessibilité (RGAA 11.1, 11.10, 11.11 — architecture.md § 31) : chaque champ a un id
       unique, relié à son libellé (for/id), à son message d'erreur et à son aide (aria-describedby),
       transmis au widget par le contrat commun inputId / labelId / describedBy / invalid. -->
  <template v-if="!invisible">
    <!-- Case en ligne (labelInline) : la case, puis son libellé et son aide en clair, sur toute la
         largeur. Même contrat d'accessibilité qu'un booléen ordinaire, erreur dessous. -->
    <div v-if="checkInline" class="form-check-inline" :style="{ gridColumn: '1 / -1' }">
      <BaseCheckbox
        v-bind="a11y"
        :modelValue="!!value"
        :disabled="disabled"
        @update:model-value="setValue"
      />
      <div class="form-check-text">
        <label class="form-check-label" :for="fieldId" :id="labelId">{{ label }}<span v-if="required" class="required-indicator" aria-hidden="true"> *</span></label>
        <div v-if="elem.help" :id="helpId" class="form-check-help" v-html="renderMarkdown(elem.help)"></div>
        <p v-if="fieldError" :id="errorId" class="form-field-error"><BaseIcon name="alert-triangle" />{{ fieldError }}</p>
      </div>
    </div>
    <template v-else>
      <!-- Cellule du libellé : le <label> ne contient que le texte (et l'astérisque, masqué aux
           lecteurs d'écran qui annoncent déjà « obligatoire » grâce à aria-required) ; l'aide et le
           badge « Modifié » sont à côté, hors du nom accessible du champ. Aucun libellé (`null`) :
           pas de cellule du tout, le widget prend sa colonne — l'astérisque, l'aide et le badge
           disparaissent avec elle, ce qui ne convient qu'aux champs qui s'en passent. -->
      <div
        v-if="!hideLabel"
        class="form-label-cell"
        :class="stateClass"
        :style="labelCellStyle"
      >
        <span :style="{ display: 'inline-flex', alignItems: 'center', gap: '4px' }">
          <label class="form-label" :for="fieldId" :id="labelId">{{ label }}<span v-if="required" class="required-indicator" aria-hidden="true"> *</span></label>
          <BaseTooltip v-if="elem.help" :htmlContent="renderMarkdown(elem.help)" :id="helpId" :label="label || undefined" />
        </span>
        <span v-if="modified" class="field-modified-badge" :style="{ marginLeft: '0px', marginTop: '4px' }"><BaseIcon name="edit" /> {{ $gettext('Modifié') }}</span>
      </div>
      <div v-if="widget && fieldError" class="form-field-error-wrap" :class="stateClass" :style="inputStyle">
        <component :is="widget.component" v-bind="widgetProps" :style="inputStyle" @update:model-value="setValue" />
        <p :id="errorId" class="form-field-error"><BaseIcon name="alert-triangle" />{{ fieldError }}</p>
      </div>
      <component
        :is="widget.component"
        v-else-if="widget"
        v-bind="widgetProps"
        :class="stateClass"
        :style="inputStyle"
        @update:model-value="setValue"
      />
    </template>
  </template>
</template>

<script setup lang="ts">
import { computed, inject, type CSSProperties } from 'vue';
import { $gettext } from '../../i18n';
import BaseCheckbox from '../BaseCheckbox.vue';
import BaseIcon from '../BaseIcon.vue';
import BaseTooltip from '../BaseTooltip.vue';
import { resolveWidget } from '../widgets/registry';
import { evaluateCondition } from '../../utils/fieldExpressions';
import { renderMarkdown } from '../../utils/markdown';
import { fieldLabel, isActiveValue, isFieldModified, resolveLabel } from './formLayout';
import { FORM_CONTEXT } from './formContext';
import type { FieldDef, FormRecord, LayoutElement } from './formTypes';

const props = defineProps<{
  elem: LayoutElement;
  localModel: FormRecord;
  isEditableForm: boolean;
  inline?: boolean;
  isMultiEdit?: boolean;
  initialModelValue: FormRecord;
  // Hérité d'un groupe ou d'un onglet `highlightActive` (voir formLayout.ts::isActiveValue).
  highlightActive?: boolean;
}>();

const form = inject(FORM_CONTEXT)!;

const field = computed(() => props.elem.originalField as FieldDef);
const key = computed(() => props.elem.key as string);
const scope = computed(() => ({ model: props.localModel }));
const value = computed(() => props.localModel[key.value]);

// Conditions déclaratives (domaines, utils/fieldExpressions.ts — audit SEP-2).
const invisible = computed(() => evaluateCondition(props.elem.invisibleExpr, scope.value));
const required = computed(() => props.elem.required === true || evaluateCondition(props.elem.requiredExpr, scope.value));
const disabled = computed(() => props.isEditableForm === false || props.elem.disabled === true
  || evaluateCondition(props.elem.readOnlyExpr, scope.value));

// `elem.label` est déjà résolu par formLayout.ts (surcharge du layout, sinon libellé du modèle) ;
// le repli ne sert qu'aux éléments construits en dehors. Libellé explicitement nul : le champ n'en
// affiche aucun. Une chaîne vide, elle, reste un libellé — elle réserve sa colonne sans rien y écrire.
const label = computed(() => resolveLabel(props.elem.label, fieldLabel(field.value)));
const hideLabel = computed(() => label.value === null);
const checkInline = computed(() => !hideLabel.value && field.value.type === 'boolean'
  && !!(props.elem.labelInline ?? field.value.labelInline) && !props.isMultiEdit);

const fieldId = computed(() => form.fieldDomId(key.value));
const labelId = computed(() => `${fieldId.value}-label`);
const errorId = computed(() => `${fieldId.value}-error`);
const helpId = computed(() => (props.elem.help ? `${fieldId.value}-help` : undefined));
const fieldError = computed(() => form.fieldErrors[key.value]);
const describedBy = computed(() => [fieldError.value ? errorId.value : null, helpId.value].filter(Boolean).join(' ') || undefined);
const a11y = computed(() => ({ inputId: fieldId.value, labelId: labelId.value, describedBy: describedBy.value, invalid: !!fieldError.value }));

// Sans libellé, le widget prend AUSSI la colonne du label : c'est un cumul de largeur et non un
// simple masquage, rien ne doit rester en blanc à sa gauche. La grille compte quatre colonnes hors
// mode inline (deux paires label/widget), deux en inline.
const inputStyle = computed(() => {
  // Déclaré sur la référence de champ du layout (ui.json) ou par le modèle : formLayout.ts l'a
  // reporté sur l'élément ; `field.fullWidth` reste pour les éléments construits en dehors.
  const isFull = (props.elem.fullWidth ?? field.value.fullWidth) === true;
  return {
    gridColumn: (isFull && !props.inline)
      ? (hideLabel.value ? 'span 4' : 'span 3')
      : (hideLabel.value ? 'span 2' : 'auto'),
  };
});

// Édition groupée : valeurs différentes selon les enregistrements (valeur commune absente), et valeur
// changée par l'utilisateur. Hors édition groupée, badge « Modifié » si la fiche le demande
// (FormConfig.showModifiedBadges), par rapport à l'état enregistré.
const divergent = computed(() => !!props.isMultiEdit && props.initialModelValue[key.value] === undefined);
const modified = computed(() => {
  if (!props.isMultiEdit) {
    const reference = form.modifiedReference();
    return !!reference && isFieldModified(props.localModel, reference, key.value);
  }
  const current = props.localModel[key.value];
  const initial = props.initialModelValue[key.value];
  if (current === undefined && initial === undefined) return false;
  return current !== initial;
});

// Mise en évidence des réglages actifs (groupe ou onglet `highlightActive`).
const stateClass = computed(() => {
  if (!props.highlightActive) return undefined;
  return isActiveValue(value.value, form.neutralValues()) ? 'form-field--active' : 'form-field--inactive';
});

// Widget du champ (widgets/registry.ts::resolveWidget). Nul pour un type inconnu : le libellé seul.
const widget = computed(() => resolveWidget(props.elem.widget, field.value, 'form'));

const labelCellStyle = computed<CSSProperties>(() => ({
  gridColumn: 'auto',
  display: 'flex',
  flexDirection: 'column',
  alignItems: 'flex-start',
  gap: '2px',
  // Widget sur plusieurs lignes (registre, labelAlignTop) : le libellé suit la première.
  ...(widget.value?.labelAlignTop ? { alignSelf: 'start', paddingTop: '4px' } : {}),
}));

// Choix d'une relation filtrés par un champ frère (LayoutElement.dynamicOptionsFilter, capacité
// standard de SearchableSelect / SearchableMultiSelect, architecture.md § 15.R) — recherchés au
// serveur à chaque changement du champ source. `recordIdQueryParam` : second filtre statique,
// l'enregistrement en cours d'édition (widgetParams.recordId, posé par GenericWizard.vue).
const dynamicSource = computed(() => {
  const filter = props.elem.dynamicOptionsFilter;
  if (!filter) return undefined;
  return {
    resource: field.value.resource!,
    filterQueryParam: filter.filterQueryParam,
    filterValue: props.localModel[filter.sourceField],
    ...(filter.recordIdQueryParam ? { recordIdQueryParam: filter.recordIdQueryParam, recordId: props.elem.widgetParams?.recordId } : {}),
  };
});

// Contrat commun à tout widget du registre : la forme de modelValue dépend du widget (liste d'ids
// pour un many2many, objet composite pour un widget d'assistant…) — chaque widget est responsable de
// sa propre valeur par défaut, pas de coercion générique ici. `parentResource` : un widget qui appelle
// une méthode de l'enregistrement de la fiche (actions par ligne d'une liste intégrée,
// ListPreviewField.vue), ou un champ qui désigne la ressource de sa propre fiche. État de saisie
// (`fieldState`, widgets/fields/fieldWidget.ts) : types simples et listes de choix des relations.
// Champ sans libellé : nommé par ariaLabel.
const widgetProps = computed(() => ({
  modelValue: value.value,
  field: field.value,
  widgetParams: props.elem.widgetParams,
  disabled: disabled.value,
  parentRecord: props.localModel,
  parentResource: form.resourceKey(),
  ...(widget.value?.fieldState ? {
    required: required.value && !props.isMultiEdit,
    placeholder: field.value.placeholder,
    divergent: divergent.value && !modified.value,
    modified: modified.value,
    dynamicSource: dynamicSource.value,
  } : {}),
  ...(hideLabel.value
    ? { ...a11y.value, labelId: undefined, ariaLabel: fieldLabel(field.value) || key.value }
    : a11y.value),
}));

function setValue(next: unknown) {
  form.setFieldValue(key.value, next);
}
</script>

<style scoped>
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
  --icon-size: 12px;
  gap: 4px;
}

/* Case en ligne (FieldDef.labelInline) : case, libellé, aide en clair dessous. */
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
.form-check-help :deep(p) {
  margin: 0;
}

/* Accessibilité des champs (RGAA 11.1, 11.10, 11.11 — architecture.md § 31) */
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
</style>
