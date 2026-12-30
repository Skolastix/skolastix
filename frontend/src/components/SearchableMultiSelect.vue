<template>
  <!-- click.stop (sauf si disabled) : voir SearchableSelect.vue — un clic sur une option/tag
       (pas de vrai <input>/<select>) remonterait sinon jusqu'à la ligne de GenericList.vue et
       déclencherait une resélection/rechargement qui écrase l'édition locale avant son envoi au
       backend. -->
  <div class="searchable-multiselect-container" :class="{ 'is-inline': inline, 'is-disabled': disabled, 'is-open': isOpen }" ref="containerRef" @click="!disabled && $event.stopPropagation()">
    <div class="input-tags-wrapper" @click="focusInput">
      <div
        v-for="val in selectedOptions"
        :key="val.value"
        class="tag-badge"
        :class="{ 'tag-badge-highlight': isHighlighted(val.value), 'is-out-of-list': val.outOfList, 'is-colored': !!val.color, 'is-draggable': !!dragType }"
        :draggable="dragType ? 'true' : undefined"
        @dragstart="onTagDragStart(val.value, $event)"
        :style="val.color && !isHighlighted(val.value) ? { '--tag-bg': val.color, '--tag-fg': readableTextOn(val.color) } : undefined"
        :title="val.outOfList ? $gettext('Valeur hors de la liste proposée') : undefined"
      >
        <!-- Widget « many2many_tags_avatar » : la photo (ou les initiales) devant le nom. -->
        <RecordAvatar v-if="avatarField" class="tag-avatar" :src="avatarSrc((val as any).rawData)" :name="val.label" />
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
        @focus="handleFocus"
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
            :key="option.value"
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
            <RecordAvatar v-if="avatarField" :src="avatarSrc((option as any).rawData)" :name="option.label" :size="20" />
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
      :excludeIds="currentValues"
      :listConfig="searchMoreListConfig"
      :allowCreate="relationApi.canCreate.value"
      @select="onSearchMoreSelect"
      @create="onSearchMoreCreate"
      @close="closeSearchMore"
    />
  </div>
</template>

<script setup lang="ts">
import { startResourceDrag } from '../utils/resourceFormatters';
import BaseIcon from './BaseIcon.vue';
import { ref, computed, watch, onMounted, onUnmounted, useId } from 'vue';
import { fetchGenericList } from '../services/api';
import { useFloatingDropdown } from '../composables/useFloatingDropdown';
import {
  MAX_RESULTS, filterRelationOptions, useRelationAutocomplete, useRelationValues, useRemoteRelationOptions, type RelationConfig,
} from '../composables/useRelationAutocomplete';
import { relatedRecord } from '../services/relatedRecords';
import { thumbnailVersionKey } from '../utils/avatarUrl';
import GenericListModal from './GenericListModal.vue';
import RecordAvatar from './RecordAvatar.vue';
import { recordAvatarUrl } from '../utils/avatarUrl';
import { readableTextOn, HEX_COLOR_PATTERN } from '../utils/recordColors';
import { $gettext } from '../i18n';
import { fallbackRelationLabel } from '../utils/relationNames';

interface Option {
  value: any;
  label: string;
  rawData?: any;
}

const props = defineProps<{
  modelValue: any[] | null | undefined;
  options: Option[];
  disabled?: boolean;
  placeholder?: string;
  required?: boolean;
  inline?: boolean;
  // Signale (fond rouge) une valeur sélectionnée jugée insuffisamment précisée par l'appelant
  // (ex: Fiche T — ressource d'un cours composé absente de tous ses enfants). Optionnelle,
  // rétrocompatible : aucun effet si omise.
  highlightValues?: any[];
  // Capacité standard du widget many2many, symétrique de SearchableSelect.vue (many2one) — voir
  // architecture.md §15.R : options recherchées côté serveur, filtrées par un champ frère, plutôt
  // que préchargées en entier. `options`, si fourni, sert alors uniquement de repli pour garder
  // visibles les libellés des valeurs déjà sélectionnées sorties du filtre courant.
  dynamicSource?: { resource: string; filterQueryParam: string; filterValue: any };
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
}>();

// Avatar : la vignette servie à part, d'après l'empreinte que porte la ligne de la liste de choix —
// jamais la photo, qu'une liste ne renvoie pas (utils/avatarUrl.ts, architecture.md § 15.AR).
function avatarSrc(record: Record<string, unknown> | null | undefined): string | null {
  if (!props.avatarField) return null;
  return recordAvatarUrl(props.relation?.resource, record, props.avatarField);
}

function onTagDragStart(value: any, event: DragEvent) {
  if (props.dragType) startResourceDrag(event, props.dragType, value);
}

