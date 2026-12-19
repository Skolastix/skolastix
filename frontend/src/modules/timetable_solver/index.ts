// Module frontend du calcul automatique (miroir du module backend timetable_solver, voir
// modules/registry.ts) : couche de progression, suivi des calculs, calcul dans le navigateur
// (WebAssembly), aide au placement et score. Sans lui, l'emploi du temps se construit à la main.
import type { FrontendModuleDefinition } from '../registry';
import { setupSolver } from './solver';

export default {
  overlays: { SolverProgressOverlay: () => import('./SolverProgressOverlay.vue') },
  setup: setupSolver,
  // Outils de l'assistant (score, explication d'un placement, état du calcul), téléchargés seulement
  // si le module llm_base les demande.
  llmTools: () => import('./llmTools'),
} satisfies FrontendModuleDefinition;
