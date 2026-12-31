import { defineStore } from 'pinia';
import { ref, watch } from 'vue';
import { getSelectedDatabase } from '../../../services/dbSession';

// Mise en page de la grille (voir spec.md, « Filtres Cumulatifs » § 5).
export type GridLayoutMode = 'merged' | 'resource_columns' | 'resource_grids';
// Volet des cours à placer : seulement s'il en reste, toujours, jamais.
export type UnplacedPanelMode = 'auto' | 'always' | 'never';
// Couleur des cartes de cours : celle de la matière, ou celle du site (spec.md BR-007, lot 5).
export type CourseColorMode = 'subject' | 'site';

const LAYOUT_MODES: GridLayoutMode[] = ['merged', 'resource_columns', 'resource_grids'];
const UNPLACED_PANEL_MODES: UnplacedPanelMode[] = ['auto', 'always', 'never'];

/** Vrai si `value`, lue dans le navigateur, est l'une des valeurs admises. */
export function isOneOf<T extends string>(values: readonly T[], value: unknown): value is T {
  return (values as readonly unknown[]).includes(value);
}

// Valeurs par défaut des réglages mémorisés (« Rétablir les réglages par défaut »).
export const GRID_PREFERENCE_DEFAULTS = {
  autoTarget: false,
  layoutMode: 'merged' as GridLayoutMode,
  // Activé par défaut : la carte de chaleur n'apparaît qu'avec un cours sélectionné ou glissé.
  placementAssistantActive: true,
  isDetailedView: false,
  unplacedPanel: 'auto' as UnplacedPanelMode,
  // Sites distants (spec.md BR-007, lot 5) : couleur des cartes selon la matière ou le site, et nom
  // du site sur les cartes. Proposés seulement s'il existe au moins deux sites.
  courseColorMode: 'subject' as CourseColorMode,
  showSiteOnCards: false,
  // Gestes sur la grille (specs/archive/proposition_visualiseur_evolutions.md § 6 et § 8) : créer un cours
  // en dessinant une plage, changer la durée d'un cours en tirant son bord haut ou bas.
  drawToCreate: true,
  resizeGestures: true,
  // Jours masqués du visualiseur (spec.md, « Filtres Cumulatifs » § 5) : on garde ceux qu'on cache,
  // pas ceux qu'on montre, pour qu'un jour ajouté à la grille horaire apparaisse d'office.
  hiddenDays: [] as number[],
};

/** Clé de mémorisation des réglages de la grille : une par base (une période n'a de sens que dans
 * sa base). Voir architecture.md § 15.AL. */
export function gridPreferencesKey(): string {
  return `skolastix.timetableGrid.${getSelectedDatabase() || 'default'}`;
}

