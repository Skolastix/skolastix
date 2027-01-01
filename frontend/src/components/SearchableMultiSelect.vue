<template>
  <!-- click.stop (sauf si disabled) : voir SearchableSelect.vue — un clic sur une option/tag
       (pas de vrai <input>/<select>) remonterait sinon jusqu'à la ligne de GenericList.vue et
       déclencherait une resélection/rechargement qui écrase l'édition locale avant son envoi au
       backend. -->
  <div class="searchable-multiselect-container" :class="{ 'is-inline': inline, 'is-disabled': disabled, 'is-open': isOpen, 'has-hidden-tags': hiddenTagCount > 0 }" ref="containerRef" @click="!disabled && $event.stopPropagation()">
    <div ref="wrapperRef" class="input-tags-wrapper" @click="focusInput">
      <!-- Étiquettes repliées au-delà de `maxTagRows` lignes (voir updateTagOverflow) : masquées par
           v-show, pas retirées, pour que la mesure les retrouve toutes. -->
      <div
        v-for="(val, index) in selectedOptions"
        v-show="index < visibleTagCount"
        :key="String(val.value)"
        class="tag-badge"
        :class="{ 'tag-badge-highlight': isHighlighted(val.value), 'is-out-of-list': val.outOfList, 'is-colored': !!val.color, 'is-draggable': !!dragType }"
        :draggable="dragType ? 'true' : undefined"
        @dragstart="onTagDragStart(val.value, $event)"
        :style="val.color && !isHighlighted(val.value) ? { '--tag-bg': val.color, '--tag-fg': readableTextOn(val.color) } : undefined"
        :title="val.outOfList ? $gettext('Valeur hors de la liste proposée') : undefined"
      >
        <!-- Widget « many2many_tags_avatar » : la photo (ou les initiales) devant le nom. -->
        <RecordAvatar v-if="avatarField" class="tag-avatar" :src="avatarSrc(val.rawData)" :name="val.label" />
        <!-- openOnClick (§ 3.1) : l'étiquette ouvre la fiche liée. -->
        <button
          v-if="canOpenTags"
          type="button"
          class="tag-label tag-open"
          :aria-label="$gettext('Ouvrir « %{name} »', { name: val.label })"
          @mousedown.prevent.stop
          @click.stop="relationApi.openRecord(val.value)"
        >{{ val.label }}</button>
        <span v-else class="tag-label">{{ val.label }}</span>
        <!-- Sélecteur de sous-mode par item (capacité optionnelle itemModeOptions, voir script) :
             select natif plutôt qu'un dropdown maison — pas de positionnement Teleport/Floating UI
             à gérer, comportement natif clavier/accessibilité gratuit. @click.stop seul (jamais
             .prevent, qui empêcherait l'ouverture native du select) : suffit à ne pas remonter vers
             input-tags-wrapper (@click="focusInput" ouvrirait le dropdown principal en plus). -->
        <select
          v-if="!disabled && itemModeOptions"
          :aria-label="$gettext('Mode pour « %{name} »', { name: val.label })"
          class="tag-mode-select"
          :value="val.mode"
          @click.stop
          @mousedown.stop
          @change="setItemMode(val.value, ($event.target as HTMLSelectElement).value)"
        >
          <option v-for="modeOpt in itemModeOptions" :key="modeOpt.value" :value="modeOpt.value">{{ modeOpt.label }}</option>
        </select>
        <!-- mousedown.prevent (pas click) : voir SearchableSelect.vue, même piège avec le
             focusout de ligne de GenericList.vue qui flush avant que le clic ne s'exécute. -->
        <!-- Vrai bouton nommé (RGAA 7.3) ; le mousedown.prevent garde le focus dans le champ
             (voir plus haut), c'est le clic — souris ou clavier — qui retire l'étiquette. -->
        <button
          v-if="!disabled"
          type="button"
          class="tag-remove"
          :aria-label="$gettext('Retirer « %{name} »', { name: val.label })"
          @mousedown.prevent.stop
          @click.stop="removeOption(val.value)"
        ><BaseIcon name="x" /></button>
      </div>

      <!-- Repli (maxTagRows) : « +N » déplie les étiquettes masquées, « Réduire » les replie. -->
      <button
        v-if="hiddenTagCount > 0"
        type="button"
        class="tag-more"
        aria-expanded="false"
        :aria-label="$ngettext('Afficher l\'étiquette masquée', 'Afficher les %{count} étiquettes masquées', hiddenTagCount, { count: hiddenTagCount })"
        @mousedown.prevent.stop
        @click.stop="tagsExpanded = true"
      >+{{ hiddenTagCount }}</button>
      <button
        v-else-if="tagsExpanded && tagsOverflow"
        type="button"
        class="tag-more"
        aria-expanded="true"
        @mousedown.prevent.stop
        @click.stop="tagsExpanded = false"
      >{{ $gettext('Réduire') }}</button>

      <input
        v-if="!disabled"
        ref="inputRef"
        type="text"
        class="search-input"
        :placeholder="selectedOptions.length === 0 ? (placeholder || $gettext('-- Choisir --')) : ''"
        v-model="searchQuery"
        :disabled="disabled"
        :id="inputId"
        :aria-label="ariaLabel"
        role="combobox"
        aria-autocomplete="list"
        :aria-expanded="isOpen ? 'true' : 'false'"
        :aria-controls="listboxId"
        :aria-activedescendant="isOpen && highlightedIndex >= 0 ? `${listboxId}-${highlightedIndex}` : undefined"
        :aria-required="required ? 'true' : undefined"
        :aria-invalid="invalid ? 'true' : undefined"
        :aria-describedby="describedBy"
        @focus="onInputFocus"
        @keydown.down.prevent="navigateOptions(1)"
        @keydown.up.prevent="navigateOptions(-1)"
        @keydown.enter.prevent="selectHighlighted"
        @keydown.backspace="handleBackspace"
        @keydown.escape="onEscape"
        @keydown.tab="isOpen && closeDropdown()"
      />

      <span v-if="selectedOptions.length === 0 && disabled" class="empty-placeholder">
        {{ $gettext('Aucun') }}
      </span>

      <span v-if="!disabled" class="chevron-icon" aria-hidden="true" @click.stop="toggleDropdown">
        <BaseIcon name="chevron-down" />
      </span>
    </div>

    <Teleport to="body">
      <div v-if="isOpen && !disabled" :id="listboxId" role="listbox" aria-multiselectable="true" :aria-labelledby="labelId" class="options-dropdown glass-morphism" :class="{ 'is-inline-dropdown': inline }" :style="dropdownStyle" @scroll="onScroll" ref="dropdownRef">
        <div v-if="filteredOptions.length === 0 && remoteLoading" class="no-options" aria-live="polite">
          {{ $gettext('Recherche…') }}
        </div>
        <div v-else-if="filteredOptions.length === 0 && actionEntries.length === 0" class="no-options">
          {{ $gettext('Aucun résultat trouvé') }}
        </div>
        <div
          v-else
          class="virtual-scroller-inner"
          :style="{ height: `${filteredOptions.length * itemHeight}px` }"
        >
          <div
            v-for="option in visibleOptions"
            :key="String(option.value)"
            :id="`${listboxId}-${option.index}`"
            role="option"
            :aria-selected="isSelected(option.value) ? 'true' : 'false'"
            class="option-item"
            :style="{ transform: `translateY(${option.index * itemHeight}px)` }"
            :class="{
              'is-selected': isSelected(option.value),
              'is-highlighted': option.index === highlightedIndex
            }"
            @mousedown.prevent="toggleOption(option)"
          >
            <span v-if="!relation" class="checkbox-indicator"><BaseIcon v-if="isSelected(option.value)" name="check" /></span>
            <RecordAvatar v-if="avatarField" :src="avatarSrc(option.rawData)" :name="option.label" :size="20" />
            <span class="option-label">{{ option.label }}</span>
          </div>
        </div>
        <!-- Entrées de pied (§ 3.1), parcourues au clavier comme les options. -->
        <div v-if="actionEntries.length" class="action-entries" role="presentation">
          <div
            v-for="(entry, i) in actionEntries"
            :key="entry.kind"
            :id="`${listboxId}-${filteredOptions.length + i}`"
            role="option"
            aria-selected="false"
            class="option-item action-entry"
            :class="{ 'is-highlighted': filteredOptions.length + i === highlightedIndex }"
            @mousedown.prevent
            @click.stop="runAction(entry.kind)"
          >{{ entry.label }}</div>
        </div>
      </div>
    </Teleport>

    <!-- « Rechercher plus… » : liste générique complète en mode sélection multiple
         (GenericListModal réutilisé, architecture.md § 31.E). -->
    <GenericListModal
      v-if="searchMoreOpen && relation"
      :resourceKey="relation.resource"
      :title="$gettext('Rechercher : %{label}', { label: relation.label || ariaLabel || relation.resource })"
      selectMode="multiple"
      :initialSearch="searchMoreQuery"
      :ids="relation.allowedIds"
      :domain="relation.domain || undefined"
      :excludeIds="currentIds"
      :listConfig="searchMoreListConfig"
      :allowCreate="relationApi.canCreate.value"
      @select="onSearchMoreSelect"
      @create="onSearchMoreCreate"
      @close="closeSearchMore"
    />
  </div>
