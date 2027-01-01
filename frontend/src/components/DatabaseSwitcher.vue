<!--
  Sélecteur de base, en tête du menu latéral (specs/spec.md, « Choisir sa base ») : il dit où l'on
  travaille — établissement, année scolaire, nom de la base — et permet d'ouvrir une autre base où
  l'on a un compte. Menu replié : la pastille seule ; téléphone : en tête du tiroir.

  Pastille : initiales du premier établissement. Bases regroupées par établissement, recherche
  au-delà de 7 bases. Compte local : une seule base, et le menu dit pourquoi (son mot de passe ne
  vaut que pour elle, voir instance_session.py::InstanceSession.db_slug).

  Changer de base : passe par la garde des modifications non enregistrées, puis recharge
  l'application sur le même écran, sans la fiche ouverte (les identifiants diffèrent d'une base à
  l'autre). La conversation de l'assistant est propre à chaque base (llm_base), rien à effacer.
-->
<template>
  <PopoverMenu
    :key="collapsed ? 'rail' : 'full'"
    :label="triggerLabel"
    :trigger-class="['database-switcher-trigger', { collapsed }]"
    panel-class="database-switcher-panel"
    :placement="collapsed ? 'right-start' : 'bottom-start'"
    :initial-focus="showSearch ? '.database-switcher-search input' : undefined"
    @open="onOpen"
  >
    <template #trigger>
      <span class="database-switcher-badge" aria-hidden="true">{{ current ? databaseInitials(current) : '…' }}</span>
      <span v-if="!collapsed" class="database-switcher-text" aria-hidden="true">
        <span class="database-switcher-school">{{ current ? schoolsLabel(current) : currentSlug }}</span>
        <span v-if="current?.school_year" class="database-switcher-detail">{{ schoolYearLabel(current.school_year) }}</span>
        <span v-if="current && (current.label || current.schools.length)" class="database-switcher-detail">{{ current.label || current.slug }}</span>
      </span>
      <BaseIcon v-if="!collapsed" name="chevrons-up-down" class="database-switcher-chevron" />
    </template>

    <template #default="{ close }">
      <div v-if="loadError" class="popover-menu-note"><BaseIcon name="alert-triangle" /><span>{{ loadError }}</span></div>
      <template v-else>
        <div v-if="showSearch" class="database-switcher-search">
          <BaseIcon name="search" />
          <input
            v-model="query"
            type="search"
            :aria-label="$gettext('Rechercher une base')"
            :placeholder="$gettext('Rechercher un établissement, une année…')"
            @keydown.down.prevent="focusFirstEntry"
          />
        </div>

        <div v-for="group in groups" :key="group.key" role="group" :aria-label="group.label || $gettext('Autres bases')">
          <div v-if="group.label" class="database-switcher-group" role="presentation">
            {{ group.label }}<span v-if="group.codes" class="database-switcher-codes">{{ group.codes }}</span>
          </div>
          <button
            v-for="database in group.databases"
            :key="database.slug"
            type="button"
            role="menuitemradio"
            tabindex="-1"
            class="popover-menu-item database-switcher-entry"
            :class="{ current: database.slug === currentSlug }"
            :aria-checked="database.slug === currentSlug ? 'true' : 'false'"
            @click="switchTo(database.slug, close)"
          >
            <span class="database-switcher-badge small" aria-hidden="true">{{ databaseInitials(database) }}</span>
            <span class="popover-menu-item-text">
              <span>{{ databaseDetail(database) || database.slug }}</span>
              <small v-if="database.slug === currentSlug">{{ $gettext('Ouverte') }}</small>
              <small v-else-if="!group.label">{{ database.slug }}</small>
            </span>
            <span v-if="database.slug === currentSlug" class="popover-menu-item-end"><BaseIcon name="check" /></span>
          </button>
        </div>
        <div v-if="showSearch && groups.length === 0" class="popover-menu-note">{{ $gettext('Aucune base ne correspond.') }}</div>

        <div class="popover-menu-separator" role="separator"></div>
        <div v-if="localIdentity" class="popover-menu-note">
          <BaseIcon name="info" />
          <span>{{ $gettext('Votre mot de passe ne vaut que pour cette base. Pour en ouvrir une autre, déconnectez-vous et connectez-vous avec le compte de cette base.') }}</span>
        </div>
        <a v-else role="menuitem" tabindex="-1" class="popover-menu-item" :href="allDatabasesHref">
          <BaseIcon name="database" /><span class="popover-menu-item-text">{{ $gettext('Toutes mes bases…') }}</span>
        </a>
      </template>
    </template>
  </PopoverMenu>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import PopoverMenu from './PopoverMenu.vue';
import BaseIcon from './BaseIcon.vue';
import { $gettext } from '../i18n';
import { confirmLeave } from '../composables/useUnsavedChanges';
import { getSelectedDatabase, setSelectedDatabase } from '../services/dbSession';
import { currentQueryClient } from '../composables/currentQueryClient';
import { invalidateGenericActions } from '../services/genericActions';
import {
  databaseDetail, databaseInitials, fetchMyDatabases, groupDatabases, matchesDatabase, schoolsLabel, schoolYearLabel,
  type DatabaseSummary,
} from '../services/databases';

