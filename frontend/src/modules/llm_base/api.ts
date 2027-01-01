// Appels du module llm_base à son backend (/api/llm, voir backend/app/modules/llm_base/routes.py).
import { apiFetch } from '../../services/api';
import type { ChatContext } from './prompt';
import type { LlmJsonSchema } from '../registry';

export interface LlmStatus {
  configured: boolean;
  allowed: boolean;
  is_admin: boolean;
  provider: string | null;
  model: string | null;
  /** Fenêtre de contexte du modèle, en jetons (null : inconnue, ou assistant non configuré). */
  context_window: number | null;
  /** Jetons par compte et par jour (0 : sans plafond) et consommation du jour. */
  daily_token_quota?: number;
  tokens_used_today?: number;
}

/** Message au format OpenAI, tel que le relais le transmet au fournisseur. */
export interface ApiMessage {
  role: 'user' | 'assistant' | 'tool';
  content?: string | null;
  tool_calls?: { id: string; type: 'function'; function: { name: string; arguments: string } }[];
  tool_call_id?: string;
  /** Tour de la question (message « user ») : local au navigateur, jamais envoyé au relais. */
  turn?: string;
}

export interface ToolDefinition {
  type: 'function';
  function: { name: string; description: string; parameters: LlmJsonSchema };
}

export async function fetchLlmStatus(): Promise<LlmStatus> {
  const response = await apiFetch('/api/llm/status');
  return response.json();
}

/** Message tel qu'envoyé au relais : sans `turn`, propre au navigateur. */
function withoutTurn(message: ApiMessage): ApiMessage {
  const sent = { ...message };
  delete sent.turn;
  return sent;
}

export async function relayChat(messages: ApiMessage[], tools: ToolDefinition[], context?: ChatContext): Promise<{ message: ApiMessage; finish_reason?: string }> {
  const response = await apiFetch('/api/llm/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ messages: messages.map(withoutTurn), tools: tools.length ? tools : undefined, context }),
  });
  return response.json();
}

/** POST d'un corps JSON : pour un texte qui ne doit pas finir dans une URL (journaux d'accès). */
export async function postJson<T>(url: string, body: unknown): Promise<T> {
  const response = await apiFetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  return response.json();
}

export async function fetchJson<T>(url: string): Promise<T> {
  const response = await apiFetch(url);
  return response.json();
}