</template>

<script setup lang="ts">
// Liste de choix à plusieurs valeurs (many2many, liste fermée de valeurs) : le comportement commun —
// ouverture, clavier, options, « Rechercher plus… », création — est dans
// composables/useSearchableDropdown.ts (audit d'architecture GEN-6 point 4) ; ce composant garde les
// valeurs (et leur sous-mode), les étiquettes et leur glisser.
import { startResourceDrag } from '../utils/resourceDrag';
import BaseIcon from './BaseIcon.vue';
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useSearchableDropdown, type DropdownOption } from '../composables/useSearchableDropdown';
import { useRelationValues, type RelationConfig } from '../composables/useRelationAutocomplete';
import { relatedRecord } from '../services/relatedRecords';
import { thumbnailVersionKey } from '../utils/avatarUrl';
import GenericListModal from './GenericListModal.vue';
import RecordAvatar from './RecordAvatar.vue';
import { recordAvatarUrl } from '../utils/avatarUrl';
import { readableTextOn, HEX_COLOR_PATTERN } from '../utils/recordColors';
import { $gettext, $ngettext } from '../i18n';
import { isRecord } from '../utils/records';
import { fallbackRelationLabel } from '../utils/relationNames';
import type { ListRow } from '../composables/listData';

const props = defineProps<{
  modelValue: unknown[] | null | undefined;
  options: DropdownOption[];
  disabled?: boolean;
  placeholder?: string;
  required?: boolean;
  inline?: boolean;
  // Signale (fond rouge) une valeur sélectionnée jugée insuffisamment précisée par l'appelant
  // (ex: Fiche T — ressource d'un cours composé absente de tous ses enfants). Optionnelle,
  // rétrocompatible : aucun effet si omise.
  highlightValues?: unknown[];
  // Capacité standard du widget many2many, symétrique de SearchableSelect.vue (many2one) — voir
  // architecture.md §15.R : options recherchées côté serveur, filtrées par un champ frère, plutôt
  // que préchargées en entier. `options`, si fourni, sert alors uniquement de repli pour garder
  // visibles les libellés des valeurs déjà sélectionnées sorties du filtre courant.
  dynamicSource?: { resource: string; filterQueryParam: string; filterValue: unknown };
  // Capacité optionnelle : quand fournie, chaque tag sélectionné porte un petit select natif pour
  // choisir un "sous-mode" propre à cet item (ex: wizard de composition de cours — une classe
  // ciblée peut être "classe entière"/"dédoublement F-G"/"dédoublement Alpha"). Change la forme de
  // `modelValue` de `id[]` à `{id, mode}[]` — voir currentEntries/emitEntries ci-dessous. Absente :
  // comportement strictement inchangé (immense majorité des usages actuels de ce composant).
  itemModeOptions?: { value: string; label: string }[];
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31).
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
  /** Nom accessible hors formulaire (cellule de liste, sans <label>). */
  ariaLabel?: string;
  // Champ de relation (many2many) : recherche limitée à 8 résultats sans les valeurs déjà
  // choisies, sélection fermante, « Rechercher plus… », création, étiquettes colorées et valeurs
  // hors liste (architecture.md § 31.E). Absent : liste de valeurs fixes, comportement d'origine.
  relation?: RelationConfig;
  // Étiquettes glissables vers une zone qui accepte ce type de ressource : le glisser porte
  // `application/x-skolastix-resource` = « dragType:valeur » (ex. une ressource de la fiche T
  // glissée sur une grille par ressource). Jamais `text/plain`, que d'autres zones lisent.
  dragType?: string;
  // Widget « many2many_tags_avatar » : champ image des enregistrements liés (ex. `photo`), montré
  // devant le nom de chaque étiquette et de chaque option (RecordAvatar.vue).
  avatarField?: string;
  // Repli des longues listes : au repos, seules les étiquettes qui tiennent sur ce nombre de lignes
  // sont montrées, suivies de « +N » ; « +N », ou l'entrée dans le champ pour le modifier, déplie
  // tout (architecture.md § 15, « Repli des étiquettes »). Absent : toutes les étiquettes.
  maxTagRows?: number;
}>();

