<template>
  <div class="shell">
    <!-- Lien d'évitement (RGAA 12.7) : premier élément atteint par Tab, visible au focus. -->
    <a href="#main-content" class="skip-link" @click.prevent="focusMain">{{ $gettext('Aller au contenu') }}</a>
    <!-- Téléphone (specs/archive/plan_pwa_mobile.md, lot 1) : le menu est un tiroir, ouvert par le bouton de la barre
         du haut et refermé par le fond, Échap ou le choix d'un écran. Fermé, il est inerte (ni focus
         ni lecteur d'écran). Au-delà, menu latéral habituel, replié en rail sous 1 024 px. -->
    <div v-if="isPhone && drawerOpen" class="drawer-backdrop" aria-hidden="true" @click="closeDrawer"></div>
    <nav
      class="sidebar"
      :class="{ collapsed: railMode, 'is-drawer': isPhone, 'drawer-open': isPhone && drawerOpen }"
      id="sidebar"
      ref="sidebarRef"
      :aria-label="$gettext('Menu principal')"
      :inert="isPhone && !drawerOpen"
      @keydown.esc="closeDrawer"
    >
      <button v-if="!isPhone" class="sidebar-toggle" @click="toggleSidebar" :title="$gettext('Ouvrir / fermer le menu')" :aria-label="$gettext('Ouvrir / fermer le menu')">
        <BaseIcon name="chevron-left" />
      </button>
      <button v-else type="button" class="drawer-close" @click="closeDrawer" :title="$gettext('Fermer le menu')" :aria-label="$gettext('Fermer le menu')">
        <BaseIcon name="x" />
      </button>

      <div class="sidebar-inner">
        <div class="sidebar-header">
          <BaseLogo size="sm" />
        </div>
        <!-- Où l'on travaille : établissement, année, nom de la base (spec.md, « Choisir sa base »). -->
        <div class="sidebar-database">
          <DatabaseSwitcher :collapsed="railMode" @loaded="onDatabaseLoaded" />
        </div>

        <div class="sidebar-body">
          <template v-for="l1 in config" :key="l1.id">
            <!-- Racine du menu : rubrique (ses entrées, à toute profondeur, par MenuBranch) ou écran. -->
            <template v-if="isGroup(l1)">
              <div class="nav-group-header" :class="[hueClass(l1), { open: isGroupOpen(l1.id), 'is-current': activeRootId === l1.id }]" role="button" tabindex="0" :aria-expanded="isGroupOpen(l1.id) ? 'true' : 'false'" @click="toggleRoot(l1, $event)" @keydown.enter.prevent="toggleRoot(l1, $event)" @keydown.space.prevent="toggleRoot(l1, $event)">
                <span class="nav-hue-icon"><BaseIcon :name="l1.icon || 'calendar'" /></span>
                <span class="label"><MenuEntry :node="l1" /></span>
                <BaseIcon name="chevron-right" class="chevron" />
              </div>
              <!-- Entrées de la rubrique, à toute profondeur (MenuBranch.vue s'appelle lui-même). -->
              <MenuCollapse class="submenu" :class="hueClass(l1)" :open="isGroupOpen(l1.id)">
                <MenuBranch :nodes="l1.children!" :ancestors="[l1]" :depth="1" variant="tree" />
              </MenuCollapse>
            </template>
            <template v-else>
              <a class="nav-item" :class="[hueClass(l1), { active: activeLeafId === l1.id }]" :href="leafHref(l1, [])" tabindex="0" @click="onLeafClick($event, l1, [])" @keydown.enter="selectLeaf(l1, [])">
                <span class="nav-hue-icon"><BaseIcon :name="l1.icon || 'calendar'" /></span>
                <span class="label"><MenuEntry :node="l1" /></span>
                <div class="tooltip-tip">{{ l1.title }}</div>
              </a>
            </template>
          </template>
        </div>
      </div>
    </nav>

    <!-- Mini Popups when collapsed -->
    <Teleport to="body">
      <div v-if="railMode && activePopupNode" 
           class="mini-popup visible" 
           :style="{ top: popupPos.top + 'px', left: popupPos.left + 'px', maxHeight: `calc(100vh - ${popupPos.top + 12}px)` }"
           @click.stop>
        <div class="mini-popup-title">{{ activePopupNode.title }}</div>
        
        <MenuBranch :nodes="activePopupNode.children || []" :ancestors="[activePopupNode]" :depth="1" variant="popup" />
      </div>
    </Teleport>

    <div class="main" :class="hueClass(activeRootNode)">
      <header class="topbar">
        <button
          v-if="isPhone"
          type="button"
          class="topbar-icon-btn topbar-menu-btn"
          :aria-label="$gettext('Ouvrir le menu')"
          :title="$gettext('Ouvrir le menu')"
          aria-controls="sidebar"
          :aria-expanded="drawerOpen ? 'true' : 'false'"
          @click="openDrawer"
        ><BaseIcon name="menu" /></button>
        <!-- Fil d'Ariane ; son dernier élément est le titre de niveau 1 de l'écran (RGAA 9.1). -->
        <nav class="topbar-title" :aria-label="$gettext('Fil d\'Ariane')">
          <template v-for="(crumb, i) in breadcrumbParts" :key="i">
            <span class="breadcrumb-sep" v-if="i > 0" aria-hidden="true">/</span>
            <component :is="i === breadcrumbParts.length - 1 ? 'h1' : 'span'" class="breadcrumb-segment" :class="{ 'breadcrumb-last': i === breadcrumbParts.length - 1 }">
              <BaseIcon v-if="crumb.icon" :name="crumb.icon" />
              <span class="breadcrumb-text" :title="crumb.title">{{ crumb.title }}</span>
            </component>
          </template>
        </nav>

        <!-- Actions globales (spec.md, « Barre du haut ») : éléments des modules (l'assistant),
             aide (guide, forum), compte (apparence, langue, console, déconnexion). La base se
             choisit en tête du menu latéral. -->
        <div class="topbar-actions">
          <!-- Éléments ajoutés par les modules (ex. le bouton de l'assistant, module llm_base). -->
          <component v-for="(item, name) in moduleTopbarItems" :key="name" :is="item" />
          <HelpMenu
            :help-target="activeHelpTarget"
            :screen-title="activeLeafNode?.title"
            :database-slug="currentDatabase"
            :database-name="currentDatabaseName"
          />
          <span class="topbar-separator" aria-hidden="true"></span>
          <AccountMenu :who-am-i="whoAmI" />
        </div>
      </header>
      <!-- Un autre onglet a ouvert une autre base : enregistrements bloqués ici (dbSession.ts). -->
      <DatabaseChangedBanner :database-name="currentDatabaseName" />
      <!-- Le serveur sert une autre version de l'interface : recharger (services/appVersion.ts). -->
      <NewVersionBanner />
      <!-- Bandeaux des modules (ex. « calcul en cours, lancé par … », module timetable_solver). -->
      <component v-for="(banner, name) in moduleBanners" :key="name" :is="banner" />
      <main id="main-content" class="content" tabindex="-1">
        <!-- Bande à la teinte du module de l'écran (audit § 5, piste D) : seul repère en tête
             d'écran, le menu dit le reste. -->
        <div class="module-band" aria-hidden="true"></div>
        <SplitPanel 
          v-if="activeLeafNode && activeLeafNode.panels && activeLeafNode.panels.length > 0" 
          :panels="activeLeafNode.panels"
          :layout="activeLeafNode.layout"
        >
          <template #default="{ panel, index }">
            <slot name="panel" :panel="panel" :index="index"></slot>
          </template>
        </SplitPanel>
        <div v-else-if="activeLeafNode && (!activeLeafNode.panels || activeLeafNode.panels.length === 0)" class="empty-state-card">
          <BaseIcon name="inbox" class="empty-illustration" />
          <span class="empty-title">{{ activeLeafNode.title }}</span>
          <span class="empty-subtitle">{{ $gettext('Cet espace est vide pour le moment.') }}</span>
        </div>
        <div v-else class="empty-state">
          <div class="spinner"></div>
          <span>{{ $gettext('Chargement de la vue...') }}</span>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { confirmLeave } from '../composables/useUnsavedChanges';
import { computed, ref, shallowRef, onMounted, onUnmounted, watch, provide, type Ref } from 'vue';
import SplitPanel from './SplitPanel.vue';
import BaseIcon from './BaseIcon.vue';
import BaseLogo from './BaseLogo.vue';
import { fetchMenus, fetchWhoAmI, fetchGenericList } from '../services/api';
import { $gettext } from '../i18n';
import { getSelectedDatabase } from '../services/dbSession';
import { databaseDetail, schoolsLabel, type DatabaseSummary } from '../services/databases';
import DatabaseSwitcher from './DatabaseSwitcher.vue';
import DatabaseChangedBanner from './DatabaseChangedBanner.vue';
import NewVersionBanner from './NewVersionBanner.vue';
import HelpMenu from './topbar/HelpMenu.vue';
import AccountMenu from './topbar/AccountMenu.vue';
import { getModuleBanners, getModuleTopbarItems } from '../modules/registry';
import { setPageScreen } from '../composables/usePageTitle';
import { useMenuGuidance } from '../composables/useMenuGuidance';
import type { GuidedMenuNode } from '../utils/tiles';
import MenuEntry from './MenuEntry.vue';
import MenuBranch from './MenuBranch.vue';
import MenuCollapse from './MenuCollapse.vue';
import { MENU_TREE_KEY, findLocation, firstLeaf, isGroup, pathIds, type NotebookNode } from './menuTree';
import { useViewport } from '../composables/useViewport';

const moduleTopbarItems = getModuleTopbarItems();
const moduleBanners = getModuleBanners();


const config = shallowRef<NotebookNode[]>([]);
const isSidebarCollapsed = ref(false);
// Téléphone : tiroir (voir le gabarit) ; ailleurs, le rail replié suit la préférence ou la largeur.
const { isPhone } = useViewport();
const drawerOpen = ref(false);
const sidebarRef = ref<HTMLElement | null>(null);
const railMode = computed(() => isSidebarCollapsed.value && !isPhone.value);
function openDrawer() {
  drawerOpen.value = true;
  activePopupNode.value = null;
  // Focus dans le tiroir, sur son bouton de fermeture : Échap et Tab partent de là.
  requestAnimationFrame(() => sidebarRef.value?.querySelector<HTMLElement>('.drawer-close')?.focus());
}
function closeDrawer() {
  if (!drawerOpen.value) return;
  drawerOpen.value = false;
  document.querySelector<HTMLElement>('.topbar-menu-btn')?.focus();
}
watch(isPhone, (phone) => { if (!phone) drawerOpen.value = false; });
const openGroupIds = ref<Set<string>>(new Set());
const activeLeafId = ref<string>('');
const activeLeafNode = ref<NotebookNode | null>(null);
// Rubrique racine de l'écran actif : sa teinte de module colore la zone principale (bande,
// onglet actif) et sa pastille dans le menu.
const activeRootId = ref<string | null>(null);
const activeRootNode = computed(() => config.value.find((n) => n.id === activeRootId.value) || null);
// Teintes de module autorisées (tokens.css, « Teintes de module ») : `borderColor` d'une racine du
// menu, par nom ; une valeur inconnue ou absente retombe sur l'ardoise neutre.
const MODULE_HUES = new Set(['teal', 'slate', 'violet', 'raspberry']);
function hueClass(node: NotebookNode | null | undefined): string {
  const hue = node?.borderColor;
  return `hue-${hue && MODULE_HUES.has(hue) ? hue : 'slate'}`;
}
const breadcrumbParts = ref<{ title: string; icon?: string }[]>([]);
// Page du guide (et ancre) de l'écran affiché, pour le menu « Aide » (clé `guide` des menus).
const activeHelpTarget = ref<string | null>(null);

const activePopupNode = ref<NotebookNode | null>(null);
const popupPos = ref({ top: 0, left: 0 });

// Guidage des rubriques `guided` : calculé seulement pour celles qui sont visibles — dépliées dans le
// menu, ou affichées en fenêtre quand le menu est replié.
const visibleGuidedRootIds = computed(() => config.value
  .filter((root) => root.guided && (railMode.value ? activePopupNode.value?.id === root.id : openGroupIds.value.has(root.id)))
  .map((root) => root.id));
const { groupStates, leafBadges } = useMenuGuidance(config as Ref<GuidedMenuNode[]>, visibleGuidedRootIds);

// Ce dont chaque branche du menu a besoin, à toute profondeur (MenuBranch.vue, menuTree.ts).
provide(MENU_TREE_KEY, { activeLeafId, groupStates, leafBadges, isGroupOpen, toggleGroup, leafHref, onLeafClick, selectLeaf });

// Base de cet onglet (dbSession.ts) et son libellé lisible, une fois la liste chargée par le
// sélecteur de base : affichés par le menu « Aide » (support) et le bandeau « autre onglet ».
const currentDatabase = ref(getSelectedDatabase());
const currentDatabaseName = ref('');
function onDatabaseLoaded(current: DatabaseSummary | null) {
  currentDatabaseName.value = current && current.schools.length
    ? [schoolsLabel(current), databaseDetail(current)].filter(Boolean).join(' — ')
    : '';
}

// Identité connectée + statut admin (voir architecture.md §19, ui_endpoints.py::whoami) — purement
// cosmétique (menu du compte, lien vers la console) : un échec ici ne doit jamais bloquer le reste
// de l'IHM, `whoAmI` reste simplement `null` (les éléments qui en dépendent ne s'affichent pas).
const whoAmI = ref<{ display_name: string; email: string | null; is_admin: boolean; must_change_password: boolean } | null>(null);

// Chemin d'IDs ui.json (racine -> feuille) à restaurer depuis l'URL — voir architecture.md, "URLs
// profondes". Surveillé en continu (pas juste lu au montage) : App.vue le remet à jour sur un
// retour navigateur (popstate), et ce composant doit alors résoudre et sélectionner la nouvelle
// cible sans être remonté.
const props = defineProps<{
  initialPath?: string[];
}>();

const emit = defineEmits<{
  (e: 'change-leaf', leaf: NotebookNode, pathIds: string[]): void;
  (e: 'trigger-action', action: { resourceKey: string; actionId: string }): void;
}>();

/** Lien d'évitement : place le focus au début du contenu principal. */
function focusMain() {
  document.getElementById('main-content')?.focus();
}

// Zoom à 200 % (RGAA 10.4, 10.11) : sous 1 024 px de large, le menu se replie de lui-même pour
// laisser la place au contenu (sans toucher à la préférence de l'utilisateur au-delà).
const narrowQuery = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(max-width: 1023px)') : null;
function onNarrowChange() {
  if (narrowQuery?.matches) isSidebarCollapsed.value = true;
}

// Titre de l'onglet : l'écran courant (voir composables/usePageTitle.ts).
watch(() => activeLeafNode.value?.title, (title) => setPageScreen(title || ''), { immediate: true });

function toggleSidebar() {
  isSidebarCollapsed.value = !isSidebarCollapsed.value;
  activePopupNode.value = null;
}

// Racine du menu : déplie sa rubrique, ou l'ouvre en fenêtre quand le menu est replié en rail.
function toggleRoot(node: NotebookNode, event: Event) {
  if (railMode.value) {
    const el = event.currentTarget as HTMLElement;
    const rect = el.getBoundingClientRect();
    if (activePopupNode.value?.id === node.id) {
      activePopupNode.value = null;
    } else {
      activePopupNode.value = node;
      popupPos.value = { top: rect.top, left: rect.right + 8 };
    }
  } else {
    toggleGroup(node.id);
  }
}

// Rubrique de n'importe quel niveau (racine dépliée ou sous-rubrique) : un seul ensemble d'ids ouverts.
function toggleGroup(id: string) {
  if (openGroupIds.value.has(id)) {
    openGroupIds.value.delete(id);
  } else {
    openGroupIds.value.add(id);
  }
}

function isGroupOpen(id: string) {
  return openGroupIds.value.has(id);
}

// URL réelle d'une feuille (même construction que le pathIds émis par selectLeaf ci-dessous, voir
// urlState.ts::buildUrl côté App.vue pour le format complet incluant l'état de liste — ici on ne
// veut que le chemin, pas cet état transitoire) — pose un vrai `href` sur chaque entrée navigable
// du menu pour que le clic droit du navigateur propose nativement "Ouvrir le lien dans un nouvel
// onglet"/"Copier le lien". `undefined` pour une feuille "action" (wizard) : elle ne correspond à
// aucune page réelle, un clic droit dessus ne doit rien proposer de plus qu'avant.
function leafHref(leaf: NotebookNode, ancestors: NotebookNode[]): string | undefined {
  if (leaf.action) return undefined;
  return '/' + pathIds({ leaf, ancestors }).join('/');
}

// Gestionnaire de clic sur une feuille devenue un vrai <a href> (voir leafHref) : un clic gauche
// simple continue de naviguer via l'état réactif interne (SPA, aucun rechargement de page) — seul
// un Ctrl/Cmd/Maj+clic est laissé au navigateur (ouverture native en nouvel onglet/fenêtre). Le
// clic milieu n'a besoin d'aucun traitement particulier : il déclenche `auxclick`, jamais `click`,
// donc ce gestionnaire ne s'exécute même pas pour lui — le navigateur ouvre déjà nativement le
// `href` dans un nouvel onglet.
async function onLeafClick(event: MouseEvent, leaf: NotebookNode, ancestors: NotebookNode[]) {
  if (event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  // Changer de page quand une fiche porte une saisie non enregistrée se confirme (voir
  // useUnsavedChanges.ts, architecture.md § 15.AI). Pas pour une feuille « action » : son
  // assistant s'ouvre par-dessus l'écran, qui reste affiché tel quel.
  if (!leaf.action && !(await confirmLeave())) return;
  selectLeaf(leaf, ancestors);
}

// Écran choisi, avec ses ancêtres de la racine du menu à son parent direct (MenuLocation).
function selectLeaf(leaf: NotebookNode, ancestors: NotebookNode[]) {
  // Téléphone : le choix d'un écran (ou d'une action) referme le tiroir.
  drawerOpen.value = false;
  if (leaf.action) {
    // Ne touche ni activeLeafId ni activeLeafNode : le contenu déjà affiché reste tel quel
    // derrière la popin que ce déclenchement va ouvrir (voir App.vue, onTriggerAction).
    activePopupNode.value = null;
    emit('trigger-action', leaf.action);
    return;
  }

  // Replie toutes les RACINES du menu qui ne sont pas celle de la feuille cliquée — sans jamais
  // toucher aux sous-rubriques (openGroupIds est un Set PARTAGÉ par tous les niveaux, voir
  // toggleGroup) : l'état "ouvert" qu'un utilisateur a déjà construit à l'intérieur d'une branche,
  // même une autre que celle-ci, reste intact et réapparaît tel quel s'il y revient plus tard —
  // seule la visibilité de la branche elle-même change, pas ce qu'elle contient. Les ancêtres de
  // l'écran, eux, sont dépliés : il reste visible dans le menu.
  const activeL1Id = ancestors[0]?.id ?? leaf.id;
  const l1Ids = new Set(config.value.map(n => n.id));
  for (const id of openGroupIds.value) {
    if (l1Ids.has(id) && id !== activeL1Id) {
      openGroupIds.value.delete(id);
    }
  }
  for (const ancestor of ancestors) openGroupIds.value.add(ancestor.id);

  activeLeafId.value = leaf.id;
  activeLeafNode.value = leaf;
  activeRootId.value = activeL1Id;

  breadcrumbParts.value = [...ancestors, leaf].map((node) => ({ title: node.title, icon: node.icon }));
  // Aide de l'écran : la sienne, sinon celle de la rubrique la plus proche qui en a une.
  activeHelpTarget.value = [...ancestors, leaf].reverse().find((node) => node.guide)?.guide ?? null;

  activePopupNode.value = null;
  // Chemin racine -> feuille, quelle que soit la profondeur de la feuille : App.vue s'en sert pour
  // synchroniser l'URL (voir architecture.md, "URLs profondes").
  emit('change-leaf', leaf, pathIds({ leaf, ancestors }));
}

// Recherche en profondeur d'une feuille "action" par resourceKey — utilisé uniquement pour
// l'auto-lancement du wizard de grille horaire ci-dessous (voir onMounted). L'arbre reçu de
// fetchMenus() est déjà filtré par droits côté backend (filter_menu_for_user, ui_endpoints.py) :
// un nœud "action" n'y survit que si l'utilisateur a le droit d'ÉCRITURE sur son resourceKey —
// donc le trouver ici suffit à prouver ce droit, sans second appel réseau dédié.
function findActionNode(nodes: NotebookNode[], resourceKey: string): NotebookNode | null {
  for (const node of nodes) {
    if (node.action?.resourceKey === resourceKey) return node;
    if (node.children) {
      const found = findActionNode(node.children, resourceKey);
      if (found) return found;
    }
  }
  return null;
}

// Auto-lancement du wizard de paramétrage de grille horaire (voir wizard_grid_settings.py) tant
// qu'aucun Timeslot n'existe — best-effort, ne bloque jamais le montage normal du menu si le
// contrôle échoue (ex: ressource "timeslots" inaccessible en lecture pour une autre raison).
async function maybeAutoLaunchGridWizard() {
  const actionNode = findActionNode(config.value, 'wizard_grid_settings');
  if (!actionNode?.action) return;
  try {
    const { total } = await fetchGenericList('timeslots', 0, 1);
    if (total === 0) {
      emit('trigger-action', actionNode.action);
    }
  } catch {
    // Best-effort : pas de wizard forcé si la vérification elle-même échoue.
  }
}

function onDocClick(e: Event) {
  const target = e.target as HTMLElement;
  if (!target.closest('.mini-popup') && !target.closest('.nav-group-header')) {
    activePopupNode.value = null;
  }
}

onMounted(() => {
  onNarrowChange();
  narrowQuery?.addEventListener('change', onNarrowChange);
});
onUnmounted(() => narrowQuery?.removeEventListener('change', onNarrowChange));

onMounted(async () => {
  document.addEventListener('click', onDocClick);
  fetchWhoAmI().then(r => {
    whoAmI.value = r;
    // Défense en profondeur côté client (le serveur bloque déjà toute autre route, voir
    // database.py::current_db_user) : redirige avant même que l'utilisateur ait l'occasion
    // d'interagir avec le reste de l'appli, plutôt que d'attendre l'échec 403 du premier appel API
    // qu'il déclencherait lui-même.
    if (r.must_change_password) {
      const next = window.location.pathname + window.location.search;
      window.location.href = `/password-change?forced=1&next=${encodeURIComponent(next)}`;
    }
  }).catch(() => {});
  try {
    const data = await fetchMenus();
    config.value = data as NotebookNode[];
    if (config.value.length > 0) {
      // Restauration depuis l'URL (voir architecture.md, "URLs profondes") si un chemin valide
      // est fourni ; repli sur le comportement historique (première feuille de l'arbre) sinon —
      // aucune régression pour un premier chargement sans URL de navigation.
      const location = (props.initialPath ? findLocation(config.value, props.initialPath) : null) ?? firstLeaf(config.value[0]);
      selectLeaf(location.leaf, location.ancestors);
    }
    maybeAutoLaunchGridWizard();
  } catch (e) {
    console.error("Failed to load menus from backend:", e);
  }
});

// Retour navigateur (popstate) : App.vue remet à jour initialPath, qu'il faut alors résoudre et
// appliquer sans attendre un nouveau montage du composant (le montage n'a lieu qu'une fois).
watch(() => props.initialPath, (newPath) => {
  if (!newPath || newPath.length === 0 || config.value.length === 0) return;
  const location = findLocation(config.value, newPath);
  if (location) selectLeaf(location.leaf, location.ancestors);
});

onUnmounted(() => {
  document.removeEventListener('click', onDocClick);
});
</script>

<style scoped>
*, *::before, *::after { box-sizing: border-box; }

/* --module-side-panel-width : place laissée libre à droite par le panneau latéral d'un module
   (AppHost.setSidePanelWidth, ex. l'assistant). */
.shell { display: flex; height: var(--app-height); width: calc(100vw - var(--module-side-panel-width, 0px)); background: var(--color-bg-canvas); }
.main { border-radius: 0; overflow: hidden; flex: 1; display: flex; flex-direction: column; min-width: 0; }

/* ── SIDEBAR ── */
/* Menu latéral sarcelle foncé (audit § 5, piste A) : les jetons sémantiques sont redéfinis ici à
   partir des jetons --color-nav-* (tokens.css) ; libellés, survol, élément actif, pastilles d'état
   de MenuEntry, logo et focus suivent sans règle particulière. */
.sidebar {
  --color-bg-subtle: var(--color-nav-bg);
  --color-text: var(--color-nav-text-strong);
  --color-text-secondary: var(--color-nav-text);
  --color-text-muted: var(--color-nav-muted);
  --color-text-disabled: var(--color-nav-muted);
  --color-hover: var(--color-nav-hover);
  --color-accent: var(--color-nav-indicator);
  --color-accent-subtle: var(--color-nav-active-bg);
  --color-on-accent-subtle: var(--color-nav-text-strong);
  --color-text-on-accent: var(--color-nav-bg);
  --color-focus-ring: var(--color-nav-indicator);
  --color-border: var(--color-nav-border);
  --color-border-strong: var(--color-nav-muted);
  --color-surface: var(--color-nav-surface);
  --color-success: var(--color-nav-success);
  --color-warning: var(--color-nav-warning);
  --color-warning-bg: var(--color-nav-warning-bg);
  --color-warning-border: var(--color-nav-warning);
  --color-danger: var(--color-nav-danger);
  --color-danger-bg: var(--color-nav-danger-bg);
  --color-danger-border: var(--color-nav-danger);
}
.sidebar { --icon-size: 18px; width: 220px; min-width: 220px; background: var(--color-nav-bg); border-right: 1px solid var(--color-nav-border); display: flex; flex-direction: column; transition: width 0.22s cubic-bezier(.4,0,.2,1), min-width 0.22s cubic-bezier(.4,0,.2,1); flex-shrink: 0; position: relative; overflow: visible; z-index: 50; }
.sidebar.collapsed { width: 52px; min-width: 52px; }
.sidebar-inner { display: flex; flex-direction: column; flex: 1; overflow: hidden; }

/* ── DISQUE TOGGLE ── */
/* Au niveau de l'en-tête du menu : en dessous, le sélecteur de base occupe toute la largeur. */
.sidebar-toggle { position: absolute; top: 10px; right: -12px; width: 24px; height: 24px; background: var(--color-surface); border: 1px solid var(--color-border); border-radius: 50%; cursor: pointer; display: flex; align-items: center; justify-content: center; z-index: 100; box-shadow: var(--shadow-sm); padding: 0; transition: background 0.12s, box-shadow 0.12s; }
.sidebar-toggle:hover { background: var(--color-hover); box-shadow: var(--shadow-md); }
.sidebar-toggle svg { width: 13px; height: 13px; stroke: var(--color-text-secondary); transition: transform 0.22s cubic-bezier(.4,0,.2,1); }
.sidebar.collapsed .sidebar-toggle svg { transform: rotate(180deg); }

/* ── HEADER ── */
.sidebar-header { display: flex; align-items: center; padding: 0 24px 0 14px; border-bottom: 1px solid var(--color-border); height: 44px; flex-shrink: 0; }
.sidebar.collapsed .sidebar-header { padding: 0; justify-content: center; }
.sidebar-header :deep(.base-logo-text) { opacity: 1; transition: opacity 0.15s; }
/* Sélecteur de base (DatabaseSwitcher.vue), en tête du menu ; replié : la pastille seule. */
.sidebar-database { padding: 8px 8px 4px; flex-shrink: 0; display: flex; }
.sidebar-database > :deep(.popover-menu) { width: 100%; }
.sidebar.collapsed .sidebar-database { padding: 8px 0 4px; justify-content: center; }
.sidebar.collapsed .sidebar-database > :deep(.popover-menu) { width: auto; }
.sidebar.collapsed :deep(.base-logo-text) { opacity: 0; width: 0; }

/* ── NAV ── */
.sidebar-body { flex: 1; overflow-y: auto; overflow-x: hidden; padding: 8px 0; }
.sidebar-body::-webkit-scrollbar { width: 6px; }
.sidebar-body::-webkit-scrollbar-thumb { background: var(--color-border); border-radius: var(--radius-control); }

/* .nav-item et les écrans de MenuBranch.vue sont de vrais <a href>
   (voir leafHref/onLeafClick, script) — sans cette ligne, ils hériteraient du soulignement/couleur
   par défaut du navigateur pour un lien, jamais nécessaire ici puisque la couleur est déjà pilotée
   explicitement par ces mêmes règles. */
.nav-item { display: flex; align-items: center; gap: 10px; padding: 10px 14px; cursor: pointer; color: var(--color-text-secondary); font-size: var(--text-md); white-space: nowrap; position: relative; transition: background 0.12s; user-select: none; text-decoration: none; }
.nav-item:hover { background: var(--color-hover); color: var(--color-text); }
.nav-item.active { background: var(--hue-subtle); color: var(--hue-ink); font-weight: 600; box-shadow: inset 3px 0 0 var(--hue); }
.nav-item .label { flex: 1; }
.sidebar.collapsed .nav-item .label { opacity: 0; width: 0; }
.sidebar.collapsed .nav-item { padding: 10px; justify-content: center; }
.sidebar.collapsed .nav-item.active::before { content: ''; position: absolute; left: 0; top: 6px; bottom: 6px; width: 3px; background: var(--color-accent); border-radius: 0 3px 3px 0; }

.tooltip-tip { position: absolute; left: 60px; top: 50%; transform: translateY(-50%); background: var(--color-surface); border: 1px solid var(--color-border); border-radius: var(--radius-control); padding: 4px 10px; font-size: var(--text-sm); color: var(--color-text); white-space: nowrap; pointer-events: none; opacity: 0; transition: opacity 0.12s; z-index: 300; box-shadow: var(--shadow-md); }
.sidebar.collapsed .nav-item:hover .tooltip-tip { opacity: 1; }

/* ── NIVEAU 1 : GROUP HEADER ── */
.nav-group-header { display: flex; align-items: center; gap: 10px; padding: 10px 14px; cursor: pointer; color: var(--color-text-secondary); font-size: var(--text-md); white-space: nowrap; position: relative; transition: background 0.12s; user-select: none; }
.nav-group-header:hover { background: var(--color-hover); color: var(--color-text); }
.nav-group-header.open { color: var(--color-text); font-weight: 600; }
.nav-group-header .label { flex: 1; }
.sidebar.collapsed .nav-group-header .label { opacity: 0; width: 0; }
.sidebar.collapsed .nav-group-header { padding: 10px; justify-content: center; }
.sidebar.collapsed .nav-group-header.open { background: var(--color-accent-subtle); }

.chevron { width: 16px; height: 16px; stroke: currentColor; flex-shrink: 0; transition: transform 0.2s; }
.nav-group-header.open .chevron { transform: rotate(90deg); }
.sidebar.collapsed .chevron { display: none; }

/* ── ENTRÉES D'UNE RUBRIQUE ── */
/* À toute profondeur, dans le menu déplié comme dans la fenêtre du menu replié : MenuBranch.vue
   (retrait, puces, chevrons) et MenuCollapse.vue (dépliage). Contenu d'une entrée (libellé, pastille,
   compteur, icône des assistants) : MenuEntry.vue. */
.sidebar.collapsed .submenu { display: none !important; }
.label :deep(.menu-wizard-icon) { margin-right: 6px; vertical-align: -1px; }

/* ── MINI POPUP (sidebar fermée) ── */
.mini-popup { position: fixed; background: var(--color-surface); border: 1px solid var(--color-border); border-radius: var(--radius-container); box-shadow: var(--shadow-lg); padding: 4px 0; z-index: 9999; min-width: 200px; overflow-y: auto; box-sizing: border-box; }
.mini-popup-title { font-size: var(--text-xs); font-weight: 600; color: var(--color-text-muted); text-transform: uppercase; letter-spacing: 0.08em; padding: 7px 12px 5px; border-bottom: 1px solid var(--color-border); margin-bottom: 3px; }

/* ── MAIN ── */
.topbar { background: var(--color-surface); border-bottom: 1px solid var(--color-border); height: 44px; display: flex; align-items: center; justify-content: space-between; padding: 0 20px; flex-shrink: 0; }
.topbar-title { font-size: var(--text-md); font-weight: 500; color: var(--color-text); display: flex; align-items: center; gap: 6px; flex: 1 1 auto; min-width: 0; overflow: hidden; margin-right: 12px; }
/* Fil d'Ariane aussi long que le menu est profond : faute de place, les ancêtres se tronquent (texte
   entier en infobulle) avant l'écran courant, qui ne se tronque qu'en dernier recours. */
.breadcrumb-segment { display: inline-flex; align-items: center; gap: 5px; color: var(--color-text-muted); flex: 0 1 auto; min-width: 2.5em; white-space: nowrap; }
.breadcrumb-segment.breadcrumb-last { flex-shrink: 0; min-width: 0; max-width: 100%; }
.breadcrumb-text { overflow: hidden; text-overflow: ellipsis; min-width: 0; }
.breadcrumb-sep { flex-shrink: 0; }

/* ── ACTIONS GLOBALES (barre du haut) — modules, aide, compte ── */
.topbar-actions { display: flex; align-items: center; gap: 6px; flex-shrink: 0; }
.topbar-icon { --icon-size: 15px; flex-shrink: 0; }

.topbar-icon-btn {
  display: flex; align-items: center; justify-content: center;
  width: max(32px, var(--target-min)); height: max(32px, var(--target-min)); --icon-size: 17px;
  background: transparent; border: 1px solid transparent; border-radius: var(--radius-control);
  color: var(--color-text-secondary); cursor: pointer;
  text-decoration: none;
  transition: background 0.12s, border-color 0.12s;
}
.topbar-icon-btn:hover { background: var(--color-hover); color: var(--color-text); }
.topbar-separator { width: 1px; height: 20px; background: var(--color-border); margin: 0 4px; flex-shrink: 0; }

.breadcrumb-segment .icon { width: 16px; height: 16px; }
.breadcrumb-last { color: var(--color-text); font-weight: 600; }
.breadcrumb-sep { color: var(--color-text-disabled); font-size: var(--text-sm); margin: 0 2px; }
/* Hauteur : le reste de la colonne, sous la barre du haut et l'éventuel bandeau « autre onglet ». */
.content { flex: 1; min-height: 0; overflow: hidden; position: relative; display: flex; flex-direction: column; }

/* Teinte de module (audit § 5, piste D) : pastille d'icône des rubriques racines, pleine pour la
   rubrique de l'écran ; bande en tête de la zone principale. */
.nav-hue-icon { display: inline-grid; place-items: center; flex-shrink: 0; width: 26px; height: 26px; border-radius: 7px; background: var(--hue-subtle); color: var(--hue); --icon-size: 15px; transition: background 0.12s, color 0.12s; }
.nav-group-header.is-current .nav-hue-icon, .nav-item.active .nav-hue-icon { background: var(--hue); color: var(--color-nav-bg); }
.module-band { flex-shrink: 0; height: 4px; background: var(--hue); }
.content > :deep(.split-panel-container) { flex: 1; min-height: 0; height: auto; }


/* Empty states */
.empty-state, .empty-state-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: var(--color-text-muted);
}
.empty-state-card {
  background: var(--color-surface);
  margin: var(--spacing-lg);
  border-radius: var(--radius-container);
  border: 1px dashed var(--color-border);
  height: calc(100% - var(--spacing-lg) * 2);
}
.empty-illustration { --icon-size: 40px; stroke-width: 1.5; color: var(--color-text-disabled); margin-bottom: var(--spacing-md); }
.empty-title { font-size: var(--text-lg); font-weight: 600; color: var(--color-text); margin-bottom: var(--spacing-xs); }
.empty-subtitle { font-size: var(--text-md); }
.spinner { border: 3px solid var(--color-border); border-top-color: var(--color-accent); border-radius: 50%; width: 24px; height: 24px; animation: spin 1s linear infinite; margin-bottom: 12px; }
@keyframes spin { to { transform: rotate(360deg); } }

/* ── ACCESSIBILITÉ (architecture.md § 31) ── */
.skip-link {
  position: absolute;
  left: 8px;
  top: -100px;
  z-index: 20000;
  padding: 8px 14px;
  border-radius: var(--radius-control);
  background: var(--color-surface-raised);
  color: var(--color-text);
  font-weight: 600;
  box-shadow: var(--shadow-lg);
  text-decoration: none;
}
.skip-link:focus { top: 8px; }
.content:focus { outline: none; } /* cible du lien d'évitement, sans anneau */
h1.breadcrumb-segment { font-size: inherit; font-weight: 600; margin: 0; }
.topbar-title { min-width: 0; }

/* Téléphone (< 640 px, specs/archive/plan_pwa_mobile.md lot 1) : menu en tiroir par-dessus le contenu. */
.drawer-backdrop { position: fixed; inset: 0; z-index: 1190; background: var(--color-overlay); animation: fadeIn var(--transition-normal); }
.sidebar.is-drawer {
  position: fixed; top: 0; bottom: 0; left: 0; z-index: 1200;
  width: min(85vw, 300px); min-width: 0;
  transform: translateX(-100%); visibility: hidden;
  transition: transform var(--transition-normal), visibility 0s linear 0.25s;
  box-shadow: var(--shadow-lg);
}
.sidebar.is-drawer.drawer-open { transform: none; visibility: visible; transition: transform var(--transition-normal); }
.drawer-close {
  position: absolute; top: 0; right: 0; z-index: 2;
  display: inline-grid; place-items: center;
  width: var(--target-min); height: 44px; min-width: 44px;
  background: none; border: 0; color: var(--color-text-secondary); cursor: pointer;
}
.topbar-menu-btn { margin-right: 4px; }
@media (max-width: 639px) {
  .topbar { padding: 0 6px; gap: 4px; }
  .topbar-actions { gap: 2px; }
  /* Un panneau latéral de module (l'assistant) passe par-dessus sur téléphone : rien à resserrer. */
  .shell { width: 100vw; }
  .topbar :deep(.assistant-toggle-label) { display: none; }
  .topbar-separator { display: none; }
  .topbar-title { overflow: hidden; white-space: nowrap; flex: 1; }
  .breadcrumb-last { overflow: hidden; text-overflow: ellipsis; display: block; }
}

/* Écran étroit (zoom à 200 %) : la barre du haut garde ses icônes, pas ses libellés. */
@media (max-width: 1023px) {
  .topbar { padding: 0 10px; gap: 8px; }
  .topbar :deep(.assistant-toggle-label) { display: none; }
  .breadcrumb-segment:not(.breadcrumb-last), .breadcrumb-sep { display: none; }
}
</style>
