"""
Service de l'IHM compilée (`frontend/dist`) par le process FastAPI lui-même — uniquement quand
`server.frontend_dist` est renseigné (distribution Windows autonome, plan_migration_multi_solver.md
§3.3). Partout ailleurs, l'IHM reste servie par Vite (dev) ou le reverse proxy (production, voir
deploy/reverse-proxy/Caddyfile.example) : ce module n'est alors jamais monté.

Mêmes règles que le Caddyfile d'exemple, pour les mêmes raisons (§5.6) :
- `/assets/*` (noms content-hashés par Vite, binaire WASM compris) : cache `immutable` un an ;
- `index.html` (et toute route SPA qui y retombe) : `no-cache`, c'est lui qui porte les URLs
  hashées courantes ;
- toute route inconnue HORS `/api/` retombe sur `index.html` (routage côté Vue) ; une route `/api/…`
  inconnue reste un vrai 404 JSON — jamais une page HTML servie à la place d'une réponse d'API.

Deux pièges propres à Windows, traités ici plutôt que découverts sur un poste :
- `mimetypes` lit la base de registre Windows, où un logiciel tiers peut avoir associé `.js` à
  `text/plain` (cas documenté et fréquent) : le navigateur refuse alors d'exécuter un module ES
  servi avec ce type, page blanche sans autre symptôme. Les types utiles sont donc imposés
  explicitement, jamais devinés.
- `.wasm` doit être servi en `application/wasm` pour `WebAssembly.instantiateStreaming` (mode
  client, §5.1) — même traitement.

La CSP de l'IHM, que `core/security_headers.py` ne peut pas poser (il ne sert que l'API), est posée
ici sur `index.html` : c'est précisément « là où index.html est servi » dans ce mode de
distribution. `'wasm-unsafe-eval'` est le minimum requis pour compiler le moteur WASM du mode
client ; aucun `'unsafe-eval'` ni script inline.
"""
import mimetypes
from pathlib import Path

from starlette.exceptions import HTTPException
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles

UI_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'wasm-unsafe-eval'; "
    # Google Fonts : seule ressource tierce de l'IHM (police Outfit, frontend/index.html) — autorisée
    # pour un rendu identique à la version serveur. Hors ligne, le navigateur retombe sur une
    # police système sans rien casser. L'auto-héberger supprimerait cet appel tiers (piste notée
    # dans desktop/README.md).
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data: https://fonts.gstatic.com; "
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
}


def _force_mime_types() -> None:
    for ext, mime in _FORCED_TYPES.items():
        mimetypes.add_type(mime, ext)


class SpaStaticFiles(StaticFiles):
    """StaticFiles + repli SPA sur index.html + en-têtes de cache/CSP (voir docstring du module)."""

    def __init__(self, directory: Path, api_prefix: str):
        _force_mime_types()
        self._index = Path(directory) / "index.html"
        self._api_prefix = api_prefix.strip("/") + "/"
        super().__init__(directory=str(directory), html=False, check_dir=True)

    def _index_response(self) -> FileResponse:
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
        # CSP de l'IHM sur TOUTE réponse de ce montage, pas seulement index.html : un Worker (la
        # heatmap locale, §5.4) tire sa CSP de la réponse de SON PROPRE script — sans ceci,
        # SecurityHeadersMiddleware y poserait la CSP des réponses d'API (`default-src 'none'`),
        # qui interdirait au Worker de charger/compiler le moteur WASM. Le middleware n'écrase
        # jamais une CSP déjà présente.
        response.headers["Content-Security-Policy"] = UI_CSP
        return response
