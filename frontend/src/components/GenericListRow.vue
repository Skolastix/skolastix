<template>
  <!-- Ligne focalisable (audit RGAA § 2.2) : tabindex itinérant, flèches/Début/Fin pour passer
       d'une ligne à l'autre, Entrée = clic, Espace = case à cocher (voir onRowKeydown dans
       GenericList.vue). aria-selected restitue la sélection, que la couleur seule ne dit pas. -->
  <tr
    class="body-tr"
    :class="[{ 'selected-row': ctx.isRowSelected(item.id) }, ctx.rowDecorations(item)]"
    :tabindex="ctx.rowTabIndex(item.id)"
    :aria-selected="ctx.isRowSelected(item.id) ? 'true' : 'false'"
    @click="ctx.onRowClick(item, $event)"
    @keydown="ctx.onRowKeydown(item, $event)"
    @focusin="ctx.onRowFocusIn(item)"
    @focusout="ctx.onRowFocusOut(item, $event)"
  >
    <td
      v-if="ctx.isMultiSelectAllowed()"
      class="body-td checkbox-td"
      :class="{ 'column-frozen': ctx.frozenColumnCount() > 0 }"
      :style="{ textAlign: 'center', width: '40px', padding: '0 4px', ...(ctx.frozenColumnCount() > 0 ? { position: 'sticky', left: '0px' } : {}) }"
    >
      <!-- La case pilote elle-même la sélection (clic, ou Espace quand elle a le focus) — jadis en
           pointer-events:none sans gestionnaire : Espace la cochait sans que la sélection suive.
           .stop : le clic ne remonte pas à la ligne, qui basculerait la sélection une 2e fois. -->
      <input
        type="checkbox"
        :checked="ctx.isRowSelected(item.id)"
        :aria-label="$gettext('Sélectionner « %{name} »', { name: ctx.rowLabel(item) })"
        @click.stop="ctx.onRowCheckboxClick(item, $event)"
      />
    </td>
    <!-- Dépli/repli de la vue arbre (voir listConfig.treeBy, GenericList.vue) — une seule cellule
         narrow avant les colonnes de données, indentée par niveau, flèche seulement si la ligne a
         des enfants (une feuille n'a pas de flèche, juste l'indentation de son niveau). -->
    <td
      v-if="ctx.isTreeMode()"
      class="body-td tree-toggle-td"
      :style="{ width: '28px', textAlign: 'center', padding: 0 }"
      @click.stop="treeMeta?.hasChildren && ctx.toggleTreeNode(item.id)"
    >
      <!-- Vrai bouton (clavier, lecteur d'écran) dès que la ligne a des enfants ; le clic sur toute
           la cellule reste géré par le <td> ci-dessus. .stop : sinon le <td> rebascule aussitôt. -->
      <button
        v-if="treeMeta?.hasChildren"
        type="button"
        class="tree-toggle-arrow tree-toggle-arrow-clickable tree-toggle-btn"
        :style="{ marginLeft: (treeMeta.level * 16) + 'px' }"
        :aria-expanded="treeMeta.expanded ? 'true' : 'false'"
        :aria-label="treeMeta.expanded
          ? $gettext('Replier « %{name} »', { name: ctx.rowLabel(item) })
          : $gettext('Déplier « %{name} »', { name: ctx.rowLabel(item) })"
        @click.stop="ctx.toggleTreeNode(item.id)"
      ><BaseIcon :name="treeMeta.expanded ? 'chevron-down' : 'chevron-right'" /></button>
      <span
        v-else-if="treeMeta"
        class="tree-toggle-arrow"
        :style="{ marginLeft: (treeMeta.level * 16) + 'px' }"
      ></span>
    </td>
    <td
      v-for="(col, index) in ctx.visibleColumns()"
      :key="col.key"
      class="body-td"
      :class="{
        'has-select': ctx.getFieldDef(col.key)?.type === 'select' || ctx.getFieldDef(col.key)?.type === 'multiselect',
        'column-frozen': ctx.frozenLeftStyle(index),
        'column-frozen-last': ctx.isLastFrozenColumn(index),
        'cell-invalid': !!ctx.cellError(item, col.key)
      }"
      :style="ctx.frozenLeftStyle(index)"
      :data-error-cell="ctx.cellError(item, col.key) ? errorCellToken(item.id, col.key) : undefined"
      @keydown.esc="onCellEscape(col.key, $event)"
    >
      <!-- Édition en ligne façon tableur. Chaque cellule rend le widget du champ (registre partagé
           avec la fiche, widgets/registry.ts::resolveWidget) : le widget déclaré, sinon celui de sa
           nature relationnelle, sinon celui de son type (types simples, audit GEN-3), en rendu de
           cellule (`inline`). Chaque champ éditable est nommé par le libellé de sa colonne
           (ariaLabel, audit RGAA § 2.4 « Champs des listes ») : une cellule n'a pas de <label for>. -->
      <slot :name="'col-' + col.key" :item="item">
        <!-- ID est immuable -->
        <span v-if="col.key === 'id'" class="immutable-id">
          {{ item[col.key] }}
        </span>
        <component
          v-else
          :is="ctx.cellWidget(col.key, item).component"
          v-bind="cellProps(col)"
          @update:modelValue="ctx.updateInline(item, col.key, $event)"
          @commit="ctx.commitInline(item)"
        />
      </slot>
      <!-- Refus du serveur (useInlineEdit.ts) : message de la cellule en infobulle, relié au champ
           par aria-describedby (cellProps). -->
      <ListCellErrorTip
        v-if="ctx.cellError(item, col.key)"
        :id="errorId(col.key)"
        :message="ctx.cellError(item, col.key)!"
      />
    </td>
    <td class="body-td actions-td">
      <div class="actions-group">
        <button
          v-for="action in ctx.rowActions(item)"
          :key="action.id"
          type="button"
          class="btn-action btn-row-action"
          :disabled="ctx.isRowActionPending(action, item)"
          :aria-label="$gettext('%{action} « %{name} »', { action: action.label, name: ctx.rowLabel(item) })"
          @click.stop="ctx.onRowAction(action, item)"
        >
          <BaseIcon v-if="action.icon" :name="action.icon" />
          <span>{{ action.label }}</span>
        </button>
        <!-- Ligne pas encore enregistrée : on annule son ajout (flèche de retour), on ne la
             supprime pas — elle n'existe que dans la page. Proposé même quand la suppression est
             désactivée : seul celui qui peut ajouter voit une telle ligne. -->
        <button
          v-if="isDraft"
          type="button"
          class="btn-action btn-discard"
          :title="$gettext('Annuler l\'ajout')"
          :aria-label="$gettext('Annuler l\'ajout de cette ligne')"
          @click.stop="ctx.onDeleteItem(item)"
        >
          <BaseIcon name="rotate-ccw" />
        </button>
        <button
          v-else-if="!ctx.disableDelete()"
          type="button"
          class="btn-action btn-delete"
          :title="$gettext('Supprimer')"
          :aria-label="$gettext('Supprimer « %{name} »', { name: ctx.rowLabel(item) })"
          @click.stop="ctx.onDeleteItem(item)"
        >
          <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
          </svg>
        </button>
      </div>
    </td>
  </tr>
