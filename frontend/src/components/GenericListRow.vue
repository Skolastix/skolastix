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
        'column-frozen-last': ctx.isLastFrozenColumn(index)
      }"
      :style="ctx.frozenLeftStyle(index)"
    >
      <!-- Formatage personnalisé des valeurs (Édition en ligne Airtable). Chaque champ éditable est
           nommé par le libellé de sa colonne (aria-label, audit RGAA § 2.4 « Champs des listes ») :
           une cellule n'a pas de <label for>. DurationInput le reçoit sur son <select> (attribut
           hérité), et seulement s'il est éditable : en lecture seule, sa racine est un <span>. -->
      <slot :name="'col-' + col.key" :item="item">
        <!-- ID est immuable -->
        <span v-if="col.key === 'id'" class="immutable-id">
          {{ item[col.key] }}
        </span>

        <!-- Widget du champ (registre partagé avec GenericForm.vue, voir
             widgets/registry.ts::resolveWidget) : le widget déclaré, sinon le défaut d'une
             relation (many2one, many2many_tags, one2many_tags) — toujours prioritaire sur le
             rendu par type, comme côté formulaire. cellWidgetProps ajoute ce qui est propre à
             une cellule (rendu compact, enregistrement immédiat de la popin d'un one2many). -->
        <component
          v-else-if="ctx.getWidgetComponent(col.key)"
          :is="ctx.getWidgetComponent(col.key)"
          :modelValue="ctx.rowSource(item)[col.key]"
          :field="ctx.getFieldDef(col.key)"
          :widgetParams="ctx.getFieldDef(col.key)?.widgetParams"
          :disabled="ctx.isColumnReadOnly(col.key, ctx.rowSource(item))"
          :parentRecord="item"
          :ariaLabel="col.label"
          v-bind="cellWidgetProps(col)"
          @update:modelValue="ctx.updateInline(item, col.key, $event)"
          @commit="ctx.commitInline(item)"
        />

        <!-- Booléen (Switch / Checkbox en ligne) -->
        <!-- Case à cocher par défaut, interrupteur par widget « boolean_toggle » (audit § 3.6). -->
        <div v-else-if="ctx.getFieldDef(col.key)?.type === 'boolean' || typeof item[col.key] === 'boolean'" class="inline-checkbox-wrapper">
          <component
            :is="ctx.getFieldDef(col.key)?.widget === 'boolean_toggle' ? BaseToggle : BaseCheckbox"
            :model-value="!!ctx.rowSource(item)[col.key]"
            :disabled="ctx.isColumnReadOnly(col.key, ctx.rowSource(item))"
            :aria-label="col.label"
            @update:model-value="ctx.updateInline(item, col.key, $event)"
          />
        </div>

        <!-- Couleur : sélecteur maison en ligne (ColorSwatchPicker.vue), palette finie et saisie hexadécimale -->
        <div v-else-if="ctx.getFieldDef(col.key)?.type === 'color'" class="inline-color-swatch-wrapper" :class="{ 'readonly-swatch': ctx.isColumnReadOnly(col.key, ctx.rowSource(item)) }">
          <color-swatch-picker
            :model-value="ctx.rowSource(item)[col.key] || DEFAULT_RECORD_COLOR"
            :disabled="ctx.isColumnReadOnly(col.key, ctx.rowSource(item))"
            @change="ctx.updateInline(item, col.key, $event)"
          />
        </div>

        <!-- Liste de choix à valeurs fixes (un many2one passe par le widget ci-dessus). -->
        <SearchableSelect
          :aria-label="col.label"
          v-else-if="ctx.getFieldDef(col.key)?.type === 'select'"
          :model-value="ctx.rowSource(item)[col.key]"
          :options="ctx.getFieldDef(col.key)?.options || []"
          :disabled="ctx.isColumnReadOnly(col.key, ctx.rowSource(item))"
          :required="ctx.isColumnRequired(col.key)"
          :nullable="ctx.getFieldDef(col.key)?.nullable"
          :inline="true"
          @update:model-value="ctx.updateInline(item, col.key, $event)"
          @commit="ctx.commitInline(item)"
        />

        <!-- Choix multiple parmi des valeurs fixes (un many2many passe par le widget). -->
        <SearchableMultiSelect
          :aria-label="col.label"
          v-else-if="ctx.getFieldDef(col.key)?.type === 'multiselect'"
          :model-value="ctx.rowSource(item)[col.key]"
          :options="ctx.getFieldDef(col.key)?.options || []"
          :itemModeOptions="ctx.getFieldDef(col.key)?.itemModeOptions"
          :disabled="ctx.isColumnReadOnly(col.key, ctx.rowSource(item))"
          :required="ctx.isColumnRequired(col.key)"
          :inline="true"
          @update:model-value="ctx.updateInline(item, col.key, $event)"
          @commit="ctx.commitInline(item)"
        />

        <!-- Durée (minutes en base, affichage/saisie Xh/XhYY — voir DurationInput.vue).
             Avant la branche "Nombre" ci-dessous : sa valeur est aussi un number JS brut,
             le repli typeof de cette dernière l'intercepterait sinon en premier. -->
        <DurationInput
          v-else-if="ctx.getFieldDef(col.key)?.type === 'duration'"
          :modelValue="ctx.rowSource(item)[col.key]"
          :disabled="ctx.isColumnReadOnly(col.key, ctx.rowSource(item))"
          :includeZero="ctx.getFieldDef(col.key)?.durationIncludeZero"
          :aria-label="ctx.isColumnReadOnly(col.key, ctx.rowSource(item)) ? undefined : col.label"
          @update:modelValue="ctx.updateInline(item, col.key, $event)"
        />

        <!-- Nombre -->
        <input
          v-else-if="ctx.getFieldDef(col.key)?.type === 'number' || typeof item[col.key] === 'number'"
          type="number"
          :value="ctx.rowSource(item)[col.key]"
          :min="ctx.getFieldDef(col.key)?.min"
          :max="ctx.getFieldDef(col.key)?.max"
          :step="ctx.getFieldDef(col.key)?.step || '1'"
          :disabled="ctx.isColumnReadOnly(col.key, ctx.rowSource(item))"
          :required="ctx.isColumnRequired(col.key)"
          :aria-label="col.label"
          @change="ctx.updateInline(item, col.key, ($event.target as HTMLInputElement).value !== '' ? Number(($event.target as HTMLInputElement).value) : null)"
          class="inline-input inline-number"
        />

        <!-- Date : même widget que GenericForm.vue (input natif type=date), pour ne pas
             éditer une date en texte libre ici alors que le formulaire propose un vrai
             sélecteur de date. -->
        <input
          v-else-if="ctx.getFieldDef(col.key)?.type === 'date'"
          type="date"
          :value="ctx.rowSource(item)[col.key] || ''"
          :disabled="ctx.isColumnReadOnly(col.key, ctx.rowSource(item))"
          :required="ctx.isColumnRequired(col.key)"
          :aria-label="col.label"
          @change="ctx.updateInline(item, col.key, ($event.target as HTMLInputElement).value)"
          class="inline-input"
        />

        <!-- Champ objet calculé côté serveur (ex: Course.underventilated_resource_ids) :
             jamais un input texte brut sur un objet JS — un résumé compact en lecture
             seule, détail derrière un bouton (JsonSummaryField). Toujours read-only, aucun widget d'édition générique
             sensé pour un JSON arbitraire. -->
        <JsonSummaryField
          v-else-if="ctx.getFieldDef(col.key)?.type === 'json'"
          compact
          :value="item[col.key]"
          :label="col.label"
        />

        <!-- Photo (champ binaire, widget="image") : une vignette ronde, la photo ou les initiales
             de la ligne (RecordAvatar.vue, comme le widget « image » d'une liste d'Odoo) ; elle
             s'agrandit et se change dans la fiche. Nommée par la colonne et la ligne. La ligne ne
             porte jamais la photo, seulement l'empreinte de sa vignette, servie à part
             (utils/avatarUrl.ts, architecture.md § 15.AR). -->
        <span
          v-else-if="ctx.getFieldDef(col.key)?.type === 'binary' && ctx.getFieldDef(col.key)?.widget === 'image'"
          class="inline-photo"
          role="img"
          :aria-label="item[thumbnailVersionKey(col.key)] ? $gettext('%{field} de « %{name} »', { field: col.label, name: ctx.rowLabel(item) }) : $gettext('Aucune photo')"
        ><RecordAvatar :src="recordAvatarUrl(ctx.resourceKey?.(), item, col.key)" :name="ctx.rowLabel(item)" :size="32" /></span>

        <!-- Autre champ binaire (n'importe quel fichier) : jamais le contenu du fichier dans une
             cellule de liste — juste un badge de présence, le détail/l'édition se fait dans le
             formulaire (BinaryFileField). Une liste ne renvoie aucune colonne binaire (§ 15.AR) :
             le badge ne voit le fichier que dans une ligne déjà complétée par la fiche. -->
        <span
          v-else-if="ctx.getFieldDef(col.key)?.type === 'binary'"
          class="inline-binary-badge"
          :title="item[col.key]?.filename || ''"
        ><template v-if="item[col.key]?.data_base64"><BaseIcon name="paperclip" /> {{ $gettext('Fichier') }}</template><template v-else>—</template></span>

        <!-- Texte mis en forme (colonne RichText) : son texte brut sur une ligne, entier au survol ;
             jamais modifié dans la liste — la mise en forme se fait dans la fiche. -->
        <InlineTextArea
          v-else-if="ctx.getFieldDef(col.key)?.type === 'richtext'"
          :modelValue="richTextToPlain(ctx.rowSource(item)[col.key])"
          disabled
          :ariaLabel="col.label"
        />

        <!-- Texte long (colonne `Text`, champ multiline) : zone d'une ligne au repos, agrandie en
             saisie (InlineTextArea.vue) — un input texte retirerait ses retours à la ligne. -->
        <InlineTextArea
          v-else-if="ctx.getFieldDef(col.key)?.multiline"
          :modelValue="ctx.rowSource(item)[col.key]"
          :disabled="ctx.isColumnReadOnly(col.key, ctx.rowSource(item))"
          :required="ctx.isColumnRequired(col.key)"
          :ariaLabel="col.label"
          @change="ctx.updateInline(item, col.key, $event)"
        />

        <!-- Texte standard (ex: nom, code) -->
        <input
          v-else
          type="text"
          :value="ctx.rowSource(item)[col.key] || ''"
          :disabled="ctx.isColumnReadOnly(col.key, ctx.rowSource(item))"
          :required="ctx.isColumnRequired(col.key)"
          :aria-label="col.label"
          @change="ctx.updateInline(item, col.key, ($event.target as HTMLInputElement).value)"
          class="inline-input"
        />
      </slot>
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
import { computed, inject } from 'vue';
import ColorSwatchPicker from './ColorSwatchPicker.vue';
import { DEFAULT_RECORD_COLOR } from '../utils/recordColors';
import DurationInput from './DurationInput.vue';
import SearchableSelect from './SearchableSelect.vue';
import SearchableMultiSelect from './SearchableMultiSelect.vue';
import BaseToggle from './BaseToggle.vue';
import BaseCheckbox from './BaseCheckbox.vue';
import JsonSummaryField from './JsonSummaryField.vue';
import RecordAvatar from './RecordAvatar.vue';
import { recordAvatarUrl, thumbnailVersionKey } from '../utils/avatarUrl';
import InlineTextArea from './InlineTextArea.vue';
import { richTextToPlain } from '../utils/richText';
import { GENERIC_LIST_ROW_CONTEXT } from './genericListRowContext';
import { isDraftRecord } from '../utils/draftRecords';
import { $gettext, $ngettext } from '../i18n';

const props = defineProps<{ item: any }>();

const ctx = inject(GENERIC_LIST_ROW_CONTEXT)!;
const isDraft = computed(() => isDraftRecord(props.item));

// Ce qu'une cellule ajoute au contrat commun d'un widget du registre, selon le widget résolu :
// - many2one (et many2one_avatar) / many2many_tags : rendu compact (`inline`), caractère obligatoire, et la relation
//   (« Rechercher plus… », création, ouverture de la fiche liée — architecture.md § 31.E) titrée
//   par le libellé de la colonne ;
// - one2many_tags : la popin enregistre chaque changement aussitôt (`liveSync`, la ligne existe
//   déjà), avec la configuration de colonnes déclarée par le panneau pour cette relation.
function cellWidgetProps(col: { key: string; label: string }): Record<string, any> {
  const field = ctx.getFieldDef(col.key);
  const name = ctx.getWidgetName(col.key);
  if (name === 'many2one' || name === 'many2one_avatar' || name === 'many2many_tags' || name === 'many2many_tags_avatar') {
    return {
      inline: true,
      required: ctx.isColumnRequired(col.key),
      itemModeOptions: field?.itemModeOptions,
      relation: field?.resource ? { resource: field.resource, params: field.widgetParams, label: col.label } : undefined,
    };
  }
  if (name === 'one2many_tags') {
    return { liveSync: true, widgetParams: { listConfig: ctx.columnListConfig(col.key) } };
  }
  return {};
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

/* Vignette d'une photo (widget « image ») dans une cellule : centrée verticalement dans la ligne. */
.inline-photo {
  display: inline-flex;
  align-items: center;
  vertical-align: middle;
}

/* Repris tel quel de GenericList.vue (voir ses commentaires "déplacée dans GenericListRow.vue") —
   ce composant rendait auparavant ces éléments directement dans GenericList.vue ; un style scoped
   Vue ne s'applique qu'aux éléments du template du composant qui le déclare, jamais à ceux rendus
   par un composant enfant (frontière de scope) — d'où le déplacement, pas une simple copie. */
.inline-input:invalid, .inline-select:invalid, .inline-number:invalid {
  border-color: var(--color-danger) !important;
  background-color: var(--color-danger-bg) !important;
  outline: 2px solid var(--color-danger-border) !important;
}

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

.inline-input, .inline-select {
  width: 100%;
  background-color: transparent;
  border: 1px solid transparent;
  color: var(--color-text);
  padding: 6px 10px;
  border-radius: var(--radius-control);
  font-family: var(--font-sans);
  font-size: var(--text-sm);
  transition: all var(--transition-fast);
}

.inline-binary-badge {
  display: inline-block;
  width: 100%;
  padding: 6px 10px;
  box-sizing: border-box;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.inline-input:hover, .inline-select:hover {
  background-color: var(--color-bg-subtle);
  border-color: var(--color-border);
}

.inline-input:focus, .inline-select:focus {
  background-color: var(--color-surface);
  border-color: var(--color-accent);
}

/* Anneau plein de 2 px (critère 10.7), tracé à l'intérieur : la cellule (overflow: hidden)
   rognait l'ancienne ombre extérieure, dont il ne restait que la bordure de 1 px. */
.inline-input:focus-visible, .inline-select:focus-visible {
  outline: 2px solid var(--color-focus-ring);
  outline-offset: -2px;
}

.inline-input:disabled, .inline-select:disabled {
  background-color: transparent !important;
  border-color: transparent !important;
  color: var(--color-text) !important;
  cursor: default;
  pointer-events: none;
}

/* Convention comptable : les valeurs numériques calées à droite de leur colonne. */
.inline-number {
  text-align: right;
}

/* Les flèches +/- natives n'ont de sens que pour une valeur éditable — en lecture seule, elles ne
   font qu'ajouter du bruit visuel à côté d'une valeur qu'on ne peut de toute façon pas modifier. */
.inline-number:disabled {
  -moz-appearance: textfield;
}

.inline-number:disabled::-webkit-inner-spin-button,
.inline-number:disabled::-webkit-outer-spin-button {
  -webkit-appearance: none;
  margin: 0;
}

.inline-checkbox-wrapper {
  display: flex;
  align-items: center;
  height: 28px;
  padding: 0 10px;
}

.inline-color-swatch-wrapper {
  padding: 4px 10px;
  display: flex;
  align-items: center;
}

.readonly-swatch {
  pointer-events: none;
  opacity: 0.6;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.tree-toggle-arrow { --icon-size: 14px; color: var(--color-text-muted); }
.inline-binary-badge { --icon-size: 13px; }

/* Couleur en ligne : même hauteur que le many2one en ligne (.is-inline .form-input : 28 px). */
.inline-color-swatch-wrapper :deep(.swatch-trigger) {
  min-height: 28px;
  padding: 0 6px 0 4px;
  font-size: var(--text-sm);
}
</style>
