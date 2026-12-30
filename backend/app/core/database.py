from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from backend.app.core import db_registry
from backend.app.core.config import settings
from backend.app.core.db_registry import DEFAULT_DB_NAME
from backend.app.core.instance_session import require_instance_session, InstanceSession
from backend.app.core.i18n import _, N_
from backend.app.core.errors import WRITE_TOKEN_STALE, declare_error_code

# Codes des refus d'identité (current_db_user) : l'interface redirige selon le code (services/api.ts).
MASTER_IDENTITY_FORBIDDEN = declare_error_code(
    "MASTER_IDENTITY_FORBIDDEN", 403, N_("Le mot de passe maître ne donne accès à aucune base : connectez-vous avec un compte."))
WRONG_DATABASE_FOR_LOCAL_IDENTITY = declare_error_code(
    "WRONG_DATABASE_FOR_LOCAL_IDENTITY", 403, N_("Votre connexion vaut pour une autre base : reconnectez-vous."))
NOT_PROVISIONED = declare_error_code("NOT_PROVISIONED", 403, N_("Vous n'avez pas de compte dans cette base."))
USER_INACTIVE = declare_error_code("USER_INACTIVE", 403, N_("Ce compte est désactivé."))
PASSWORD_CHANGE_REQUIRED = declare_error_code(
    "PASSWORD_CHANGE_REQUIRED", 403, N_("Vous devez changer votre mot de passe avant de continuer."))

# Base par défaut des usages mono-base (scripts init_db/init_demo, application de bureau) : nom
# constant, et base qui peut ne pas exister encore — ces scripts la créent en s'y connectant. Seul
# appel légitime à `allow_missing` (voir db_registry.engine_for) ; une requête HTTP qui vise
# `timetable` passe par resolve_database, qui exige que la base existe.
engine = db_registry.engine_for(DEFAULT_DB_NAME, allow_missing=True)
SessionLocal = db_registry.sessionmaker_for(DEFAULT_DB_NAME, allow_missing=True)


# Nom du paramètre d'adresse qui porte la base, à la place de l'en-tête `X-Skolastix-Database`.
DATABASE_PATH_PARAM = "db_slug"


def resolve_database(request: Request, response: Response) -> str:
    """
    Dépendance FastAPI résolvant la base courante depuis l'en-tête `X-Skolastix-Database` — voir
    architecture.md. `get_db` en dépend explicitement (`Depends(resolve_database)`), donc aucun
    ordre implicite à retenir à part la contextualisation des LOGS par base, posée plus tôt, au
    niveau middleware ASGI (voir core/log_context.py::DbSlugContextMiddleware, architecture.md
    §16.F) — une dépendance FastAPI synchrone comme celle-ci ne s'y prête pas (le `ContextVar` posé
    ici ne se propagerait pas aux dépendances/l'endpoint suivants).
    """
    # Base portée par l'adresse (`{db_slug}`), pour les seules routes qu'appelle une balise du
    # navigateur, qui ne sait pas envoyer d'en-tête : l'avatar d'un enregistrement
    # (api/avatar_endpoints.py, `<img src>`). Même vérifications ensuite que pour l'en-tête.
    slug = request.path_params.get(DATABASE_PATH_PARAM) or request.headers.get("x-skolastix-database")
    if not slug:
        raise HTTPException(status_code=428, detail={"code": "DATABASE_REQUIRED"})
    if not db_registry.is_known_slug(slug):
        raise HTTPException(status_code=404, detail={"code": "DATABASE_UNKNOWN"})
    # Base à jour des modules chargés, ou mise à niveau automatiquement au premier accès (voir
    # core/modules/upgrade.py) ; une base en retard ou dont la mise à niveau a échoué est
    # indisponible — elle seule, les autres bases fonctionnent normalement.
    from backend.app.core.modules.upgrade import DatabaseUnavailable, ensure_database_ready
    try:
        ensure_database_ready(slug)
    except DatabaseUnavailable as unavailable:
        raise HTTPException(status_code=503, detail={"code": unavailable.code, "message": unavailable.message})
    response.headers["X-Skolastix-Database"] = slug
    request.state.db_slug = slug
    return slug


# Confirmation de l'utilisateur : son écriture peut reprendre le bail échu d'un calcul fait dans
# le navigateur, ce qui annule ce calcul (core/exclusive_mode.py, 409 `SOLVE_LEASE_STALE`).
TAKE_OVER_SOLVE_HEADER = "x-skolastix-take-over-solve"


