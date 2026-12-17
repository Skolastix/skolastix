import logging
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from backend.app.core.config import settings
from backend.app.core.database import check_write_token, current_db_user
from backend.app.core.log_context import attach_to_handlers, DbSlugContextMiddleware
from backend.app.core.route_guard import assert_all_routes_scoped, system_scoped
from backend.app.core.error_handlers import register_exception_handlers
from backend.app.core.startup_checks import assert_safe_configuration
from backend.app.solver.solver_orchestration import assert_consistent_solver_configuration
from backend.app.core.csrf import OriginCheckMiddleware
from backend.app.core.security_headers import SecurityHeadersMiddleware
from backend.app.core.upload_limits import ContentLengthLimitMiddleware
from backend.app.core.instance_session import cookies_secure

# Logs applicatifs contextualisés par base (voir architecture.md, "Architecture de routage HTTP",
# core/log_context.py::attach_to_handlers pour le détail du piège évité). Les logs d'accès uvicorn
# eux-mêmes ne sont pas encore reformatés (nécessiterait de surcharger la config de logging
# d'uvicorn) — limite connue, pas encore traitée à ce stade du chantier.
LOG_FORMAT = "%(asctime)s %(levelname)s [db=%(db_slug)s] %(name)s: %(message)s"
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)


def _attach_file_log_handler() -> None:
    """Fichier de log tournant si `logging.directory` est configuré (voir config.py::LoggingConfig,
    plan_migration_multi_solver.md §3.3 point 2) — AJOUTÉ à la sortie standard, jamais à sa place.
    Avant `attach_to_handlers` : le filtre db_slug doit aussi être posé sur CE handler (voir
    log_context.py, un handler sans lui ferait échouer silencieusement le formatage)."""
    directory = settings.logging.directory
    if not directory:
        return
    from logging.handlers import RotatingFileHandler
    from pathlib import Path
    log_dir = Path(directory).expanduser()
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_dir / "klepsydrix.log", maxBytes=settings.logging.max_bytes,
        backupCount=settings.logging.backup_count, encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    logging.getLogger().addHandler(handler)


_attach_file_log_handler()
attach_to_handlers(logging.getLogger())


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Un mode exclusif encore actif en base au démarrage ne peut être que le résidu d'un arrêt
    # brutal du process précédent (kill, crash) pendant une résolution — puisqu'on vient tout
    # juste de démarrer, aucune résolution n'est réellement en cours. Sans ce nettoyage, ce résidu
    # bloquerait toute écriture indéfiniment. Ne touche PAS le jeton d'écriture : les données en
    # base n'ont pas changé du fait de ce redémarrage (voir core/exclusive_mode.py).
    # Uniquement la base par défaut mono-process (DEFAULT_DB_NAME) : les autres bases de l'instance
    # ne sont nettoyées qu'à la première requête qui les résout (voir get_db/resolve_database).
    from backend.app.core.database import SessionLocal
    from backend.app.core.exclusive_mode import clear_exclusive_mode
    # MODE SYSTÈME assumé : au démarrage, hors de toute requête, il n'existe aucun utilisateur
    # courant à qui rapporter cette écriture — et c'est une donnée d'infrastructure (le verrou du
    # mode exclusif), pas une donnée d'établissement.
    db = SessionLocal()
    try:
        clear_exclusive_mode(db)
    finally:
        db.close()

    # Refuse de démarrer si une route n'est ni authentifiée ni marquée @system_scoped — voir
    # core/route_guard.py pour le pourquoi (une route qui oublie current_db_user ne plante pas,
    # elle répond en mode système avec toutes les données). Ici plutôt qu'au niveau module : les
    # include_router() ont déjà tous été exécutés à l'import, l'inventaire des routes est complet.
    assert_all_routes_scoped(app)

    # Même esprit que la ligne ci-dessus, appliqué à la configuration plutôt qu'aux routes : une
    # instance exposée avec la clé de signature de démonstration (ou sans https) ne doit pas
    # démarrer en silence — voir core/startup_checks.py.
    assert_safe_configuration()

    # Même principe encore, appliqué à la cohérence SOLVER_ENGINE/SOLVER_EXECUTION_MODE plutôt
    # qu'à l'authentification — voir solver_orchestration.py::assert_consistent_solver_
    # configuration (aucun mode client pour Timefold, structurellement).
    assert_consistent_solver_configuration()

    # Mise à niveau des bases en retard sur les modules chargés (voir core/modules/upgrade.py) —
    # une base qui échoue reste indisponible, avec son motif, sans empêcher les autres de servir.
    from backend.app.core import db_registry
    from backend.app.core.modules.upgrade import DatabaseUnavailable, ensure_database_ready
    for slug in sorted(db_registry.known_slugs()):
        try:
            ensure_database_ready(slug)
        except DatabaseUnavailable as unavailable:
            logging.getLogger(__name__).error(unavailable.message)

    # Points d'entrée de démarrage des modules (hooks.py::on_startup), dans l'ordre des dépendances
    # — voir core/modules/, architecture.md § 28.
    from backend.app.core.modules import run_hook
    run_hook("on_startup", app)

    yield

    # Arrêt : dans l'ordre inverse du démarrage (un module s'arrête avant ceux dont il dépend).
    run_hook("on_shutdown", app, reverse=True)

    # Arrêt du process : interrompre proprement les résolutions serveur en cours plutôt que de les
    # laisser mourir avec lui (threads daemon) — leur meilleure solution est enregistrée, comme
    # avec le bouton « Arrêter ». Dans un thread : l'attente est bloquante, la boucle d'événements
    # doit rester libre. Voir SolverState.stop_all.
    import asyncio
    from backend.app.solver.solver_orchestration import SolverState
    await asyncio.to_thread(SolverState.stop_all, settings.server.shutdown_solver_timeout_seconds)


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
    lifespan=lifespan,
)

