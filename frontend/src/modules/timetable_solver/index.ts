// Module frontend du calcul automatique (miroir du module backend timetable_solver, voir
// modules/registry.ts) : couche de progression, suivi des calculs, calcul dans le navigateur
// (WebAssembly), aide au placement et score. Sans lui, l'emploi du temps se construit à la main.
import type { FrontendModuleDefinition } from '../registry';
import { setupSolver } from './solver';

export default {
  overlays: { SolverProgressOverlay: () => import('./SolverProgressOverlay.vue') },
  // « Calcul en cours, lancé par … » : chez les autres utilisateurs, à la place du voile.
  // « Votre calcul a été interrompu… [Reprendre le calcul] » : à la réouverture, dans le navigateur
  // qui calculait (reprise après la fermeture de l'onglet).
  banners: {
    SolverRunningBanner: () => import('./SolverRunningBanner.vue'),
    SolverResumeBanner: () => import('./SolverResumeBanner.vue'),
  },
  setup: setupSolver,
  // Outils de l'assistant (score, explication d'un placement, état du calcul), téléchargés seulement
  // si le module llm_base les demande.
  llmTools: () => import('./llmTools'),
} satisfies FrontendModuleDefinition;
