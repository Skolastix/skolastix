<template>
  <!-- click.stop (sauf si disabled) sur le conteneur : sans ça, un clic sur une option du
       dropdown ou sur la croix "effacer" (qui ne sont pas de vrais <input>/<select>, donc pas
       exclus par les closest() de GenericList.vue::onRowClick) remonte jusqu'à la ligne,
       sélectionne la ligne et déclenche une recharge (selection-change -> re-fetch) qui écrase la
       valeur locale tout juste posée avant même son envoi au backend au focusout — l'édition
       semblait "ne rien faire". Le cas disabled reste propagé pour garder le même comportement
       qu'un <input disabled> natif : cliquer une cellule en lecture seule sélectionne la ligne. -->
  <div class="searchable-select-container" :class="{ 'is-inline': inline }" ref="containerRef" @click="!disabled && $event.stopPropagation()">
    <div class="input-wrapper">
      <input
        v-if="!disabled"
        type="text"
        class="form-input searchable-select-input"
        :class="{ 'has-value': modelValue !== null && modelValue !== '' }"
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
        @input="handleInput"
        @keydown.down.prevent="navigateOptions(1)"
        @keydown.up.prevent="navigateOptions(-1)"
        @keydown.enter.prevent="selectHighlighted"
        @keydown.escape="onEscape"
        @keydown.tab="isOpen && closeDropdown()"
      />
      <span v-else class="disabled-text">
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
      <span v-if="!disabled" class="chevron-icon" aria-hidden="true" @click.stop="toggleDropdown">
        <BaseIcon name="chevron-down" />
      </span>
    </div>

    <Teleport to="body">
      <div v-if="isOpen && !disabled" :id="listboxId" role="listbox" :aria-labelledby="labelId" class="options-dropdown glass-morphism" :style="dropdownStyle" @scroll="onScroll" ref="dropdownRef">
        <div v-if="filteredOptions.length === 0" class="no-options">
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
            :aria-selected="option.value === modelValue ? 'true' : 'false'"
            class="option-item"
            :style="{ transform: `translateY(${option.index * itemHeight}px)` }"
            :class="{
              'is-selected': option.value === modelValue,
              'is-highlighted': option.index === highlightedIndex
            }"
            @mousedown.prevent="selectOption(option)"
          >
            {{ option.label }}
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import BaseIcon from './BaseIcon.vue';
import { ref, computed, watch, onMounted, onUnmounted, useId } from 'vue';
import { fetchGenericList } from '../services/api';
import { useFloatingDropdown } from '../composables/useFloatingDropdown';
import { $gettext } from '../i18n';

interface Option {
  value: any;
  label: string;
}

const props = withDefaults(defineProps<{
  modelValue: any;
  options: Option[];
  disabled?: boolean;
  placeholder?: string;
  required?: boolean;
  inline?: boolean;
  // false uniquement pour une colonne SQL nullable=False (voir App.vue::getFormFieldsConfig) :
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
  dynamicSource?: { resource: string; filterQueryParam: string; filterValue: any; recordIdQueryParam?: string; recordId?: any };
  // Contrat d'accessibilité commun aux widgets de formulaire (architecture.md § 31) : id du
  // contrôle (cible du <label for>), id du libellé, ids des textes d'aide/d'erreur, état invalide.
  inputId?: string;
  labelId?: string;
  describedBy?: string;
  invalid?: boolean;
  /** Nom accessible hors formulaire (cellule de liste, sans <label>). */
  ariaLabel?: string;
}>(), {
  nullable: true
});

const emit = defineEmits<{
  (e: 'update:modelValue', value: any): void;
  (e: 'change', value: any): void;
}>();

const isOpen = ref(false);
const listboxId = `ss-${useId()}`;
const searchQuery = ref('');
const highlightedIndex = ref(-1);
const containerRef = ref<HTMLElement | null>(null);
const dropdownRef = ref<HTMLElement | null>(null);

// Dropdown téléporté hors du flux (voir template) + positionné via Floating UI — voir
// useFloatingDropdown.ts pour le pourquoi (échappe à l'overflow de tout ancêtre scrollable, ex:
// GenericWizard.vue dans une modale).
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

// Source active des options : le résultat de la requête dynamique si dynamicSource est fourni,
// sinon la liste préchargée classique (comportement inchangé pour tout champ existant).
const dynamicOptions = ref<Option[]>([]);
let dynamicDebounce: ReturnType<typeof setTimeout> | null = null;

function currentValueFallback(): Option[] {
  if (props.modelValue === null || props.modelValue === undefined) return [];
  const fallback = props.options.find(o => o.value === props.modelValue);
  return fallback ? [fallback] : [];
}