# Configuration du middleware CORS pour autoriser l'IHM Vue 3 (Vite)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.server.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # X-Write-Token/X-Klepsydrix-Database : sans expose_headers, le navigateur bloque
    # silencieusement la lecture de tout en-tête de réponse "custom" par le JS appelant (fetch),
    # même si la requête elle-même passe — allow_headers ne contrôle que les en-têtes de REQUÊTE
    # autorisés, pas ceux exposés en retour.
    # Content-Disposition : lu par le JS pour nommer le PDF téléchargé (voir
    # services/api.ts::downloadReport). Sans effet dans la configuration actuelle — Vite proxifie
    # /api (vite.config.ts), donc le navigateur ne voit que du same-origin et CORS ne s'applique
    # pas. Listé par précaution pour le jour où l'IHM serait servie depuis une origine distincte de
    # l'API, une forme de déploiement que `allowed_origins` prévoit explicitement : le symptôme
    # serait alors un nom de fichier générique, sans aucune erreur visible.
    expose_headers=["X-Write-Token", "X-Klepsydrix-Database", "Content-Disposition"],
)

# Session Starlette dédiée à Authlib (state/nonce OIDC, voir core/oidc.py) — un cookie distinct de
# klepsydrix_session (notre propre session instance, voir core/instance_session.py) : celui-ci ne
# sert qu'à sécuriser l'aller-retour vers le fournisseur d'identité, pas à authentifier l'usager.
app.add_middleware(
    SessionMiddleware, secret_key=settings.secret_key, same_site="lax",
    # Même règle que nos propres cookies (voir instance_session.py::cookies_secure) : ce cookie
    # porte le `state`/`nonce` OIDC, dont l'interception permettrait de rejouer l'aller-retour
    # d'authentification.
    https_only=cookies_secure(),
)

# Plafond de taille des corps de requête (voir core/upload_limits.py) — avant tout le reste : un
# corps hors gabarit doit être refusé sans être lu.
app.add_middleware(ContentLengthLimitMiddleware)

# En-têtes de sécurité sur chaque réponse (voir core/security_headers.py — portée limitée aux
# réponses d'API, la CSP qui protège l'IHM se configure là où index.html est servi, §20.C).
app.add_middleware(SecurityHeadersMiddleware)