// Avatar : la vignette servie à part, d'après l'empreinte que porte la ligne de la liste de choix —
// jamais la photo, qu'une liste ne renvoie pas (utils/avatarUrl.ts, architecture.md § 15.AR).
function avatarSrc(record: unknown): string | null {
  if (!props.avatarField) return null;
  return recordAvatarUrl(props.relation?.resource, isRecord(record) ? record : null, props.avatarField);
}

function onTagDragStart(value: unknown, event: DragEvent) {
  if (props.dragType) startResourceDrag(event, props.dragType, value);
}

const emit = defineEmits<{
  // Valeurs choisies (identifiants, `{id, mode}` avec itemModeOptions, valeurs d'une liste fixe) :
  // leur type dépend de l'appelant, qui les reçoit sous le type de ses options.
  (e: 'update:modelValue', value: unknown[]): void;
  (e: 'change', value: unknown[]): void;
  // Valeurs posées par une fenêtre ou une création : à enregistrer tout de suite par une cellule
  // de liste, dont le focus a déjà quitté la ligne (voir SearchableSelect.vue).
  (e: 'commit'): void;
}>();

const inputRef = ref<HTMLInputElement | null>(null);

interface TaggedValue { id: unknown; mode: string }

// Normalise modelValue en tableau {id, mode} interne, quelle que soit la forme reçue :
// - itemModeOptions fourni : modelValue est {id, mode}[] (ou une valeur brute pour un item pas
//   encore doté d'un mode explicite — repli sur la première option de mode).
// - itemModeOptions absent (immense majorité des usages) : modelValue reste id[] comme toujours,
//   mode vaut '' et n'est jamais lu/émis.
const currentEntries = computed<TaggedValue[]>(() => {
  if (!props.modelValue) return [];
  const raw = Array.isArray(props.modelValue) ? props.modelValue : [props.modelValue];
  if (!props.itemModeOptions) return raw.map((v) => ({ id: v, mode: '' }));
  const defaultMode = props.itemModeOptions[0]?.value ?? '';
  return raw.map((v) => (isRecord(v) && 'id' in v)
    ? { id: v.id, mode: typeof v.mode === 'string' ? v.mode : defaultMode }
    : { id: v, mode: defaultMode });
});

