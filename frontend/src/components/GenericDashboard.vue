<template>
  <div class="generic-dashboard">
    <header class="dashboard-head">
      <span v-if="computedAt" class="dashboard-time">{{ $gettext('Calculé le %{date}', { date: formatDateTime(computedAt) }) }}</span>
      <button type="button" class="dashboard-refresh" :disabled="loading" @click="refresh">
        <BaseIcon name="refresh" class="refresh-icon" :class="{ spinning: loading }" />
        {{ $gettext('Actualiser') }}
      </button>
    </header>

    <div class="dashboard-columns" :class="{ single: !side.length || (!counters.length && !steps.length) }">
      <div v-if="steps.length || counters.length" class="dashboard-main">
        <!-- Serpentin d'avancement : toutes les tuiles `step`, au-dessus des points à traiter -->
        <nav v-if="steps.length" class="dashboard-card dashboard-steps" :aria-label="$gettext('Étapes')">
          <StepTrail :states="steps.map((step) => stepStates[step.id] as StepState)">
            <template #default="{ index }">
              <TileHost
                :tile="steps[index]"
                :records="recordsOf(steps[index])"
                :context="{ state: stepStates[steps[index].id], detail: stepDetails[steps[index].id], active: stepFilter === steps[index].id }"
                :error="tileError(steps[index])"
                @select="toggleStep"
              />
            </template>
          </StepTrail>
        </nav>

        <!-- Points à traiter : les tuiles `counter`, triées par gravité puis par étape -->
        <section v-if="counters.length" class="dashboard-card todo-card">
          <div class="card-head">
            <span class="card-title">{{ $gettext('Points à traiter') }}</span>
            <button v-if="stepFilter" type="button" class="card-link" @click="stepFilter = null">
              {{ $gettext('Tout afficher') }}
            </button>
          </div>
          <p v-if="stepFilter" class="todo-filter">{{ $gettext('Étape : %{step}', { step: stepTitle(stepFilter) }) }}</p>
          <template v-if="counters.length">
            <TileHost
              v-for="item in visibleCounters"
              :key="item.tile.id"
              :tile="item.tile"
              :records="recordsOf(item.tile)"
              :context="{ count: item.count, pending: item.pending, clickable: isClickable(item.tile) }"
              :error="tileError(item.tile)"
              @open="(domain: any[]) => open(item.tile, domain)"
            />
            <p v-for="tile in failedCounters" :key="tile.id" class="tile-error">
              {{ $gettext('« %{title} » : chargement impossible.', { title: tile.title || tile.id }) }}
            </p>
            <p v-if="!visibleCounters.some(isOpen) && !anyCounterPending && !failedCounters.length" class="todo-empty">{{ $gettext('Rien à traiter.') }}</p>
            <p v-if="hiddenByFilter > 0" class="todo-hidden">
              {{ $ngettext('+ %{count} point dans les autres étapes', '+ %{count} points dans les autres étapes', hiddenByFilter, { count: hiddenByFilter }) }}
            </p>
          </template>
        </section>
      </div>

      <!-- Encarts : toutes les autres tuiles (anneau, statistiques, types des modules) -->
      <div v-if="side.length" class="dashboard-side">
        <section v-for="tile in side" :key="tile.id" class="dashboard-card">
          <div v-if="isLoading(tile)" class="tile-loading">
            <span class="card-title">{{ tile.title }}</span>
            <span>{{ $gettext('Chargement en cours...') }}</span>
          </div>
          <TileHost
            v-else
            :tile="tile"
            :records="recordsOf(tile)"
            :context="{ clickable: isClickable(tile), compareRecords: tile.compare?.resourceKey ? records[tile.compare.resourceKey] || [] : [] }"
            :error="tileError(tile)"
            @open="(domain: any[]) => open(tile, domain)"
          />
        </section>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
// Tableau de bord générique (architecture.md § 28.Q) : un panneau du socle, placé dans n'importe
// quelle feuille par ui.json (`component: "GenericDashboard"`, `tiles: [...]`), que chaque module
// remplit de ses tuiles. Ce composant ne connaît aucun métier : il charge une fois chaque ressource
// lue par ses tuiles — par le même cache que les listes (genericCacheKey/fetchAllGenericItems, comme
// GenericPivot) —, calcule avec utils/tiles.ts l'état des étapes et les points à traiter, et dispose
// les tuiles : à gauche le serpentin des étapes puis les points à traiter, à droite les encarts.
import { computed, defineComponent, h, onBeforeUnmount, onMounted, reactive, ref, watch, type PropType } from 'vue';
import { useQueryClient } from '@tanstack/vue-query';
import BaseIcon from './BaseIcon.vue';
import { $gettext, $ngettext } from '../i18n';
import { fetchAllGenericItems } from '../services/api';
import { loadScreens, screenById, screenUrl, type Screen } from '../services/screens';
import { genericCacheKey } from '../composables/useGenericCache';
import { getAppHost } from '../modules/registry';
import { formatDateTime } from '../utils/format';
import { countMatching, sortCounters, stepDetail, stepState, tileResources, type CounterResult, type StepState, type TileConfig } from '../utils/tiles';
import { tileComponent } from './tiles/registry';
import StepTrail from './tiles/StepTrail.vue';