# Refuse toute méthode d'écriture provenant d'une origine inconnue (voir core/csrf.py) : rend
# explicite et testable une protection anti-CSRF qui ne reposait jusque-là que sur la conjonction
# de SameSite, du préflight imposé par X-Klepsydrix-Database et du corps JSON obligatoire.
app.add_middleware(OriginCheckMiddleware)

# Pose current_db_slug tôt, au niveau ASGI — voir core/log_context.py::DbSlugContextMiddleware pour
# le pourquoi (un ContextVar posé dans une dépendance FastAPI synchrone ne se propage pas aux
# dépendances/l'endpoint suivants, voir architecture.md §16.F).
app.add_middleware(DbSlugContextMiddleware)

# Un refus du moteur de droits doit être un 403 partout, y compris sur les chemins qu'aucun
# try/except n'enveloppe (voir core/error_handlers.py) — sans quoi il remonterait en 500.
register_exception_handlers(app)

# Point d'entrée de santé (Healthcheck) et de bienvenue de l'API — portée instance, aucune base
# résolue (voir architecture.md, "Architecture de routage HTTP").
def _health_payload():
    return {
        "status": "online",
        "project": settings.PROJECT_NAME,
        "version": "0.1.0",
        "documentation": f"{settings.API_V1_STR}/docs"
    }


@app.get(f"{settings.API_V1_STR}/health")
@system_scoped("Healthcheck : doit répondre sans aucune session, y compris à une sonde de supervision. Ne sert aucune donnée de base. Sous /api, car `/` sert l'IHM (core/spa.py).")
def read_health():
    return _health_payload()

from backend.app.api.endpoints import router as api_router
from backend.app.api.generic import router as generic_router
from backend.app.api.ui_endpoints import router as ui_router
from backend.app.api.instance_endpoints import router as instance_router
from backend.app.api.auth_endpoints import router as auth_router
from backend.app.api.report import router as report_router
from backend.app.api.solver_endpoints import router as solver_router

# current_db_user exige une session instance valide (Depends(require_instance_session)) ET résout/
# crée le User de la base courante ; check_write_token exige l'en-tête X-Klepsydrix-Database (via
# get_db) et fait respecter le jeton d'écriture. Les poser en dépendances de routeur suffit à
# imposer les deux sur TOUTES les routes applicatives, générique comme non-générique (RPC,
# /timetable/*), sans rien écrire par endpoint — remplace l'ancien WriteTokenMiddleware (voir
# architecture.md). ui_router (menus) déclare sa propre dépendance current_db_user par route (pas
# check_write_token, non concerné par le jeton d'écriture) — voir ui_endpoints.py::get_menus, dont
# le filtrage par droits (lot menu/droits) a justement besoin de connaître l'utilisateur.
app.include_router(api_router, dependencies=[Depends(current_db_user), Depends(check_write_token)])
app.include_router(generic_router, dependencies=[Depends(current_db_user), Depends(check_write_token)])
app.include_router(report_router, dependencies=[Depends(current_db_user), Depends(check_write_token)])
app.include_router(solver_router, dependencies=[Depends(current_db_user), Depends(check_write_token)])
app.include_router(ui_router)
app.include_router(instance_router)
app.include_router(auth_router)

# Routes particulières des modules (routes.py, voir core/modules/) : mêmes dépendances que les
# routes applicatives ci-dessus. Le garde-fou de portée (route_guard) s'applique aussi à elles.
from backend.app.core.modules import include_module_routes
include_module_routes(app, dependencies=[Depends(current_db_user), Depends(check_write_token)])

# IHM compilée servie par ce process, dans tous les déploiements compilés (voir core/spa.py et
# server.frontend_dist) — montée EN DERNIER : toutes les routes d'API ci-dessus sont essayées avant
# le repli SPA.
from pathlib import Path
from backend.app.core.spa import SpaStaticFiles
app.mount("/", SpaStaticFiles(Path(settings.server.frontend_dist), settings.API_V1_STR), name="spa")
