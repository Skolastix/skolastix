// Module frontend timetable_base (voir modules/registry.ts, specs/architecture.md § 28.J) : la grille
// d'emploi du temps, la saisie des vœux, la Fiche T et le placement à la main. Sans lui (application
// réduite à l'établissement), l'interface ne charge rien de l'emploi du temps.
import type { FrontendModuleDefinition } from '../registry';
import { setupTimetable } from './timetable';

export default {
  // Mêmes noms de composants que dans ui.json : les panneaux ne changent pas.
  panels: {
    TimetableGrid: () => import('./TimetableView.vue'),
    PreferenceGrid: () => import('./PreferenceView.vue'),
  },
  // La grille occupe toute sa page (sa feuille n'est pas un écran de liste et de formulaire).
  pages: ['TimetableGrid'],
  widgets: {
    // Horaire choisi parmi les créneaux du pas de la grille (wizard_grid_settings.py, demi-pension) :
    // 'list' pour les colonnes de day_rows/display_rows (cellules éditées dans un list_preview),
    // 'form' pour les champs de récréation de l'assistant.
    timeslot_picker: { component: () => import('./components/TimeslotPickerField.vue'), contexts: ['list', 'form'] },
    // Mini-grille de l'assistant « Décomposer le cours » (proposition_decomposition_cours.md, P3) :
    // aperçu du résultat à l'étape 1, séances au glisser-déposer et Fiches T à l'étape 2.
    course_composition_grid: { component: () => import('./components/CourseCompositionGrid.vue'), contexts: ['form'] },
  },
  overlays: {
    CoursePopin: () => import('./CoursePopinOverlay.vue'),
    // Fenêtre de conflit au dépôt : montée à la racine, pour s'ouvrir d'où que vienne le refus
    // (grille, Fiche T, formulaire générique d'un cours — code d'erreur `PLACEMENT_CONFLICT`).
    PlacementConflict: () => import('./PlacementConflictOverlay.vue'),
  },
  setup: setupTimetable,
  // Outils de l'assistant (emploi du temps d'une ressource, salles libres), téléchargés seulement si
  // le module llm_base les demande.
  llmTools: () => import('./llmTools'),
} satisfies FrontendModuleDefinition;