const props = defineProps<{ tiles: TileConfig[] }>();

const queryClient = useQueryClient();
const records = reactive<Record<string, any[]>>({});
const failed = reactive<Record<string, boolean>>({});
const pending = reactive<Record<string, boolean>>({});
const screens = ref<Screen[]>([]);
const computedAt = ref<Date | null>(null);
const loading = ref(false);
const stepFilter = ref<string | null>(null);

// Hôte d'une tuile : le composant de son type, ou un message d'erreur nommé (type inconnu,
// ressource illisible) — une tuile en échec ne fait jamais tomber le panneau.
const TileHost = defineComponent({
  props: {
    tile: { type: Object as PropType<TileConfig>, required: true },
    records: { type: Array as PropType<any[]>, default: () => [] },
    context: { type: Object, default: () => ({}) },
    error: { type: String, default: '' },
  },
  emits: ['open', 'select'],
  setup(hostProps, { emit }) {
    return () => {
      const component = tileComponent(hostProps.tile.type);
      if (hostProps.error || !component) {
        const message = hostProps.error || $gettext('Type de tuile inconnu : %{type}', { type: hostProps.tile.type });
        return h('p', { class: 'tile-error' }, `${hostProps.tile.title || hostProps.tile.id} — ${message}`);
      }
      return h(component, {
        tile: hostProps.tile,
        records: hostProps.records,
        context: hostProps.context,
        onOpen: (domain: any[]) => emit('open', domain),
        onSelect: (id: string) => emit('select', id),
      });
    };
  },
});

// Tuiles déjà rangées par `sequence` à l'assemblage des ui.json (core/modules/ui.py::UiAssembler.order),
// comme les menus : l'ordre reçu est l'ordre d'affichage.
const ordered = computed(() => props.tiles || []);
const steps = computed(() => ordered.value.filter((tile) => tile.type === 'step'));
const counterTiles = computed(() => ordered.value.filter((tile) => tile.type === 'counter'));
const side = computed(() => ordered.value.filter((tile) => tile.type !== 'step' && tile.type !== 'counter'));
const counters = counterTiles;

function recordsOf(tile: TileConfig): any[] {
  return (tile.resourceKey && records[tile.resourceKey]) || [];
}

function isReady(tile: TileConfig): boolean {
  return tileResources(tile).every((key) => key in records || failed[key]);
}

function isLoading(tile: TileConfig): boolean {
  return !isReady(tile) || tileResources(tile).some((key) => pending[key]);
}

function tileError(tile: TileConfig): string {
  return tileResources(tile).some((key) => failed[key]) ? $gettext('chargement impossible.') : '';
}

// Points à traiter : un point encore en calcul est rangé à sa place dès le départ (son rang ne
// dépend que de sa gravité et de son étape, voir sortCounters), avec « … » et sans lien ; tant qu'il
// en reste un, les points à zéro restent affichés, grisés. Ainsi la liste ne bouge pas sous le
// pointeur pendant le chargement : elle ne se resserre qu'une fois, quand tout est arrivé.
const counterResults = computed<CounterResult[]>(() => counterTiles.value
  .filter((tile) => !tileError(tile))
  .map((tile) => (isReady(tile)
    ? { tile, count: countMatching(recordsOf(tile), tile.domain) }
    : { tile, count: 0, pending: true })));
const anyCounterPending = computed(() => counterResults.value.some((item) => item.pending));
const failedCounters = computed(() => counterTiles.value.filter((tile) => tileError(tile)));
const sortedCounters = computed(() => sortCounters(counterResults.value, steps.value.map((step) => step.id), { keepZero: anyCounterPending.value }));
const visibleCounters = computed(() => sortedCounters.value.filter((item) => !stepFilter.value || item.tile.step === stepFilter.value));
function isOpen(item: CounterResult): boolean {
  return !item.pending && item.count > 0;
}
const hiddenByFilter = computed(() => sortedCounters.value.filter(isOpen).length - visibleCounters.value.filter(isOpen).length);

const stepStates = computed<Record<string, string>>(() => Object.fromEntries(steps.value.map((step) => [
  step.id, isReady(step) ? stepState(step, recordsOf(step), counterResults.value) : 'todo',
])));
const stepDetails = computed<Record<string, string>>(() => Object.fromEntries(steps.value.map((step) => [
  step.id, isReady(step) ? stepDetail(step, recordsOf(step)) : '',
])));

function stepTitle(id: string): string {
  return steps.value.find((step) => step.id === id)?.title || id;
}

function toggleStep(id: string) {
  stepFilter.value = stepFilter.value === id ? null : id;
}

