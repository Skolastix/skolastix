<template>
  <!-- Sélecteur d'un type de ressource dans la barre de filtres de la grille (spec.md, « Filtres
       Cumulatifs » § 5 ; architecture.md § 15.AL) : un bouton qui résume la sélection, un menu avec
       recherche au fil de la saisie, sélection épinglée, « Seulement », compteur de cours à placer,
       et des flèches pour passer à la ressource voisine quand une seule est choisie. -->
  <div class="rfp" ref="wrapperRef">
    <span class="rfp-label" :id="`${uid}-label`">
      <BaseIcon v-if="icon" :name="icon" />
      {{ label }}
    </span>
    <div class="rfp-control" :class="{ 'has-stepper': showStepper }">
      <button
        v-if="showStepper"
        type="button"
        class="rfp-step rfp-step-prev"
        :disabled="stepIndex <= 0"
        :aria-label="$gettext('%{label} : précédent', { label })"
        :title="$gettext('Précédent (Alt + ←)')"
        @click="step(-1)"
      ><BaseIcon name="chevron-left" /></button>
      <button
        ref="triggerRef"
        type="button"
        class="rfp-trigger select-custom"
        :class="{ 'is-open': isOpen }"
        aria-haspopup="listbox"
        :aria-expanded="isOpen ? 'true' : 'false'"
        :aria-labelledby="`${uid}-label ${uid}-value`"
        @click="toggle"
        @keydown.alt.left.prevent="step(-1)"
        @keydown.alt.right.prevent="step(1)"
        @keydown.down.prevent="open"
      >
        <span :id="`${uid}-value`" class="rfp-value">{{ summary }}</span>
        <BaseIcon name="chevron-down" />
      </button>
      <button
        v-if="showStepper"
        type="button"
        class="rfp-step rfp-step-next"
        :disabled="stepIndex >= options.length - 1"
        :aria-label="$gettext('%{label} : suivant', { label })"
        :title="$gettext('Suivant (Alt + →)')"
        @click="step(1)"
      ><BaseIcon name="chevron-right" /></button>
    </div>

    <Teleport to="body">
      <div v-if="isOpen" ref="popoverRef" class="rfp-popover" :style="dropdownStyle" @keydown.esc.stop.prevent="closeAndFocus">
        <div class="rfp-head">
          <div class="rfp-search">
            <BaseIcon name="search" />
            <input
              ref="inputRef"
              v-model="query"
              type="text"
              role="combobox"
              aria-autocomplete="list"
              :aria-expanded="'true'"
              :aria-controls="`${uid}-list`"
              :aria-activedescendant="activeIndex >= 0 ? `${uid}-opt-${activeIndex}` : undefined"
              :aria-label="$gettext('Rechercher : %{label}', { label })"
              :placeholder="searchPlaceholder || $gettext('Rechercher…')"
              @keydown.down.prevent="move(1)"
              @keydown.up.prevent="move(-1)"
              @keydown.enter.prevent="onEnter"
              @keydown.space="onSpace"
            />
            <span class="rfp-count">{{ $gettext('%{shown} sur %{total}', { shown: matching.length, total: options.length }) }}</span>
          </div>
          <div class="rfp-actions">
            <button type="button" class="rfp-link" :disabled="matching.length === 0" @click="checkMatching">
              {{ query ? $ngettext('Cocher le résultat', 'Cocher les %{count} résultats', matching.length, { count: matching.length }) : $gettext('Tout cocher') }}
            </button>
            <button type="button" class="rfp-link" :disabled="modelValue.length === 0" @click="emit('update:modelValue', [])">{{ $gettext('Tout décocher') }}</button>
          </div>
        </div>

        <div :id="`${uid}-list`" class="rfp-list" role="listbox" aria-multiselectable="true" :aria-labelledby="`${uid}-label`">
          <template v-for="(row, index) in rows" :key="row.kind + '-' + (row.option?.id ?? index)">
            <div v-if="row.kind === 'header'" class="rfp-group" role="presentation">{{ row.title }}</div>
            <div
              v-else
              :id="`${uid}-opt-${row.navIndex}`"
              class="rfp-option"
              :class="{ 'is-active': row.navIndex === activeIndex }"
              role="option"
              :aria-selected="isSelected(row.option!.id) ? 'true' : 'false'"
              @mousemove="activeIndex = row.navIndex!"
              @mousedown.prevent
              @click="toggleOption(row.option!.id)"
            >
              <span class="rfp-check" :class="{ 'is-on': isSelected(row.option!.id) }" aria-hidden="true">
                <BaseIcon v-if="isSelected(row.option!.id)" name="check" />
              </span>
              <span class="rfp-name">
                <template v-for="(part, i) in highlight(row.option!.label)" :key="i"><mark v-if="part.hit">{{ part.text }}</mark><template v-else>{{ part.text }}</template></template>
              </span>
              <button
                type="button"
                class="rfp-only"
                tabindex="-1"
                @mousedown.prevent
                @click.stop="only(row.option!.id)"
              >{{ $gettext('Seulement') }}</button>
              <span v-if="pendingCount(row.option!.id) > 0" class="rfp-pending">
                {{ $ngettext('%{count} à placer', '%{count} à placer', pendingCount(row.option!.id), { count: pendingCount(row.option!.id) }) }}
              </span>
            </div>
          </template>
          <div v-if="rows.length === 0" class="rfp-empty">{{ $gettext('Aucune ressource') }}</div>
        </div>

        <div class="rfp-foot" aria-hidden="true">
          <span><kbd>↑</kbd> <kbd>↓</kbd> {{ $gettext('parcourir') }}</span>
          <span><kbd>{{ $gettext('Espace') }}</kbd> {{ $gettext('cocher') }}</span>
          <span><kbd>{{ $gettext('Entrée') }}</kbd> {{ $gettext('seulement') }}</span>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, useId, watch } from 'vue';
