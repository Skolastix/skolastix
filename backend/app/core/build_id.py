"""
Identifiant de la compilation de l'interface servie, annoncé sur chaque réponse d'API
(`X-Skolastix-Build`) — audit d'architecture SEP-3 point 3, avancé en vague 0 avec SEP-1.

`vite build` tire un identifiant de compilation (`__SKOLASTIX_BUILD_ID__`, frontend/build-constants.ts)
et l'écrit aussi dans `frontend/dist/build-id.txt`. Ce processus le relit et le pose sur ses réponses
d'API ; l'interface le compare au sien (services/api.ts::apiFetch). Un onglet ouvert avant une mise à
jour garde son ancien JavaScript et son ancien moteur WASM : l'écart fait afficher le bandeau « Une
nouvelle version de Skolastix est disponible — Recharger », et le calcul dans le navigateur attend le
rechargement.

Sans interface compilée (développement sous Vite, tests), aucun en-tête : rien à comparer. Le fichier
est relu au plus toutes les `_RECHECK_SECONDS`, d'après sa date de modification : une interface
recompilée sans redémarrer le serveur est vue sans attendre.
"""
import time
from pathlib import Path
from typing import Optional

from backend.app.core.config import settings

BUILD_ID_FILE = "build-id.txt"
HEADER = b"x-skolastix-build"
_RECHECK_SECONDS = 10.0

_cache: dict = {"checked_at": 0.0, "mtime": None, "value": None}


def frontend_build_id() -> Optional[str]:
    now = time.monotonic()
    if now - _cache["checked_at"] < _RECHECK_SECONDS:
        return _cache["value"]
    _cache["checked_at"] = now
    path = Path(settings.server.frontend_dist) / BUILD_ID_FILE
    try:
        mtime = path.stat().st_mtime
    except OSError:
        _cache.update(mtime=None, value=None)
        return None
    if mtime != _cache["mtime"]:
        try:
            value = path.read_text(encoding="utf-8").strip()
        except OSError:
            value = ""
        # Un identifiant de compilation est court et sans caractère de contrôle (en-tête HTTP).
        _cache.update(mtime=mtime, value=value if value and value.isprintable() and len(value) <= 64 else None)
    return _cache["value"]


class BuildIdHeaderMiddleware:
    """Pose `X-Skolastix-Build` sur les réponses de `/api/…`. Middleware ASGI « brut », comme
    `SecurityHeadersMiddleware`."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope.get("path", "").startswith("/api/"):
            await self.app(scope, receive, send)
            return
        build_id = frontend_build_id()
        if not build_id:
            await self.app(scope, receive, send)
            return

        async def send_with_build(message):
            if message["type"] == "http.response.start":
                message.setdefault("headers", []).append((HEADER, build_id.encode("latin-1")))
            await send(message)

        await self.app(scope, receive, send_with_build)