// Vue plate (juste les ids) pour tout ce qui n'a pas besoin du mode : isSelected, comparaisons,
// fallback d'options.
const currentValues = computed(() => currentEntries.value.map(e => e.id));
// Identifiants des valeurs choisies d'une relation : exclus de « Rechercher plus… ».
const currentIds = computed(() => currentValues.value.filter((id): id is number | string => typeof id === 'number' || typeof id === 'string'));

// Émission dans la forme attendue par l'appelant selon itemModeOptions — seul point d'écriture de
// modelValue de tout le composant, pour ne jamais désynchroniser les deux formes possibles.
function emitEntries(entries: TaggedValue[]) {
  const value = props.itemModeOptions ? entries.map(e => ({ id: e.id, mode: e.mode })) : entries.map(e => e.id);
  emit('update:modelValue', value);
  emit('change', value);
}

function setItemMode(id: unknown, mode: string) {
  emitEntries(currentEntries.value.map(e => (String(e.id) === String(id) ? { ...e, mode } : e)));
}

const dropdown = useSearchableDropdown(props, {
  idPrefix: 'sms',
  // Choix cherchés au serveur et liste filtrée : sans les valeurs déjà choisies.
  excluded: () => currentValues.value,
  currentValueOptions: () => currentValues.value
    .map(val => props.options.find(opt => String(opt.value) === String(val)))
    .filter((opt): opt is DropdownOption => !!opt),
  resetQuery: () => { searchQuery.value = ''; },
  onChoose: (option) => toggleOption(option),
  onCreated: (option) => {
    addValues([option]);
    emit('commit');
  },
  afterCreate: () => focusInput(),
});
const {
  isOpen, listboxId, searchQuery, highlightedIndex, containerRef, dropdownRef, dropdownStyle, itemHeight,
  onScroll, visibleOptions, relationApi, isRemote, remoteLoading, activeOptions, filteredOptions, actionEntries,
  searchMoreOpen, searchMoreQuery, searchMoreListConfig, closeSearchMore, runAction, onSearchMoreCreate,
  handleFocus, closeDropdown, onEscape, selectHighlighted, navigateOptions,
} = dropdown;

const canOpenTags = computed(() => !!props.relation?.params?.openOnClick && relationApi.canOpen.value);

