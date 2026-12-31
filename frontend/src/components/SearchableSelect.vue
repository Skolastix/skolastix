<template>
  <!-- click.stop (sauf si disabled) sur le conteneur : sans ça, un clic sur une option du
       dropdown ou sur la croix "effacer" (qui ne sont pas de vrais <input>/<select>, donc pas
       exclus par les closest() de list/useListSelection.ts::onRowClick) remonte jusqu'à la ligne,
       sélectionne la ligne et déclenche une recharge (selection-change -> re-fetch) qui écrase la
       valeur locale tout juste posée avant même son envoi au backend au focusout — l'édition
       semblait "ne rien faire". Le cas disabled reste propagé pour garder le même comportement
       qu'un <input disabled> natif : cliquer une cellule en lecture seule sélectionne la ligne. -->
  <div class="searchable-select-container" :class="{ 'is-inline': inline }" ref="containerRef" @click="!disabled && $event.stopPropagation()">
    <div class="input-wrapper" :class="{ 'has-avatar': !!avatarField }">
      <!-- Widget « many2one_avatar » : la photo (ou les initiales) de la valeur choisie, devant
           son nom ; rien tant qu'aucune valeur n'est choisie. -->
      <RecordAvatar
        v-if="avatarField && hasValue"
        class="value-avatar"
        :src="avatarSrc(selectedRecord)"
        :name="selectedOption?.label"
      />
      <input
        v-if="!disabled"
        type="text"
        class="form-input searchable-select-input"
        :class="{ 'has-value': modelValue !== null && modelValue !== '', 'is-out-of-list': isOutOfList, 'has-open-btn': showOpenButton }"
        :title="isOutOfList ? $gettext('Valeur hors de la liste proposée') : undefined"
        :placeholder="placeholder || $gettext('-- Choisir --')"
        :value="searchQuery"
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
        @click="openOnClick"
        @input="handleInput"
        @keydown.down.prevent="navigateOptions(1)"
        @keydown.up.prevent="navigateOptions(-1)"
        @keydown.enter.prevent="selectHighlighted"
        @keydown.escape="onEscape"
        @keydown.tab="isOpen && closeDropdown()"
      />
      <!-- Lecture seule, dans une fiche : la valeur ouvre la fiche liée quand c'est permis (lien
           interne d'Odoo). Pas dans une cellule de liste, où elle reste un texte simple : une liste
           en lecture seule ne se couvre pas de liens, et un clic y sélectionne la ligne. -->
      <button
        v-else-if="showOpenButton && !inline"
        type="button"
        class="disabled-text readonly-link"
        :class="{ 'is-out-of-list': isOutOfList }"
        :aria-label="$gettext('Ouvrir « %{name} »', { name: searchQuery })"
        @click.stop="relationApi.openRecord(modelValue)"
      >{{ searchQuery }}</button>
      <span v-else class="disabled-text" :class="{ 'is-empty': !searchQuery, 'is-out-of-list': isOutOfList }">
        {{ searchQuery || $gettext('Aucun') }}
      </span>

      <!-- mousedown.prevent (pas click) : sur mousedown le navigateur retire déjà le focus de
           l'input, ce qui déclenche le focusout de la ligne (GenericList.vue) et flush
           pendingUpdates AVANT que le clic ne mette à jour la valeur — le clear passait donc
           inaperçu en édition en ligne. preventDefault garde le focus le temps d'émettre. -->
      <!-- Vrai bouton (RGAA 7.3) : utilisable au clavier ; le mousedown.prevent garde le focus
           dans le champ, comme avant, et c'est le clic qui efface. -->
      <button
        v-if="modelValue !== null && modelValue !== '' && !disabled && nullable"
        type="button"
        class="clear-btn"
        :title="$gettext('Effacer')"
        :aria-label="$gettext('Effacer la valeur')"
        @mousedown.prevent.stop
        @click.stop="clearSelection"
      >
        <BaseIcon name="x" />
      </button>
      <span v-if="!disabled" class="chevron-icon" :class="{ 'with-open-btn': showOpenButton }" aria-hidden="true" @click.stop="toggleDropdown">
        <BaseIcon name="chevron-down" />
      </span>
      <!-- Ouvrir la fiche liée (§ 3.2) : en fenêtre, ou sur l'écran de la ressource selon
           widgetParams.openTarget. -->
      <button
        v-if="!disabled && showOpenButton"
        type="button"
        class="open-btn"
        :title="$gettext('Ouvrir la fiche')"
        :aria-label="$gettext('Ouvrir « %{name} »', { name: searchQuery })"
        @mousedown.prevent.stop
        @click.stop="relationApi.openRecord(modelValue)"
      >
        <BaseIcon name="arrow-right" />
      </button>
    </div>

    <Teleport to="body">
      <div v-if="isOpen && !disabled" :id="listboxId" role="listbox" :aria-labelledby="labelId" class="options-dropdown glass-morphism" :class="{ 'is-inline-dropdown': inline }" :style="dropdownStyle" @scroll="onScroll" ref="dropdownRef">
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
            :aria-selected="option.value === modelValue ? 'true' : 'false'"
            class="option-item"
            :style="{ transform: `translateY(${option.index * itemHeight}px)` }"
            :class="{
              'is-selected': option.value === modelValue,
              'is-highlighted': option.index === highlightedIndex
            }"
            @mousedown.prevent="selectOption(option)"
          >
            <RecordAvatar v-if="avatarField" :src="avatarSrc((option as any).rawData)" :name="option.label" :size="20" />
            {{ option.label }}
          </div>
        </div>
        <!-- Entrées de pied (§ 3.1) : « Rechercher plus… », « Créer « xxx » », « Créer et
             modifier… » — des options comme les autres pour le clavier (flèches, Entrée). -->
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

    <!-- « Rechercher plus… » : la liste générique complète de la ressource, en mode sélection
         (GenericListModal réutilisé, architecture.md § 31.E). -->
    <GenericListModal
      v-if="searchMoreOpen && relation"
      :resourceKey="relation.resource"
      :title="$gettext('Rechercher : %{label}', { label: relation.label || ariaLabel || relation.resource })"
      :selectMode="searchMoreMultiple ? 'multiple' : 'single'"
      :initialSearch="searchMoreQuery"
      :ids="relation.allowedIds"
      :domain="relation.domain || undefined"
      :listConfig="searchMoreListConfig"
      :allowCreate="relationApi.canCreate.value"
      @select="onSearchMoreSelect"
      @create="onSearchMoreCreate"
      @close="closeSearchMore"
    />
  </div>
