// Contexte de l'écran envoyé au relais avec chaque requête. Le prompt système (rôle, périmètre,
// règles, glossaire, skills) n'est PAS composé ici : le relais le pose lui-même et refuse tout message
// « system » venu du navigateur (backend/app/modules/llm_base/prompt.py, spec §6.I) — sinon
// /api/llm/chat servirait d'accès généraliste au modèle à qui l'appellerait directement.
import { language } from '../../i18n';

export interface ScreenContext {
  screenTitle?: string | null;
  recordLabel?: string | null;
  resource?: string | null;
  recordId?: number | null;
}

/** Contexte au format du relais (ChatContext dans routes.py) : des données, jamais des consignes. */
export interface ChatContext {
  screen_title?: string | null;
  record_label?: string | null;
  resource?: string | null;
  record_id?: number | null;
  language: 'fr' | 'en';
}

export function chatContext(context: ScreenContext): ChatContext {
  return {
    screen_title: context.screenTitle || null,
    record_label: context.recordLabel || null,
    resource: context.resource || null,
    record_id: context.recordId || null,
    language: language.value === 'en' ? 'en' : 'fr',
  };
}
