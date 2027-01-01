// Module frontend de l'assistant (miroir du module backend llm_base, voir modules/registry.ts et
// specs/archive/reflexion_integration_llm.md) : panneau de chat en surimpression, bouton de la barre du
// haut, harnais qui exécute les outils dans le navigateur.
import type { FrontendModuleDefinition } from '../registry';
import { fetchWhoAmICached } from '../../services/api';
import { getSelectedDatabase } from '../../services/dbSession';
import { fetchLlmStatus } from './api';
import { assistant, bindStorage } from './state';
import { isRecord } from '../../utils/records';

async function start() {
  try {
    assistant.status = await fetchLlmStatus();
    assistant.statusError = '';
  } catch (error: unknown) {
    assistant.statusError = String((isRecord(error) && error.message) || error);
  }
  try {
    const whoami = await fetchWhoAmICached();
    // Conversation propre à la base et au compte (sessionStorage, effacé à la déconnexion).
    bindStorage(`klepsydrix.assistant.${getSelectedDatabase() || '-'}.${whoami.id}`);
  } catch {
    // sans identité : conversation en mémoire seulement
  }
}

export default {
  overlays: { AssistantPanel: () => import('./AssistantPanel.vue') },
  topbarItems: { AssistantToggle: () => import('./AssistantToggle.vue') },
  setup: () => ({
    start,
    // Paramètres système modifiés (clé renseignée…) : l'état est relu.
    resourceMutated: (resource: string) => {
      if (resource === 'system_settings') start();
    },
  }),
} satisfies FrontendModuleDefinition;
