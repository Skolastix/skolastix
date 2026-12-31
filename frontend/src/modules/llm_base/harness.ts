// Harnais de l'assistant (spec §6.C) : la boucle qui fait dialoguer la conversation, le relais et les
// outils. Les outils s'exécutent ici, dans le navigateur, avec les droits de l'utilisateur ; leurs
// résultats sont renvoyés au modèle jusqu'à ce qu'il réponde par du texte.
//
// Fonctions pures autant que possible (le relais et les outils sont passés en paramètres) : la boucle
// se teste sans serveur ni modèle (harness.test.ts).
import type { LlmJsonSchema, LlmTool, LlmToolArgs, LlmToolContext } from '../registry';
import type { ApiMessage, ToolDefinition } from './api';
import { $gettext } from '../../i18n';
import { isRecord } from '../../utils/records';

/** Nombre maximal d'appels au modèle pour une même question (spec §6.C). */
export const MAX_ROUNDS = 8;

export type RelayFn = (messages: ApiMessage[], tools: ToolDefinition[]) => Promise<{ message: ApiMessage }>;

export interface TurnEvents {
  /** Un outil vient d'être exécuté : trace à afficher. */
  onTrace?: (text: string) => void;
}

export function toolDefinitions(tools: LlmTool[]): ToolDefinition[] {
  return tools.map((tool) => ({ type: 'function', function: { name: tool.name, description: tool.description, parameters: tool.parameters } }));
}

// --- Vérification des paramètres contre le schéma JSON de l'outil (sous-ensemble utile) ----------

function typeMatches(expected: string, value: unknown): boolean {
  switch (expected) {
    case 'string': return typeof value === 'string';
    case 'integer': return typeof value === 'number' && Number.isInteger(value);
    case 'number': return typeof value === 'number' && Number.isFinite(value);
    case 'boolean': return typeof value === 'boolean';
    case 'array': return Array.isArray(value);
    case 'object': return typeof value === 'object' && value !== null && !Array.isArray(value);
    case 'null': return value === null;
    default: return true;
  }
}

/** Message d'erreur pour le modèle, ou null si les paramètres conviennent. */
export function validateArgs(schema: LlmJsonSchema, args: unknown): string | null {
  if (typeof args !== 'object' || args === null || Array.isArray(args)) return 'les paramètres doivent former un objet JSON';
  const record = args as Record<string, unknown>;
  for (const name of schema.required || []) {
    if (record[name] === undefined || record[name] === null) return `paramètre obligatoire manquant : ${name}`;
  }
  const properties: Record<string, LlmJsonSchema> = schema.properties || {};
  for (const [name, value] of Object.entries(record)) {
    const property = properties[name];
    if (!property) {
      if (schema.additionalProperties === false) return `paramètre inconnu : ${name}`;
      continue;
    }
    if (value === null || value === undefined) continue;
    const types: string[] = Array.isArray(property.type) ? property.type : property.type ? [property.type] : [];
    if (types.length && !types.some((type) => typeMatches(type, value))) return `type attendu pour ${name} : ${types.join(' ou ')}`;
    if (property.enum && !property.enum.includes(value)) return `valeur non admise pour ${name} : ${JSON.stringify(value)}`;
  }
  return null;
}

// --- Exécution d'un appel d'outil -----------------------------------------------------------------

/** Sérialise un résultat d'outil dans le budget ; au-delà, une consigne plutôt qu'une coupure muette. */
export function serializeResult(result: unknown, budget: number): string {
  const text = typeof result === 'string' ? result : JSON.stringify(result ?? null);
  if (text.length <= budget) return text;
  return JSON.stringify({
    error: `Résultat trop volumineux (${text.length} caractères pour un budget de ${budget}) : affinez le domaine, demandez moins de champs (fields), passez à la page suivante (offset) ou agrégez (aggregate).`,
  });
}

