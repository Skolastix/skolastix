<template>
  <!-- Grille de la fiche générique (architecture.md § 15.AX) : quatre colonnes (deux paires libellé /
       widget), deux en fiche étroite (`inline`). Rend chaque élément de la mise en page
       (formLayout.ts) : saut de ligne, séparateur, groupe (titré, repliable), panneau de module,
       onglets (FormNotebook), champ (FormFieldCells). Un groupe ou un onglet rend une grille
       imbriquée (`isNested` : `display: contents`, ses cellules prennent place dans la grille
       parente ou dans celle du groupe). -->
  <div class="fields-layout-container" :style="containerStyle">
    <template v-for="(elem, index) in elements" :key="index">
      <div
        v-if="elem.type === 'newline'"
        class="form-layout-newline"
        :style="{ gridColumn: '1 / -1', height: '0', width: '100%', margin: '0', padding: '0' }"
      ></div>

      <!-- Bandeau conditionnel (nœud 'alert', formLayout.ts) : toute la largeur, masqué tant que sa
           condition `invisible` est vraie sur l'enregistrement affiché. -->
      <!-- Bandeau masqué : retiré du DOM (v-if), pas caché (v-show). Les règles de GenericForm.vue
           qui placent un onglet à panneau sous les blocs qui le précèdent (`:nth-child`) compteraient
           sinon un bandeau invisible, qui n'occupe pourtant aucune rangée de la grille. -->
      <template v-else-if="elem.type === 'alert'">
        <div
          v-if="!evaluateCondition(elem.invisibleExpr, { model: localModel })"
          class="form-alert"
          :class="`form-alert--${elem.severity || 'warning'}`"
          role="status"
          :style="{ gridColumn: '1 / -1' }"
        >
          <BaseIcon :name="elem.severity === 'info' ? 'info' : 'alert-triangle'" class="form-alert-icon" />
          <span>{{ elem.label }}</span>
        </div>
      </template>

      <div
        v-else-if="elem.type === 'separator'"
        class="form-layout-separator"
        :style="{ gridColumn: '1 / -1', display: 'flex', alignItems: 'center', gap: '12px', margin: '0', width: '100%' }"
      >
        <span v-if="elem.label" class="separator-title">{{ elem.label }}</span>
        <hr class="separator-hr" />
      </div>

      <!-- Groupe repliable : une ligne-bouton (titre, chevron, résumé quand il est replié), puis le
           corps. Le corps est toujours rendu, seulement masqué : un champ non rendu échapperait aux
           erreurs et à la validation, et un champ invalide masqué doit pouvoir rouvrir son pli
           (GenericForm.vue::onFormInvalid). Pas de pli sans champ visible. -->
      <template v-else-if="elem.type === 'group' && elem.foldable && elem.foldId">
        <div
          v-if="hasVisibleField(elem.children || [], localModel)"
          class="form-fold"
          :class="{ 'is-open': isFoldOpen(elem) }"
          :style="{ gridColumn: groupColumn(elem) }"
        >
          <button
            type="button"
            class="form-fold-toggle"
            :aria-expanded="isFoldOpen(elem) ? 'true' : 'false'"
            :aria-controls="foldBodyId(elem)"
            @click="toggleFold(elem)"
          >
            <BaseIcon name="chevron-right" class="form-fold-chevron" />
            <span class="form-fold-title">{{ elem.label }}</span>
            <span v-if="!isFoldOpen(elem) && elem.summary" class="form-fold-summary">— {{ foldSummary(elem, localModel) }}</span>
          </button>
          <div
            :id="foldBodyId(elem)"
            class="form-fold-body"
            :data-fold-id="elem.foldId"
            :style="{ display: isFoldOpen(elem) ? 'grid' : 'none', gridTemplateColumns: groupTemplate(elem) }"
          >
            <FormLayoutGrid
              :elements="elem.children || []"
              :localModel="localModel"
              :isEditableForm="isEditableForm"
              :inline="inline"
              isNested
              :isMultiEdit="isMultiEdit"
              :initialModelValue="initialModelValue"
              :highlightActive="highlightActive || !!elem.highlightActive"
            />
          </div>
        </div>
      </template>

      <div
        v-else-if="elem.type === 'group'"
        class="form-layout-group"
        :role="elem.label ? 'group' : undefined"
        :aria-labelledby="elem.label ? form.groupDomId(elem) : undefined"
        :style="{ display: 'grid', gridTemplateColumns: groupTemplate(elem), gap: '10px', gridColumn: groupColumn(elem), alignItems: 'center', margin: '0' }"
      >
        <!-- Titre. Un groupe titré dont le seul élément est un champ sans libellé (`label:
             null`, typiquement une liste pleine largeur) fait de son titre le libellé du champ :
             l'aide « ? » du champ, qui n'a plus de libellé où s'afficher, passe à côté du titre —
             hors du <h3>, pour ne pas entrer dans le nom accessible du groupe. Même id que l'aide
             d'un champ libellé : l'aria-describedby du champ la retrouve. -->
        <div v-if="elem.label && titleHelpField(elem)" class="group-title-row">
          <h3 :id="form.groupDomId(elem)" class="group-title">{{ elem.label }}</h3>
          <BaseTooltip
            :htmlContent="renderMarkdown(titleHelpField(elem)!.help)"
            :id="`${form.fieldDomId(titleHelpField(elem)!.key!)}-help`"
            :label="elem.label || undefined"
          />
        </div>
        <h3 v-else-if="elem.label" :id="form.groupDomId(elem)" class="group-title">{{ elem.label }}</h3>
        <FormLayoutGrid
          :elements="elem.children || []"
          :localModel="localModel"
          :isEditableForm="isEditableForm"
          :inline="inline"
          isNested
          :isMultiEdit="isMultiEdit"
          :initialModelValue="initialModelValue"
          :highlightActive="highlightActive || !!elem.highlightActive"
        />
      </div>

      <!-- Panneau de module dans la fiche : contexte explicite plutôt que la sélection de l'écran —
           la fiche peut être ouverte ailleurs que dans un écran liste + fiche (fenêtre, assistant),
           où la ligne sélectionnée n'est pas l'enregistrement affiché. -->
      <div
        v-else-if="elem.type === 'panel'"
        class="form-layout-panel"
        :style="{ gridColumn: '1 / -1', minWidth: '0' }"
      >
        <ScreenView
          v-if="form.currentRecordIds().length"
          :panel="{ ...elem.panel!, context: { resourceKey: form.resourceKey(), recordIds: form.currentRecordIds() } }"
        />
        <div v-else class="form-panel-placeholder">{{ elem.panel!.placeholderText || $gettext("Enregistrez d'abord l'élément pour accéder à ce panneau.") }}</div>
      </div>

      <FormNotebook
        v-else-if="elem.type === 'notebook'"
        :notebookId="elem.notebookId || ''"
        :pages="elem.children || []"
        :localModel="localModel"
        :inline="inline"
      >
        <template #page="{ page }">
          <FormLayoutGrid
            :elements="page.children || []"
            :localModel="localModel"
            :isEditableForm="isEditableForm"
            :inline="inline"
            isNested
            :isMultiEdit="isMultiEdit"
            :initialModelValue="initialModelValue"
            :highlightActive="!!page.highlightActive"
          />
        </template>
      </FormNotebook>

      <FormFieldCells
        v-else-if="elem.type === 'field' && elem.originalField"
        :elem="elem"
        :localModel="localModel"
        :isEditableForm="isEditableForm"
        :inline="inline"
        :isMultiEdit="isMultiEdit"
        :initialModelValue="initialModelValue"
        :highlightActive="highlightActive"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, inject } from 'vue';
