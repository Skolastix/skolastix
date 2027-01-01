// Erreurs de l'API : une seule lecture pour toute l'application (audit d'architecture SEP-6 point 4,
// architecture.md § 18.J et § 15.AU).
//
// Le serveur répond toujours en échec par la même enveloppe (backend/app/core/errors.py) :
//
//   { "code": "PLACEMENT_CONFLICT", "message": "Conflit : …", "details": { "conflicts": [...] } }
//
// `apiFetch` (services/api.ts) transforme toute réponse en échec en `ApiError`, lue ici une fois :
// les écrans affichent `error.message` et reconnaissent un cas par `error.code`, jamais en relisant le
// corps de la réponse. Les comportements propres à un code (fenêtre de conflit, rechargement…) sont
// enregistrés par les modules (services/errorBehaviors.ts).
//
// Les anciennes formes de corps (`{detail: "texte"}`, `{detail: {code, message}}`,
// `{detail: {confirmation_required}}`, liste de Pydantic, `{detail, conflicts}`) sont encore lues :
// un serveur plus ancien que l'interface, ou une réponse fabriquée sans le serveur, donnent la même
// `ApiError`.
import { $gettext, $ngettext } from '../i18n';

/** Un champ refusé par la validation du serveur (`VALIDATION_ERROR`, `details.fields`). */
export interface ValidationFieldError {
  field: string;
  label: string;
  message: string;
}

/** Données structurées propres au code d'une erreur (`details` de l'enveloppe). */
export type ApiErrorDetails = Record<string, unknown>;

export interface ApiErrorInit {
  status: number;
  code: string;
  details?: ApiErrorDetails;
}

/** Codes dérivés d'un statut, comme le serveur le fait pour une erreur levée sans code. */
const STATUS_CODES: Record<number, string> = {
  400: 'BAD_REQUEST', 401: 'UNAUTHORIZED', 403: 'FORBIDDEN', 404: 'NOT_FOUND', 405: 'METHOD_NOT_ALLOWED',
  409: 'CONFLICT', 413: 'PAYLOAD_TOO_LARGE', 422: 'UNPROCESSABLE', 423: 'LOCKED', 428: 'PRECONDITION_REQUIRED',
  429: 'TOO_MANY_REQUESTS', 500: 'INTERNAL_ERROR', 501: 'NOT_IMPLEMENTED', 502: 'BAD_GATEWAY',
  503: 'SERVICE_UNAVAILABLE', 504: 'GATEWAY_TIMEOUT',
};

export function codeForStatus(status: number): string {
  return STATUS_CODES[status] || (status >= 500 || status === 0 ? 'INTERNAL_ERROR' : 'BAD_REQUEST');
}

/** Réponse en échec de l'API : statut HTTP, code stable, message (déjà traduit) et détails. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: ApiErrorDetails;
  /** Vrai une fois qu'un comportement enregistré pour son code l'a prise en charge (fenêtre de
   *  conflit ouverte, données rechargées…) : l'écran n'a plus à l'afficher. */
  handled = false;

  constructor(message: string, init: ApiErrorInit) {
    super(message);
    this.name = 'ApiError';
    this.status = init.status;
    this.code = init.code;
    this.details = init.details || {};
  }

  /** Champs refusés par la validation (`VALIDATION_ERROR`), vide sinon. */
  get fields(): ValidationFieldError[] {
    return Array.isArray(this.details.fields) ? (this.details.fields as ValidationFieldError[]) : [];
  }

  /** L'erreur lue dans un corps de réponse déjà décodé (toutes les formes, voir l'en-tête). */
  static fromBody(status: number, body: unknown, fallback?: string): ApiError {
    const data: ApiErrorDetails = isObject(body) ? body : {};
    const defaultMessage = fallback || $gettext('La requête a échoué (%{status}).', { status });
    const detail = data.detail;

    // Enveloppe du serveur.
    if (typeof data.code === 'string') {
      const message = typeof data.message === 'string' && data.message ? data.message
        : typeof detail === 'string' && detail ? detail : defaultMessage;
      return new ApiError(message, { status, code: data.code, details: isObject(data.details) ? data.details : {} });
    }
    // Anciennes formes.
    if (Array.isArray(detail)) {
      const fields = detail.map((entry: unknown) => {
        const item: ApiErrorDetails = isObject(entry) ? entry : {};
        const name = Array.isArray(item.loc) ? String(item.loc[item.loc.length - 1] ?? '') : '';
        return { field: name, label: name, message: String(item.msg ?? entry) };
      });
      return new ApiError(fields.map(f => f.message).join('\n') || defaultMessage, { status, code: 'VALIDATION_ERROR', details: { fields } });
    }
    if (isObject(detail)) {
      const spec = detail.confirmation_required;
      if (isObject(spec)) {
        return new ApiError(String(spec.title || defaultMessage), {
          status, code: 'CONFIRMATION_REQUIRED', details: { confirmation_required: spec },
        });
      }
      const { code, message, ...rest } = detail;
      return new ApiError(typeof message === 'string' && message ? message : defaultMessage, {
        status, code: typeof code === 'string' ? code : codeForStatus(status), details: rest,
      });
    }
    const message = typeof detail === 'string' && detail ? detail : defaultMessage;
    if (Array.isArray(data.conflicts)) {
      return new ApiError(message, { status, code: 'PLACEMENT_CONFLICT', details: { conflicts: data.conflicts } });
    }
    return new ApiError(message, { status, code: codeForStatus(status) });
  }

  /** L'erreur d'une réponse en échec ; le corps est lu sur une copie quand c'est possible. */
  static async fromResponse(response: Response, fallback?: string): Promise<ApiError> {
    let body: unknown = null;
    try {
      const source = typeof response.clone === 'function' ? response.clone() : response;
      body = await source.json();
    } catch {
      // Corps absent ou non JSON (proxy, page d'erreur du serveur web) : message par défaut.
    }
    return ApiError.fromBody(response.status, body, fallback || response.statusText || undefined);
  }
}

function isObject(value: unknown): value is ApiErrorDetails {
  return !!value && typeof value === 'object' && !Array.isArray(value);
}

/** Vrai pour une `ApiError` (et, si `code` est donné, de ce code). */
export function isApiError(error: unknown, code?: string): error is ApiError {
  return error instanceof ApiError && (code === undefined || error.code === code);
}

/** Message à montrer pour une erreur quelconque (`ApiError`, `Error`, autre). */
export function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

/** Notification d'un enregistrement refusé dont les champs en erreur sont montrés à leur place (sous
 *  le champ de la fiche, dans la cellule d'une liste) : une phrase courte qui ne répète pas leurs
 *  messages, suivie des messages des champs cités qui n'ont pas d'autre place (non affichés), un par
 *  ligne. Partagée par la fiche (form/useFormState.ts) et l'édition en ligne (list/useInlineEdit.ts). */
export function fieldRefusalSummary(placedCount: number, otherMessages: string[]): string {
  const summary = $ngettext(
    'Enregistrement refusé : un champ est à corriger.',
    'Enregistrement refusé : %{count} champs sont à corriger.',
    placedCount,
    { count: placedCount },
  );
  return [summary, ...new Set(otherMessages)].join('\n');
}
