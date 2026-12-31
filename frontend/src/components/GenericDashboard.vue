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
// remplit de ses tuiles. Ce composant ne connaît aucun métier : il demande au serveur les NOMBRES de
// lignes de ses étapes et points à traiter (services/tileData.ts, audit SEP-5 temps 2 — plus de
// ressource entière téléchargée pour la compter), lit les enregistrements des seules tuiles qui en
// ont besoin (anneau, statistiques : ressources virtuelles), calcule avec utils/tiles.ts l'état des
// étapes et les points à traiter, et dispose les tuiles : à gauche le serpentin des étapes puis les
// points à traiter, à droite les encarts.
import { computed, defineComponent, h, onBeforeUnmount, onMounted, reactive, ref, watch, type PropType } from 'vue';
import { useQueryClient } from '@tanstack/vue-query';
import BaseIcon from './BaseIcon.vue';
import { $gettext, $ngettext } from '../i18n';
import { loadScreens, screenById, screenUrl, type Screen } from '../services/screens';
import { cachedRecords, countQueryKey, countQueryOptions, loadAllRecords } from '../services/tileData';
import { useResourceSchema, useSchemaReady } from '../services/resourceSchema';
import { getAppHost } from '../modules/registry';
import { fetchGenericList } from '../services/api';
import type { DomainNode } from '../utils/domain';
import { formatDateTime } from '../utils/format';
import {
  countKey, sortCounters, stepDetail, stepState, tileCountRequests, tileRecordResources,
  type CountOf, type CounterResult, type StepState, type TileConfig,
} from '../utils/tiles';
import { tileComponent } from './tiles/registry';
import StepTrail from './tiles/StepTrail.vue';

const props = defineProps<{ tiles: TileConfig[] }>();

const queryClient = useQueryClient();
const resourceSchema = useResourceSchema();
const schemaReady = useSchemaReady();
// Enregistrements des ressources lues en entier (anneau, statistiques) et nombres de lignes (étapes,
// points à traiter, par `countKey`) ; un chargement en échec, par la même clé.
const records = reactive<Record<string, unknown[]>>({});
const counts = reactive<Record<string, number>>({});
const failed = reactive<Record<string, boolean>>({});
const screens = ref<Screen[]>([]);
const computedAt = ref<Date | null>(null);
const loading = ref(false);
const stepFilter = ref<string | null>(null);