const emit = defineEmits<{
  (e: 'update:modelValue', value: any[]): void;
  (e: 'change', value: any[]): void;
  // Valeurs posées par une fenêtre ou une création : à enregistrer tout de suite par une cellule
  // de liste, dont le focus a déjà quitté la ligne (voir SearchableSelect.vue).
  (e: 'commit'): void;
}>();

const isOpen = ref(false);
const listboxId = `sms-${useId()}`;
const searchQuery = ref('');
const highlightedIndex = ref(-1);
const containerRef = ref<HTMLElement | null>(null);
const inputRef = ref<HTMLInputElement | null>(null);
const dropdownRef = ref<HTMLElement | null>(null);

// Voir SearchableSelect.vue/useFloatingDropdown.ts — même correctif, même raison (dropdown
// téléporté hors du flux + positionné via Floating UI, pour échapper à l'overflow de tout ancêtre
// scrollable).
const { dropdownStyle } = useFloatingDropdown(containerRef, dropdownRef, isOpen);

// Virtual scrolling variables
const itemHeight = 32; // Fixed height per option
const scrollTop = ref(0);

function onScroll(e: Event) {
  scrollTop.value = (e.target as HTMLElement).scrollTop;
}

const visibleOptions = computed(() => {
  const start = Math.max(0, Math.floor(scrollTop.value / itemHeight) - 2);
  const end = Math.min(filteredOptions.value.length, start + Math.ceil(220 / itemHeight) + 4);

  return filteredOptions.value.slice(start, end).map((opt, i) => ({
    ...opt,
    index: start + i
  }));
});

interface TaggedValue { id: any; mode: string }

// Normalise modelValue en tableau {id, mode} interne, quelle que soit la forme reçue :
// - itemModeOptions fourni : modelValue est {id, mode}[] (ou une valeur brute pour un item pas
//   encore doté d'un mode explicite — repli sur la première option de mode).
// - itemModeOptions absent (immense majorité des usages) : modelValue reste id[] comme toujours,
//   mode vaut '' et n'est jamais lu/émis.
const currentEntries = computed<TaggedValue[]>(() => {
  if (!props.modelValue) return [];
  const raw = Array.isArray(props.modelValue) ? props.modelValue : [props.modelValue];
  if (!props.itemModeOptions) return raw.map((v: any) => ({ id: v, mode: '' }));
  const defaultMode = props.itemModeOptions[0]?.value ?? '';
  return raw.map((v: any) => (v !== null && typeof v === 'object' && 'id' in v)
    ? { id: v.id, mode: v.mode ?? defaultMode }
    : { id: v, mode: defaultMode });
});

// Vue plate (juste les ids) pour tout ce qui n'a pas besoin du mode : isSelected, comparaisons,
// fallback d'options — inchangé par rapport à l'ancien currentValues pour ces usages.
const currentValues = computed(() => currentEntries.value.map(e => e.id));

// Émission dans la forme attendue par l'appelant selon itemModeOptions — seul point d'écriture de
// modelValue de tout le composant, pour ne jamais désynchroniser les deux formes possibles.
function emitEntries(entries: TaggedValue[]) {
  const value = props.itemModeOptions ? entries.map(e => ({ id: e.id, mode: e.mode })) : entries.map(e => e.id);
  emit('update:modelValue', value);
  emit('change', value);
}

function setItemMode(id: any, mode: string) {
  emitEntries(currentEntries.value.map(e => (String(e.id) === String(id) ? { ...e, mode } : e)));
}

const dynamicOptions = ref<Option[]>([]);
let dynamicDebounce: ReturnType<typeof setTimeout> | null = null;

function currentValuesFallback(): Option[] {
  return currentValues.value
    .map(val => props.options.find(opt => String(opt.value) === String(val)))
    .filter((opt): opt is Option => !!opt);
}

async function refreshDynamicOptions() {
  if (!props.dynamicSource) return;
  const { resource, filterQueryParam, filterValue } = props.dynamicSource;
  if (!resource || filterValue === undefined || filterValue === null || filterValue === '') {
    dynamicOptions.value = currentValuesFallback();
    return;
  }
  try {
    const res = await fetchGenericList(resource, 0, 50, undefined, { [filterQueryParam]: filterValue });
    const fetched: Option[] = (res.items || []).map((item: any) => ({
      value: item.id,
      label: item.display_name || item.name || item.code || String(item.id)
    }));
    for (const fb of currentValuesFallback()) {
      if (!fetched.some(o => String(o.value) === String(fb.value))) fetched.push(fb);
    }
    dynamicOptions.value = fetched;
  } catch (e) {
    console.error(`Échec du chargement filtré de ${resource}`, e);
    dynamicOptions.value = currentValuesFallback();
  }
}

