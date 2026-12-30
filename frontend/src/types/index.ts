// Types du socle du front. Les types métier de l'emploi du temps sont dans le module qui les porte
// (modules/timetable_base/types.ts, audit d'architecture MOD-2).

// Descripteur de panneau (ui.json) — partagé par SplitPanel.vue (qui le reçoit en prop) et
// NotebooksTree.vue (qui le relaie via son slot #panel jusqu'à App.vue) : une seule déclaration
// pour éviter que les deux dérivent l'une de l'autre (déjà arrivé : NotebooksTree.vue avait sa
// propre copie, jamais celle qui compte réellement pour le typage du slot #panel).
export interface Panel {
  id: string;
  component: string;
  resourceKey?: string;
  width: string;
  // Hauteur d'un panneau d'écran empilé (`layout: "HORIZONTAL"`, voir SplitPanel.vue), en
  // pourcentage ; sans elle, les panneaux empilés se partagent la hauteur.
  height?: string;
  // Titre affiché en tête du panneau (SplitPanel.vue), traduit comme tout `title` de ui.json.
  title?: string;
  // "detail" : liste filtrée par la sélection du panneau maître (voir composables/useListFormScreen.ts, GenericList
  // role="detail") — seule valeur observée à ce jour, gardé en string pour rester permissif comme
  // le reste de cette interface pilotée par ui.json.
  role?: string;
  placeholderText?: string;
  gridConfig?: { hideWeekSelector?: boolean; hidePeriodSelector?: boolean };
  // Panneau « nu » (sans carte ni marge, voir SplitPanel.vue et architecture.md § 15.AL).
  bare?: boolean;
  // Voir GenericPivot.vue pour la forme exacte attendue (row/columns/matrix/...) — non dupliquée
  // ici, ce descripteur de panneau reste volontairement peu typé (piloté par ui.json).
  pivotConfig?: any;
  // Tuiles d'un tableau de bord (GenericDashboard.vue, architecture.md § 28.Q) — forme exacte dans
  // utils/tiles.ts (TileConfig).
  tiles?: any[];
}
