<template>
  <GenericList
    title=""
    :columns="listColumns"
    :fields="fields"
    :items="rows"
    :listConfig="listConfig"
    :rowActionHandler="runRowAction"
    @selection-change="onSelectionChange"
    @update-item="onUpdateItem"
    @add="onAdd"
    @delete="onDelete"
  >
    <!-- Cellules fournies par l'appelant (`col-<clé>`, ex. la poignée d'une liste intégrée,
         OwnedRelationField.vue) : transmises telles quelles à la liste générique. -->
    <template v-for="(_, slotName) in $slots" #[slotName]="slotProps" :key="slotName">
      <slot :name="slotName" v-bind="slotProps || {}" />
    </template>
  </GenericList>
</template>

<script setup lang="ts">
// Widget "aperçu de liste transitoire" (widget: "list_preview") : affiche un tableau de lignes
// déjà en mémoire (modelValue), jamais récupérées depuis /api/generic/{resource} — contrairement
// à tout le reste de GenericList.vue, qui ne fait déjà QUE rendre le tableau `items` qu'on lui
// donne (aucune logique de fetch ne vit dans GenericList.vue lui-même, c'est toujours l'appelant
// qui la porte). Aucun changement structurel n'a donc été nécessaire dans GenericList.vue au-delà
// d'un paramètre générique (listConfig.selectAllLine, voir plus bas) : ce widget est un pur
// enrobage qui adapte modelValue à la prop `items`, et fait passe-plat de `widgetParams.columns`/
// `widgetParams.listConfig` vers les props `columns`/`listConfig` de GenericList — exactement le
// même dictionnaire de config qu'un panneau GenericList classique déclarerait dans ui.json, rien
// de spécifique à un wizard précis n'est codé en dur ici. C'est chaque `__actions__`/wizard_*.py
// appelant (ex: wizard_teacher_assignment.py::proposals, Course.__actions__::compose_course) qui
// porte la configuration réelle des colonnes et du listConfig.
//
// `title=""` (jamais un libellé cosmétique) : GenericList.vue réutilise sa prop `title` comme clé
// de ressource pour chercher les actions de portée liste (`GET /api/generic/{title}/actions`,
// voir son commentaire "props.title EST la clé de ressource") — un list_preview n'a par
// définition AUCUNE ressource propre, donc aucune action de ce genre n'a de sens ici. Une chaîne
// vide laisse ce watch se taire (`if (!resourceKey) return`) au lieu de déclencher un 404 silencieux
// à chaque rendu vers une fausse ressource ("Propositions", valeur historique codée en dur ici).
//
// Sélection multiple (cases à cocher, voir wizard_teacher_assignment.py::proposals) : sert à
// choisir quelles lignes garder plutôt qu'à déclencher une action groupée classique — le widget ne
// force plus lui-même "tout coché par défaut" : c'est listConfig.selectAllLine (déclaré côté
// appelant) qui pilote ce comportement, un paramètre générique de GenericList, pas une bidouille
// propre à ce widget. Décocher une ligne la retire de modelValue, donc de ce que l'étape suivante
// du wizard recevra à sa soumission.
//
// Édition inline (@update-item, voir wizard_grid_settings.py) : symétrique du panneau détail
// (architecture.md §15.E, onUpdateDetailGenericInline) mais sur des lignes TRANSITOIRES — aucun
// appel réseau, l'édition ne fait que remplacer la ligne dans modelValue par son id. C'est ce qui
// permet à un wizard de proposer une GenericList "éditable" (listConfig.editableInline: true) dont
// rien n'est jamais persisté avant sa propre étape de confirmation finale (rpc_apply) : la ressource
// éditée n'est jamais une vraie ressource /api/generic/{resource}, seulement le champ courant.
import { computed } from 'vue';
import GenericList from '../GenericList.vue';
import type { RowAction } from '../genericListRowContext';
import type { ListColumn } from '../list/listTypes';
import * as api from '../../services/api';
import { $gettext } from '../../i18n';
import type { ListRow } from '../../composables/listData';
import type { FieldDef } from '../../types/ui';
import type { ListPreviewParams } from '../../utils/relationColumns';

const props = defineProps<{
  modelValue: ListRow[];
  field?: FieldDef;
  widgetParams?: ListPreviewParams;
  disabled?: boolean;
  parentRecord?: ListRow;
  // Ressource de la fiche (GenericForm.vue) : cible des actions par ligne (voir runRowAction).
  parentResource?: string;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: ListRow[]): void;
}>();

const rows = computed(() => props.modelValue || []);
const rawColumns = computed(() => props.widgetParams?.columns || []);