function isClickable(tile: TileConfig): boolean {
  return !!tile.screen && !!screenById(screens.value, tile.screen);
}

function open(tile: TileConfig, domain: any[]) {
  const screen = tile.screen ? screenById(screens.value, tile.screen) : undefined;
  if (!screen) return;
  getAppHost().navigate(screenUrl(screen, { domain }));
}

// --- Chargement -----------------------------------------------------------------------------

const allResources = computed(() => [...new Set(ordered.value.flatMap(tileResources))]);
const deferredResources = computed(() => {
  const eager = new Set(ordered.value.filter((tile) => !tile.deferred).flatMap(tileResources));
  return allResources.value.filter((key) => !eager.has(key));
});

async function loadResource(key: string, force = false) {
  pending[key] = true;
  try {
    if (force) await queryClient.invalidateQueries({ queryKey: genericCacheKey(key) });
    const result = await queryClient.fetchQuery({ queryKey: genericCacheKey(key), queryFn: ({ signal }) => fetchAllGenericItems(key, undefined, undefined, { signal }) });
    records[key] = result?.items || [];
    delete failed[key];
  } catch (error) {
    console.warn(`Tableau de bord : ressource « ${key} » illisible.`, error);
    failed[key] = true;
    delete records[key];
  } finally {
    pending[key] = false;
  }
}

async function loadAll(force = false) {
  loading.value = true;
  try {
    const deferred = new Set(deferredResources.value);
    await Promise.all(allResources.value.filter((key) => !deferred.has(key)).map((key) => loadResource(key, force)));
    computedAt.value = new Date();
    // Les tuiles coûteuses (calcul côté serveur) se chargent après l'affichage des autres.
    await Promise.all([...deferred].map((key) => loadResource(key, force)));
    computedAt.value = new Date();
  } finally {
    loading.value = false;
  }
}

function refresh() {
  loadAll(true);
}

// Données modifiées ailleurs dans l'application : recharger la ressource concernée.
function onMutated(event: Event) {
  const resource = (event as CustomEvent).detail?.resource_name;
  if (resource && allResources.value.includes(resource)) loadResource(resource, true);
}

onMounted(() => {
  loadScreens().then((list) => { screens.value = list; }).catch(() => { screens.value = []; });
  loadAll();
  window.addEventListener('resource:mutated', onMutated);
});
onBeforeUnmount(() => window.removeEventListener('resource:mutated', onMutated));
watch(allResources, (now, before) => {
  const added = now.filter((key) => !before.includes(key));
  if (added.length) Promise.all(added.map((key) => loadResource(key)));
});
</script>

<style scoped>
.generic-dashboard {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-lg);
  padding: var(--spacing-md) var(--spacing-lg) var(--spacing-lg);
  height: 100%;
  overflow: auto;
  box-sizing: border-box;
}
.dashboard-head { display: flex; align-items: center; justify-content: flex-end; gap: var(--spacing-md); font-size: var(--text-sm); color: var(--color-text-muted); }
.dashboard-refresh {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 4px 10px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  color: var(--color-text-secondary);
  font: inherit;
  cursor: pointer;
}
.dashboard-refresh:hover:not(:disabled) { border-color: var(--color-border-strong); }
.refresh-icon { width: 14px; height: 14px; stroke: currentColor; }
.refresh-icon.spinning { animation: dashboard-spin 0.9s linear infinite; }
@keyframes dashboard-spin { to { transform: rotate(360deg); } }
.dashboard-steps { padding-top: var(--spacing-lg); }
.dashboard-columns { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); gap: var(--spacing-lg); align-items: start; }
.dashboard-main { display: flex; flex-direction: column; gap: var(--spacing-lg); min-width: 0; }
.dashboard-columns.single { grid-template-columns: minmax(0, 1fr); }
.dashboard-side { display: flex; flex-direction: column; gap: var(--spacing-lg); }
.dashboard-card {
  background: var(--color-surface);
  border: 1px solid var(--color-card-border);
  border-radius: var(--radius-container);
  box-shadow: var(--shadow-card);
  padding: var(--spacing-lg);
}
.card-head { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: var(--spacing-sm); }
.card-title { font-size: var(--text-lg); font-weight: 700; color: var(--color-text); }
.card-link { border: none; background: transparent; color: var(--color-accent); font: inherit; font-size: var(--text-sm); cursor: pointer; }
.todo-filter, .todo-hidden, .todo-empty { margin: var(--spacing-xs) 0; font-size: var(--text-sm); color: var(--color-text-muted); }
.todo-empty { padding: var(--spacing-md) 0; color: var(--color-success); font-size: var(--text-lg); }
.tile-loading { display: flex; flex-direction: column; gap: 4px; font-size: var(--text-md); color: var(--color-text-muted); }
:deep(.tile-error) { margin: var(--spacing-xs) 0; font-size: var(--text-sm); color: var(--color-danger); }
@media (max-width: 900px) {
  .dashboard-columns { grid-template-columns: minmax(0, 1fr); }
}
</style>