</template>

<script setup lang="ts">
import BaseIcon from './BaseIcon.vue';
// Ligne de donnée du tableau générique — extraite de GenericList.vue pour être partagée à
// l'identique entre le corps plat existant et le rendu des lignes feuilles en mode regroupé (voir
// GenericListGroupHeaderRow.vue / architecture.md), sans dupliquer la longue chaîne de rendu par
// type de colonne. Tout l'état/les fonctions partagées viennent du contexte injecté depuis
// GenericList.vue (voir genericListRowContext.ts) — jamais dupliqués ici, pour garantir un
// comportement pixel-identique entre ligne groupée et ligne plate (y compris les brouillons
// d'édition en ligne, centralisés dans le parent).
import { computed, inject, useId } from 'vue';
import { GENERIC_LIST_ROW_CONTEXT } from './genericListRowContext';
import ListCellErrorTip from './list/ListCellErrorTip.vue';
import { errorCellToken } from './list/useInlineEdit';
import type { ListItem } from './list/listTypes';
import { isDraftRecord } from '../utils/draftRecords';
import { $gettext } from '../i18n';

const props = defineProps<{ item: ListItem }>();

const ctx = inject(GENERIC_LIST_ROW_CONTEXT)!;
const isDraft = computed(() => isDraftRecord(props.item));

