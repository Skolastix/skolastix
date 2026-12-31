import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from backend.app.core.config import settings
from backend.app.core.csrf import OriginCheckMiddleware
from backend.app.core.database import check_write_token, current_db_user
from backend.app.core.error_handlers import register_exception_handlers
from backend.app.core.instance_session import cookies_secure
from backend.app.core.log_context import DbSlugContextMiddleware, attach_to_handlers
from backend.app.core.route_guard import assert_all_routes_scoped, assert_unique_routes, system_scoped
from backend.app.core.secret_key import instance_secret_key
from backend.app.core.security_headers import SecurityHeadersMiddleware
from backend.app.core.startup_checks import assert_safe_configuration
from backend.app.core.upload_limits import ContentLengthLimitMiddleware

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
        log_dir / "skolastix.log", maxBytes=settings.logging.max_bytes,
        backupCount=settings.logging.backup_count, encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    logging.getLogger().addHandler(handler)


_attach_file_log_handler()
attach_to_handlers(logging.getLogger())


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Le verrou du mode exclusif resté posé par un arrêt brutal pendant une résolution n'est plus
    # levé ici : un worker web ne sait pas si un calcul tourne ailleurs (exécuteur à part, autre
    # worker). C'est l'exécuteur des calculs, unique par instance, qui reprend les bases à son
    # démarrage (timetable_solver, executor.py::SolveExecutor.recover — voir
    # architecture.md §9.J).

    # Refuse de démarrer si une route n'est ni authentifiée ni marquée @system_scoped — voir
    # core/route_guard.py pour le pourquoi (une route qui oublie current_db_user ne plante pas,
    # elle répond en mode système avec toutes les données). Ici plutôt qu'au niveau module : les
    # include_router() ont déjà tous été exécutés à l'import, l'inventaire des routes est complet.
    assert_all_routes_scoped(app)
    # Deux routes de même méthode et même chemin (deux modules sous le même préfixe) : FastAPI ne
    # servirait que la première, sans rien dire. Refus au démarrage (audit MOD-4).
    assert_unique_routes(app)

    # Même esprit que la ligne ci-dessus, appliqué à la configuration plutôt qu'aux routes : une
    # instance exposée avec la clé de signature de démonstration (ou sans https) ne doit pas
    # démarrer en silence — voir core/startup_checks.py.
    assert_safe_configuration()

    # La cohérence SOLVER_ENGINE/SOLVER_EXECUTION_MODE est contrôlée par le module timetable_solver
    # (hooks.py::on_startup, ci-dessous).

    # Mise à niveau des bases en retard sur les modules chargés (voir core/modules/upgrade.py) —
    # une base qui échoue reste indisponible, avec son motif, sans empêcher les autres de servir.
    from backend.app.core import db_registry
    from backend.app.core.modules.upgrade import DatabaseUnavailable, ensure_database_ready
    ready: list[str] = []
    for slug in sorted(db_registry.known_slugs()):
        try:
            ensure_database_ready(slug)
            ready.append(slug)
        except DatabaseUnavailable as unavailable:
            logging.getLogger(__name__).error(unavailable.message)

    # Sessions révoquées dont la session aurait de toute façon expiré : retirées de la liste de
    # chaque base prête, avec la règle de la déconnexion (core/session_revocation.py::purge_expired).
    # Ici seulement, pas dans l'exécuteur à part : c'est le site qui lit et écrit cette liste.
    # Plusieurs workers la passent chacun : sans danger, elle est idempotente.
    from backend.app.core.session_revocation import purge_at_startup
    purge_at_startup(ready)

    # Points d'entrée de démarrage des modules (hooks.py::on_startup), dans l'ordre des dépendances
    # — voir core/modules/, architecture.md § 28.
    from backend.app.core.modules import run_hook
    run_hook("on_startup", app)

    yield

    # Arrêt : dans l'ordre inverse du démarrage (un module s'arrête avant ceux dont il dépend). Dans
    # un thread : un point d'arrêt peut attendre (timetable_solver laisse les calculs en cours
    # enregistrer leur meilleure solution), la boucle d'événements doit rester libre.
    import asyncio
    await asyncio.to_thread(run_hook, "on_shutdown", app, reverse=True)

    # Processus d'impression (core/pdf/pool.py) : arrêtés en dernier, aucune conversion en cours
    # n'a plus de requête à qui répondre.
    from backend.app.core.pdf.pool import shutdown_pool
    shutdown_pool()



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
    # X-Write-Token/X-Skolastix-Database : sans expose_headers, le navigateur bloque
    # silencieusement la lecture de tout en-tête de réponse "custom" par le JS appelant (fetch),
    # même si la requête elle-même passe — allow_headers ne contrôle que les en-têtes de REQUÊTE
    # autorisés, pas ceux exposés en retour.
    # Content-Disposition : lu par le JS pour nommer le PDF téléchargé (voir
    # services/api.ts::downloadReport). Sans effet dans la configuration actuelle — Vite proxifie
    # /api (vite.config.ts), donc le navigateur ne voit que du same-origin et CORS ne s'applique
    # pas. Listé par précaution pour le jour où l'IHM serait servie depuis une origine distincte de
    # l'API, une forme de déploiement que `allowed_origins` prévoit explicitement : le symptôme
    # serait alors un nom de fichier générique, sans aucune erreur visible.
    # X-Skolastix-Build : identifiant de la compilation de l'interface servie (core/build_id.py).
    expose_headers=["X-Write-Token", "X-Skolastix-Database", "X-Skolastix-Build", "Content-Disposition"],
)