async function refreshDynamicOptions() {
  if (!props.dynamicSource) return;
  const { resource, filterQueryParam, filterValue, recordIdQueryParam, recordId } = props.dynamicSource;
  if (!resource || filterValue === undefined || filterValue === null || filterValue === '') {
    dynamicOptions.value = currentValueFallback();
    return;
  }
  const filters: Record<string, any> = { [filterQueryParam]: filterValue };
  if (recordIdQueryParam !== undefined && recordId !== undefined && recordId !== null) {
    filters[recordIdQueryParam] = recordId;
  }
  try {
    const res = await fetchGenericList(resource, 0, 50, undefined, filters);
    const fetched: Option[] = (res.items || []).map((item: any) => ({
      value: item.id,
      label: item.display_name || item.name || item.code || String(item.id)
    }));
    for (const fb of currentValueFallback()) {
      if (!fetched.some(o => o.value === fb.value)) fetched.push(fb);
    }
    dynamicOptions.value = fetched;
  } catch (e) {
    console.error(`Échec du chargement filtré de ${resource}`, e);
    dynamicOptions.value = currentValueFallback();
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

const activeOptions = computed(() => props.dynamicSource ? dynamicOptions.value : props.options);

// Trouver l'option courante
const selectedOption = computed(() => {
  return activeOptions.value.find(opt => opt.value === props.modelValue) || null;
});

// Mettre à jour la recherche quand la valeur change
watch(
  () => props.modelValue,
  () => {
    if (selectedOption.value) {
      searchQuery.value = selectedOption.value.label;
    } else {
      searchQuery.value = '';
    }
  },
  { immediate: true }
);

// Mettre à jour la recherche quand les options se chargent
watch(
  activeOptions,
  () => {
    if (selectedOption.value) {
      searchQuery.value = selectedOption.value.label;
    }
  },
  { deep: true }
);

// Filtrage des options
const filteredOptions = computed(() => {
  if (!isOpen.value) return activeOptions.value;
  // Si l'utilisateur n'a pas tapé, ou si la recherche correspond exactement à l'option sélectionnée, montrer toutes les options
  if (!searchQuery.value || (selectedOption.value && searchQuery.value === selectedOption.value.label)) {
    return activeOptions.value;
  }
  const query = searchQuery.value.toLowerCase();
  return activeOptions.value.filter(opt =>
    opt.label.toLowerCase().includes(query)
  );
});

// Réinitialiser l'index en surbrillance lors du filtrage
watch(filteredOptions, () => {
  highlightedIndex.value = 0;
});

function handleFocus() {
  if (props.disabled) return;
  isOpen.value = true;
  // Sélectionner tout le texte pour faciliter la saisie
  searchQuery.value = '';
  highlightedIndex.value = 0;
}

function handleInput(e: Event) {
  const target = e.target as HTMLInputElement;
  searchQuery.value = target.value;
  isOpen.value = true;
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

/** Échap ferme la liste si elle est ouverte ; sinon il remonte (pour fermer une fenêtre). */
function onEscape(event: KeyboardEvent) {
  if (!isOpen.value) return;
  event.preventDefault();
  closeDropdown();
}

function closeDropdown() {
  isOpen.value = false;
  // Restaurer le libellé si aucune option n'a été validée
  if (selectedOption.value) {
    searchQuery.value = selectedOption.value.label;
  } else {
    searchQuery.value = '';
  }
}

function selectOption(option: Option) {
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

function selectHighlighted() {
  if (!isOpen.value) {
    isOpen.value = true;
    return;
  }
  if (filteredOptions.value.length > 0 && highlightedIndex.value >= 0) {
    selectOption(filteredOptions.value[highlightedIndex.value]);
  }
}

function navigateOptions(direction: number) {
  if (!isOpen.value) {
    isOpen.value = true;
    return;
  }
  const count = filteredOptions.value.length;
  if (count === 0) return;

  highlightedIndex.value = (highlightedIndex.value + direction + count) % count;

  // Auto-scroll pour garder l'élément en surbrillance visible
  if (dropdownRef.value) {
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

// Clic à l'extérieur pour fermer — le dropdown étant téléporté hors de containerRef (voir
// template/useFloatingDropdown), un clic dedans doit aussi compter comme "à l'intérieur" malgré
// sa position dans le DOM, sans quoi il se refermerait avant que selectOption (mousedown) n'ait
// eu l'occasion d'agir.
function handleClickOutside(e: MouseEvent) {
  const target = e.target as Node;
  const insideContainer = containerRef.value?.contains(target);
  const insideDropdown = dropdownRef.value?.contains(target);
  if (!insideContainer && !insideDropdown) {
    closeDropdown();
  }
}

// Écouteur posé en phase de CAPTURE (3e argument `true`), pas la phase bubble par défaut : le
// conteneur de CE widget (comme celui de tout autre SearchableSelect/SearchableMultiSelect voisin,
// ex: une autre colonne éditable de la même ligne) stoppe volontairement la propagation de ses
// propres clics (`@click="...stopPropagation()"`, nécessaire pour ne pas resélectionner la ligne
// en édition inline) — un écouteur en phase bubble sur document ne verrait donc jamais un clic
// commencé dans un widget voisin, laissant ce dropdown ouvert indéfiniment. La capture s'exécute
// AVANT que quoi que ce soit ne puisse stopPropagation() en phase bubble, donc toujours déclenchée.
onMounted(() => {
  document.addEventListener('click', handleClickOutside, true);
});

onUnmounted(() => {
  document.removeEventListener('click', handleClickOutside, true);
});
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

.disabled-text:empty::after,
.disabled-text:contains('Aucun') {
  color: var(--color-text-muted);
  font-style: italic;
}

.options-dropdown {
  /* position/top/left/width : posés en inline style par useFloatingDropdown (voir template) —
     téléporté dans <body>, ce dropdown n'est plus positionné relativement à son conteneur mais en
     coordonnées écran (position: fixed), pour échapper à l'overflow de tout ancêtre scrollable
     (ex: une modale de wizard). z-index au-dessus de BaseModal.vue (1000) : le dropdown peut
     s'ouvrir alors que le composant est affiché à l'intérieur d'une modale. */
  max-height: 220px;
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

.is-inline .options-dropdown {
  /* position/top/left/width : voir .options-dropdown, inline style (useFloatingDropdown) */
  max-height: 200px;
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
</style>