// Une colonne qui déclare `resource` sans `options` est une relation comme une autre : ses choix
// sont cherchés au serveur à l'édition (`name_search`, audit FRONT-1, widgets/registry.ts), et le
// nom de chaque valeur — ces lignes en mémoire n'ont pas de `relation_names` — est lu par
// identifiant, en lot pour toute la liste (services/relatedRecords.ts). Plus de ressource liée
// chargée en entier.
// Fiche qui contient la liste : le `parent` du domaine et du contexte de chaque colonne (comme
// OwnedRelationField.vue, widgets/registry.ts) — ex. les listes de l'assistant « Décomposer le cours »
// limitées aux ressources du cours (`["id", "in", {"field": "parent.group_ids"}]`).
const columns = computed(() => rawColumns.value.map(c => ({ ...c, relationParent: props.parentRecord })));
// GenericList lit width/label sur `columns` mais widget/type/options/readOnlyExpr sur `fields`
// (deux props distinctes, voir list/useListFields.ts::getFieldDef) — un list_preview n'a pas de schéma
// OpenAPI dont dériver `fields` séparément (contrairement à un panneau ui.json classique), donc le
// même tableau `widgetParams.columns` (options désormais résolues ci-dessus) sert directement les
// deux : chaque entrée peut porter à la fois les clés de présentation (label, width) ET de
// comportement (widget, widgetParams, readOnlyExpr, options) sans redondance à déclarer côté
// appelant (ex: wizard_grid_settings.py). Une colonne d'aperçu ne déclare pas toujours son libellé ni
// son type : la liste générique les lit sur ses colonnes et ses champs tels quels.
const listColumns = computed(() => columns.value as ListColumn[]);
const fields = computed(() => columns.value as FieldDef[]);

const listConfig = computed(() => ({
  ...(props.widgetParams?.listConfig || {}),
  // Ces lignes ne sont jamais un vrai PATCH réseau (voir le commentaire d'en-tête, "aucun appel
  // réseau") : rien ne justifie ici le blur-jusqu'à-la-ligne de GenericList.vue (pensé pour batcher
  // plusieurs cellules en UN SEUL PATCH sur une vraie ressource) — au contraire, il retarde
  // silencieusement applyCrossRowRules ci-dessous jusqu'à ce que l'utilisateur clique en dehors de
  // la ligne éditée. Toujours forcé à true, jamais un passe-plat de widgetParams.listConfig (aucune
  // raison de le désactiver pour CE widget).
  immediateInlineUpdate: true,
  // Toujours forcé à false, jamais un passe-plat non plus : un list_preview est un brouillon entier
  // déjà en mémoire (pas de fetch paginé côté serveur, voir le commentaire d'en-tête), typiquement
  // court (une étape de wizard à relire/corriger avant validation) — une barre de pagination n'y a
  // aucun rôle, seulement le loisir de cacher des lignes que l'utilisateur doit justement TOUTES
  // voir d'un coup avant de confirmer.
  disablePagination: true,
  // Seule autre exception au passe-plat : le contrat générique `disabled` de tout widget de champ,
  // sans rapport avec la configuration propre à cette ressource — une vue désactivée ne doit
  // jamais autoriser d'interaction, quel que soit ce que widgetParams.listConfig déclare par
  // ailleurs : ni sélection multiple, ni ajout, ni suppression, ni édition dans les cellules
  // (audit § 3.5 ; auparavant, seule la sélection multiple était coupée).
  ...(props.disabled ? {
    allowMultiSelect: false,
    editableInline: false,
    disableAdd: true,
    disableDelete: true,
    // Ni actions par ligne : un bouton sans effet serait trompeur (voir runRowAction).
    rowActions: [],
  } : {}),
}));

// Actions par ligne (listConfig.rowActions, RowAction dans GenericList.vue) : une liste intégrée
// n'a pas de ressource propre, ses lignes ne sont pas des enregistrements — l'action appelle donc
// une méthode de l'ENREGISTREMENT DE LA FICHE, avec la ligne en paramètre `row`. La méthode peut
// renvoyer `{ mutated: [ressources] }` : ces ressources sont signalées modifiées, en plus de celle
// de la fiche (rechargée, ce qui recalcule la liste).
async function runRowAction(action: RowAction, item: ListRow) {
  if (props.disabled) return;
  if (!props.parentResource || props.parentRecord?.id == null) {
    throw new Error($gettext("Enregistrez d'abord la fiche."));
  }
  if (!action.method) return;  // `open` n'a pas de sens ici : ces lignes ne sont pas des enregistrements
  // Fiche enregistrée (id non nul, vérifié ci-dessus) : son identifiant en base.
  const recordId = props.parentRecord.id as number;
  const result = await api.callInstanceMethod<{ mutated?: string[] } | null>(props.parentResource, recordId, action.method, { kwargs: { row: item } });
  const mutated = new Set<string>([props.parentResource, ...((result && Array.isArray(result.mutated)) ? result.mutated : [])]);
  for (const resource of mutated) {
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: resource } }));
  }
}