import BaseIcon from '../../../components/BaseIcon.vue';
import { useFloatingDropdown } from '../../../composables/useFloatingDropdown';
import { normalizeForSearch } from '../../../utils/searchText';
import { $gettext, $ngettext } from '../../../i18n';

interface ResourceOption {
  id: number;
  label: string;
  /** Groupe dans le menu (classe d'un élève) : les options non cochées sont rangées par groupe. */
  group?: string;
}

const props = withDefaults(defineProps<{
  label: string;
  icon?: string;
  options: ResourceOption[];
  modelValue: number[];
  /** Résumé d'une sélection vide (« Tous », « Toutes »). */
  allLabel?: string;
  searchPlaceholder?: string;
  /** Nombre de cours à placer par ressource (affiché en orange quand il en reste). */
  pendingCounts?: Record<number, number>;
}>(), {
  icon: undefined,
  allLabel: undefined,
  searchPlaceholder: undefined,
  pendingCounts: () => ({}),
});

const emit = defineEmits<{
  (e: 'update:modelValue', value: number[]): void;
}>();

const uid = `rfp-${useId()}`;
const isOpen = ref(false);
const query = ref('');
const activeIndex = ref(-1);
const wrapperRef = ref<HTMLElement | null>(null);
const triggerRef = ref<HTMLButtonElement | null>(null);
const popoverRef = ref<HTMLElement | null>(null);
const inputRef = ref<HTMLInputElement | null>(null);
const { dropdownStyle } = useFloatingDropdown(triggerRef, popoverRef, isOpen, { matchAnchorWidth: false, fitViewportHeight: true });

const selectedSet = computed(() => new Set(props.modelValue));
const isSelected = (id: number) => selectedSet.value.has(id);
const pendingCount = (id: number) => props.pendingCounts[id] || 0;

const summary = computed(() => {
  if (props.modelValue.length === 0) return props.allLabel || $gettext('Tous');
  if (props.modelValue.length === 1) {
    return props.options.find(o => o.id === props.modelValue[0])?.label || $gettext('1 sélectionné');
  }
  return $ngettext('%{count} sélectionnés', '%{count} sélectionnés', props.modelValue.length, { count: props.modelValue.length });
});

// Recherche : casse et accents ignorés (« therese » trouve « Thérèse »).
const matching = computed(() => {
  const q = normalizeForSearch(query.value);
  return q ? props.options.filter(o => normalizeForSearch(o.label).includes(q) || (o.group && normalizeForSearch(o.group).includes(q))) : props.options;
});

