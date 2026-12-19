// Appels du module llm_base à son backend (/api/llm, voir backend/app/modules/llm_base/routes.py).
import { apiFetch } from '../../services/api';
import { $gettext } from '../../i18n';
import type { ChatContext } from './prompt';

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
  function: { name: string; description: string; parameters: Record<string, any> };
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body?.detail === 'string') return body.detail;
  } catch {
    // corps illisible : message générique ci-dessous
  }
  return $gettext("L'assistant ne répond pas (erreur %{status}).", { status: String(response.status) });
}

export async function fetchLlmStatus(): Promise<LlmStatus> {
  const response = await apiFetch('/api/llm/status');
  if (!response.ok) throw new Error(await errorMessage(response));
  return response.json();
}

export async function relayChat(messages: ApiMessage[], tools: ToolDefinition[], context?: ChatContext): Promise<{ message: ApiMessage; finish_reason?: string }> {
  const response = await apiFetch('/api/llm/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ messages: messages.map(({ turn: _turn, ...message }) => message), tools: tools.length ? tools : undefined, context }),
  });
  if (!response.ok) throw new Error(await errorMessage(response));
  return response.json();
}

/** POST d'un corps JSON : pour un texte qui ne doit pas finir dans une URL (journaux d'accès). */
export async function postJson<T>(url: string, body: unknown): Promise<T> {
  const response = await apiFetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error(await errorMessage(response));
  return response.json();
}

export async function fetchJson<T>(url: string): Promise<T> {
  const response = await apiFetch(url);
  if (!response.ok) throw new Error(await errorMessage(response));
  return response.json();
}