// Propriétés du widget d'une cellule : le contrat commun du registre (valeur du brouillon de la
// ligne, champ, lecture seule, ligne, nom accessible), puis, selon le widget résolu :
// - état de saisie (`fieldState` : types simples, listes de choix des relations) : rendu compact
//   (`inline`) et caractère obligatoire de la colonne ;
// - variante de cellule (vignette d'une photo…) : ressource de la liste et nom de la ligne ;
// - one2many_tags : la popin enregistre chaque changement aussitôt (`liveSync`, la ligne existe
//   déjà), avec la configuration de colonnes déclarée par le panneau pour cette relation.
function cellProps(col: { key: string; label: string }): Record<string, unknown> {
  const field = ctx.getFieldDef(col.key);
  const widget = ctx.cellWidget(col.key, props.item);
  const source = ctx.rowSource(props.item);
  return {
    modelValue: source[col.key],
    field,
    widgetParams: field?.widgetParams,
    disabled: ctx.isColumnReadOnly(col.key, source),
    parentRecord: props.item,
    ariaLabel: col.label,
    ...(widget.fieldState ? { inline: true, required: ctx.isColumnRequired(col.key) } : {}),
    ...(widget.cell ? { parentResource: ctx.resourceKey?.(), recordLabel: ctx.rowLabel(props.item) } : {}),
    ...(widget.name === 'one2many_tags' ? { liveSync: true, widgetParams: { listConfig: ctx.columnListConfig(col.key) } } : {}),
    // Cellule en erreur (refus du serveur) : même contrat que la fiche (fieldWidget.ts).
    ...(ctx.cellError(props.item, col.key) ? { invalid: true, describedBy: errorId(col.key) } : {}),
  };
}

// Identifiant du message d'erreur d'une cellule (ListCellErrorTip), unique dans la page.
const rowUid = useId();
function errorId(key: string): string {
  return `${rowUid}-${key}-error`;
}

// Échap dans une cellule en erreur : la saisie de la cellule est annulée et l'erreur effacée. Une
// liste déroulante ouverte dans la cellule consomme Échap la première (preventDefault) ; la touche
// consommée ici ne ferme pas non plus la fenêtre qui contiendrait la liste.
function onCellEscape(key: string, event: KeyboardEvent) {
  if (event.defaultPrevented) return;
  if (ctx.cancelCellEdit(props.item, key)) event.preventDefault();
}

// Vue arbre (voir ListConfig.treeBy) : null tant que ctx.isTreeMode() est faux, ou pour une ligne
// hors arbre (ne devrait pas arriver tant que le panneau est cohérent, garde défensive).
const treeMeta = computed(() => (ctx.isTreeMode() ? ctx.treeMetaFor(props.item.id) : null));
</script>

<style scoped>
/* Décorations de ligne (ListConfig.decorations, `decoration-*` d'Odoo) : couleur du texte, gras,
   italique. Les champs d'une cellule en héritent ; la couleur ne porte jamais seule le sens
   (la donnée qui la déclenche reste affichée dans sa colonne). */
.body-tr.decoration-muted :deep(td),
.body-tr.decoration-muted :deep(input),
.body-tr.decoration-muted :deep(.disabled-text) { color: var(--color-text-muted); }
.body-tr.decoration-danger :deep(td),
.body-tr.decoration-danger :deep(.disabled-text) { color: var(--color-danger); }
.body-tr.decoration-warning :deep(td),
.body-tr.decoration-warning :deep(.disabled-text) { color: var(--color-warning); }
.body-tr.decoration-success :deep(td),
.body-tr.decoration-success :deep(.disabled-text) { color: var(--color-success); }
.body-tr.decoration-info :deep(td),
.body-tr.decoration-info :deep(.disabled-text) { color: var(--color-info); }
.body-tr.decoration-bf :deep(td) { font-weight: 600; }
.body-tr.decoration-it :deep(td) { font-style: italic; }

