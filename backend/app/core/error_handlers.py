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
from backend.app.core.exclusive_mode import ExclusiveModeActiveError
from backend.app.core.pdf.pool import PrintEngineError, PrintQueueFullError, PrintTimeoutError

logger = logging.getLogger(__name__)

# (exception, statut) — l'ordre ne compte pas, Starlette résout par la classe la plus spécifique.
BUSINESS_EXCEPTIONS = [
    (AccessDeniedError, 403),          # moteur de droits (base.py, browse(), @requires_access)
    (UnsupportedOperationError, 405),  # opération interdite sur ce modèle (ex: création d'un TransientModel)
    (ExclusiveModeActiveError, 423),   # écriture pendant une résolution du solveur
    (ValueError, 400),                 # validation métier — convention du projet
    (PrintQueueFullError, 503),        # pool d'impression saturé (core/pdf/pool.py) : réessayer
    (PrintTimeoutError, 504),          # conversion trop longue : réessayer n'y changerait rien
    (PrintEngineError, 500),           # processus d'impression en échec deux fois de suite
]


def _make_handler(status_code: int):
    async def handler(request, exc):
        # Message traduit dans la langue de l'utilisateur s'il figure tel quel au catalogue (un
        # message à trous l'est déjà, par `_()`, au moment où il est levé) — voir core/i18n.
        return JSONResponse(status_code=status_code, content={"detail": translate_detail(str(exc))})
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
    from starlette.exceptions import HTTPException as StarletteHTTPException
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