// Étiquettes des valeurs choisies : nom quand la ligne ne le donne pas, couleur de l'enregistrement
// lié (champ `color`) et empreinte de sa vignette, lus par identifiant, en lot pour toute la page.
useRelationValues(
  relationApi,
  () => (isRemote.value ? currentValues.value : []),
  () => ['color', ...(props.avatarField ? [thumbnailVersionKey(props.avatarField)] : [])],
);

function recordColor(opt: DropdownOption | undefined): string | undefined {
  const color = isRecord(opt?.rawData) ? opt.rawData.color : undefined;
  return typeof color === 'string' && HEX_COLOR_PATTERN.test(color) ? color : undefined;
}

// Trouver les options sélectionnées — porte aussi `mode` (chaîne vide si itemModeOptions absent),
// lu par le select de sous-mode dans le template. Pour une relation, une valeur absente des
// options reste affichée (§ 3.1, point 8), avec le nom lu dans la ligne (`relation.labels`,
// utils/relationNames.ts), « Élément n° 12 » à défaut.
const selectedOptions = computed(() => {
  return currentEntries.value
    .map(entry => {
      const opt = activeOptions.value.find(o => String(o.value) === String(entry.id));
      if (opt && !isRemote.value) return { ...opt, mode: entry.mode, color: recordColor(opt), outOfList: false };
      if (!props.relation) return null;
      const label = relationApi.labelOf(entry.id) ?? fallbackRelationLabel(entry.id);
      // Choix cherchés au serveur : la valeur n'est pas « hors liste », son enregistrement (couleur,
      // vignette) est celui lu par identifiant.
      if (isRemote.value) {
        const rawData = relatedRecord(props.relation.resource, entry.id);
        return { value: entry.id, label, rawData, mode: entry.mode, color: recordColor({ value: entry.id, label, rawData }), outOfList: false };
      }
      return { value: entry.id, label, mode: entry.mode, color: undefined, outOfList: true };
    })
    .filter((opt): opt is DropdownOption & { mode: string; color: string | undefined; outOfList: boolean } => !!opt);
});

// Vérifier si une option est sélectionnée
function isSelected(value: unknown) {
  return currentValues.value.some(val => String(val) === String(value));
}

function isHighlighted(value: unknown) {
  return (props.highlightValues || []).some(val => String(val) === String(value));
}

function addValues(options: DropdownOption[]) {
  const entries = [...currentEntries.value];
  for (const option of options) {
    if (!entries.some(e => String(e.id) === String(option.value))) {
      entries.push({ id: option.value, mode: props.itemModeOptions?.[0]?.value ?? '' });
      if (props.relation && option.label) {
        relationApi.knownLabels.value = { ...relationApi.knownLabels.value, [String(option.value)]: option.label };
      }
    }
  }
  emitEntries(entries);
}

function onSearchMoreSelect(ids: Array<number | string>, records: ListRow[] = []) {
  closeSearchMore();
  addValues(ids.map(id => activeOptions.value.find(o => String(o.value) === String(id))
    || { value: id, label: displayNameOf(records.find((r) => String(r?.id) === String(id))) }));
  if (ids.length) emit('commit');
}

function focusInput() {
  if (props.disabled) return;
  inputRef.value?.focus();
}

// --- Repli des étiquettes au-delà de `maxTagRows` lignes ---
// La ligne d'une étiquette se lit à sa position (offsetTop) : toutes sont d'abord montrées, mesurées,
// puis celles qui dépassent sont masquées — avant l'affichage (nextTick, puis ResizeObserver, tous
// deux avant que le navigateur ne dessine), sans clignotement. « +N » doit tenir sur la dernière
// ligne permise : des étiquettes sont retirées tant qu'il la dépasse.
const wrapperRef = ref<HTMLElement | null>(null);
const tagsExpanded = ref(false);
// Nombre d'étiquettes montrées ; Infinity : toutes.
const visibleTagCount = ref(Number.POSITIVE_INFINITY);
// Les étiquettes dépassent `maxTagRows` lignes (dépliées ou non) : « Réduire » a un sens.
const tagsOverflow = ref(false);
const hiddenTagCount = computed(() => Math.max(0, selectedOptions.value.length - visibleTagCount.value));

