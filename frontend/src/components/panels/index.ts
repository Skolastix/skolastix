// Panneaux du socle (audit d'architecture GEN-1) : enregistrés dans le registre UNIQUE des panneaux
// (modules/registry.ts::registerPanels), comme ceux des modules — App.vue n'en choisit plus aucun par
// une cascade de `v-if`. Le nom est celui de `component` dans ui.json. Chacun est chargé à son premier
// affichage, et lit l'écran affiché par le contrôleur (composables/useListFormScreen.ts).
import { registerPanels, type ComponentLoader } from '../../modules/registry';

export const CORE_PANELS: Record<string, ComponentLoader> = {
  // Liste maître, ou liste détail (`role: "detail"`) filtrée par la sélection du maître.
  GenericList: () => import('./ListPanel.vue'),
  // Fiche en panneau, à côté de la liste (ou fiche d'un enregistrement singleton).
  GenericForm: () => import('./FormPanel.vue'),
  // Fiche d'un enregistrement unique, sans liste (ex. la page de réglages).
  SingleRecordForm: () => import('./SingleRecordPanel.vue'),
  // Tableau croisé (architecture.md § 15.L) et tableau de bord (§ 28.Q), autonomes.
  GenericPivot: () => import('./PivotPanel.vue'),
  GenericDashboard: () => import('./DashboardPanel.vue'),
};

/** Enregistre les panneaux du socle — par App.vue, avant l'activation des modules. */
export function registerCorePanels(): void {
  registerPanels('socle', CORE_PANELS);
}
