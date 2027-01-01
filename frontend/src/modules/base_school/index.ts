// Module frontend base_school (voir modules/registry.ts, specs/architecture.md § 28.J) : les écrans
// propres à l'établissement qui ne sont pas des listes et des fiches génériques. Aujourd'hui le
// calendrier des périodes (panneau « PeriodTransitionManager » de l'écran des types de période),
// déclaré comme panneau de module au lieu d'être codé en dur dans App.vue (audit d'architecture
// MOD-2, GEN-6 point 1).
import type { FrontendModuleDefinition } from '../registry';

export default {
  // Même nom de composant que dans ui.json (backend/app/modules/base_school/ui.json).
  panels: {
    PeriodTransitionManager: () => import('./PeriodTransitionPanel.vue'),
  },
} satisfies FrontendModuleDefinition;