// Hôte d'une tuile : le composant de son type, ou un message d'erreur nommé (type inconnu,
// ressource illisible) — une tuile en échec ne fait jamais tomber le panneau.
const TileHost = defineComponent({
  props: {
    tile: { type: Object as PropType<TileConfig>, required: true },
    records: { type: Array as PropType<readonly unknown[]>, default: () => [] },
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
        onOpen: (domain: DomainNode) => emit('open', domain),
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

function recordsOf(tile: TileConfig): unknown[] {
  return (tile.resourceKey && records[tile.resourceKey]) || [];
}

// Ce qu'une tuile attend : ses comptages (clés `countKey`) et ses ressources lues en entier.
function tileKeys(tile: TileConfig): { counts: string[]; resources: string[] } {
  return {
    counts: tileCountRequests(tile).map((request) => countKey(request.resource, request.domain)),
    resources: tileRecordResources(tile),
  };
}

function isReady(tile: TileConfig): boolean {
  const { counts: countKeys, resources } = tileKeys(tile);
  return countKeys.every((key) => key in counts || failed[key]) && resources.every((key) => key in records || failed[key]);
}

// En chargement tant qu'une donnée de la tuile manque : relue à l'ouverture (décision n° 19), une
// tuile garde la valeur du cache affichée jusqu'à la réponse.
function isLoading(tile: TileConfig): boolean {
  return !isReady(tile);
}

function tileError(tile: TileConfig): string {
  const { counts: countKeys, resources } = tileKeys(tile);
  return [...countKeys, ...resources].some((key) => failed[key]) ? $gettext('chargement impossible.') : '';
}

const countOf: CountOf = (resource, domain) => counts[countKey(resource, domain)];

// Points à traiter : un point encore en calcul est rangé à sa place dès le départ (son rang ne
// dépend que de sa gravité et de son étape, voir sortCounters), avec « … » et sans lien ; tant qu'il
// en reste un, les points à zéro restent affichés, grisés. Ainsi la liste ne bouge pas sous le
// pointeur pendant le chargement : elle ne se resserre qu'une fois, quand tout est arrivé.
const counterResults = computed<CounterResult[]>(() => counterTiles.value
  .filter((tile) => !tileError(tile))
  .map((tile) => (isReady(tile)
    ? { tile, count: countOf(tile.resourceKey, tile.domain) ?? 0 }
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
  step.id, isReady(step) ? stepState(step, countOf, counterResults.value) : 'todo',
])));
const stepDetails = computed<Record<string, string>>(() => Object.fromEntries(steps.value.map((step) => [
  step.id, isReady(step) ? stepDetail(step, countOf) : '',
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

async function open(tile: TileConfig, domain: DomainNode) {
  // Une seule ligne et une action déclarée (`singleRecordAction`, ex. « Décomposer le cours » sur
  // l'anomalie des cours composés partiels) : l'action s'ouvre directement sur cette ligne, au lieu
  // de la liste filtrée.
  if (tile.singleRecordAction && tile.resourceKey && countOf(tile.resourceKey, tile.domain) === 1) {
    try {
      const res = await fetchGenericList<{ id: number }>(tile.resourceKey, 0, 1, undefined, { domain: tile.domain ?? domain });
      const recordId = res.items?.[0]?.id;
      if (recordId != null) {
        await getAppHost().triggerAction({ resourceKey: tile.resourceKey, actionId: tile.singleRecordAction, recordId });
        return;
      }
    } catch (e) {
      console.error('Ouverture directe de l\'action impossible', e);
    }
  }
  const screen = tile.screen ? screenById(screens.value, tile.screen) : undefined;
  if (!screen) return;
  getAppHost().navigate(screenUrl(screen, { domain }));
}

// --- Chargement -----------------------------------------------------------------------------

// Une unité de chargement : un comptage (`count`) ou une ressource lue en entière (`records`).
// `showCached` : ce que le cache en garde, affiché aussitôt (tableau de bord revisité) ; `load` relit
// toujours le serveur (`staleTime` 0, décision n° 19).
interface LoadUnit { key: string; resource: string; showCached: () => void; load: (force: boolean) => Promise<void> }

function unitsOf(tiles: TileConfig[]): LoadUnit[] {
  const units = new Map<string, LoadUnit>();
  for (const tile of tiles) {
    for (const request of tileCountRequests(tile)) {
      const key = countKey(request.resource, request.domain);
      if (units.has(key)) continue;
      units.set(key, {
        key, resource: request.resource,
        showCached: () => {
          const cached = queryClient.getQueryData<number>(countQueryKey(request.resource, request.domain));
          if (cached !== undefined && !(key in counts)) counts[key] = cached;
        },
        load: async (force) => {
          const options = countQueryOptions(queryClient, resourceSchema, request.resource, request.domain);
          if (force) await queryClient.invalidateQueries({ queryKey: options.queryKey, exact: true });
          counts[key] = await queryClient.fetchQuery(options);
        },
      });
    }
    for (const resource of tileRecordResources(tile)) {
      if (units.has(resource)) continue;
      units.set(resource, {
        key: resource, resource,
        showCached: () => {
          const cached = cachedRecords(queryClient, resource);
          if (cached && !(resource in records)) records[resource] = cached;
        },
        load: async (force) => { records[resource] = await loadAllRecords(queryClient, resource, force); },
      });
    }
  }
  return [...units.values()];
}

async function loadUnit(unit: LoadUnit, force = false) {
  unit.showCached();
  try {
    await unit.load(force);
    delete failed[unit.key];
  } catch (error) {
    console.warn(`Tableau de bord : « ${unit.key} » illisible.`, error);
    failed[unit.key] = true;
    delete counts[unit.key];
    delete records[unit.key];
  }
}

const allUnits = computed(() => unitsOf(ordered.value));
const deferredKeys = computed(() => {
  const eager = new Set(unitsOf(ordered.value.filter((tile) => !tile.deferred)).map((unit) => unit.key));
  return new Set(allUnits.value.map((unit) => unit.key).filter((key) => !eager.has(key)));
});

async function loadAll(force = false) {
  loading.value = true;
  try {
    // Le schéma dit quelles ressources le serveur sait compter : sans lui, toutes seraient lues
    // entières.
    await schemaReady();
    // Toutes les tuiles d'abord avec ce que le cache garde (les différées comprises), puis relues.
    for (const unit of allUnits.value) unit.showCached();
    const deferred = deferredKeys.value;
    await Promise.all(allUnits.value.filter((unit) => !deferred.has(unit.key)).map((unit) => loadUnit(unit, force)));
    computedAt.value = new Date();
    // Les tuiles coûteuses (calcul côté serveur) se chargent après l'affichage des autres.
    await Promise.all(allUnits.value.filter((unit) => deferred.has(unit.key)).map((unit) => loadUnit(unit, force)));
    computedAt.value = new Date();
  } finally {
    loading.value = false;
  }
}

function refresh() {
  loadAll(true);
}

// Données modifiées ailleurs dans l'application : recharger ce qui lit la ressource concernée.
function onMutated(event: Event) {
  const resource = (event as CustomEvent).detail?.resource_name;
  if (!resource) return;
  for (const unit of allUnits.value) if (unit.resource === resource) loadUnit(unit, true);
}

onMounted(() => {
  loadScreens().then((list) => { screens.value = list; }).catch(() => { screens.value = []; });
  loadAll();
  window.addEventListener('resource:mutated', onMutated);
});
onBeforeUnmount(() => window.removeEventListener('resource:mutated', onMutated));
watch(() => allUnits.value.map((unit) => unit.key), (now, before) => {
  const added = allUnits.value.filter((unit) => !before.includes(unit.key));
  if (added.length) Promise.all(added.map((unit) => loadUnit(unit)));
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
