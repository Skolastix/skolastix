"""
Erreurs de l'application : codes déclarés, classe de base `AppError` et enveloppe unique des
réponses en échec (audit d'architecture SEP-6 point 4 ; architecture.md § 18.J).

**L'enveloppe.** Toute réponse en échec de l'API a la même forme, quelle que soit la route ou le
module :

    {"code": "PLACEMENT_CONFLICT", "message": "Conflit : …", "details": {"conflicts": [...]},
     "detail": "Conflit : …"}

- `code` : identifiant stable, en majuscules, que l'interface reconnaît sans lire le texte ;
- `message` : phrase lisible, déjà traduite dans la langue de l'utilisateur ;
- `details` : données structurées propres au code (cours qui gênent, champs invalides, choix à
  confirmer…), `{}` sinon ;
- `detail` : **clé de transition**, égale au message, pour un client pas encore migré (scripts,
  anciennes interfaces). L'interface du dépôt ne la lit plus ; elle disparaîtra.

**Les codes sont déclarés**, comme les paramètres système le sont par `declare_setting` : chaque
module déclare les siens (`declare_error_code`), avec leur statut HTTP et une description qui sert
aussi de message par défaut. La liste (`declared_error_codes()`) documente le contrat d'API, et un
test vérifie que tout code levé dans le code source est déclaré (`tests/test_error_codes.py`).

**Lever une erreur.** Une exception métier hérite d'`AppError` et nomme son code une fois pour
toutes (le statut vient de la déclaration). La couche modèle ne connaît pas FastAPI : elle lève une
`AppError` (ou une `ValueError`, convention historique, ramenée à `VALIDATION_ERROR`), jamais une
`HTTPException`. Une route peut lever `AppError(message, code=…, details=…)` directement.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Any, Mapping, Optional

from backend.app.core.i18n import N_, gettext


@dataclass(frozen=True)
class ErrorCode:
    code: str
    status: int
    description: str
    module: str


_CODES: dict[str, ErrorCode] = {}


def _caller_module() -> str:
    # Cadre de l'appelant de `declare_error_code` (inspect.stack() relirait le source de chaque cadre).
    return sys._getframe(2).f_globals.get("__name__", "?")


def declare_error_code(code: str, status: int, description: str) -> str:
    """
    Déclare un code d'erreur de l'API : son statut HTTP et une description (texte à traduire,
    marqué `N_`), qui sert de message quand l'erreur n'en porte pas. Retourne le code, pour en faire
    une constante ou l'attribut `code` d'une exception. Redéclarer un code à l'identique est sans
    effet (rechargement d'un module) ; le déclarer autrement, ou depuis un autre module, est refusé.
    """
    if not code or code.upper() != code or " " in code:
        raise ValueError(f"Code d'erreur invalide : {code!r} (majuscules et soulignés).")
    module = _caller_module()
    declared = _CODES.get(code)
    if declared and (declared.module, declared.status) != (module, status):
        raise ValueError(f"Code d'erreur « {code} » déjà déclaré par {declared.module} (statut {declared.status}).")
    _CODES[code] = ErrorCode(code, status, description, module)
    return code


def declared_error_codes() -> list[ErrorCode]:
    """Tous les codes déclarés par le socle et les modules chargés, triés par code."""
    return sorted(_CODES.values(), key=lambda entry: entry.code)


def error_code(code: str) -> Optional[ErrorCode]:
    return _CODES.get(code)


# --------------------------------------------------------------------------------------------
# Codes du socle
# --------------------------------------------------------------------------------------------

VALIDATION_ERROR = declare_error_code("VALIDATION_ERROR", 400, N_("Les données envoyées sont invalides."))
INTEGRITY_ERROR = declare_error_code(
    "INTEGRITY_ERROR", 400, N_("Cette opération viole une contrainte d'unicité ou de référence en base."))
# Règle d'unicité violée (core/models/unique.py) : le message est celui de la règle déclarée par le
# modèle (`_unique`), ou tiré des libellés des champs ; `details.constraint`, `details.columns`.
UNIQUE_VIOLATION = declare_error_code("UNIQUE_VIOLATION", 400, N_("Un enregistrement avec les mêmes valeurs existe déjà."))
ACCESS_DENIED = declare_error_code("ACCESS_DENIED", 403, N_("Accès refusé."))
UNSUPPORTED_OPERATION = declare_error_code("UNSUPPORTED_OPERATION", 405, N_("Opération non permise sur cette ressource."))
CONFIRMATION_REQUIRED = declare_error_code(
    "CONFIRMATION_REQUIRED", 409, N_("Cette opération a des effets à confirmer avant d'être appliquée."))
WRITE_TOKEN_STALE = declare_error_code(
    "WRITE_TOKEN_STALE", 409,
    N_("Les données ont été modifiées depuis votre dernier chargement (ex: une résolution automatique vient de se "
       "terminer). Rechargez la page avant de réessayer."))
MODULE_INACTIVE = declare_error_code("MODULE_INACTIVE", 403, N_("Ce module n'est pas activé dans cette base."))
INTERNAL_ERROR = declare_error_code("INTERNAL_ERROR", 500, N_("Erreur interne du serveur."))
# Session d'instance absente ou expirée (instance_session.py, database.py) : l'interface renvoie à la
# page de connexion. Distinct d'`UNAUTHORIZED` (401 sans code, ex. mot de passe incorrect).
NOT_AUTHENTICATED = declare_error_code("NOT_AUTHENTICATED", 401, N_("Vous n'êtes pas connecté."))

# Codes dérivés du statut d'une `HTTPException` levée sans code (`detail` simple texte) : un nom
# stable, indépendant de la version de Python (`http.HTTPStatus` renomme certains statuts).
STATUS_CODES: dict[int, str] = {
    400: declare_error_code("BAD_REQUEST", 400, N_("Requête invalide.")),
    401: declare_error_code("UNAUTHORIZED", 401, N_("Authentification refusée.")),
    403: declare_error_code("FORBIDDEN", 403, N_("Accès refusé.")),
    404: declare_error_code("NOT_FOUND", 404, N_("Élément introuvable.")),
    405: declare_error_code("METHOD_NOT_ALLOWED", 405, N_("Méthode non permise.")),
    409: declare_error_code("CONFLICT", 409, N_("Conflit avec l'état actuel des données.")),
    413: declare_error_code("PAYLOAD_TOO_LARGE", 413, N_("Envoi trop volumineux.")),
    422: declare_error_code("UNPROCESSABLE", 422, N_("Requête impossible à traiter.")),
    423: declare_error_code("LOCKED", 423, N_("Ressource verrouillée.")),
    428: declare_error_code("PRECONDITION_REQUIRED", 428, N_("Précondition requise.")),
    429: declare_error_code("TOO_MANY_REQUESTS", 429, N_("Trop de requêtes : réessayez dans un instant.")),
    500: INTERNAL_ERROR,
    501: declare_error_code("NOT_IMPLEMENTED", 501, N_("Fonction non disponible.")),
    502: declare_error_code("BAD_GATEWAY", 502, N_("Service intermédiaire injoignable.")),
    503: declare_error_code("SERVICE_UNAVAILABLE", 503, N_("Service momentanément indisponible.")),
    504: declare_error_code("GATEWAY_TIMEOUT", 504, N_("Délai dépassé.")),
}


def code_for_status(status: int) -> str:
    """Code d'une erreur levée sans code, dérivé de son statut (`BAD_REQUEST` ou `INTERNAL_ERROR`
    pour un statut rare)."""
    return STATUS_CODES.get(status) or ("BAD_REQUEST" if 400 <= status < 500 else "INTERNAL_ERROR")


# --------------------------------------------------------------------------------------------
# Classe de base
# --------------------------------------------------------------------------------------------

class AppError(Exception):
    """
    Erreur métier de l'application, traduite par le gestionnaire unique (core/error_handlers.py) en
    une réponse `{"code", "message", "details"}` avec le statut du code déclaré.

    Une sous-classe fixe son code (`code = declare_error_code(...)`) ; une erreur ponctuelle d'une
    route peut aussi le passer à la construction (`AppError(message, code=…, details={...})`, par
    exemple le code `SOLVE_LEASE_LOST` du module de calcul). `message` : texte déjà traduit (`_()`), ou texte du catalogue traduit à la
    réponse ; sans message, la description du code. `details` : données structurées propres au code
    (sérialisables en JSON), que l'interface lit sans analyser le texte.
    """

    code: str = "BAD_REQUEST"

    def __init__(self, message: Optional[str] = None, *, code: Optional[str] = None,
                 details: Optional[Mapping[str, Any]] = None):
        if code is not None:
            self.code = code
        declared = _CODES.get(self.code)
        self.message = message or (declared.description if declared else self.code)
        self.details: dict[str, Any] = dict(details or {})
        super().__init__(self.message)

    @property
    def status(self) -> int:
        declared = _CODES.get(self.code)
        return declared.status if declared else 400


class RecordNotFoundError(AppError):
    """Enregistrement absent ou hors de portée de l'utilisateur (lecture filtrée par ses droits)."""
    code = "NOT_FOUND"