</template>

<script setup lang="ts">
// Liste de choix à une valeur (many2one, liste fermée de valeurs) : le comportement commun —
// ouverture, clavier, options, « Rechercher plus… », création — est dans
// composables/useSearchableDropdown.ts (audit d'architecture GEN-6 point 4) ; ce composant garde la
// valeur, son libellé dans le champ et l'ouverture de la fiche liée.
import BaseIcon from './BaseIcon.vue';
import { computed, watch } from 'vue';
import { useSearchableDropdown, type DropdownOption, type DynamicOptionsSource } from '../composables/useSearchableDropdown';
import { useRelationValues, type RelationConfig } from '../composables/useRelationAutocomplete';
import { relatedRecord } from '../services/relatedRecords';
import { thumbnailVersionKey } from '../utils/avatarUrl';
import GenericListModal from './GenericListModal.vue';
import RecordAvatar from './RecordAvatar.vue';
import { recordAvatarUrl } from '../utils/avatarUrl';
import { $gettext } from '../i18n';
import { isRecord } from '../utils/records';
import { fallbackRelationLabel } from '../utils/relationNames';
import type { ListRow } from '../composables/listData';

const props = withDefaults(defineProps<{
  modelValue: unknown;
  options: DropdownOption[];
  disabled?: boolean;
  placeholder?: string;
  required?: boolean;
  inline?: boolean;
  // false uniquement pour une colonne SQL nullable=False (voir composables/useListFormScreen.ts::getFormFieldsConfig) :
  // effacer un tel champ vers null est un no-op silencieux côté backend (CRUDMixin.clean_payload),
  // donc le bouton "×" ne doit pas être proposé — seule une vraie option (ex: "Aucune") est valide.
  nullable?: boolean;
  // Capacité standard du widget many2one (voir architecture.md §15.R, symétrique sur
  // SearchableMultiSelect.vue pour le many2many) : quand présent, les options ne viennent plus de
  // `options` (liste préchargée statique) mais d'une requête serveur filtrée, refaite à chaque
  // changement de filterValue (débounce) — équivalent de l'attribut `domain` d'Odoo sur un champ
  // relationnel. `options`, si fourni, sert alors uniquement de repli pour garder visible le
  // libellé de la valeur déjà sélectionnée si elle sort du filtre courant.
  // recordIdQueryParam/recordId (optionnels) : second filtre statique, voir GenericForm.vue —
  // envoyé en plus de filterQueryParam/filterValue, jamais à sa place.
  dynamicSource?: DynamicOptionsSource;
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31) : id du
  // contrôle (cible du <label for>), id du libellé, ids des textes d'aide/d'erreur, état invalide.
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
  /** Nom accessible hors formulaire (cellule de liste, sans <label>). */
  ariaLabel?: string;
  // Champ de relation (many2one) : active la recherche limitée à 8 résultats, « Rechercher
  // plus… », la création, l'ouverture de la fiche liée et l'affichage des valeurs hors liste
  // (architecture.md § 31.E). Absent pour une liste fermée de valeurs fixes.
  relation?: RelationConfig;
  // « Rechercher plus… » en sélection multiple : émet `select-many` (ids) au lieu de choisir une
  // seule valeur — champ d'ajout de la liste many2many (Many2ManyOrderedList).
  searchMoreMultiple?: boolean;
  // Widget « many2one_avatar » : champ image des enregistrements liés (ex. `photo`), dont la
  // vignette (servie à part, utils/avatarUrl.ts) est montrée en
  // rond devant le nom de la valeur et de chaque option.
  avatarField?: string;
}>(), {
  nullable: true
});

