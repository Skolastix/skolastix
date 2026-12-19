// Module frontend timetable_preparation (miroir du module backend, voir modules/registry.ts) : pour
// l'instant, ses seuls outils pour l'assistant (synthèse du TRMD), téléchargés seulement si le module
// llm_base les demande.
import type { FrontendModuleDefinition } from '../registry';

export default {
  llmTools: () => import('./llmTools'),
} satisfies FrontendModuleDefinition;
