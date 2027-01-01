"""
Service de l'IHM compilée (`frontend/dist`, `server.frontend_dist`) par le process FastAPI
lui-même, dans TOUS les déploiements compilés : serveur de production (derrière Caddy, réduit au
HTTPS, à la compression et au relais — deploy/reverse-proxy/Caddyfile.example) et distribution
Windows autonome (desktop/). Une seule implémentation des règles ci-dessous, donc un seul chemin à
tester par release. En développement, l'IHM est servie par Vite, avec rechargement à chaud.

Règles (§5.6) :
- `/assets/*` (noms content-hashés par Vite, binaire WASM compris) : cache `immutable` un an ;
- `index.html` (et toute route SPA qui y retombe) : `no-cache`, c'est lui qui porte les URLs
  hashées courantes ;
- application installable (architecture.md § 32.D) : `sw.js`, `manifest.webmanifest` et
  `offline.html`, à noms fixes, en `no-cache` eux aussi — le navigateur doit voir tout de suite un
  nouveau service worker ou un nouveau manifeste ;
- toute route inconnue HORS `/api/` retombe sur `index.html` (routage côté Vue) ; une route `/api/…`
  inconnue reste un vrai 404 JSON — jamais une page HTML servie à la place d'une réponse d'API ;
- IHM pas encore compilée (`npm run build` jamais lancé) : 503 explicite, plutôt qu'un échec au
  démarrage — le backend reste utilisable seul (dev, tests).

Deux pièges propres à Windows, traités ici plutôt que découverts sur un poste :
- `mimetypes` lit la base de registre Windows, où un logiciel tiers peut avoir associé `.js` à
  `text/plain` (cas documenté et fréquent) : le navigateur refuse alors d'exécuter un module ES
  servi avec ce type, page blanche sans autre symptôme. Les types utiles sont donc imposés
  explicitement, jamais devinés.
- `.wasm` doit être servi en `application/wasm` pour `WebAssembly.instantiateStreaming` (mode
  client, §5.1) — même traitement.

La CSP de l'IHM, que `core/security_headers.py` ne peut pas poser (il ne sert que l'API), est posée
ici sur toutes les réponses de l'IHM. `'wasm-unsafe-eval'` est le minimum requis pour compiler le
moteur WASM du mode client ; aucun `'unsafe-eval'` ni script inline.
"""
import mimetypes
from pathlib import Path

from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, PlainTextResponse
from starlette.staticfiles import StaticFiles

UI_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'wasm-unsafe-eval'; "
    # Aucune ressource tierce : les polices sont hébergées avec l'application (Inter,
    # frontend/src/assets/fonts/, tokens.css). Les domaines de Google Fonts ont été retirés (audit
    # d'architecture, SEC-5 point 4) : une autorisation qui ne sert plus serait utilisée par un
    # futur ajout sans que personne ne le remarque, et enverrait l'adresse IP des utilisateurs à
    # un tiers. Toute nouvelle police s'héberge de la même façon.
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "worker-src 'self' blob:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)

_FORCED_TYPES = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".html": "text/html",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".wasm": "application/wasm",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".webmanifest": "application/manifest+json",
}

# Fichiers à nom fixe de l'application installable, toujours revalidés (voir la docstring).
_NO_CACHE_FILES = {"sw.js", "manifest.webmanifest", "offline.html"}


def _force_mime_types() -> None:
    for ext, mime in _FORCED_TYPES.items():
        mimetypes.add_type(mime, ext)


class SpaStaticFiles(StaticFiles):
    """StaticFiles + repli SPA sur index.html + en-têtes de cache/CSP (voir docstring du module)."""

    def __init__(self, directory: Path, api_prefix: str):
        _force_mime_types()
        self._index = Path(directory) / "index.html"
        self._api_prefix = api_prefix.strip("/") + "/"
        self._directory = Path(directory)
        # check_dir=False + check_config surchargé : un dossier absent (IHM jamais compilée) ne
        # doit empêcher ni le démarrage ni l'API — voir `_index_response`.
        super().__init__(directory=str(directory), html=False, check_dir=False)

    async def check_config(self) -> None:
        if self._directory.is_dir():
            await super().check_config()

    def _index_response(self):
        if not self._index.is_file():
            return PlainTextResponse(
                f"L'interface n'est pas compilée : {self._index} est introuvable. Lancer "
                f"`npm run build` dans frontend/ (ou renseigner server.frontend_dist). L'API reste "
                f"disponible sous /{self._api_prefix}.",
                status_code=503,
            )
        return FileResponse(self._index, media_type="text/html", headers={
            "Cache-Control": "no-cache",
            "Content-Security-Policy": UI_CSP,
        })

    async def get_response(self, path: str, scope):
        normalized = path.replace("\\", "/").lstrip("/")
        if normalized == self._api_prefix.rstrip("/") or normalized.startswith(self._api_prefix):
            raise HTTPException(status_code=404)
        if normalized in ("", "index.html"):
            return self._index_response()
        try:
            response = await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            # Une ressource statique absente sous /assets/ est une vraie 404 (fichier hashé d'un
            # ancien déploiement) — seules les routes « applicatives » retombent sur index.html.
            if normalized.startswith("assets/"):
                raise
            return self._index_response()
        if normalized.startswith("assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif normalized in _NO_CACHE_FILES:
            response.headers["Cache-Control"] = "no-cache"
        # CSP de l'IHM sur TOUTE réponse de ce montage, pas seulement index.html : un Worker (la
        # heatmap locale, §5.4) tire sa CSP de la réponse de SON PROPRE script — sans ceci,
        # SecurityHeadersMiddleware y poserait la CSP des réponses d'API (`default-src 'none'`),
        # qui interdirait au Worker de charger/compiler le moteur WASM. Le middleware n'écrase
        # jamais une CSP déjà présente.
        response.headers["Content-Security-Policy"] = UI_CSP
        return response