const emit = defineEmits<{
  // Valeur choisie : son type dépend de l'appelant (identifiant, clé de ressource, valeur d'une liste
  // fixe), qui la reçoit sous le type de ses options.
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- type de valeur propre à l'appelant
  (e: 'update:modelValue', value: any): void;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- type de valeur propre à l'appelant
  (e: 'change', value: any): void;
  (e: 'select-many', values: Array<number | string>): void;
  // Valeur posée par une fenêtre ou une création (« Rechercher plus… », « Créer… ») : à enregistrer
  // tout de suite par une cellule de liste, dont le focus a déjà quitté la ligne.
  (e: 'commit'): void;
}>();

const dropdown = useSearchableDropdown(props, {
  idPrefix: 'ss',
  // Saisie de recherche effective : vide tant que le champ affiche simplement la valeur choisie.
  query: () => effectiveQuery.value,
  filterOnlyWhenOpen: true,
  searchMoreOnQuery: true,
  selectTextOnFocus: true,
  currentValueOptions: () => {
    if (props.modelValue === null || props.modelValue === undefined) return [];
    const fallback = props.options.find(o => o.value === props.modelValue);
    return fallback ? [fallback] : [];
  },
  // Restaurer le libellé si aucune option n'a été validée
  resetQuery: () => { searchQuery.value = selectedOption.value ? selectedOption.value.label : ''; },
  onChoose: (option) => selectOption(option),
  onCreated: (option) => commitOption(option),
});
const {
  isOpen, listboxId, searchQuery, highlightedIndex, containerRef, dropdownRef, dropdownStyle, itemHeight, scrollTop,
  onScroll, visibleOptions, relationApi, isRemote, remoteLoading, activeOptions, filteredOptions, actionEntries,
  searchMoreOpen, searchMoreQuery, searchMoreListConfig, closeSearchMore, runAction, onSearchMoreCreate,
  handleFocus, closeDropdown, onEscape, selectHighlighted, navigateOptions,
} = dropdown;

