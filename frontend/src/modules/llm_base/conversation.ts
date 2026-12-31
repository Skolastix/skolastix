// Orchestration d'une question : état du panneau, prompt, outils, harnais. Séparé du composant pour
// rester testable et réutilisable (ex. une question envoyée depuis un autre écran).
import { getAppHost, loadModuleLlmTools, type LlmTool } from '../registry';
import { appendTrace, assistant, newTurn, pushEntry, truncateFromTurn } from './state';
import { relayChat } from './api';
import { compactHistory, runTurn } from './harness';
import { chatContext, type ScreenContext } from './prompt';
import { historyBudget, labelOf, toolContext } from './context';
import { loadScreens } from './screens';
import { genericTools } from './tools/generic';
import { navigationTools } from './tools/navigation';
import { $gettext } from '../../i18n';
import { isRecord } from '../../utils/records';

let toolsPromise: Promise<LlmTool[]> | null = null;

/** Outils de l'assistant : génériques (llm_base) puis ceux des modules (point d'extension llmTools). */
export function loadTools(): Promise<LlmTool[]> {
  if (!toolsPromise) {
    toolsPromise = loadModuleLlmTools().then((moduleTools) => {
      const own = [...genericTools, ...navigationTools];
      const names = new Set(own.map((tool) => tool.name));
      return [...own, ...moduleTools.filter((tool) => !names.has(tool.name))];
    }).catch((error) => {
      toolsPromise = null;
      throw error;
    });
  }
  return toolsPromise;
}

/** Ce que l'utilisateur regarde : écran, enregistrement ouvert (spec §6.C, ligne de contexte). */
export async function currentScreenContext(): Promise<ScreenContext> {
  const { selection } = getAppHost();
  const leafId = selection.leafId.value;
  let screenTitle: string | null = null;
  try {
    const screen = (await loadScreens()).find((candidate) => candidate.id === leafId);
    screenTitle = screen?.title || null;
  } catch {
    // menus indisponibles : pas de ligne de contexte
  }
  const record = selection.record.value || {};
  const resource = selection.resourceKey.value || null;
  const recordId = typeof record.id === 'number' ? record.id : null;
  return { screenTitle, resource: recordId ? resource : null, recordId, recordLabel: recordId ? labelOf(record) : null };
}

export async function ask(question: string): Promise<void> {
  const text = question.trim();
  if (!text || assistant.busy) return;
  assistant.busy = true;
  const turn = newTurn();
  pushEntry('user', text, turn);
  const userMessage = { role: 'user' as const, content: text, turn };
  assistant.history.push(userMessage);
  try {
    const [tools, screenContext] = await Promise.all([loadTools(), currentScreenContext()]);
    compactHistory(assistant.history, historyBudget());
    const context = chatContext(screenContext);
    const answer = await runTurn({
      history: assistant.history,
      tools,
      context: toolContext(),
      relay: (messages, definitions) => relayChat(messages, definitions, context),
      events: { onTrace: appendTrace },
    });
    pushEntry('assistant', answer || $gettext("Je n'ai pas de réponse à donner."));
  } catch (error: unknown) {
    pushEntry('error', String((isRecord(error) && error.message) || error), turn);
    // Le tour inachevé (question, appels d'outils sans réponse finale) est retiré de l'historique
    // envoyé au modèle : une nouvelle tentative repart d'une conversation cohérente.
    const start = assistant.history.indexOf(userMessage);
    if (start >= 0) assistant.history.splice(start);
  } finally {
    assistant.busy = false;
  }
}

/**
 * Reprend la conversation à une question : efface ce tour et tout ce qui suit, puis pose `question`
 * (la même pour réessayer après une erreur, une autre pour modifier la question).
 */
export async function restartFrom(turn: string, question?: string): Promise<void> {
  if (assistant.busy) return;
  const previous = truncateFromTurn(turn);
  if (previous === null) return;
  await ask(question ?? previous);
}
