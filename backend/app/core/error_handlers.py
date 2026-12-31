"""
Traduction en réponses HTTP des exceptions métier de la couche modèle (voir architecture.md §18.J).
La couche modèle ne connaît pas FastAPI : `base.py` lève `ValueError`, `AccessDeniedError`,
`UnsupportedOperationError`… jamais `HTTPException` — c'est ici que le statut est décidé, une fois
pour toutes les routes.

**Une seule enveloppe** (audit d'architecture SEP-6 point 4, core/errors.py) : toute réponse en
échec est `{"code", "message", "details"}` (plus `detail`, clé de transition égale au message),
message traduit dans la langue de l'utilisateur. Une `AppError` (socle ou module) porte son code
déclaré et ses détails ; `ValueError` devient `VALIDATION_ERROR` (400), `IntegrityError`
`UNIQUE_VIOLATION` (400, message de la règle d'unicité) ou `INTEGRITY_ERROR` (400), une erreur de Pydantic `VALIDATION_ERROR` (422) avec `details.fields` ;
une `HTTPException` garde son code, ou en reçoit un dérivé de son statut (`NOT_FOUND`…) ; toute
autre exception, un bug, `INTERNAL_ERROR` (500), sans rien de l'exception interne.

**Pourquoi centraliser plutôt qu'un try/except par endpoint** : chaque endpoint générique répétait
la même cascade de branches, terminée par un `except Exception` fourre-tout qui transformait
N'IMPORTE QUELLE exception en 400. Un `AttributeError`, un `KeyError`, une erreur SQLAlchemy —
c'est-à-dire un BUG SERVEUR — était annoncé au client comme « votre requête est invalide », sans
trace dans les logs, sans 500 pour la supervision, avec le texte de l'exception interne renvoyé tel
quel. Les vrais défauts se déguisaient en erreurs de saisie.

Ici, seules les exceptions qui SIGNIFIENT quelque chose côté client sont traduites. Tout le reste
remonte en 500 avec sa traceback, ce qui est le comportement correct pour un bug.

`ValueError` = erreur de validation métier : convention explicite du projet (une centaine
d'occurrences dans `backend/app/core/models/`, voir aussi la docstring d'`AccessDeniedError`), pas une
interception opportuniste.
"""
import logging

from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from backend.app.core.errors import (
    INTEGRITY_ERROR,
    INTERNAL_ERROR,
    VALIDATION_ERROR,
    AppError,
    code_for_status,
    error_body,
    error_code,
)
from backend.app.core.i18n import _, translate_detail
from backend.app.core.models.unique import unique_violation_error

logger = logging.getLogger(__name__)


def _response(status: int, code: str, message, details=None, headers=None) -> JSONResponse:
    if error_code(code) is None:
        # Le test des codes (tests/test_error_codes.py) l'interdit ; ici, on répond quand même.
        logger.warning("Code d'erreur non déclaré : %s", code)
    return JSONResponse(status_code=status, content=error_body(code, message, details), headers=headers)


async def app_error_handler(request, exc: AppError):
    """Erreur métier déclarée (`AppError` et ses sous-classes, du socle et des modules) : son code,
    son statut, son message traduit et ses détails."""
    return _response(exc.status, exc.code, exc.message, exc.details)


async def value_error_handler(request, exc: ValueError):
    """`ValueError` = erreur de validation métier, convention du projet (docstring du fichier)."""
    return _response(400, VALIDATION_ERROR, str(exc))


async def http_exception_handler(request, exc):
    """
    `HTTPException` des routes : même statut et mêmes en-têtes, dans l'enveloppe. Son `detail` peut
    être un texte (code dérivé du statut : `NOT_FOUND`…) ou un objet qui porte son code
    (`{"code": "NOT_AUTHENTICATED"}`, `{"code", "message", …}` : les autres clés vont dans
    `details`).
    """
    detail = exc.detail
    headers = getattr(exc, "headers", None)
    if isinstance(detail, dict) and isinstance(detail.get("code"), str):
        extra = {key: value for key, value in detail.items() if key not in ("code", "message")}
        return _response(exc.status_code, detail["code"], detail.get("message"), extra, headers)
    message = detail if isinstance(detail, str) else None
    if message == _status_phrase(exc.status_code):
        # Levée sans texte (`HTTPException(413)`) : Starlette y met la formule anglaise du statut ;
        # la description du code, traduite, la remplace.
        message = None
    return _response(exc.status_code, code_for_status(exc.status_code), message, None, headers)


def _status_phrase(status: int):
    from http import HTTPStatus

    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return None


async def internal_error_handler(request, exc: Exception):
    """Exception inattendue (un bug) : 500 dans l'enveloppe, sans rien de l'exception elle-même.
    Starlette la relance après la réponse : la pile d'appels reste au journal du serveur."""
    return _response(500, INTERNAL_ERROR, None)


async def integrity_error_handler(request, exc: IntegrityError):
    """
    Violation de contrainte SQL (unicité, clé étrangère). `str(exc)` contient la requête et ses
    paramètres : journalisé, jamais renvoyé au client — un message d'erreur ne doit pas exposer le
    schéma. 400 plutôt que 409, pour ne pas changer le contrat déjà connu du frontend.

    Une violation d'unicité est reconnue (core/models/unique.py, par le nom de la contrainte sous
    PostgreSQL, par la table et les colonnes sous SQLite) : code `UNIQUE_VIOLATION` et message de la
    règle déclarée par le modèle (`_unique`), ou tiré des libellés des champs. `create()`/`update()`
    la traduisent déjà ; ce gestionnaire couvre une violation survenue à une autre écriture.
    """
    logger.warning("Violation de contrainte d'intégrité sur %s : %s", request.url.path, exc)
    violation = unique_violation_error(exc)
    if violation is not None:
        return _response(violation.status, violation.code, violation.message, violation.details)
    return _response(400, INTEGRITY_ERROR, None)