// Lignes du menu : la sélection épinglée en tête, puis les résultats non cochés. `navIndex` numérote
// les options dans l'ordre de parcours au clavier.
type Row = { kind: 'header'; title: string; option?: undefined; navIndex?: undefined } | { kind: 'option'; option: ResourceOption; navIndex: number; title?: undefined };
const rows = computed<Row[]>(() => {
  const pinned = props.options.filter(o => isSelected(o.id));
  const rest = matching.value.filter(o => !isSelected(o.id));
  const out: Row[] = [];
  let nav = 0;
  if (pinned.length) {
    out.push({ kind: 'header', title: $gettext('Sélection') });
    for (const option of pinned) out.push({ kind: 'option', option, navIndex: nav++ });
  }
  if (rest.length) {
    if (rest.some(o => o.group)) {
      let group: string | undefined;
      for (const option of rest) {
        if (option.group !== group) { group = option.group; out.push({ kind: 'header', title: group || '' }); }
        out.push({ kind: 'option', option, navIndex: nav++ });
      }
    } else {
      if (pinned.length) out.push({ kind: 'header', title: query.value ? $gettext('Résultats') : $gettext('Autres') });
      for (const option of rest) out.push({ kind: 'option', option, navIndex: nav++ });
    }
  }
  return out;
});
const navOptions = computed(() => rows.value.filter((r): r is Extract<Row, { kind: 'option' }> => r.kind === 'option').map(r => r.option));

watch(query, () => {
  activeIndex.value = navOptions.value.length ? 0 : -1;
});

// Surlignage de la correspondance (comparaison simple, sans accents ignorés : elle sert seulement
// à l'œil ; une correspondance accentuée reste trouvée, juste pas soulignée).
function highlight(text: string): { text: string; hit: boolean }[] {
  const q = query.value.trim();
  if (!q) return [{ text, hit: false }];
  const i = text.toLowerCase().indexOf(q.toLowerCase());
  if (i < 0) return [{ text, hit: false }];
  return [
    { text: text.slice(0, i), hit: false },
    { text: text.slice(i, i + q.length), hit: true },
    { text: text.slice(i + q.length), hit: false },
  ].filter(p => p.text);
}

function open() {
  if (isOpen.value) return;
  isOpen.value = true;
  query.value = '';
  activeIndex.value = navOptions.value.length ? 0 : -1;
  nextTick(() => inputRef.value?.focus());
}

function toggle() {
  if (isOpen.value) isOpen.value = false;
  else open();
}

function closeAndFocus() {
  isOpen.value = false;
  triggerRef.value?.focus();
}

function toggleOption(id: number) {
  emit('update:modelValue', isSelected(id) ? props.modelValue.filter(x => x !== id) : [...props.modelValue, id]);
}

function only(id: number) {
  emit('update:modelValue', [id]);
  closeAndFocus();
}

function checkMatching() {
  const ids = new Set(props.modelValue);
  for (const o of matching.value) ids.add(o.id);
  emit('update:modelValue', props.options.filter(o => ids.has(o.id)).map(o => o.id));
}

function move(delta: number) {
  const n = navOptions.value.length;
  if (!n) return;
  activeIndex.value = (activeIndex.value + delta + n) % n;
  nextTick(() => document.getElementById(`${uid}-opt-${activeIndex.value}`)?.scrollIntoView({ block: 'nearest' }));
}

function onEnter() {
  const option = navOptions.value[activeIndex.value];
  if (option) only(option.id);
}

// Espace coche l'option active quand la recherche est vide ; pendant une saisie, elle reste une
// espace (un nom peut en contenir).
function onSpace(event: KeyboardEvent) {
  const option = navOptions.value[activeIndex.value];
  if (!option || query.value.length > 0) return;
  event.preventDefault();
  toggleOption(option.id);
}

// --- Flèches ◀ ▶ : une seule ressource choisie, on passe à sa voisine dans la liste.
const showStepper = computed(() => props.modelValue.length === 1 && props.options.length > 1);
const stepIndex = computed(() => props.options.findIndex(o => o.id === props.modelValue[0]));
function step(delta: number) {
  if (!showStepper.value) return;
  const next = props.options[stepIndex.value + delta];
  if (next) emit('update:modelValue', [next.id]);
}

// Menu téléporté hors du wrapper : un clic dedans reste « dedans » (patron de
// GenericListFilterPicker.vue).
function onDocumentMousedown(event: MouseEvent) {
  const target = event.target as Node;
  if (wrapperRef.value?.contains(target) || popoverRef.value?.contains(target)) return;
  isOpen.value = false;
}
onMounted(() => document.addEventListener('mousedown', onDocumentMousedown));
onUnmounted(() => document.removeEventListener('mousedown', onDocumentMousedown));
</script>