const hasValue = computed(() => props.modelValue !== null && props.modelValue !== undefined && props.modelValue !== '');

// Nom de la valeur quand la ligne ne le donne pas, et empreinte de sa vignette (avatar).
useRelationValues(
  relationApi,
  () => (isRemote.value && hasValue.value ? [props.modelValue] : []),
  () => (props.avatarField ? [thumbnailVersionKey(props.avatarField)] : []),
);

// Valeur enregistrée absente des options (§ 3.1, point 8) : jamais masquée, son libellé est le
// nom lu dans la ligne (`relation.labels`, utils/relationNames.ts), « Élément n° 12 » à défaut.
// Sans objet pour des choix cherchés au serveur : ils ne sont qu'une page de résultats.
const isOutOfList = computed(() => hasValue.value && !!props.relation && !isRemote.value
  && !activeOptions.value.some(opt => opt.value === props.modelValue));

const selectedOption = computed(() => {
  const found = activeOptions.value.find(opt => opt.value === props.modelValue);
  if (found) return found;
  if (!hasValue.value || !props.relation) return null;
  return { value: props.modelValue, label: relationApi.labelOf(props.modelValue) ?? fallbackRelationLabel(props.modelValue) };
});

// Enregistrement de la valeur choisie, tel que la liste de choix ou la lecture par identifiant
// l'a lu (empreinte de sa vignette).
const selectedRecord = computed(() => activeOptions.value.find(opt => opt.value === props.modelValue)?.rawData
  ?? (isRemote.value ? relatedRecord(props.relation?.resource, props.modelValue) : undefined));

// Avatar (many2one_avatar) : la vignette servie à part, d'après l'empreinte que porte la ligne —
// jamais la photo, qu'une liste ne renvoie pas (utils/avatarUrl.ts, architecture.md § 15.AR).
function avatarSrc(record: unknown): string | null {
  if (!props.avatarField) return null;
  return recordAvatarUrl(props.relation?.resource ?? props.dynamicSource?.resource, isRecord(record) ? record : null, props.avatarField);
}

const showOpenButton = computed(() => hasValue.value && relationApi.canOpen.value);

// Mettre à jour la recherche quand la valeur change
watch(
  () => props.modelValue,
  () => {
    searchQuery.value = selectedOption.value ? selectedOption.value.label : '';
  },
  { immediate: true }
);

// Mettre à jour la recherche quand les options (ou un libellé hors liste) arrivent. Sans `deep`
// (audit FRONT-2) : chaque option porte l'enregistrement lié complet (`rawData`), et un `watch`
// profond parcourait tous les champs de tous les enregistrements, dans chaque cellule (281 ms par
// cellule mesurés avec 827 cours). Le tableau d'options est remplacé à chaque rechargement, et le
// libellé choisi est suivi à part : cela suffit.
// Choix cherchés au serveur : ils changent pendant la frappe, qu'il ne faut pas effacer.
watch(
  [activeOptions, () => selectedOption.value?.label],
  () => {
    if (selectedOption.value && !(isRemote.value && isOpen.value)) {
      searchQuery.value = selectedOption.value.label;
    }
  },
);

const effectiveQuery = computed(() => (
  selectedOption.value && searchQuery.value === selectedOption.value.label ? '' : searchQuery.value
));

function commitOption(option: DropdownOption) {
  selectOption(option);
  emit('commit');
}

function onSearchMoreSelect(ids: Array<number | string>, records: ListRow[] = []) {
  closeSearchMore();
  if (!ids.length) return;
  if (props.searchMoreMultiple) {
    emit('select-many', ids);
    return;
  }
  const option = activeOptions.value.find(opt => opt.value === ids[0]);
  const record = records.find((r) => String(r?.id) === String(ids[0]));
  const name = record?.display_name;
  const label = (typeof name === 'string' && name) || relationApi.labelOf(ids[0]) || fallbackRelationLabel(ids[0]);
  commitOption(option || { value: ids[0], label });
}