import { $gettext } from '../../i18n';
import BaseIcon from '../BaseIcon.vue';
import BaseTooltip from '../BaseTooltip.vue';
import ScreenView from '../ScreenView.vue';
import FormNotebook from './FormNotebook.vue';
import FormFieldCells from './FormFieldCells.vue';
import { renderMarkdown } from '../../utils/markdown';
import { foldSummary, hasVisibleField } from './formLayout';
import { evaluateCondition } from '../../utils/fieldExpressions';
import { FORM_CONTEXT } from './formContext';
import type { FormRecord, LayoutElement } from './formTypes';

const props = withDefaults(defineProps<{
  elements: LayoutElement[];
  localModel: FormRecord;
  isEditableForm: boolean;
  inline?: boolean;
  isNested?: boolean;
  isMultiEdit?: boolean;
  initialModelValue?: FormRecord;
  // Hérité d'un groupe ou d'un onglet `highlightActive` (voir formLayout.ts::isActiveValue).
  highlightActive?: boolean;
}>(), {
  initialModelValue: () => ({}),
});

const form = inject(FORM_CONTEXT)!;

const containerStyle = computed(() => (props.isNested
  ? { display: 'contents' }
  : {
    display: 'grid',
    gridTemplateColumns: props.inline ? 'max-content 1fr' : 'max-content 1fr max-content 1fr',
    gap: '10px',
    alignItems: 'center',
    width: '100%',
  }));

/** Colonnes d'un groupe : `col` paires libellé / widget (une en fiche étroite, à défaut). */
function groupTemplate(elem: LayoutElement): string {
  const cols = elem.col || (props.inline ? 1 : 2);
  return Array(cols).fill('max-content 1fr').join(' ');
}

/** Place d'un groupe dans la grille parente : toute la ligne, ou `span` paires. */
function groupColumn(elem: LayoutElement): string {
  return elem.span ? `span ${elem.span * 2}` : '1 / -1';
}

/** Pli ouvert : l'état tenu par la fiche (validation), sinon l'état déclaré. */
function isFoldOpen(elem: LayoutElement): boolean {
  return form.foldOpen[elem.foldId!] ?? !elem.folded;
}

function toggleFold(elem: LayoutElement) {
  form.foldOpen[elem.foldId!] = !isFoldOpen(elem);
}

function foldBodyId(elem: LayoutElement): string {
  return `${form.formId}-${elem.foldId}`;
}

/** Seul champ d'un groupe titré, sans libellé et avec une aide : son aide passe à côté du titre. */
function titleHelpField(elem: LayoutElement): LayoutElement | undefined {
  const only = elem.children?.length === 1 ? elem.children[0] : undefined;
  return only && only.type === 'field' && only.label === null && only.help && only.key ? only : undefined;
}
</script>

<style scoped>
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

/* Nœud 'panel' : panneau de module dans le formulaire (ex. grille de vœux dans un onglet). */
.form-panel-placeholder {
  padding: 24px;
  text-align: center;
  color: var(--color-text-secondary);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-container);
}

/* Onglet occupé par un panneau de module (FormNotebook) : le panneau remplit la page. */
.form-notebook--panel-page .form-layout-panel {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.form-notebook--panel-page .form-layout-panel > :deep(*) {
  flex: 1 1 auto;
  min-height: 0;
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

/* Bandeau conditionnel (nœud 'alert'). */
.form-alert {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  font-size: var(--text-sm);
  line-height: 1.45;
  border: 1px solid var(--color-warning-border);
  background: var(--color-warning-bg);
  color: var(--color-text);
}
.form-alert--danger { border-color: var(--color-danger-border); background: var(--color-danger-bg); }
.form-alert--info { border-color: var(--color-border-strong); background: var(--color-bg-subtle); }
.form-alert-icon { flex: none; margin-top: 2px; }
</style>