watch(() => props.dynamicSource?.filterValue, () => {
  if (!props.dynamicSource) return;
  if (dynamicDebounce) clearTimeout(dynamicDebounce);
  dynamicDebounce = setTimeout(refreshDynamicOptions, 300);
});

onMounted(() => {
  if (props.dynamicSource) refreshDynamicOptions();
});

const relationApi = useRelationAutocomplete(() => props.relation);
const canOpenTags = computed(() => !!props.relation?.params?.openOnClick && relationApi.canOpen.value);

// Choix cherchés au serveur (`name_search`, audit FRONT-1) pour une relation sans liste fournie,
// sans les valeurs déjà choisies (voir SearchableSelect.vue).
const isRemote = computed(() => !!props.relation?.remote && !props.dynamicSource);
const remote = useRemoteRelationOptions({
  relation: () => props.relation,
  enabled: () => isRemote.value && !props.disabled,
  isOpen: () => isOpen.value,
  query: () => searchQuery.value,
  excluded: () => currentValues.value,
  extraFields: () => (props.avatarField ? relationApi.publishedFields([thumbnailVersionKey(props.avatarField)]) : []),
});
const remoteLoading = computed(() => isRemote.value && remote.loading.value);
// Étiquettes des valeurs choisies : nom quand la ligne ne le donne pas, couleur de l'enregistrement
// lié (champ `color`) et empreinte de sa vignette, lus par identifiant, en lot pour toute la page.
useRelationValues(
  relationApi,
  () => (isRemote.value ? currentValues.value : []),
  () => ['color', ...(props.avatarField ? [thumbnailVersionKey(props.avatarField)] : [])],
);

const activeOptions = computed<Option[]>(() => {
  if (isRemote.value) return remote.options.value;
  return props.dynamicSource ? dynamicOptions.value : props.options;
});

function recordColor(opt: Option | undefined): string | undefined {
  const color = opt?.rawData?.color;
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
    .filter((opt): opt is Option & { mode: string; color: string | undefined; outOfList: boolean } => !!opt);
});

// Vérifier si une option est sélectionnée
function isSelected(value: any) {
  return currentValues.value.some(val => String(val) === String(value));
}

function isHighlighted(value: any) {
  return (props.highlightValues || []).some(val => String(val) === String(value));
}

// Filtrer les options par recherche (casse et accents ignorés). Pour une relation : valeurs déjà
// choisies exclues et 8 résultats au plus, le reste par « Rechercher plus… » (§ 3.1).
// Choix cherchés au serveur : déjà filtrés par la saisie et sans les valeurs choisies.
const filtered = computed(() => filterRelationOptions(
  activeOptions.value,
  isRemote.value ? '' : searchQuery.value,
  props.relation ? new Set(currentValues.value.map(String)) : new Set(),
  props.relation ? MAX_RESULTS : Infinity,
));
const filteredOptions = computed(() => filtered.value.items);

type ActionKind = 'search-more' | 'quick-create' | 'create-edit';
const actionEntries = computed<{ kind: ActionKind; label: string }[]>(() => {
  if (!props.relation) return [];
  const query = searchQuery.value.trim();
  const entries: { kind: ActionKind; label: string }[] = [];
  if (activeOptions.value.length > 0 || (isRemote.value && (remote.hasMore.value || query))) {
    entries.push({ kind: 'search-more', label: $gettext('Rechercher plus…') });
  }
  if (relationApi.canQuickCreate(query)) entries.push({ kind: 'quick-create', label: $gettext('Créer « %{name} »', { name: query }) });
  if (relationApi.canCreateEdit.value) entries.push({ kind: 'create-edit', label: $gettext('Créer et modifier…') });
  return entries;
});

const searchMoreOpen = ref(false);
const searchMoreQuery = ref('');
const searchMoreListConfig = ref<Record<string, any> | undefined>(undefined);

