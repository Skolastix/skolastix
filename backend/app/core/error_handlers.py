"""
Traduction en réponses HTTP des exceptions métier de la couche modèle (voir architecture.md §18.J).
La couche modèle ne connaît pas FastAPI : `base.py` lève `ValueError`, `AccessDeniedError`,
`UnsupportedOperationError`… jamais `HTTPException` — c'est ici que le statut est décidé, une fois
pour toutes les routes.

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

from backend.app.core.i18n import _, translate_detail
from backend.app.core.models.base import AccessDeniedError, UnsupportedOperationError
from backend.app.core.exclusive_mode import ExclusiveModeActiveError, StaleSolveLeaseError
from backend.app.core.pdf.pool import PrintEngineError, PrintQueueFullError, PrintTimeoutError
from backend.app.core.db_registry import UnknownDatabaseError

logger = logging.getLogger(__name__)

# (exception, statut) — l'ordre ne compte pas, Starlette résout par la classe la plus spécifique.
BUSINESS_EXCEPTIONS = [
    (AccessDeniedError, 403),          # moteur de droits (base.py, browse(), @requires_access)
    (UnsupportedOperationError, 405),  # opération interdite sur ce modèle (ex: création d'un TransientModel)
    (ExclusiveModeActiveError, 423),   # écriture pendant une résolution du solveur
    (StaleSolveLeaseError, 409),       # écriture pendant un calcul navigateur au bail échu : à confirmer (SOLVE_LEASE_STALE)
    (ValueError, 400),                 # validation métier — convention du projet
    (PrintQueueFullError, 503),        # pool d'impression saturé (core/pdf/pool.py) : réessayer
    (PrintTimeoutError, 504),          # conversion trop longue : réessayer n'y changerait rien
    (PrintEngineError, 500),           # processus d'impression en échec deux fois de suite
    (UnknownDatabaseError, 404),       # nom de base invalide ou inconnu, refusé avant connexion (db_registry.engine_for)
]


def _make_handler(status_code: int):
    async def handler(request, exc):
        # Message traduit dans la langue de l'utilisateur s'il figure tel quel au catalogue (un
        # message à trous l'est déjà, par `_()`, au moment où il est levé) — voir core/i18n.
        message = translate_detail(str(exc))
        # Exception qui déclare un code (attribut de classe `code`, ex. SOLVE_LEASE_STALE) : forme
        # `{"code", "message"}`, que l'interface reconnaît sans lire le texte.
        code = getattr(exc, "code", None)
        detail = {"code": code, "message": message} if isinstance(code, str) else message
        return JSONResponse(status_code=status_code, content={"detail": detail})
    return handler


async def http_exception_handler(request, exc):
    """HTTPException des routes : même traitement que FastAPI, message traduit (voir core/i18n)."""
    from fastapi.exception_handlers import http_exception_handler as default_handler

    exc.detail = translate_detail(exc.detail)
    return await default_handler(request, exc)


async def integrity_error_handler(request, exc: IntegrityError):
    """
    Violation de contrainte SQL (unicité, clé étrangère). `str(exc)` contient la requête et ses
    paramètres : journalisé, jamais renvoyé au client — un message d'erreur ne doit pas exposer le
    schéma. 400 plutôt que 409, pour ne pas changer le contrat déjà connu du frontend.
    """
    logger.warning("Violation de contrainte d'intégrité sur %s : %s", request.url.path, exc)
    return JSONResponse(
        status_code=400,
        content={"detail": _("Cette opération viole une contrainte d'unicité ou de référence en base.")},
    )


def _resource_model_for_path(path: str):
    """Modèle visé par une route (`/api/generic/<ressource>[/<id>]`, `/api/timetable/<ressource>/…`) :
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
        except Exception:  # un libellé introuvable ne doit jamais masquer l'erreur d'origine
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
    Erreur de validation des données reçues (422, Pydantic) : une phrase par champ, en clair, dans la
    langue de l'utilisateur, avec le libellé du champ (« Le champ « Nom du site » est obligatoire. »)
    plutôt que le message brut de Pydantic (« body.name : Field required »). Le détail technique reste
    disponible sous `errors` (journal, outils), le message lisible sous `detail`, que l'interface
    affiche tel quel.
    """
    from fastapi.encoders import jsonable_encoder

    model = _resource_model_for_path(request.url.path)
    messages = []
    for error in exc.errors():
        location = [str(part) for part in error.get("loc", ()) if part not in ("body", "query", "path", "header")]
        field = location[0] if location else ""
        messages.append(_describe_validation_error(error, _field_label(model, field) if field else _("valeur")))
    detail = "\n".join(dict.fromkeys(messages)) or _("Les données envoyées sont invalides.")
    errors = jsonable_encoder(exc.errors(), custom_encoder={Exception: str})
    return JSONResponse(status_code=422, content={"detail": detail, "errors": errors})


def _module_exceptions() -> list:
    """
    Exceptions métier des modules chargés : chaque paquet de module peut déclarer
    `HTTP_EXCEPTIONS = [(ExceptionMetier, 400), …]` (ex. CompositionError, dans le bloc).
    """
    import sys

    from backend.app.core.modules import loaded_modules

    found = []
    for manifest in loaded_modules():
        package = sys.modules.get(f"backend.app.modules.{manifest.name}")
        found += list(getattr(package, "HTTP_EXCEPTIONS", []))
    return found


def register_exception_handlers(app) -> None:
    """Appelé une fois depuis main.py. Fonction séparée pour être testable sur une app jetable."""
    for exception_class, status_code in BUSINESS_EXCEPTIONS + _module_exceptions():
        app.add_exception_handler(exception_class, _make_handler(status_code))
    app.add_exception_handler(IntegrityError, integrity_error_handler)
    from fastapi.exceptions import RequestValidationError
    app.add_exception_handler(RequestValidationError, request_validation_error_handler)
    from starlette.exceptions import HTTPException as StarletteHTTPException
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