function handleInput(e: Event) {
  searchQuery.value = (e.target as HTMLInputElement).value;
  isOpen.value = true;
}

// Clic dans le champ déjà focalisé sans que la liste se soit dépliée (focus d'ouverture d'une
// fenêtre, useDialogFocus.ts) : le clic la déplie, comme un premier focus.
function openOnClick() {
  if (!props.disabled && !isOpen.value) isOpen.value = true;
}

function toggleDropdown() {
  if (props.disabled) return;
  if (isOpen.value) {
    closeDropdown();
  } else {
    isOpen.value = true;
    searchQuery.value = '';
    scrollTop.value = 0;
  }
}

function selectOption(option: DropdownOption) {
  if (props.relation && option.label) {
    relationApi.knownLabels.value = { ...relationApi.knownLabels.value, [String(option.value)]: option.label };
  }
  emit('update:modelValue', option.value);
  emit('change', option.value);
  searchQuery.value = option.label;
  isOpen.value = false;
}

function clearSelection() {
  if (props.disabled) return;
  emit('update:modelValue', null);
  emit('change', null);
  searchQuery.value = '';
  isOpen.value = false;
}
</script>

<style scoped>
.searchable-select-container {
  position: relative;
  width: 100%;
}

.input-wrapper {
  position: relative;
  display: flex;
  align-items: center;
}

.searchable-select-input {
  width: 100%;
  padding-right: 45px !important;
}

/* Avatar (many2one_avatar) : posé dans le champ, à gauche du texte. */
.value-avatar {
  position: absolute;
  left: 6px;
  z-index: 1;
  pointer-events: none;
}
.has-avatar .searchable-select-input {
  padding-left: 36px !important;
}
.has-avatar .disabled-text,
.has-avatar .readonly-link {
  padding-left: 36px;
}
.option-item .record-avatar {
  margin-right: 6px;
  vertical-align: middle;
}

.clear-btn {
  position: absolute;
  right: 28px;
  cursor: pointer;
  color: var(--color-text-muted);
  font-size: var(--text-lg);
  font-weight: bold;
  user-select: none;
  transition: color 0.15s;
}

.clear-btn:hover {
  color: var(--color-danger);
}

.chevron-icon {
  position: absolute;
  right: 12px;
  cursor: pointer;
  color: var(--color-text-muted);
  font-size: var(--text-xs);
  user-select: none;
}