export async function executeToolCall(
  call: NonNullable<ApiMessage['tool_calls']>[number],
  tools: Map<string, LlmTool>,
  context: LlmToolContext,
): Promise<{ content: string; trace: string }> {
  const name = call.function.name;
  const tool = tools.get(name);
  if (!tool) return { content: JSON.stringify({ error: `Outil inconnu : ${name}.` }), trace: $gettext('Outil inconnu : %{name}', { name }) };
  let args: LlmToolArgs;
  try {
    args = call.function.arguments ? JSON.parse(call.function.arguments) : {};
  } catch {
    return { content: JSON.stringify({ error: 'Paramètres illisibles : JSON invalide.' }), trace: name };
  }
  const invalid = validateArgs(tool.parameters, args);
  if (invalid) return { content: JSON.stringify({ error: `Paramètres invalides : ${invalid}.` }), trace: name };
  try {
    const result = await tool.execute(args, context);
    let trace = name;
    try {
      trace = tool.summarize ? tool.summarize(args, result) : name;
    } catch {
      // trace facultative
    }
    return { content: serializeResult(result, context.budget), trace };
  } catch (error: unknown) {
    // Erreur de l'outil (droit refusé, ressource inconnue…) : renvoyée au modèle, qui peut se corriger.
    return { content: JSON.stringify({ error: String((isRecord(error) && error.message) || error) }), trace: name };
  }
}

// --- La boucle ------------------------------------------------------------------------------------

/**
 * Un tour de conversation : la question est déjà dans `history` (dernier message). Ajoute à
 * `history` les réponses du modèle et les résultats des outils, et renvoie le texte final.
 */
export async function runTurn(options: {
  history: ApiMessage[];
  tools: LlmTool[];
  context: LlmToolContext;
  relay: RelayFn;
  events?: TurnEvents;
  maxRounds?: number;
}): Promise<string> {
  const { history, tools, context, relay, events } = options;
  const byName = new Map(tools.map((tool) => [tool.name, tool]));
  const definitions = toolDefinitions(tools);
  const maxRounds = options.maxRounds ?? MAX_ROUNDS;
  for (let round = 0; round < maxRounds; round += 1) {
    // Pas de prompt système ici : le relais le compose et le pose lui-même (prompt.ts). Une copie de
    // l'historique : le harnais continue d'y ajouter des messages après l'envoi.
    const { message } = await relay([...history], definitions);
    const calls = message.tool_calls || [];
    history.push(calls.length
      ? { role: 'assistant', content: message.content ?? null, tool_calls: calls }
      : { role: 'assistant', content: message.content ?? '' });
    if (!calls.length) return message.content || '';
    for (const call of calls) {
      const { content, trace } = await executeToolCall(call, byName, context);
      history.push({ role: 'tool', tool_call_id: call.id, content });
      events?.onTrace?.(trace);
    }
  }
  const stop = $gettext("Je n'ai pas pu terminer : la question a demandé trop d'étapes. Reformulez-la plus précisément.");
  history.push({ role: 'assistant', content: stop });
  return stop;
}

/**
 * Allège l'historique quand il approche de la fenêtre du modèle : les résultats d'outils des tours
 * précédents sont remplacés par une mention, les questions et réponses restent.
 */
export function compactHistory(history: ApiMessage[], maxChars: number): ApiMessage[] {
  const REMOVED = '[résultat retiré pour faire de la place]';
  const size = () => history.reduce((total, message) => total + JSON.stringify(message).length, 0);
  const lastUser = history.map((m) => m.role).lastIndexOf('user');
  for (let i = 0; i < lastUser && size() > maxChars; i += 1) {
    if (history[i].role === 'tool' && history[i].content !== REMOVED) history[i] = { ...history[i], content: REMOVED };
  }
  // Encore trop long : on retire les échanges les plus anciens, un par un, jamais la question en cours.
  while (size() > maxChars) {
    const secondUser = history.findIndex((m, index) => index > 0 && m.role === 'user');
    if (secondUser <= 0) break;
    history.splice(0, secondUser);
  }
  return history;
}