// En lecture seule (`disabled`), chaque gestionnaire ci-dessous ignore aussi l'événement : double
// garde, au cas où la liste générique en émettrait un malgré le listConfig forcé plus haut.
function onSelectionChange(ids: Array<number | string>) {
  if (props.disabled) return;
  const kept = new Set<unknown>(ids);
  emit('update:modelValue', rows.value.filter((r) => kept.has(r.id)));
}

// GenericList.vue suit chaque ligne éditable par `item.id` (Map d'édition en attente
// `pendingUpdates`, `:key` de la boucle de rendu) — sans id unique par ligne, TOUTES les lignes
// partagent la même clé `undefined` : éditer une ligne recopiait alors son contenu complet sur
// toutes les autres (bug constaté : choisir une matière/un professeur sur la 1re ligne se
// répercutait sur toutes). Les lignes issues d'un champ calculé côté backend (ex:
// Course.composition_mapping) portent déjà un id ; toute ligne ajoutée ici doit continuer la même
// numérotation, jamais en revenir à `undefined`.
function nextRowId(): number {
  const maxId = rows.value.reduce((max: number, r) => (typeof r.id === 'number' && r.id > max ? r.id : max), 0);
  return maxId + 1;
}

function onAdd() {
  if (props.disabled) return;
  const blank: ListRow = { id: nextRowId() };
  for (const col of rawColumns.value) {
    blank[col.key] = col.type === 'multiselect' ? [] : null;
  }
  emit('update:modelValue', [...rows.value, blank]);
}

function onDelete(item: ListRow) {
  if (props.disabled) return;
  emit('update:modelValue', rows.value.filter((r) => r.id !== item.id));
}

// Capacité générique symétrique du pré-remplissage déjà fait une fois côté backend à l'ouverture
// du wizard (ex: Course.composition_mapping) : une colonne peut déclarer `prefillFromField` pour
// se faire remplir automatiquement depuis un champ FK frère de LA MÊME ligne dès que celui-ci
// change — ex: la matière depuis la matière préférée du professeur qu'on vient de choisir.
// `onlyIfEmpty` (recommandé) ne remplace jamais une valeur déjà choisie, manuellement ou par un
// pré-remplissage précédent. Le champ de l'enregistrement source est lu à la demande, sur ce seul
// enregistrement (`?ids=…&fields=…`, audit FRONT-1 : plus de ressource liée chargée en entier) ;
// la valeur est posée à son arrivée, si la ligne désigne toujours le même enregistrement.
async function applyPrefills(previous: ListRow | undefined, updated: ListRow): Promise<void> {
  for (const col of rawColumns.value) {
    const prefill = col.prefillFromField;
    if (!prefill) continue;
    const newSource = updated[prefill.sourceField];
    if (JSON.stringify(previous?.[prefill.sourceField]) === JSON.stringify(newSource)) continue;
    if (prefill.onlyIfEmpty && updated[col.key] !== null && updated[col.key] !== undefined) continue;
    const sourceResource = rawColumns.value.find(c => c.key === prefill.sourceField)?.resource;
    const firstId = Array.isArray(newSource) ? newSource[0] : newSource;
    if (firstId == null || !sourceResource) continue;
    let prefillValue: unknown;
    try {
      const res = await api.fetchGenericList(sourceResource, 0, 1, undefined, { ids: String(firstId), fields: prefill.sourceItemField });
      prefillValue = res.items?.[0]?.[prefill.sourceItemField];
    } catch {
      continue;
    }
    if (prefillValue === null || prefillValue === undefined) continue;
    const current = rows.value.find((r) => r.id === updated.id);
    if (!current || JSON.stringify(current[prefill.sourceField]) !== JSON.stringify(newSource)) continue;
    if (prefill.onlyIfEmpty && current[col.key] !== null && current[col.key] !== undefined) continue;
    emit('update:modelValue', applyCrossRowRules({ ...current, [col.key]: prefillValue }, rows.value, current));
  }
}