.disabled-text {
  padding: 4px 8px;
  color: var(--color-text);
  font-size: var(--text-sm);
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.disabled-text.is-empty {
  color: var(--color-text-muted);
  font-style: italic;
}

/* Lecture seule : la valeur est un lien vers la fiche liée. */
.readonly-link {
  background: none;
  border: none;
  text-align: left;
  cursor: pointer;
  color: var(--color-accent);
  text-decoration: underline;
  text-underline-offset: 2px;
  font-family: inherit;
  min-height: var(--target-min);
}

/* Valeur hors de la liste proposée (§ 3.1, point 8) : bordure en pointillés. */
.searchable-select-input.is-out-of-list {
  border-style: dashed;
}
.disabled-text.is-out-of-list {
  font-style: italic;
}

.searchable-select-input.has-open-btn {
  padding-right: 70px !important;
}

.open-btn {
  position: absolute;
  right: 4px;
  display: inline-grid;
  place-items: center;
  min-width: var(--target-min);
  min-height: var(--target-min);
  padding: 0;
  border: none;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--color-text-secondary);
  cursor: pointer;
  --icon-size: 14px;
}
.open-btn:hover {
  background: var(--color-hover);
  color: var(--color-accent);
}
.chevron-icon.with-open-btn {
  right: 32px;
}
.has-open-btn ~ .clear-btn {
  right: 50px;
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

.options-dropdown {
  /* position/top/left/width : posés en inline style par useFloatingDropdown (voir template) —
     téléporté dans <body>, ce dropdown n'est plus positionné relativement à son conteneur mais en
     coordonnées écran (position: fixed), pour échapper à l'overflow de tout ancêtre scrollable
     (ex: une modale de wizard). z-index au-dessus de BaseModal.vue (1000) : le dropdown peut
     s'ouvrir alors que le composant est affiché à l'intérieur d'une modale. */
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

.option-item:hover, .option-item.is-highlighted {
  background-color: var(--color-accent-subtle-hover);
  color: var(--color-accent);
}

.option-item.is-selected {
  background-color: var(--color-accent);
  color: var(--color-surface);
}

.no-options {
  padding: 12px;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
  text-align: center;
  font-style: italic;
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
.is-inline .input-wrapper {
  min-width: 0;
}

.is-inline .form-input {
  background-color: transparent;
  border-color: transparent;
  padding: 4px 8px;
  height: 28px;
  font-size: var(--text-sm);
  border-radius: var(--radius-control);
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.is-inline .form-input:hover {
  background-color: var(--color-bg-subtle);
  border-color: var(--color-border);
}

.is-inline .form-input:focus {
  background-color: var(--color-surface);
  border-color: var(--color-accent);
  box-shadow: 0 0 0 2px var(--color-focus-ring);
}

.is-inline .chevron-icon {
  right: 8px;
}

.is-inline .clear-btn {
  right: 20px;
}

.is-inline .searchable-select-input {
  padding-right: 32px !important;
}

/* Cellule de liste avec bouton d'ouverture de la fiche liée (§ 3.2) : flèche, croix et bouton
   côte à côte, sans chevauchement. */
.is-inline .searchable-select-input.has-open-btn {
  padding-right: 60px !important;
}
.is-inline .open-btn {
  right: 0;
}
.is-inline .chevron-icon.with-open-btn {
  right: 26px;
}
.is-inline .has-open-btn ~ .clear-btn {
  right: 40px;
}
/* Au repos, une cellule étroite garde toute sa largeur pour le libellé : le bouton d'ouverture
   n'apparaît qu'au survol ou au focus de la cellule (comme Odoo sur la ligne en édition) ; il reste
   atteignable au clavier, puisque le focus dans la cellule le fait apparaître. */
.is-inline:not(:hover):not(:focus-within) .open-btn {
  opacity: 0;
}
.is-inline:not(:hover):not(:focus-within) .searchable-select-input.has-open-btn {
  padding-right: 32px !important;
}
.is-inline:not(:hover):not(:focus-within) .chevron-icon.with-open-btn {
  right: 8px;
}
.is-inline:not(:hover):not(:focus-within) .has-open-btn ~ .clear-btn {
  right: 20px;
}

.is-inline .options-dropdown {
  /* position/top/left/width : voir .options-dropdown, inline style (useFloatingDropdown) */
  max-height: 340px;

  background-color: var(--color-surface);
  border: 1.5px solid var(--color-accent); /* Bordure d'accent violette prononcée */
  border-radius: var(--radius-container);
  z-index: 9999 !important; /* Force le dropdown au-dessus du tableau */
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
.clear-btn { background: transparent; border: none; cursor: pointer; --icon-size: 14px; display: inline-grid; place-items: center; min-width: var(--target-min); min-height: var(--target-min); padding: 0; border-radius: var(--radius-control); color: var(--color-text-muted); }
.clear-btn:hover { background: var(--color-hover); color: var(--color-text); }

/* Liste ouverte depuis une cellule de liste : téléportée dans <body>, elle porte sa propre classe
   (un sélecteur « .is-inline .options-dropdown » ne l'atteindrait pas). Une colonne étroite ne
   doit pas rogner les libellés ni les entrées de pied. */
.options-dropdown.is-inline-dropdown {
  min-width: 240px;
}
</style>