class FieldValidationError(AppError, ValueError):
    """
    Valeurs refusées champ par champ par la couche modèle (bornes `min`/`max` déclarées, voir
    core/models/bounds.py) : même code et même forme que le refus de Pydantic (`VALIDATION_ERROR`,
    `details.fields: [{field, label, message}]`), pour que la fiche et la cellule d'une liste
    l'affichent sous le champ ; statut 400 (celui du code). Hérite aussi de `ValueError` : le code qui
    attrape les erreurs de validation métier (import générique, assistants) la traite comme elles.
    """
    code = VALIDATION_ERROR

    def __init__(self, fields: list[dict[str, Any]]):
        self.fields: list[dict[str, Any]] = [dict(entry) for entry in fields]
        message = "\n".join(dict.fromkeys(str(entry["message"]) for entry in self.fields))
        super().__init__(message or None, details={"fields": self.fields})

    def within(self, field: str) -> "FieldValidationError":
        """Le même refus, rapporté au champ `field` du parent : une ligne d'une liste intégrée
        (one2many possédé) est refusée sous la liste, comme le premier segment du `loc` de Pydantic."""
        return FieldValidationError([{**entry, "field": field} for entry in self.fields])


class ConfirmationRequiredError(AppError):
    """
    L'opération a des effets à confirmer avant d'être appliquée (architecture.md § 33.F et § 15.AJ :
    enregistrement, suppression avec impact) : rien n'est écrit ; `details.confirmation_required`
    porte les choix à présenter, que l'interface renvoie dans `?confirmations=`.
    """
    code = CONFIRMATION_REQUIRED

    def __init__(self, spec: Mapping[str, Any]):
        super().__init__(spec.get("title") or None, details={"confirmation_required": dict(spec)})


# --------------------------------------------------------------------------------------------
# Enveloppe
# --------------------------------------------------------------------------------------------

def error_body(code: str, message: Optional[str] = None, details: Optional[Mapping[str, Any]] = None) -> dict:
    """Corps d'une réponse en échec, message traduit s'il figure tel quel au catalogue. `detail`
    (égal au message) est la clé de transition (voir la docstring du fichier)."""
    if not message:
        declared = _CODES.get(code)
        message = declared.description if declared else code
    message = gettext(message)
    return {"code": code, "message": message, "details": dict(details or {}), "detail": message}


def error_response(status: int, code: str, message: Optional[str] = None,
                   details: Optional[Mapping[str, Any]] = None, headers: Optional[Mapping[str, str]] = None):
    """Réponse JSON en échec, pour les rares endroits hors des gestionnaires d'exceptions (middlewares)."""
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=status, content=error_body(code, message, details), headers=dict(headers or {}) or None)