/** Réglages mémorisés, lus sans jamais lever : une valeur illisible retombe sur le défaut. */
export function readGridPreferences(): Record<string, unknown> {
  try {
    const raw = localStorage.getItem(gridPreferencesKey());
    const parsed = raw ? JSON.parse(raw) : null;
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

/** Fusionne `patch` dans les réglages mémorisés (les réglages du module emploi du temps, semaine et
 * période, partagent la même clé, voir timetable.ts). */
export function writeGridPreferences(patch: Record<string, unknown>) {
  try {
    localStorage.setItem(gridPreferencesKey(), JSON.stringify({ ...readGridPreferences(), ...patch }));
  } catch {
    // Stockage plein ou interdit (navigation privée stricte) : le réglage vaut pour la session.
  }
}

export const useGridStore = defineStore('grid', () => {
  // Sélection des cours sur la grille
  const selectedCourseIds = ref<number[]>([]);

  // Options d'affichage et outils d'aide au placement, mémorisés dans le navigateur.
  const saved = readGridPreferences();
  const autoTarget = ref<boolean>(typeof saved.autoTarget === 'boolean' ? saved.autoTarget : GRID_PREFERENCE_DEFAULTS.autoTarget);
  const layoutMode = ref<GridLayoutMode>(isOneOf(LAYOUT_MODES, saved.layoutMode) ? saved.layoutMode : GRID_PREFERENCE_DEFAULTS.layoutMode);
  const placementAssistantActive = ref<boolean>(typeof saved.placementAssistantActive === 'boolean' ? saved.placementAssistantActive : GRID_PREFERENCE_DEFAULTS.placementAssistantActive);
  const isDetailedView = ref<boolean>(typeof saved.isDetailedView === 'boolean' ? saved.isDetailedView : GRID_PREFERENCE_DEFAULTS.isDetailedView);
  const unplacedPanel = ref<UnplacedPanelMode>(isOneOf(UNPLACED_PANEL_MODES, saved.unplacedPanel) ? saved.unplacedPanel : GRID_PREFERENCE_DEFAULTS.unplacedPanel);
  const courseColorMode = ref<CourseColorMode>(saved.courseColorMode === 'site' ? 'site' : GRID_PREFERENCE_DEFAULTS.courseColorMode);
  const showSiteOnCards = ref<boolean>(typeof saved.showSiteOnCards === 'boolean' ? saved.showSiteOnCards : GRID_PREFERENCE_DEFAULTS.showSiteOnCards);
  const drawToCreate = ref<boolean>(typeof saved.drawToCreate === 'boolean' ? saved.drawToCreate : GRID_PREFERENCE_DEFAULTS.drawToCreate);
  const resizeGestures = ref<boolean>(typeof saved.resizeGestures === 'boolean' ? saved.resizeGestures : GRID_PREFERENCE_DEFAULTS.resizeGestures);
  const hiddenDays = ref<number[]>(Array.isArray(saved.hiddenDays) ? saved.hiddenDays.filter((d: unknown) => Number.isInteger(d)) : [...GRID_PREFERENCE_DEFAULTS.hiddenDays]);

  watch([autoTarget, layoutMode, placementAssistantActive, isDetailedView, unplacedPanel, courseColorMode, showSiteOnCards, drawToCreate, resizeGestures, hiddenDays], () => {
    writeGridPreferences({
      autoTarget: autoTarget.value,
      layoutMode: layoutMode.value,
      placementAssistantActive: placementAssistantActive.value,
      isDetailedView: isDetailedView.value,
      unplacedPanel: unplacedPanel.value,
      courseColorMode: courseColorMode.value,
      showSiteOnCards: showSiteOnCards.value,
      drawToCreate: drawToCreate.value,
      resizeGestures: resizeGestures.value,
      hiddenDays: hiddenDays.value,
    });
  });

  function resetDisplayPreferences() {
    autoTarget.value = GRID_PREFERENCE_DEFAULTS.autoTarget;
    layoutMode.value = GRID_PREFERENCE_DEFAULTS.layoutMode;
    placementAssistantActive.value = GRID_PREFERENCE_DEFAULTS.placementAssistantActive;
    isDetailedView.value = GRID_PREFERENCE_DEFAULTS.isDetailedView;
    unplacedPanel.value = GRID_PREFERENCE_DEFAULTS.unplacedPanel;
    courseColorMode.value = GRID_PREFERENCE_DEFAULTS.courseColorMode;
    showSiteOnCards.value = GRID_PREFERENCE_DEFAULTS.showSiteOnCards;
    drawToCreate.value = GRID_PREFERENCE_DEFAULTS.drawToCreate;
    resizeGestures.value = GRID_PREFERENCE_DEFAULTS.resizeGestures;
    hiddenDays.value = [...GRID_PREFERENCE_DEFAULTS.hiddenDays];
  }

  function toggleCourseSelection(id: number, isMulti: boolean) {
    const isSelected = selectedCourseIds.value.includes(id);

    if (isMulti) {
      if (isSelected) {
        selectedCourseIds.value = selectedCourseIds.value.filter(x => x !== id);
      } else {
        selectedCourseIds.value.push(id);
      }
    } else {
      // Single selection mode
      if (isSelected && selectedCourseIds.value.length === 1) {
        selectedCourseIds.value = [];
      } else {
        selectedCourseIds.value = [id];
      }
    }
  }

  function clearCourseSelection() {
    selectedCourseIds.value = [];
  }

  return {
    selectedCourseIds,
    autoTarget,
    layoutMode,
    placementAssistantActive,
    isDetailedView,
    unplacedPanel,
    courseColorMode,
    showSiteOnCards,
    drawToCreate,
    resizeGestures,
    hiddenDays,
    resetDisplayPreferences,
    toggleCourseSelection,
    clearCourseSelection
  };
});