async function updateTagOverflow() {
  const maxRows = props.maxTagRows;
  if (!maxRows) {
    visibleTagCount.value = Number.POSITIVE_INFINITY;
    tagsOverflow.value = false;
    return;
  }
  visibleTagCount.value = Number.POSITIVE_INFINITY;
  await nextTick();
  const wrapper = wrapperRef.value;
  if (!wrapper) return;
  const rowTops: number[] = [];
  let firstHidden = -1;
  wrapper.querySelectorAll<HTMLElement>(':scope > .tag-badge').forEach((tag, index) => {
    const top = Math.round(tag.offsetTop);
    if (!rowTops.includes(top)) rowTops.push(top);
    if (firstHidden < 0 && rowTops.indexOf(top) >= maxRows) firstHidden = index;
  });
  tagsOverflow.value = firstHidden >= 0;
  if (firstHidden < 0 || tagsExpanded.value) return;
  // « +N » doit tenir sur la dernière ligne permise : on retire des étiquettes tant qu'il la dépasse.
  // Marge d'une demi-étiquette : « +N », centré dans la ligne, peut en différer d'un pixel.
  const firstTag = wrapper.querySelector<HTMLElement>(':scope > .tag-badge');
  const lastRowLimit = rowTops[maxRows - 1] + (firstTag?.offsetHeight || 26) / 2;
  let count = firstHidden;
  visibleTagCount.value = count;
  await nextTick();
  while (count > 1) {
    const more = wrapper.querySelector<HTMLElement>(':scope > .tag-more');
    if (!more || more.offsetTop < lastRowLimit) break;
    count -= 1;
    visibleTagCount.value = count;
    await nextTick();
  }
}

// Entrer dans le champ pour le modifier : tout est montré (la saisie, sinon, n'aurait pas de place).
function onInputFocus(event: FocusEvent) {
  if (hiddenTagCount.value > 0) tagsExpanded.value = true;
  handleFocus(event);
}

watch(
  () => [props.maxTagRows, tagsExpanded.value, selectedOptions.value.map(o => `${String(o.value)}:${o.label}`).join('|')],
  () => { void updateTagOverflow(); },
);
// Largeur du champ : seule sa variation demande une nouvelle mesure (pas la hauteur, que le repli
// lui-même fait varier).
let tagsResizeObserver: ResizeObserver | null = null;
let lastWrapperWidth = -1;
onMounted(() => {
  void updateTagOverflow();
  if (!props.maxTagRows || typeof ResizeObserver === 'undefined' || !wrapperRef.value) return;
  tagsResizeObserver = new ResizeObserver(([entry]) => {
    const width = Math.round(entry.contentRect.width);
    if (width === lastWrapperWidth) return;
    lastWrapperWidth = width;
    void updateTagOverflow();
  });
  tagsResizeObserver.observe(wrapperRef.value);
});
onBeforeUnmount(() => tagsResizeObserver?.disconnect());

function toggleDropdown() {
  if (props.disabled) return;
  if (isOpen.value) {
    closeDropdown();
  } else {
    isOpen.value = true;
    focusInput();
  }
}

function toggleOption(option: DropdownOption) {
  // Relation : sélection fermante, comme dans Odoo — choisir ajoute la valeur, vide la saisie et
  // ferme la liste ; la sélection multiple passe par « Rechercher plus… ».
  if (props.relation) {
    addValues([option]);
    closeDropdown();
    return;
  }
  const entries = [...currentEntries.value];
  const idx = entries.findIndex(e => String(e.id) === String(option.value));
  if (idx > -1) {
    entries.splice(idx, 1);
  } else {
    entries.push({ id: option.value, mode: props.itemModeOptions?.[0]?.value ?? '' });
  }
  emitEntries(entries);
  searchQuery.value = ''; // Vider la recherche pour enchaîner
  focusInput();
}

// Nom d'un enregistrement choisi dans « Rechercher plus… » (vide s'il ne le porte pas).
function displayNameOf(record: ListRow | undefined): string {
  const name = record?.display_name;
  return typeof name === 'string' ? name : '';
}

function removeOption(value: unknown) {
  emitEntries(currentEntries.value.filter(e => String(e.id) !== String(value)));
}

function handleBackspace() {
  if (!searchQuery.value && currentEntries.value.length > 0) {
    const entries = [...currentEntries.value];
    entries.pop();
    emitEntries(entries);
  }
}
</script>

<style scoped>
.searchable-multiselect-container {
  position: relative;
  width: 100%;
}

.input-tags-wrapper {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  /* Même cadre et même hauteur que les autres champs de fiche (.form-input, main.css ;
     --control-height, 2026-12-31) : 38 px, une bordure plus claire et des coins de carte jusque-là. */
  min-height: var(--control-height);
  padding: 4px 35px 4px 12px;
  background-color: var(--color-surface);
  border: 1px solid var(--color-border-control);
  border-radius: var(--radius-control);
  cursor: text;
  transition: all var(--transition-fast);
  position: relative;
}