function addValues(options: Option[]) {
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

async function runAction(kind: ActionKind) {
  const query = searchQuery.value.trim();
  closeDropdown();
  if (kind === 'search-more') {
    searchMoreQuery.value = query;
    searchMoreListConfig.value = await relationApi.screenListConfig();
    searchMoreOpen.value = true;
    return;
  }
  const created = kind === 'quick-create' ? await relationApi.quickCreate(query) : await relationApi.createAndEdit(query);
  if (created) {
    addValues([created]);
    emit('commit');
  }
  focusInput();
}

// La fenêtre « Rechercher plus… » rend le focus au champ en se fermant : ce retour ne doit pas
// rouvrir la liste.
let skipOpenOnFocus = false;

function closeSearchMore() {
  skipOpenOnFocus = true;
  // Le focus revient tout de suite ; passé ce délai, un focus normal rouvre de nouveau la liste.
  setTimeout(() => { skipOpenOnFocus = false; }, 300);
  searchMoreOpen.value = false;
}

function onSearchMoreSelect(ids: any[], records: any[] = []) {
  closeSearchMore();
  addValues(ids.map(id => activeOptions.value.find(o => String(o.value) === String(id))
    || { value: id, label: records.find((r: any) => String(r?.id) === String(id))?.display_name || '' }));
  if (ids.length) emit('commit');
}

async function onSearchMoreCreate(search: string) {
  closeSearchMore();
  const created = await relationApi.createAndEdit(search);
  if (created) {
    addValues([created]);
    emit('commit');
  }
}

// Réinitialiser le focus lors du filtrage
watch(filteredOptions, () => {
  highlightedIndex.value = 0;
});

function focusInput() {
  if (props.disabled) return;
  inputRef.value?.focus();
}

function handleFocus() {
  if (props.disabled) return;
  if (skipOpenOnFocus) {
    skipOpenOnFocus = false;
    return;
  }
  isOpen.value = true;
  highlightedIndex.value = 0;
}

function toggleDropdown() {
  if (props.disabled) return;
  if (isOpen.value) {
    closeDropdown();
  } else {
    isOpen.value = true;
    focusInput();
  }
}

/** Échap ferme la liste si elle est ouverte ; sinon il remonte (pour fermer une fenêtre). */
function onEscape(event: KeyboardEvent) {
  if (!isOpen.value) return;
  event.preventDefault();
  closeDropdown();
}

function closeDropdown() {
  isOpen.value = false;
  searchQuery.value = '';
}

function toggleOption(option: Option) {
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

function removeOption(value: any) {
  emitEntries(currentEntries.value.filter(e => String(e.id) !== String(value)));
}

function selectHighlighted() {
  const index = highlightedIndex.value;
  if (!isOpen.value) {
    isOpen.value = true;
    return;
  }
  if (index >= 0 && index < filteredOptions.value.length) {
    toggleOption(filteredOptions.value[index]);
  } else if (actionEntries.value[index - filteredOptions.value.length]) {
    runAction(actionEntries.value[index - filteredOptions.value.length].kind);
  }
}

function handleBackspace() {
  if (!searchQuery.value && currentEntries.value.length > 0) {
    const entries = [...currentEntries.value];
    entries.pop();
    emitEntries(entries);
  }
}

function navigateOptions(direction: number) {
  if (!isOpen.value) {
    isOpen.value = true;
    highlightedIndex.value = 0;
    return;
  }
  const len = filteredOptions.value.length + actionEntries.value.length;
  if (len === 0) return;
  highlightedIndex.value = (highlightedIndex.value + direction + len) % len;

  // Auto-scroll
  if (dropdownRef.value && highlightedIndex.value < filteredOptions.value.length) {
    const el = dropdownRef.value;
    const top = highlightedIndex.value * itemHeight;
    const bottom = top + itemHeight;
    if (top < el.scrollTop) {
      el.scrollTop = top;
    } else if (bottom > el.scrollTop + el.clientHeight) {
      el.scrollTop = bottom - el.clientHeight;
    }
  }
}

// Voir SearchableSelect.vue::handleClickOutside — même raison (dropdown téléporté hors de containerRef).
function handleClickOutside(event: MouseEvent) {
  const target = event.target as Node;
  const insideContainer = containerRef.value?.contains(target);
  const insideDropdown = dropdownRef.value?.contains(target);
  if (!insideContainer && !insideDropdown) {
    closeDropdown();
  }
}

// Phase de CAPTURE (3e argument `true`) — voir SearchableSelect.vue::handleClickOutside pour le
// raisonnement complet (un widget voisin qui stoppe la propagation de ses propres clics en phase
// bubble ne doit jamais empêcher CE dropdown de détecter un clic extérieur).
onMounted(() => {
  document.addEventListener('click', handleClickOutside, true);
});

onUnmounted(() => {
  document.removeEventListener('click', handleClickOutside, true);
});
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
  min-height: 38px;
  padding: 5px 35px 5px 12px;
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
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
  min-width: 60px;
  border: none;
  background: transparent;
  outline: none; /* anneau reporté sur le cadre, voir .input-tags-wrapper:has(…) */
  font-family: var(--font-sans);
  font-size: var(--text-md);
  color: var(--color-text);
  padding: 2px 0;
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