// Correction croisée entre lignes (voir course.py::widgetParams.crossRowExclusiveColumn, ex.
// composition_mapping::division_targets) — seul mécanisme de ce genre dans tout GenericList/
// GenericListRow (architecture volontairement mono-ligne ailleurs, voir readOnlyExpr/parentRecord
// scopés à UNE ligne) : `onUpdateItem` est le seul point qui a déjà `rows.value` complet en main
// juste avant son unique émission. Reste générique (pas de nom de mode/domaine codé en dur) :
// - un même `id` dans la colonne désignée ne peut porter qu'UN SEUL mode à travers tout le
//   tableau — la ligne qu'on vient d'éditer fait foi, ses entrées remplacent silencieusement toute
//   entrée contradictoire (mode différent) du même id sur les autres lignes ;
// - `crossRowMaxRowsByMode` plafonne en plus le nombre de lignes portant un `id` donné pour les
//   modes qui y figurent (au-delà, les lignes les plus anciennes perdent cette entrée) — la ligne
//   éditée n'est jamais celle qu'on retire.
// - un `id` qu'on vient d'AJOUTER à la ligne (absent de sa version précédente) arrive toujours
//   avec le premier mode de la liste (SearchableMultiSelect.vue) : s'il figure déjà sur une autre
//   ligne, il prend le mode qu'il y porte au lieu d'évincer cette autre ligne. Sans ça, un
//   dédoublement (ou une classe entière) sur deux lignes était impossible à saisir : chaque ajout
//   retirait la classe de l'autre ligne. Changer le mode d'un `id` DÉJÀ présent garde la règle
//   « la ligne éditée fait foi ».
// Entrée de la colonne désignée (ex. `{ id, mode }` de division_targets).
type CrossRowEntry = { id?: unknown; mode?: string } | null;
// Entrée déjà rangée (`{ id, mode }`) : celle de la ligne éditée, ou d'une autre ligne.
type CrossRowValue = { id: unknown; mode: string };

function applyCrossRowRules(enriched: ListRow, allRows: ListRow[], previous?: ListRow): ListRow[] {
  const columnKey = props.widgetParams?.crossRowExclusiveColumn;
  if (!columnKey) return allRows.map((r) => (r.id === enriched.id ? enriched : r));

  const previousIds = new Set(((previous?.[columnKey] as CrossRowEntry[] | undefined) || []).map((e) => String(e?.id)));
  const modeElsewhere = (id: unknown): string | undefined => {
    for (const r of allRows) {
      const rowEntries = r[columnKey];
      if (r.id === enriched.id || !Array.isArray(rowEntries)) continue;
      const found = rowEntries.find((e: CrossRowEntry) => String(e?.id) === String(id));
      if (found?.mode) return found.mode;
    }
    return undefined;
  };
  const enrichedEntries = enriched[columnKey];
  if (Array.isArray(enrichedEntries)) {
    enriched = {
      ...enriched,
      [columnKey]: enrichedEntries.map((e: CrossRowEntry) => {
        if (e == null || typeof e !== 'object' || previousIds.has(String(e.id))) return e;
        const mode = modeElsewhere(e.id);
        return mode && mode !== e.mode ? { ...e, mode } : e;
      }),
    };
  }

  let rows2 = allRows.map((r) => (r.id === enriched.id ? enriched : r));
  const maxRowsByMode: Record<string, number> = props.widgetParams?.crossRowMaxRowsByMode || {};
  const entries = (enriched[columnKey] || []) as CrossRowValue[];

  for (const entry of entries) {
    // Un seul mode par id à travers tout le tableau : retire toute entrée contradictoire ailleurs.
    rows2 = rows2.map((r) => {
      if (r.id === enriched.id) return r;
      const col = r[columnKey];
      if (!Array.isArray(col)) return r;
      const filtered = col.filter((e: CrossRowValue) => !(String(e.id) === String(entry.id) && e.mode !== entry.mode));
      return filtered.length === col.length ? r : { ...r, [columnKey]: filtered };
    });

    // Plafond de lignes pour ce mode (dédoublement : 2 max) — la ligne éditée n'est jamais retirée,
    // les lignes en trop les plus anciennes (ordre du tableau) perdent l'entrée.
    const maxRows = maxRowsByMode[entry.mode];
    if (!maxRows) continue;
    const rowsWithEntry = rows2.filter((r) => ((r[columnKey] || []) as CrossRowValue[]).some((e) => String(e.id) === String(entry.id) && e.mode === entry.mode));
    const overflow = rowsWithEntry.filter((r) => r.id !== enriched.id).slice(maxRows - 1);
    if (!overflow.length) continue;
    const overflowIds = new Set(overflow.map((r) => r.id));
    rows2 = rows2.map((r) => (overflowIds.has(r.id)
      ? { ...r, [columnKey]: ((r[columnKey] || []) as CrossRowValue[]).filter((e) => !(String(e.id) === String(entry.id) && e.mode === entry.mode)) }
      : r));
  }
  return rows2;
}

function onUpdateItem(updated: ListRow) {
  if (props.disabled) return;
  const previous = rows.value.find((r) => r.id === updated.id);
  emit('update:modelValue', applyCrossRowRules(updated, rows.value, previous));
  void applyPrefills(previous, updated);
}
</script>
