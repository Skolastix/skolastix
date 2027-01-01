<template>
  <!-- Racine UNIQUE (voir OwnedRelationField.vue pour le même correctif) : le modal est imbriqué
       ici plutôt qu'en racine soeur, pour que Vue puisse attribuer automatiquement les attributs
       de fallthrough (ex: le `style` de positionnement grille posé par FormLayoutGrid) sans
       avertissement "Extraneous non-props attributes". type="button" est indispensable : ce
       widget est instancié à l'intérieur du <form> de GenericForm.vue, un <button> sans type
       explicite vaut type="submit" et soumettrait le formulaire entier au clic (avant même que le
       modal ne s'ouvre) — bug réel constaté sur OwnedRelationField, corrigé ici par précaution. -->
  <span class="relation-browser-field">
    <!-- Résumé de ce qui est lié (« 12 éléments ») suivi de l'icône, sur le modèle du bouton
         intelligent d'Odoo (audit § 3.5). Le nom accessible reprend le texte visible, précédé de
         l'action : « Gérer : 12 éléments » ou « Consulter : 12 éléments ». -->
    <button
      v-if="!disabled || hasRecords"
      type="button"
      class="btn-relation-browser"
      :title="buttonLabel"
      :aria-label="buttonLabel"
      :aria-describedby="labelId"
      @click.stop="showModal = true"
    >
      <span class="relation-browser-summary">{{ summary }}</span>
      <BaseIcon name="search" class="relation-browser-icon" />
    </button>
    <!-- Vide et en lecture seule : rien à consulter, mais le champ dit qu'il est vide. -->
    <span v-else class="relation-browser-empty">—</span>

    <GenericListModal
      v-if="showModal"
      :resourceKey="(field?.resource as string)"
      :title="field?.label"
      :readOnly="disabled"
      :listConfig="listConfigFromColumns(widgetParams)"
      :draftItems="draftRows"
      :manageMembership="!disabled"
      @update:draftItems="onDraftChange"
      @close="showModal = false"
    />
  </span>
</template>

<script setup lang="ts">
import { listConfigFromColumns, type RelationWidgetParams } from '../../utils/relationColumns';
// Widget générique "parcourir/gérer une relation" (one2many ou many2many, JAMAIS many2one) : un
// bouton « 12 éléments » + loupe (résumé de ce qui est lié, audit § 3.5) ouvrant une popin listant les enregistrements liés (GenericList générique,
// configurables par widgetParams.columns, voir utils/relationColumns.ts). Se déclare explicitement (widget: "relation_browser"),
// contrairement à OwnedRelationField.vue qui se déclenche automatiquement dès que
// field.resource + field.parentField sont présents (relation "possédée").
//
// Différence de fond avec OwnedRelationField : les enregistrements ciblés existent INDÉPENDAMMENT
// du parent (pas de FK retour vers lui) — le "lien" n'est qu'une valeur de champ sur le parent
// (une liste d'ids), exactement comme n'importe quel autre champ. Donc, contrairement à
// OwnedRelationField (qui a besoin d'un mode liveSync=true en liste, la ligne parente existant déjà,
// pour persister directement), ce widget n'a besoin que d'UN SEUL mode, dans tous les contextes :
// hydrater une copie locale (draftRows) à partir de modelValue, puis ne remonter que via
// update:modelValue — jamais de requête faite par la popin elle-même pour lier/délier (voir
// GenericListModal.vue::manageMembership), afin de fonctionner même si le parent n'est pas encore
// enregistré. Éditer un champ propre d'une ligne déjà liée reste une exception : cet enregistrement
// existe indépendamment du parent, son édition persiste donc immédiatement (voir
// GenericListModal.vue::onUpdateItem).
import { computed, ref, watch } from 'vue';
import BaseIcon from '../BaseIcon.vue';
import GenericListModal from '../GenericListModal.vue';
import * as api from '../../services/api';
import { $gettext, $ngettext, locale } from '../../i18n';
import type { ListRow } from '../../composables/listData';
import type { WidgetField } from './fields/fieldWidget';

const props = defineProps<{
  // Identifiants des enregistrements liés.
  modelValue: unknown[];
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
  (e: 'update:modelValue', value: unknown[]): void;
}>();

const showModal = ref(false);
const draftRows = ref<ListRow[]>([]);

// En lecture seule, un champ vide n'a rien à parcourir : le bouton (qui n'ouvrirait qu'une popin
// vide) laisse alors la place à « — ». Basé sur modelValue (synchrone) plutôt que draftRows
// (peuplé de façon asynchrone après le fetch d'hydratation, voir plus bas) pour éviter que le
// bouton clignote brièvement à l'affichage le temps que la requête réponde. Pas de repli : quand le
// champ est éditable, le bouton reste toujours affiché pour permettre de lier un premier élément.
const hasRecords = computed(() => Array.isArray(props.modelValue) && props.modelValue.length > 0);

// Nombre d'éléments liés, lu sur modelValue (synchrone, voir hasRecords) : le résumé s'affiche
// tout de suite, sans attendre l'hydratation des lignes.
const count = computed(() => (Array.isArray(props.modelValue) ? props.modelValue.length : 0));

// « 12 éléments » par défaut. Un appelant peut nommer la cible (« 12 élèves ») par
// `widgetParams.countLabel: ["%{n} élève", "%{n} élèves"]` (singulier, pluriel ; textes déjà
// traduits par le serveur) : le pluriel suit alors la règle de la langue (Intl.PluralRules), le
// texte n'étant pas dans le catalogue du frontend.
const summary = computed(() => {
  const n = count.value;
  const custom = props.widgetParams?.countLabel;
  if (Array.isArray(custom) && custom.length === 2) {
    const form = new Intl.PluralRules(locale()).select(n) === 'one' ? custom[0] : custom[1];
    return String(form).replace('%{n}', String(n));
  }
  return $ngettext('%{n} élément', '%{n} éléments', n, { n: String(n) });
});

const buttonLabel = computed(() => (props.disabled
  ? $gettext('Consulter : %{summary}', { summary: summary.value })
  : $gettext('Gérer : %{summary}', { summary: summary.value })));

let lastEmittedJson = '';

function emitIds() {
  const ids = draftRows.value.map((r) => r.id);
  const json = JSON.stringify(ids);
  if (json === lastEmittedJson) return;
  lastEmittedJson = json;
  emit('update:modelValue', ids);
}

// Hydrate draftRows depuis modelValue (tableau d'ids "à plat") via UNE requête de lecture — même
// principe que OwnedRelationField.vue : lire pour afficher n'a pas le problème du parent pas
// encore créé (les enregistrements ciblés existent indépendamment de lui), seules les mutations de
// membership doivent l'éviter (voir manageMembership). Le garde anti-écho ignore notre propre
// émission (ex: après un lier/délier dans la popin, modelValue nous revient inchangé).
watch(() => props.modelValue, async (val) => {
  const ids = Array.isArray(val) ? val : [];
  const json = JSON.stringify(ids);
  if (json === lastEmittedJson) return;
  if (!props.field?.resource || ids.length === 0) {
    draftRows.value = [];
    return;
  }
  const res = await api.fetchAllGenericItems(props.field.resource, undefined, { ids: ids.join(',') });
  draftRows.value = res.items || [];
}, { immediate: true });

function onDraftChange(rows: ListRow[]) {
  draftRows.value = rows;
  emitIds();
}
</script>

<style scoped>
.btn-relation-browser {
  /* Bouton à la taille de son contenu (résumé + icône), borné à la cellule ou au champ : un
     résumé trop long pour une colonne étroite se coupe par des points de suspension. */
  display: inline-flex;
  max-width: 100%;
  align-items: center;
  gap: 6px;
  background: none;
  border: 1px solid var(--color-border);
  cursor: pointer;
  padding: 2px 8px;
  border-radius: var(--radius-control);
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  white-space: nowrap;
}

.btn-relation-browser:hover {
  background-color: var(--color-bg-subtle);
  color: var(--color-text);
}

.relation-browser-summary {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.relation-browser-icon {
  --icon-size: 14px;
  flex-shrink: 0;
}

.relation-browser-empty {
  color: var(--color-text-muted);
}
</style>