defineProps<{ collapsed?: boolean }>();
const emit = defineEmits<{ (e: 'loaded', current: DatabaseSummary | null): void }>();

const SEARCH_THRESHOLD = 7;

const currentSlug = getSelectedDatabase();
const databases = ref<DatabaseSummary[]>([]);
const localIdentity = ref(false);
const loadError = ref('');
const query = ref('');

const current = computed<DatabaseSummary | null>(() => databases.value.find((d) => d.slug === currentSlug)
  ?? (currentSlug ? { slug: currentSlug, label: null, schools: [], school_year: null } : null));

const showSearch = computed(() => databases.value.length > SEARCH_THRESHOLD);
const groups = computed(() => groupDatabases(databases.value.filter((d) => matchesDatabase(d, query.value))));

const triggerLabel = computed(() => {
  const where = current.value ? [schoolsLabel(current.value), databaseDetail(current.value)].filter(Boolean).join(', ') : '';
  return where ? $gettext('Base ouverte : %{name}. Changer de base', { name: where }) : $gettext('Changer de base');
});

const allDatabasesHref = computed(() => `/select-database?all=1&next=${encodeURIComponent(window.location.pathname)}`);

async function load() {
  try {
    const result = await fetchMyDatabases();
    databases.value = result.databases;
    localIdentity.value = result.localIdentity;
    loadError.value = '';
  } catch {
    loadError.value = $gettext('Liste des bases indisponible pour le moment.');
  }
  emit('loaded', current.value);
}

function onOpen() {
  query.value = '';
}

function focusFirstEntry(event: KeyboardEvent) {
  const panel = (event.target as HTMLElement).closest('.database-switcher-panel');
  panel?.querySelector<HTMLElement>('.database-switcher-entry')?.focus({ preventScroll: true });
}

const queryClient = currentQueryClient();

async function switchTo(slug: string, close: (restoreFocus?: boolean) => void) {
  close(true);
  if (slug === currentSlug) return;
  if (!(await confirmLeave())) return;
  setSelectedDatabase(slug);
  // Les actions des modèles dépendent de la base (modules activés) : relues après le changement, même
  // si le rechargement de la page qui suit vide aujourd'hui tous les caches (services/genericActions.ts).
  void invalidateGenericActions(queryClient);
  // Même écran (le chemin de l'adresse désigne l'entrée du menu), sans la fiche ouverte.
  window.location.href = window.location.pathname;
}

onMounted(load);

defineExpose({ current, reload: load });
</script>

<style>
/* Non scopé : le bouton et le panneau sont rendus par PopoverMenu (panneau téléporté). */
.database-switcher-trigger {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  min-height: var(--target-min);
  padding: 6px 8px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  background: var(--color-surface);
  color: var(--color-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.database-switcher-trigger:hover, .database-switcher-trigger[aria-expanded="true"] { background: var(--color-hover); }
.database-switcher-trigger[aria-expanded="true"] { border-color: var(--color-accent-border); }
.database-switcher-trigger.collapsed { width: auto; padding: 4px; border-color: transparent; justify-content: center; }
.database-switcher-text { display: flex; flex-direction: column; min-width: 0; flex: 1; line-height: 1.25; }
.database-switcher-school { font-weight: 600; font-size: var(--text-sm); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.database-switcher-detail { color: var(--color-text-muted); font-size: var(--text-xs); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.database-switcher-chevron { --icon-size: 14px; color: var(--color-text-muted); flex-shrink: 0; }
.database-switcher-badge {
  display: inline-grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 7px;
  background: var(--color-accent);
  color: var(--color-text-on-accent);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
  flex-shrink: 0;
}
.database-switcher-badge.small { width: 22px; height: 22px; border-radius: 6px; font-size: 9.5px; }

.database-switcher-panel { width: 360px; }
@media (max-width: 639px) { .database-switcher-panel { width: auto; } }
.database-switcher-search {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 2px 2px 6px;
  padding: 0 9px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  --icon-size: 14px;
}
.database-switcher-search:focus-within { border-color: var(--color-accent); }
.database-switcher-search input {
  flex: 1;
  min-width: 0;
  min-height: max(32px, var(--target-min));
  border: none;
  outline: none;
  background: transparent;
  color: var(--color-text);
  font: inherit;
}
.database-switcher-group { display: flex; flex-wrap: wrap; align-items: baseline; column-gap: 8px; padding: 8px 10px 3px; font-size: var(--text-xs); font-weight: 600; color: var(--color-text-secondary); }
.database-switcher-codes { color: var(--color-text-muted); font-weight: 500; }
.database-switcher-entry.current { background: var(--color-accent-subtle); }
.database-switcher-entry.current .popover-menu-item-text > span { color: var(--color-on-accent-subtle); font-weight: 600; }
.database-switcher-entry.current .popover-menu-item-end { color: var(--color-accent); }
</style>
