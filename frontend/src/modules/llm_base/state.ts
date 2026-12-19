// État du module llm_base : panneau, configuration lue sur le serveur, conversation.
//
// La conversation vit dans le navigateur seulement (spec §6.C) : en mémoire, et dans le
// sessionStorage pour survivre à un rechargement de page. Elle est propre à la base et au compte
// (clé de stockage), effacée par le bouton du panneau, et à la déconnexion (NotebooksTree.vue vide le
// sessionStorage). Rien n'est gardé côté serveur.
import { reactive, watch } from 'vue';
import type { ApiMessage, LlmStatus } from './api';

export type EntryKind = 'user' | 'assistant' | 'trace' | 'error';

export interface Entry {
  id: number;
  kind: EntryKind;
  text: string;
}

/** Largeur par défaut du panneau ; bornes : 320 px, et 60 % de la fenêtre (spec §7). */
export const DEFAULT_PANEL_WIDTH = 420;
export const MIN_PANEL_WIDTH = 320;
export const MAX_PANEL_RATIO = 0.6;

export const assistant = reactive({
  open: false,
  width: DEFAULT_PANEL_WIDTH,
  status: null as LlmStatus | null,
  statusError: '',
  entries: [] as Entry[],
  /** Historique envoyé au modèle (format OpenAI), résultats d'outils compris. */
  history: [] as ApiMessage[],
  busy: false,
  storageKey: '',
});

let nextId = 1;

export function pushEntry(kind: EntryKind, text: string): void {
  assistant.entries.push({ id: nextId++, kind, text });
}

/**
 * Trace d'un outil (« Lu : cours (28) ») : les traces successives d'une même question tiennent sur une
 * ligne, le verbe n'étant pas répété (« Lu : cours (28) · matières (12) · Calculé : TRMD (9) »).
 */
export function mergeTrace(line: string, trace: string): string {
  const verbOf = (text: string) => /^([^:]{1,30}) : /.exec(text)?.[1];
  const segments = line.split(' · ');
  let lastVerb: string | undefined;
  for (const segment of segments) lastVerb = verbOf(segment) ?? lastVerb;
  const verb = verbOf(trace);
  return `${line} · ${verb && verb === lastVerb ? trace.slice(verb.length + 3) : trace}`;
}

export function appendTrace(trace: string): void {
  const last = assistant.entries[assistant.entries.length - 1];
  if (last?.kind === 'trace') {
    last.text = mergeTrace(last.text, trace);
    saveConversation();
  } else {
    pushEntry('trace', trace);
  }
}

export function clearConversation(): void {
  assistant.entries.splice(0);
  assistant.history.splice(0);
}

/**
 * Recharge la conversation de cette base et de ce compte, puis la sauvegarde à chaque changement.
 * Une conversation déjà commencée (question posée avant que l'identité du compte soit connue) est
 * gardée telle quelle : l'effacer ici retirerait la question en cours d'envoi.
 */
export function bindStorage(key: string): void {
  assistant.storageKey = key;
  if (assistant.entries.length || assistant.history.length) {
    saveConversation();
    return;
  }
  try {
    const raw = sessionStorage.getItem(key);
    if (raw) {
      const saved = JSON.parse(raw);
      for (const entry of saved.entries || []) pushEntry(entry.kind, entry.text);
      assistant.history.push(...(saved.history || []));
    }
  } catch {
    sessionStorage.removeItem(key);
  }
}

function saveConversation(): void {
  if (!assistant.storageKey) return;
  try {
    sessionStorage.setItem(assistant.storageKey, JSON.stringify({
      entries: assistant.entries.map(({ kind, text }) => ({ kind, text })),
      history: assistant.history,
    }));
  } catch {
    // Stockage plein : la conversation reste en mémoire pour cette page.
  }
}

watch(() => [assistant.entries.length, assistant.history.length], saveConversation);