# Session Starlette dédiée à Authlib (state/nonce OIDC, voir core/oidc.py) — un cookie distinct de
# skolastix_session (notre propre session instance, voir core/instance_session.py) : celui-ci ne
# sert qu'à sécuriser l'aller-retour vers le fournisseur d'identité, pas à authentifier l'usager.
app.add_middleware(
    SessionMiddleware, secret_key=instance_secret_key(), same_site="lax",
    # Même règle que nos propres cookies (voir instance_session.py::cookies_secure) : ce cookie
    # porte le `state`/`nonce` OIDC, dont l'interception permettrait de rejouer l'aller-retour
    # d'authentification.
    https_only=cookies_secure(),
)

# Plafond de taille des corps de requête (voir core/upload_limits.py) — avant tout le reste : un
# corps hors gabarit doit être refusé sans être lu.
app.add_middleware(ContentLengthLimitMiddleware)

# Identifiant de la compilation de l'interface sur chaque réponse d'API (voir core/build_id.py) :
# l'interface le compare au sien et propose de recharger après une mise à jour.
from backend.app.core.build_id import BuildIdHeaderMiddleware

app.add_middleware(BuildIdHeaderMiddleware)

# En-têtes de sécurité sur chaque réponse (voir core/security_headers.py — portée limitée aux
# réponses d'API, la CSP qui protège l'IHM se configure là où index.html est servi, §20.C).
app.add_middleware(SecurityHeadersMiddleware)

# Refuse toute méthode d'écriture provenant d'une origine inconnue (voir core/csrf.py) : rend
# explicite et testable une protection anti-CSRF qui ne reposait jusque-là que sur la conjonction
# de SameSite, du préflight imposé par X-Skolastix-Database et du corps JSON obligatoire.
app.add_middleware(OriginCheckMiddleware)

# Pose current_db_slug tôt, au niveau ASGI — voir core/log_context.py::DbSlugContextMiddleware pour
# le pourquoi (un ContextVar posé dans une dépendance FastAPI synchrone ne se propage pas aux
# dépendances/l'endpoint suivants, voir architecture.md §16.F).
app.add_middleware(DbSlugContextMiddleware)

# Langue de la requête (voir core/i18n) : celle du navigateur avant la connexion, celle du compte
# ensuite (posée par current_db_user).
from backend.app.core.i18n import LanguageMiddleware

app.add_middleware(LanguageMiddleware)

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

from backend.app.core.api.auth_endpoints import router as auth_router
from backend.app.core.api.avatar_endpoints import router as avatar_router
from backend.app.core.api.generic import router as generic_router
from backend.app.core.api.instance_endpoints import router as instance_router
from backend.app.core.api.push_endpoints import router as push_router
from backend.app.core.api.report import router as report_router
from backend.app.core.api.ui_endpoints import router as ui_router

# current_db_user exige une session instance valide (Depends(require_instance_session)) ET résout/
# crée le User de la base courante ; check_write_token exige l'en-tête X-Skolastix-Database (via
# get_db) et fait respecter le jeton d'écriture. Les poser en dépendances de routeur suffit à
# imposer les deux sur TOUTES les routes applicatives, générique comme non-générique (RPC,
# /timetable/*), sans rien écrire par endpoint — remplace l'ancien WriteTokenMiddleware (voir
# architecture.md). ui_router (menus) déclare sa propre dépendance current_db_user par route (pas
# check_write_token, non concerné par le jeton d'écriture) — voir ui_endpoints.py::get_menus, dont
# le filtrage par droits (lot menu/droits) a justement besoin de connaître l'utilisateur.
app.include_router(generic_router, dependencies=[Depends(current_db_user), Depends(check_write_token)])
app.include_router(report_router, dependencies=[Depends(current_db_user), Depends(check_write_token)])
app.include_router(ui_router)
app.include_router(instance_router)
app.include_router(auth_router)
# Notifications Web Push (architecture.md § 32.E) : routes du compte connecté (current_db_user posé
# par le routeur lui-même), pas de jeton d'écriture — un abonnement n'est pas une donnée de la base.
app.include_router(push_router)
# Avatar d'un enregistrement (vignette de sa photo, architecture.md § 15.AR) : `current_db_user`
# posé par la route elle-même, base lue dans l'adresse (une balise <img> n'envoie pas d'en-tête),
# pas de jeton d'écriture — route allégée, lue une fois par photo et par navigateur.
app.include_router(avatar_router)
# Bail d'un calcul fait dans le navigateur marqué échu à la fermeture de la page (`sendBeacon`, sans
# en-têtes personnalisés : la base est dans le corps) — voir core/api/exclusive_mode_endpoints.py.
from backend.app.core.api.exclusive_mode_endpoints import router as exclusive_mode_router

app.include_router(exclusive_mode_router)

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