.input-tags-wrapper:hover {
  border-color: var(--color-text-muted);
}

.searchable-multiselect-container.is-open .input-tags-wrapper {
  border-color: var(--color-accent);
}

/* La saisie est dans le cadre : c'est le cadre qui porte l'anneau de focus (RGAA 10.7). */
.input-tags-wrapper:has(.search-input:focus-visible) {
  border-color: var(--color-focus-ring);
  outline: 2px solid var(--color-focus-ring);
  outline-offset: 1px;
}

.search-input {
  flex: 1;
  /* La recherche ne réserve aucune place tant qu'on n'y tape pas : avec 60 px minimum, elle passait
     à la ligne derrière une seule étiquette et doublait la hauteur du champ (2026-12-31). Elle
     prend la place qui reste ; au focus, elle reprend ses 60 px pour la saisie. Sans valeur, elle
     remplit le champ (texte indicatif). */
  min-width: 0;
  border: none;
  background: transparent;
  outline: none; /* anneau reporté sur le cadre, voir .input-tags-wrapper:has(…) */
  font-family: var(--font-sans);
  font-size: var(--text-md);
  color: var(--color-text);
  padding: 2px 0;
}

.search-input:focus {
  min-width: 60px;
}
/* Une étiquette plus large que le champ se tronque (points de suspension) au lieu de déborder ;
   elle laisse l'écart et quelques pixels à la recherche, qui resterait sinon seule sur une ligne. */
.tag-badge {
  min-width: 0;
  max-width: calc(100% - 10px);
}
/* « +N » / « Réduire » (maxTagRows) : une pastille discrète, à la hauteur des étiquettes. */
.tag-more {
  flex: none;
  min-height: 26px;
  padding: 0 8px;
  border: 1px dashed var(--color-border-strong);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  color: var(--color-text-muted);
  font: inherit;
  font-size: var(--text-xs);
  font-weight: 600;
  cursor: pointer;
}
.tag-more:hover { color: var(--color-text); border-color: var(--color-text-muted); }
/* Étiquettes repliées : le champ de saisie ne prend pas de place (il ouvrirait une ligne de plus) ;
   y entrer déplie tout (onInputFocus). */
.has-hidden-tags .search-input { flex: 0 0 0; min-width: 0; width: 0; padding: 0; }
.tag-label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.search-input::placeholder {
  color: var(--color-text-muted);
}

.tag-badge.is-draggable { cursor: grab; }
/* Étiquette avec avatar (many2many_tags_avatar), comme Odoo : la photo et le nom, sans fond de
   pastille — l'avatar suffit à détacher chaque personne. */
.tag-badge:has(.tag-avatar) {
  background-color: transparent;
  border-color: transparent;
  padding-left: 0;
}
.tag-avatar {
  margin-right: 6px;
}
.option-item .record-avatar {
  margin-right: 6px;
}

.tag-badge {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  background-color: var(--color-bg-muted);
  border: 1px solid var(--color-border);
  color: var(--color-text);
  min-height: 26px;
  padding: 0 2px 0 10px;
  border-radius: var(--radius-pill);
  font-size: var(--text-sm);
  font-weight: 500;
  user-select: none;
}

/* Bouton de retrait : cible de 24 px (R6), et non plus une croix de 7 px de large */
.tag-remove {
  background: transparent;
  border: none;
  padding: 0;
  --icon-size: 14px;
  display: inline-grid;
  place-items: center;
  width: var(--target-min);
  height: var(--target-min);
  border-radius: 50%;
  cursor: pointer;
  color: var(--color-text-secondary);
  transition: background-color var(--transition-fast), color var(--transition-fast);
}

.tag-mode-select {
  font-size: var(--text-xs);
  font-family: var(--font-sans);
  color: var(--color-accent);
  background-color: var(--color-accent-subtle);
  border: 1px solid var(--color-accent-border);
  border-radius: var(--radius-control);
  padding: 0 2px;
  max-width: 120px;
  cursor: pointer;
}

/* Couleur de l'enregistrement (champ `color` du modèle cible), texte blanc ou noir lisible. */
.tag-badge.is-colored {
  background-color: var(--tag-bg);
  border-color: var(--tag-bg);
  color: var(--tag-fg);
}
.tag-badge.is-colored .tag-remove {
  color: inherit;
}

/* Valeur hors de la liste proposée (§ 3.1, point 8). */
.tag-badge.is-out-of-list {
  border-style: dashed;
  font-style: italic;
}

.tag-open {
  background: none;
  border: none;
  padding: 0;
  font: inherit;
  color: inherit;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 2px;
}