<style scoped>
.rfp {
  display: flex;
  align-items: center;
  gap: 6px;
}

.rfp-label {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-secondary);
  white-space: nowrap;
  --icon-size: 15px;
}

.rfp-control {
  display: inline-flex;
  align-items: stretch;
}

.rfp-trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-width: 130px;
  max-width: 190px;
  text-align: left;
  cursor: pointer;
  --icon-size: 14px;
}

.rfp-trigger.is-open {
  border-color: var(--color-accent);
}

.rfp-value {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.has-stepper .rfp-trigger {
  border-radius: 0;
  min-width: 100px;
}

.rfp-step {
  width: 26px;
  display: inline-grid;
  place-items: center;
  border: 1px solid var(--color-border-control);
  background: var(--color-surface);
  color: var(--color-text-secondary);
  cursor: pointer;
  padding: 0;
  --icon-size: 14px;
}

.rfp-step:hover:not(:disabled) {
  background: var(--color-hover);
}

.rfp-step:disabled {
  color: var(--color-text-disabled);
  cursor: default;
}

.rfp-step-prev {
  border-radius: var(--radius-control) 0 0 var(--radius-control);
  border-right: 0;
}

.rfp-step-next {
  border-radius: 0 var(--radius-control) var(--radius-control) 0;
  border-left: 0;
}

.rfp-popover {
  z-index: 5100;
  width: 320px;
  display: flex;
  flex-direction: column;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  box-shadow: var(--shadow-lg);
  font-size: var(--text-sm);
}

.rfp-head {
  padding: 8px;
  border-bottom: 1px solid var(--color-border);
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.rfp-search {
  display: flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 8px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  --icon-size: 14px;
}

.rfp-search:focus-within {
  border-color: var(--color-accent);
  outline: 2px solid var(--color-accent);
  outline-offset: 1px;
}

.rfp-search input {
  flex: 1;
  min-width: 0;
  border: 0;
  outline: 0;
  background: transparent;
  font: inherit;
  color: var(--color-text);
}

.rfp-count {
  font-size: var(--text-xs);
  white-space: nowrap;
}

.rfp-actions {
  display: flex;
  justify-content: space-between;
}

.rfp-link {
  border: 0;
  background: none;
  padding: 0;
  font: inherit;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-accent);
  cursor: pointer;
}

.rfp-link:disabled {
  color: var(--color-text-disabled);
  cursor: default;
}

.rfp-list {
  min-height: 0;
  overflow-y: auto;
  padding: 2px 0 4px;
}

.rfp-group {
  padding: 7px 10px 2px;
  font-size: 10.5px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--color-text-muted);
}

.rfp-option {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 10px;
  cursor: pointer;
}

.rfp-option.is-active {
  background: var(--color-hover);
}

.rfp-check {
  width: 15px;
  height: 15px;
  flex: none;
  display: inline-grid;
  place-items: center;
  border: 1.5px solid var(--color-border-strong);
  border-radius: 3px;
  background: var(--color-surface);
  --icon-size: 11px;
}

.rfp-check.is-on {
  background: var(--color-accent);
  border-color: var(--color-accent);
  color: #fff;
}

.rfp-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rfp-name mark {
  background: transparent;
  color: inherit;
  font-weight: 700;
  text-decoration: underline;
  text-decoration-color: var(--color-accent);
  text-underline-offset: 2px;
}

.rfp-only {
  display: none;
  border: 0;
  background: none;
  padding: 0;
  font: inherit;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-accent);
  cursor: pointer;
}

.rfp-option.is-active .rfp-only {
  display: inline;
}

.rfp-option.is-active .rfp-pending {
  display: none;
}

.rfp-pending {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-warning);
  white-space: nowrap;
}

.rfp-empty {
  padding: 12px;
  text-align: center;
  color: var(--color-text-muted);
}

.rfp-foot {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  padding: 6px 10px;
  border-top: 1px solid var(--color-border);
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.rfp-foot kbd {
  display: inline-block;
  font: 600 10px/1 ui-monospace, monospace;
  padding: 2px 4px;
  border: 1px solid var(--color-border-strong);
  border-bottom-width: 2px;
  border-radius: 3px;
  background: var(--color-surface);
}
</style>