def get_db(request: Request, slug: str = Depends(resolve_database)):
    db = db_registry.sessionmaker_for(slug)()
    if request.headers.get(TAKE_OVER_SOLVE_HEADER) == "1":
        db.info["take_over_stale_solve"] = True
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def ensure_transaction_begun(db: Session) -> None:
    """
    Garantit qu'une vraie transaction est ouverte côté base avant d'utiliser des points de
    sauvegarde (`db.begin_nested()`). Piège du pilote Python de SQLite (mode de transaction
    historique) : il n'ouvre une transaction qu'avant une écriture. Si un `SAVEPOINT` est la première
    instruction, SQLite le traite comme la transaction elle-même, et son `RELEASE` VALIDE tout — un
    import « à blanc » écrivait donc pour de bon (constaté par les tests de l'import générique,
    architecture.md § 29.I). Sans effet sur PostgreSQL, ni si une transaction est déjà ouverte.
    """
    connection = db.connection()
    if connection.dialect.name != "sqlite":
        return
    raw = connection.connection.dbapi_connection
    if not getattr(raw, "in_transaction", True):
        connection.exec_driver_sql("BEGIN")


def check_write_token(request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    """
    Remplace l'ancien `WriteTokenMiddleware` (voir architecture.md, "Architecture de routage
    HTTP") : même comportement (rejet 409 si un jeton d'écriture périmé est envoyé sur une
    méthode d'écriture, écho du jeton courant sur toute réponse), mais comme dépendance FastAPI
    plutôt que comme middleware — testable/surchargeable via `app.dependency_overrides`, et opère
    sur la session déjà résolue pour la bonne base (`Depends(get_db)`) plutôt que d'en ouvrir une
    à part.
    """
    from backend.app.core.exclusive_mode import get_write_token

    current_token = get_write_token(db)
    incoming_token = request.headers.get("x-write-token")

    write_methods = {"POST", "PUT", "PATCH", "DELETE"}
    if (
        request.method in write_methods
        and incoming_token
        and current_token
        and incoming_token != current_token
    ):
        raise HTTPException(
            status_code=409,
            detail={"code": WRITE_TOKEN_STALE, "message": _(
                "Les données ont été modifiées depuis votre dernier chargement "
                "(ex: une résolution automatique vient de se terminer). Rechargez la page avant de réessayer.")},
            headers={"X-Write-Token": current_token},
        )

    if current_token:
        response.headers["X-Write-Token"] = current_token


# Routes exemptées du blocage `PASSWORD_CHANGE_REQUIRED` ci-dessous (must_change_password) : la
# route qui permet à l'utilisateur de sortir de cet état, et `whoami`, seule route lue par le
# frontend pour DÉTECTER l'état et déclencher la redirection (NotebooksTree.vue) — sans cette
# exemption, whoami elle-même serait bloquée et le frontend n'aurait aucun moyen de savoir pourquoi.
_PASSWORD_CHANGE_GATE_EXEMPT_PATHS = {"/api/ui/whoami", "/api/auth/password/change"}


def current_db_user(
    request: Request,
    session: InstanceSession = Depends(require_instance_session),
    db: Session = Depends(get_db),
):
    """
    Résout (ou crée) le `User` de la base courante pour l'identité déjà vérifiée au niveau
    instance (`require_instance_session`) — un `User` vit par base, une session instance non. Pose
    le drapeau ambiant `db.skolastix_user_id` (même idiome que `db.filter_discipline_id`,
    architecture.md §15.V) : lu par le moteur de droits (lot suivant), absent = mode système. Un
    utilisateur inconnu de cette base est créé à la volée SANS aucun droit (voir
    UserIdentityProvider) — visible nulle part tant qu'aucun `ResGroup` ne lui est assigné.

    L'identité fantôme du mot de passe maître (voir core/master_auth.py) est explicitement
    REJETÉE ici : elle ne doit jamais atteindre les données applicatives d'une base (seulement la
    console d'administration, `instance_router`) — sans ce garde-fou, un utilisateur inconnu
    portant ce provider_key serait silencieusement auto-créé comme n'importe quelle autre identité.
    `code: "MASTER_IDENTITY_FORBIDDEN"` structuré (comme `NOT_AUTHENTICATED`/`DATABASE_REQUIRED`,
    voir `resolve_database`) — reconnu par `apiFetch()` (frontend) pour renvoyer vers `/login` : le
    mot de passe maître ne correspondra jamais à un vrai compte dans aucune base (ce n'est pas un
    compte, juste un mot de passe partagé), rester sur l'appli dans cet état serait une impasse.

    Deux autres rejets structurés, résolus une fois `idp`/`idp.user` connus (voir fin de fonction) :
    `USER_INACTIVE` (`User.active == False`, local OU OIDC — ce point est le SEUL traversé par les
    deux, voir `models/user.py`) et `PASSWORD_CHANGE_REQUIRED` (`UserIdentityProvider.
    must_change_password`, local uniquement, sauf sur les routes exemptées ci-dessus).
    """
    from backend.app.core.master_auth import MASTER_PROVIDER_KEY
    if session.provider_key == MASTER_PROVIDER_KEY:
        raise HTTPException(status_code=403, detail={"code": "MASTER_IDENTITY_FORBIDDEN"})

    # Une identité LOCALE n'est valable que dans la base où son mot de passe a été vérifié (voir
    # instance_session.py::InstanceSession.db_slug) : le couple (provider_key="local", subject) est
    # choisi librement par l'admin de n'importe quelle base, il ne peut donc pas servir d'identité
    # d'instance. Les providers fédérés (OIDC) et le mot de passe maître n'ont pas de `db_slug` et
    # ne sont pas concernés : leur `subject` est émis par un tiers, hors de portée d'un admin de
    # base. Code structuré comme les autres refus (voir docstring) : `apiFetch()` le reconnaît et
    # renvoie vers /login, la seule issue — rester sur une base interdite serait une impasse.
    # Base courante déduite de la SESSION SQLAlchemy déjà ouverte (`slug_for_session`), pas d'un
    # second `Depends(resolve_database)` : c'est exactement la fonction qu'emploie `login_local`
    # pour sceller `db_slug` dans le cookie (auth_endpoints.py), donc les deux côtés de la
    # comparaison sont produits par le même mécanisme, et la vérification tient aussi quand
    # `get_db` est surchargé (tests via dependency_overrides). La règle elle-même est celle de la
    # console d'instance : une seule fonction, `identity_valid_in` (SEC-1 de l'audit d'architecture).
    from backend.app.core import db_registry
    from backend.app.core.instance_session import identity_valid_in
    if not identity_valid_in(session, db_registry.slug_for_session(db)):
        raise HTTPException(status_code=403, detail={"code": "WRONG_DATABASE_FOR_LOCAL_IDENTITY"})

    from backend.app.core.models.user import User, UserIdentityProvider, normalize_email
    from datetime import datetime, timezone
    from sqlalchemy import func
    from sqlalchemy.orm import joinedload

    # L'identité et son compte en une requête ; les groupes du compte ne sont pas chargés ici : la
    # résolution des droits les lit sur la session système (access_control.py::current_user), qui
    # les charge niveau par niveau — les charger aussi dans cette session doublerait ces requêtes
    # (audit d'architecture, BACK-8 point 3).
    idp = db.query(UserIdentityProvider).options(
        joinedload(UserIdentityProvider.user).lazyload(User.groups),
    ).filter(
        UserIdentityProvider.provider_key == session.provider_key,
        UserIdentityProvider.external_subject == session.subject,
    ).first()

    if idp is None:
        # Pré-appariement par email (voir architecture.md §20, console d'administration —
        # "créer une base") : à la création d'une base, l'admin désigné n'a pas encore de `sub`
        # OIDC connu (identifiant opaque, jamais deviné à l'avance) — un User + UserIdentityProvider
        # "en attente" (provider_key="pending", external_subject=email) est créé à sa place. Ici,
        # première VRAIE connexion dont l'email correspond : la ligne "en attente" est promue avec
        # le provider/sub réels, plutôt que de créer un second User en double.
        # ⚠️ Providers FÉDÉRÉS uniquement (`provider_key != "local"`) : l'email n'est une preuve
        # d'identité que si un tiers l'a vérifié. Pour le provider local, `session.email` vaut
        # l'identifiant SAISI au formulaire de connexion (voir auth_endpoints.py::login_local) —
        # une chaîne que l'admin de n'importe quelle base peut se faire attribuer en créant chez
        # lui un compte local du même nom. Sans cette condition, il lui suffisait d'employer
        # l'email de l'admin désigné d'une base fraîchement créée pour se faire promouvoir à sa
        # place, groupe "Admin" compris, tant que le vrai destinataire ne s'était pas connecté.
        # `db_slug` (voir plus haut) ferme déjà le passage d'une base à l'autre ; cette condition
        # est indépendante et tient toute seule.
        # Cas d'une instance 100 % locale : le chemin prévu reste la case "Envoyer un lien de
        # réinitialisation" à la création de la base (voir instance_endpoints.py::create_database),
        # où c'est le jeton à usage unique reçu par email qui prouve l'identité, pas une saisie.
        # ⚠️ Et seulement une adresse que le fournisseur GARANTIT (`session.email_verified` :
        # revendication `email_verified: true`, ou `trust_email: true` déclaré pour lui dans
        # instance.yaml). Chez un fournisseur où l'on déclare son adresse sans la prouver,
        # quiconque déclarait celle de l'administrateur désigné prenait sa place (audit
        # d'architecture du 2026-12-29, SEC-5). Adresses comparées après normalisation (casse,
        # espaces) : « Admin@Lycee.fr » saisi à la création reste la même personne.
        pending = None
        if session.email and session.provider_key != "local" and session.email_verified:
            pending = db.query(UserIdentityProvider).filter(
                UserIdentityProvider.provider_key == "pending",
                func.lower(func.trim(UserIdentityProvider.external_subject)) == normalize_email(session.email),
            ).first()

        if pending:
            idp = pending.update(db, {
                "provider_key": session.provider_key, "external_subject": session.subject,
                "first_login_at": session.logged_in_at, "last_login_at": session.logged_in_at,
            })
        else:
            # Auto-création d'un compte pour une identité que cette base ne connaît pas :
            # DÉSACTIVÉE par défaut. Elle visait le cas « fournisseur fédéré + établissement
            # unique », où tout porteur d'une identité valide est effectivement légitime. Sur une
            # instance qui héberge plusieurs établissements fédérés par le même OIDC académique,
            # elle signifiait tout autre chose : n'importe quel enseignant de l'académie pouvait
            # faire apparaître une ligne `users` dans CHAQUE base, en changeant un simple en-tête
            # HTTP. Aucune fuite de données (le compte créé n'a aucun droit), mais des tables qui
            # se remplissent de comptes fantômes et une isolation locative qui ne repose plus que
            # sur « le moteur de droits est restrictif par défaut » au lieu de « cette personne
            # n'a rien à faire ici ».
            # Le refus est aussi une meilleure réponse à l'utilisateur qu'une application vide :
            # `apiFetch()` le renvoie vers le sélecteur, qui liste les bases où il a un compte.
            if not settings.auth.auto_provision_users:
                raise HTTPException(status_code=403, detail={"code": "NOT_PROVISIONED"})
            user = User.create(db, {
                "first_name": session.first_name or "?",
                "last_name": session.last_name or "?",
                "email": session.email,
            })
            idp = UserIdentityProvider.create(db, {
                "user_id": user.id, "provider_key": session.provider_key, "external_subject": session.subject,
                "first_login_at": session.logged_in_at, "last_login_at": session.logged_in_at,
            })
    else:
        # Identité déjà connue de cette base : `last_login_at` doit avancer une fois PAR VRAI LOGIN
        # (session.logged_in_at, fixé une seule fois à la connexion — voir instance_session.py),
        # jamais à chaque requête (voir architecture.md §9.I — le bug d'origine, et pourquoi
        # `login_local` ne le fait plus elle-même : ce mécanisme générique suffit désormais pour
        # local ET OIDC, qui n'ont donc plus besoin d'un traitement séparé chacun de leur côté).
        # DateTime "naïve" en base (voir password_reset_token.py::_as_utc, même piège) : toujours
        # écrite en UTC ici, donc toujours sûr de réattacher tzinfo=utc avant de comparer.
        current = idp.last_login_at
        if current is not None and current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        if current is None or current < session.logged_in_at:
            idp.update(db, {"last_login_at": session.logged_in_at})

    if not idp.user.active:
        raise HTTPException(status_code=403, detail={"code": "USER_INACTIVE"})

    # Sessions révoquées avant cette date (voir User.session_epoch) : posée par tout changement de
    # mot de passe. Le cookie reste cryptographiquement valide — c'est bien pour ça qu'il faut ce
    # contrôle : sans état serveur, rien d'autre ne peut invalider une session déjà émise.
    # Comparaison contre `logged_in_at`, l'instant du VRAI parcours de connexion, jamais recalculé
    # par les réémissions de fenêtre glissante (voir instance_session.py) — une session ouverte
    # avant le changement reste donc bien du mauvais côté de la frontière, même si son cookie a été
    # réémis depuis. DateTime naïve en base, toujours écrite en UTC : tzinfo réattaché avant
    # comparaison (même piège que last_login_at ci-dessus).
    epoch = idp.user.session_epoch
    if epoch is not None:
        if epoch.tzinfo is None:
            epoch = epoch.replace(tzinfo=timezone.utc)
        if session.logged_in_at < epoch:
            raise HTTPException(status_code=401, detail={"code": "NOT_AUTHENTICATED"})

    if (
        idp.provider_key == "local"
        and idp.must_change_password
        and request.url.path not in _PASSWORD_CHANGE_GATE_EXEMPT_PATHS
    ):
        raise HTTPException(status_code=403, detail={"code": "PASSWORD_CHANGE_REQUIRED"})

    db.skolastix_user_id = idp.user_id
    # Langue de la requête (voir core/i18n) : celle du compte, à défaut celle de l'instance — plus
    # celle du navigateur, posée par LanguageMiddleware pour les pages d'avant la connexion.
    from backend.app.core.i18n import set_request_language
    db.klepsydrix_language = idp.user.language
    set_request_language(idp.user.language)
    return idp.user