.body-tr {
  border-bottom: 1px solid var(--color-border);
  transition: background-color var(--transition-fast);
  background-color: var(--color-surface);
}

.body-tr:hover {
  background-color: var(--color-bg-subtle);
}

.body-tr.selected-row {
  background-color: var(--color-accent-subtle) !important;
}

/* Barre d'accent sur la ligne choisie (audit § 5, piste A) : posée sur la première cellule, un
   <tr> ne portant pas d'ombre de façon fiable. */
.body-tr.selected-row > .body-td:first-child {
  box-shadow: inset 3px 0 0 var(--color-accent);
}

.body-tr.selected-row:hover {
  background-color: var(--color-accent-subtle-hover) !important;
}

/* Anneau de focus de la ligne (navigation au clavier, voir onRowKeydown) : tracé à l'intérieur
   (offset négatif), sinon les lignes voisines le recouvrent. */
.body-tr:focus-visible {
  outline: 2px solid var(--color-focus-ring);
  outline-offset: -2px;
}

.body-td {
  padding: 0;
  font-size: var(--text-sm);
  color: var(--color-text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* Cellule en erreur (refus du serveur) : bord rouge, la couleur danger des champs en erreur de la
   fiche (FormFieldCells.vue) ; tracé à l'intérieur, la cellule rogne ce qui dépasse. */
.body-td.cell-invalid {
  box-shadow: inset 0 0 0 2px var(--color-danger);
}

.body-td.has-select {
  overflow: visible !important;
}

.tree-toggle-td {
  overflow: visible;
}

.tree-toggle-arrow {
  display: inline-block;
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
  width: 12px;
}

.tree-toggle-arrow-clickable {
  cursor: pointer;
}

/* Bouton de dépli : aucun habillage de bouton, même rendu que l'ancienne flèche. */
.tree-toggle-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: none;
  background: none;
  font: inherit;
  vertical-align: middle;
}

/* .actions-td dupliquée depuis GenericList.vue (qui la garde pour ses propres combos
   filter-td/footer-total-td) — règle purement visuelle, duplication à faible risque. */
.actions-td {
  width: 40px !important;
  min-width: 40px !important;
  max-width: 40px !important;
  padding: 0 4px !important;
  text-align: center;
  position: sticky;
  right: 0;
  background-color: var(--color-surface);
  z-index: 9;
  border-left: 1px solid var(--color-border);
}

.actions-group {
  display: flex;
  justify-content: center;
  gap: 8px;
}

/* Actions par ligne (RowAction, GenericList.vue) : un libellé visible, la cellule s'élargit. */
.actions-td:has(.btn-row-action) {
  width: auto !important;
  max-width: none !important;
  white-space: nowrap;
}

.btn-action.btn-row-action {
  width: auto;
  gap: 4px;
  padding: 0 8px;
  border: 1px solid var(--color-border);
  color: var(--color-accent, var(--color-text));
  font: inherit;
  font-size: var(--text-sm);
}

.btn-action.btn-row-action:disabled {
  opacity: 0.5;
  cursor: progress;
}

.btn-action {
  background: transparent;
  border: none;
  width: 28px;
  height: 28px;
  border-radius: var(--radius-control);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-secondary);
  transition: all var(--transition-fast);
}

.btn-action svg {
  width: 16px;
  height: 16px;
}

.btn-delete:hover {
  background-color: var(--color-danger-bg);
  color: var(--color-danger);
}

.btn-discard:hover {
  background-color: var(--color-hover);
  color: var(--color-text);
}

.body-td.column-frozen {
  z-index: 9;
  background-color: var(--color-surface);
}

.body-tr:hover .body-td.column-frozen {
  background-color: var(--color-bg-subtle);
}

.body-tr.selected-row .body-td.column-frozen {
  background-color: var(--color-accent-subtle) !important;
}

.body-td.column-frozen-last {
  box-shadow: 1px 0 0 var(--color-border-strong);
}

.immutable-id {
  color: var(--color-text-muted);
  font-family: monospace;
  font-weight: 600;
  padding: 6px 10px;
  display: block;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.tree-toggle-arrow { --icon-size: 14px; color: var(--color-text-muted); }
</style>
