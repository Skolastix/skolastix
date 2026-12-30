"""
Plafond de taille des corps de requête (voir instance.example.yaml, `server.max_upload_mb`).

**Le problème couvert.** L'application accepte des fichiers par deux chemins, et n'en bornait aucun :
- les champs binaires génériques (`type: "binary"` — photo d'enseignant, fichier STS-web…),
  transmis dans le corps JSON sous la forme `{filename, mime_type, data_base64}` (voir
  components/widgets/BinaryFileField.vue) ;
- la restauration d'une base (api/instance_endpoints.py), désormais du JSON base64 elle aussi.
Une « photo » de 500 Mo était donc stockée en base64 dans la base (≈ +33 %) puis rechargée en
mémoire à chaque lecture de la fiche. Aucune malveillance nécessaire : un fichier déposé par erreur
suffit.

**Un seul point de contrôle** (`ContentLengthLimitMiddleware`) plutôt qu'une vérification par
endpoint : il agit AVANT que le corps soit lu, couvre les deux chemins ci-dessus et tout endpoint
futur, et ne peut pas être oublié à l'écriture d'une nouvelle route. Le contrôle par champ, lui,
n'existe que pour produire un message compréhensible (voir `assert_within_limit`) — jamais comme
protection de dernier ressort.

La restauration a son propre plafond (`max_restore_upload_mb`) : une sauvegarde d'établissement
pèse légitimement des centaines de mégaoctets, une photo de trombinoscope non.

**Les octets sont comptés, pas seulement annoncés** (audit d'architecture du 2026-12-29, SEC-4).
Le middleware ne regardait que l'en-tête `Content-Length` : une requête envoyée par morceaux
(`Transfer-Encoding: chunked`) n'en a pas, et passait sans plafond — or FastAPI lit tout le corps en
mémoire pour l'analyser, y compris avant toute authentification (route de connexion). Quelques
requêtes de plusieurs gigaoctets suffisaient à épuiser la mémoire du serveur. Le canal `receive` est
désormais enveloppé : dès que le total reçu dépasse la limite de la route, la lecture s'arrête et la
réponse est un 413, quelle que soit la façon d'envoyer le corps. L'en-tête, quand il est présent,
permet toujours de refuser avant de lire quoi que ce soit.
"""
from fastapi import HTTPException
from starlette.responses import JSONResponse

from backend.app.core.config import settings
from backend.app.core.i18n import _

_MB = 1024 * 1024
# La restauration est la seule opération dont le volume légitime se compte en centaines de Mo.
_RESTORE_PATH_SUFFIX = "/restore"


def limit_bytes_for(path: str) -> int:
    mb = settings.server.max_restore_upload_mb if path.endswith(_RESTORE_PATH_SUFFIX) else settings.server.max_upload_mb
    return mb * _MB


def assert_within_limit(data: bytes, label: str = "Ce fichier") -> bytes:
    """
    Contrôle de CONFORT sur une charge utile déjà décodée (voir docstring du module) : produit un
    message que l'utilisateur peut comprendre et corriger, là où le middleware ne peut renvoyer
    qu'un 413 générique. Lève `ValueError` (traduite en 400, voir core/error_handlers.py).
    """
    limit = settings.server.max_upload_mb * _MB
    if len(data) > limit:
        raise ValueError(
            _("{label} dépasse la taille maximale autorisée ({max_upload_mb} Mo, voir server.max_upload_mb).", label=label, max_upload_mb=settings.server.max_upload_mb)
        )
    return data


class RequestBodyTooLarge(HTTPException):
    """Levée par le canal `receive` enveloppé dès que le corps dépasse la limite. Une HTTPException :
    FastAPI la laisse passer telle quelle pendant l'analyse du corps (une autre exception y devient
    un 400 « erreur d'analyse »), et la traduit en 413 ; le middleware la rattrape sinon."""

    def __init__(self, limit_bytes: int):
        super().__init__(status_code=413, detail=_too_large_detail(limit_bytes))


def _too_large_detail(limit_bytes: int) -> str:
    return _("Requête trop volumineuse (maximum {limit_mb} Mo).", limit_mb=limit_bytes // _MB)


class ContentLengthLimitMiddleware:
    """Middleware ASGI « brut » — même choix que les autres middlewares du projet (voir
    core/log_context.py pour le raisonnement)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = limit_bytes_for(scope.get("path", ""))
        declared = None
        for name, value in scope.get("headers", ()):
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = None
                break

        # Taille annoncée : refus immédiat, sans rien lire.
        if declared is not None and declared > limit:
            await JSONResponse(status_code=413, content={"detail": _too_large_detail(limit)})(scope, receive, send)
            return

        # Taille réelle : comptée au fil des morceaux reçus (corps « chunked », ou en-tête menteur).
        received = 0

        async def counting_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise RequestBodyTooLarge(limit)
            return message

        response_started = False

        async def tracking_send(message):
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, tracking_send)
        except RequestBodyTooLarge as error:
            # Lecture abandonnée : la suite du corps est ignorée (uvicorn ferme la connexion).
            if response_started:
                raise
            await JSONResponse(status_code=413, content={"detail": error.detail})(scope, receive, send)