.action-entries {
  position: relative;
  border-top: 1px solid var(--color-border);
}
.option-item.action-entry {
  position: static;
  color: var(--color-accent);
  font-weight: 500;
}

.tag-badge-highlight {
  background-color: var(--color-danger-bg);
  border-color: var(--color-danger-border);
  color: var(--color-danger);
}

.tag-badge-highlight .tag-remove {
  color: var(--color-danger);
}

.tag-remove:hover {
  background-color: var(--color-hover);
  color: var(--color-danger);
}

.chevron-icon {
  position: absolute;
  right: 12px;
  top: 50%;
  transform: translateY(-50%);
  cursor: pointer;
  color: var(--color-text-muted);
  font-size: var(--text-xs);
  user-select: none;
}

.options-dropdown {
  /* position/top/left/width : voir SearchableSelect.vue (même composant de positionnement) */
  max-height: 360px;
  overflow-y: auto;
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  z-index: 2000;
  box-shadow: var(--shadow-lg);
  animation: slideDown 0.15s ease-out;
}

.virtual-scroller-inner {
  position: relative;
  width: 100%;
}

.option-item {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 32px;
  box-sizing: border-box;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 12px;
  line-height: 32px;
  font-size: var(--text-sm);
  color: var(--color-text);
  cursor: pointer;
  transition: background-color 0.15s, color 0.15s;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.checkbox-indicator {
  width: 14px;
  height: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: var(--text-xs);
  font-weight: bold;
  color: var(--color-accent);
}

.option-item:hover, .option-item.is-highlighted {
  background-color: var(--color-accent-subtle-hover);
  color: var(--color-accent);
}

.option-item.is-selected {
  background-color: var(--color-accent-subtle);
  font-weight: 500;
}

.no-options {
  padding: 12px;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
  text-align: center;
  font-style: italic;
}

.searchable-multiselect-container.is-disabled .input-tags-wrapper {
  background-color: transparent;
  border-color: transparent;
  cursor: default;
  padding: 0;
  min-height: auto;
}

.searchable-multiselect-container.is-disabled .tag-badge {
  padding-right: 10px;
}

.empty-placeholder {
  color: var(--color-text-muted);
  font-style: italic;
  font-size: var(--text-sm);
}

@keyframes slideDown {
  from {
    opacity: 0;
    transform: translateY(-8px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

/* Styles pour l'édition en ligne dans les tableaux */
.is-inline .input-tags-wrapper {
  background-color: transparent;
  border-color: transparent;
  padding: 2px 24px 2px 4px;
  min-height: 28px;
  border-radius: var(--radius-control);
  gap: 4px;
}

.is-inline .input-tags-wrapper:hover {
  background-color: var(--color-bg-subtle);
  border-color: var(--color-border);
}

.is-inline.is-open .input-tags-wrapper,
.is-inline .search-input:focus ~ .input-tags-wrapper {
  background-color: var(--color-surface);
  border-color: var(--color-accent);
  box-shadow: 0 0 0 2px var(--color-focus-ring);
}

.is-inline .search-input {
  height: 22px;
  font-size: var(--text-sm);
}

.is-inline .tag-badge {
  font-size: var(--text-xs);
  min-height: 22px;
  padding: 0 2px 0 8px;
  gap: 0;
}
.is-inline .tag-remove {
  --icon-size: 12px;
  width: 20px;
  height: 20px;
}

.is-inline .chevron-icon {
  right: 8px;
}

.is-inline .options-dropdown {
  /* position/top/left/width : voir .options-dropdown ci-dessus */
  max-height: 340px;

  background-color: var(--color-surface);
  border: 1.5px solid var(--color-accent);
  border-radius: var(--radius-container);
  z-index: 9999 !important;
  box-shadow: var(--shadow-lg);
  padding: 4px;
}

.is-inline .option-item {
  border-radius: var(--radius-control);
  margin-bottom: 0;
  padding: 0 10px;
}

.is-inline .option-item:last-child {
  margin-bottom: 0;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.chevron-icon { --icon-size: 15px; display: inline-flex; color: var(--color-text-secondary); opacity: 1; }
.checkbox-indicator { --icon-size: 14px; color: var(--color-accent); }

/* Liste ouverte depuis une cellule de liste : téléportée dans <body>, elle porte sa propre classe
   (un sélecteur « .is-inline .options-dropdown » ne l'atteindrait pas). Une colonne étroite ne
   doit pas rogner les libellés ni les entrées de pied. */
.options-dropdown.is-inline-dropdown {
  min-width: 240px;
}
</style>
