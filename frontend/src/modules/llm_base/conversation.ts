// Orchestration d'une question : état du panneau, prompt, outils, harnais. Séparé du composant pour
// rester testable et réutilisable (ex. une question envoyée depuis un autre écran).
import { getAppHost, loadModuleLlmTools, type LlmTool } from '../registry';
import { assistant, pushEntry } from './state';
import { relayChat } from './api';
import { compactHistory, runTurn } from './harness';
import { buildSystemPrompt, loadSkillList, type ScreenContext } from './prompt';
import { historyBudget, labelOf, toolContext } from './context';
import { loadScreens } from './screens';
import { genericTools } from './tools/generic';
import { navigationTools } from './tools/navigation';
import { $gettext } from '../../i18n';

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
  pushEntry('user', text);
  const userMessage = { role: 'user' as const, content: text };
  assistant.history.push(userMessage);
  try {
    const [tools, skills, screenContext] = await Promise.all([loadTools(), loadSkillList(), currentScreenContext()]);
    compactHistory(assistant.history, historyBudget());
    const answer = await runTurn({
      systemPrompt: buildSystemPrompt(screenContext, skills),
      history: assistant.history,
      tools,
      context: toolContext(),
      relay: relayChat,
      events: { onTrace: (trace) => pushEntry('trace', trace) },
    });
    pushEntry('assistant', answer || $gettext("Je n'ai pas de réponse à donner."));
  } catch (error: any) {
    pushEntry('error', String(error?.message || error));
    // Le tour inachevé (question, appels d'outils sans réponse finale) est retiré de l'historique
    // envoyé au modèle : une nouvelle tentative repart d'une conversation cohérente.
    const start = assistant.history.indexOf(userMessage);
    if (start >= 0) assistant.history.splice(start);
  } finally {
    assistant.busy = false;
  }
}