def _resource_model_for_path(path: str):
    """Modèle visé par une route (`/api/generic/<ressource>[/<id>]`, `/api/solver/courses/<id>/…`) :
    le premier segment du chemin qui est une ressource connue, sinon None."""
    from backend.app.core.api.generic import MODEL_MAP
    for segment in path.strip("/").split("/"):
        if segment in MODEL_MAP:
            return MODEL_MAP[segment]
    return None


def _field_label(model, field: str) -> str:
    """Libellé du champ tel que l'affichent les formulaires (`info["label"]`, le `title` du schéma de
    l'API), traduit ; à défaut, le nom du champ."""
    if model is not None:
        try:
            from backend.app.core.api.generic import make_pydantic_model
            title = make_pydantic_model(model).model_fields.get(field).title
            if title:
                return translate_detail(str(title))
        except Exception:  # noqa: BLE001 — un libellé introuvable ne doit jamais masquer l'erreur d'origine
            logger.debug("Libellé introuvable pour %s.%s", getattr(model, "__name__", model), field)
    return field


def _describe_validation_error(error: dict, label: str) -> str:
    """Une erreur de validation Pydantic en une phrase, avec le libellé du champ (types de Pydantic 2)."""
    kind = error.get("type", "")
    ctx = error.get("ctx") or {}
    if kind == "missing":
        return _("Le champ « {label} » est obligatoire.", label=label)
    if kind in ("string_too_short",) and ctx.get("min_length") == 1:
        return _("Le champ « {label} » est obligatoire.", label=label)
    if kind == "string_too_short":
        return _("Le champ « {label} » doit compter au moins {count} caractères.", label=label, count=ctx.get("min_length"))
    if kind == "string_too_long":
        return _("Le champ « {label} » ne peut pas dépasser {count} caractères.", label=label, count=ctx.get("max_length"))
    if kind in ("int_parsing", "int_type", "int_from_float"):
        return _("Le champ « {label} » attend un nombre entier.", label=label)
    if kind in ("float_parsing", "float_type", "decimal_parsing"):
        return _("Le champ « {label} » attend un nombre.", label=label)
    if kind in ("bool_parsing", "bool_type"):
        return _("Le champ « {label} » attend oui ou non.", label=label)
    if kind in ("date_parsing", "date_from_datetime_parsing", "date_type"):
        return _("Le champ « {label} » attend une date.", label=label)
    if kind in ("datetime_parsing", "datetime_type", "time_parsing", "time_type"):
        return _("Le champ « {label} » attend une date ou une heure valide.", label=label)
    if kind in ("greater_than_equal", "greater_than"):
        return _("Le champ « {label} » doit valoir au moins {limit}.", label=label, limit=ctx.get("ge", ctx.get("gt")))
    if kind in ("less_than_equal", "less_than"):
        return _("Le champ « {label} » doit valoir au plus {limit}.", label=label, limit=ctx.get("le", ctx.get("lt")))
    if kind in ("enum", "literal_error"):
        return _("Valeur non permise pour le champ « {label} ».", label=label)
    if kind in ("list_type", "dict_type", "model_type", "model_attributes_type"):
        return _("Le champ « {label} » n'a pas la forme attendue.", label=label)
    if kind == "value_error":
        # Erreur levée par un validateur : son message (« Value error, … ») est déjà une phrase.
        message = str(error.get("msg", "")).removeprefix("Value error, ")
        return _("Champ « {label} » : {message}", label=label, message=translate_detail(message))
    if kind == "json_invalid":
        return _("La requête envoyée n'est pas lisible (JSON invalide).")
    return _("Valeur invalide pour le champ « {label} ».", label=label)


async def request_validation_error_handler(request, exc):
    """
    Erreur de validation des données reçues (422, Pydantic) : `VALIDATION_ERROR`, une phrase par
    champ, en clair, dans la langue de l'utilisateur, avec le libellé du champ (« Le champ « Nom du
    site » est obligatoire. ») plutôt que le message brut de Pydantic (« body.name : Field
    required »). `message` : les phrases, une par ligne ; `details.fields` : `[{field, label,
    message}]`, pour placer chaque message à côté de son champ ; `details.errors` : le détail
    technique de Pydantic (journal, outils).
    """
    from fastapi.encoders import jsonable_encoder

    model = _resource_model_for_path(request.url.path)
    fields = []
    for error in exc.errors():
        location = [str(part) for part in error.get("loc", ()) if part not in ("body", "query", "path", "header")]
        field = location[0] if location else ""
        label = _field_label(model, field) if field else _("valeur")
        fields.append({"field": field, "label": label, "message": _describe_validation_error(error, label)})
    message = "\n".join(dict.fromkeys(entry["message"] for entry in fields)) or _("Les données envoyées sont invalides.")
    errors = jsonable_encoder(exc.errors(), custom_encoder={Exception: str})
    return _response(422, VALIDATION_ERROR, message, {"fields": fields, "errors": errors})


def register_exception_handlers(app) -> None:
    """
    Appelé une fois depuis main.py. Fonction séparée pour être testable sur une app jetable.
    Starlette résout par la classe la plus spécifique (ordre du MRO) : une `AppError` qui hérite
    aussi de `ValueError` (`PlacementConflictError`) prend le gestionnaire d'`AppError`.
    """
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(ValueError, value_error_handler)
    app.add_exception_handler(IntegrityError, integrity_error_handler)
    from fastapi.exceptions import RequestValidationError
    app.add_exception_handler(RequestValidationError, request_validation_error_handler)
    from starlette.exceptions import HTTPException as StarletteHTTPException
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, internal_error_handler)
