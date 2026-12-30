"""
Routes d'authentification au niveau instance — voir architecture.md, "Architecture de routage
HTTP". Toutes publiques (aucune session requise) sauf /logout, qui accepte l'absence de session
sans erreur (déconnecter un utilisateur déjà déconnecté doit rester un no-op réussi, pas une 401),
et les routes d'un utilisateur connecté (changement de mot de passe, déconnexion de tous ses
appareils).
"""
import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session
from pydantic import BaseModel

from backend.app.core.config import settings
from backend.app.core.database import get_db, current_db_user
from backend.app.core import db_registry
from backend.app.core.client_ip import client_ip
from backend.app.core.log_privacy import identifier_fingerprint
from backend.app.core import rate_limit
from backend.app.core.instance_session import (
    InstanceSession, set_session_cookie, clear_session_cookie, cookies_secure, read_session,
    require_instance_session,
)
from backend.app.core.session_revocation import revoke_all_sessions_of, revoke_session
from backend.app.core.oidc import oauth, claim_is_true, claim_mapping_for, provider_trusts_email
from backend.app.core.route_guard import system_scoped
from backend.app.core.mailer import send_password_reset_email
from backend.app.core.models.user import UserIdentityProvider
from backend.app.core.models.password_reset_token import PasswordResetToken
from backend.app.core.i18n import _, gettext

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth")


@router.get("/providers")
@system_scoped("Affiché sur l'écran de connexion, avant toute session. Ne renvoie que les fournisseurs actifs, jamais leurs secrets.")
def list_providers():
    """Fournisseurs actifs de l'instance — jamais `params` (secrets client OIDC)."""
    return [
        {"key": p.key, "label": gettext(p.label), "logo": p.logo, "protocol": p.protocol}
        for p in settings.identity_providers if p.active
    ]


class LocalLoginPayload(BaseModel):
    identifier: str
    password: str


def _login_counters(ip: str, slug: str, identifier: str) -> list[tuple[str, str, int]]:
    """(seau, clé, plafond) des compteurs d'échecs de la connexion locale — voir login_local."""
    auth = settings.auth
    return [
        ("login_local", f"{ip}|{slug}|{identifier}", auth.rate_limit_attempts),
        ("login_local_ip", ip, auth.rate_limit_attempts_per_ip),
        ("login_local_account", f"{slug}|{identifier}", auth.rate_limit_attempts_per_account),
    ]


@router.post("/login/local")
@system_scoped("Authentification : on ne peut pas exiger un utilisateur déjà résolu pour se connecter.")
def login_local(payload: LocalLoginPayload, request: Request, response: Response, db: Session = Depends(get_db)):
    """
    Connexion au provider "local", propre à UNE base (voir architecture.md : contrairement à un
    provider OIDC fédéré, le mot de passe local vit dans `user_identity_providers` de la base
    ciblée — le frontend envoie donc explicitement l'en-tête X-Skolastix-Database, ici depuis le
    champ "base" du formulaire, pas depuis le cookie skolastix_db habituel). Succès : pose la
    session instance ET le cookie de base en une seule réponse (l'utilisateur a déjà choisi les
    deux dans le même formulaire, inutile de le refaire passer par /select-database).

    Journalise chaque ÉCHEC en WARNING (voir architecture.md §17.H, deploy/fail2ban/klepsydrix-
    local-login.conf), pour fail2ban, ET oppose un plancher applicatif (core/rate_limit.py) — les
    deux sont complémentaires : fail2ban bannit plus tôt et pour toute la machine, le limiteur
    garantit qu'une instance où fail2ban n'est pas déployé n'est pas sans protection du tout.

    Pas de log pour un SUCCÈS (contrairement au mot de passe maître) : une connexion
    locale réussie est le flux normal et quotidien de l'application, pas un évènement rare à haut
    privilège — la journaliser en WARNING noierait le signal utile.
    """
    ip = client_ip(request)
    slug = db_registry.slug_for_session(db)

    # Plancher applicatif en complément de fail2ban (voir core/rate_limit.py pour le pourquoi de ce
    # changement de doctrine). Trois compteurs d'échecs à la fois (audit d'architecture, SEC-4) :
    # - IP + base + identifiant : l'acharnement sur un compte depuis une adresse ;
    # - IP seule, tous comptes : la « pulvérisation » (un mot de passe courant essayé sur mille
    #   comptes ne touchait jamais deux fois le compteur précédent) ;
    # - base + identifiant, toutes adresses : un compte visé depuis plusieurs adresses.
    # Contrôlés AVANT la vérification Argon2, l'opération coûteuse qu'on ne veut pas offrir.
    counters = _login_counters(ip, slug, payload.identifier)
    for bucket, key, limit in counters:
        rate_limit.enforce(bucket, key, ip=ip, limit=limit)

    idp = UserIdentityProvider.verify_local_password(db, payload.identifier, payload.password)
    if idp is None:
        for bucket, key, limit in counters:
            rate_limit.record(bucket, key, limit=limit)
        # Empreinte de l'identifiant, jamais l'adresse elle-même (core/log_privacy.py, SEC-5 point 8).
        logger.warning(
            "Échec de connexion locale depuis %s (base : %s, empreinte de l'identifiant : %s)",
            ip, slug, identifier_fingerprint(payload.identifier),
        )
        raise HTTPException(status_code=401, detail=_("Identifiant ou mot de passe incorrect."))

    # Rejet immédiat, avant même de poser la session — meilleure UX qu'attendre le premier appel
    # applicatif (bloqué de toute façon par database.py::current_db_user, protection faisant
    # autorité pour les sessions déjà ouvertes et pour OIDC, que ce contrôle précoce ne couvre pas).
    # Pas de log WARNING ici (contrairement à l'échec de mot de passe ci-dessus) : le mot de passe
    # était CORRECT, ce n'est pas un signal de brute-force à faire remonter à fail2ban.
    if not idp.user.active:
        raise HTTPException(status_code=403, detail=_("Ce compte est désactivé."))

    # last_login_at n'est PAS mise à jour ici — mécanisme générique désormais commun à local ET
    # OIDC (voir database.py::current_db_user, architecture.md §9.I) : dès la prochaine requête sur
    # cette base (le rechargement de page qui suit immédiatement ce login), current_db_user la fait
    # avancer à session.logged_in_at, fixé par set_session_cookie ci-dessous.

    # identifier sert aussi d'email pour le pré-appariement par email (voir database.py::
    # current_db_user) : convention du provider local, ses identifiants sont par nature des emails.
    # `db_slug=slug` : la base dans laquelle le mot de passe VIENT d'être vérifié est scellée dans
    # le cookie signé — `current_db_user` refuse ensuite cette identité sur toute autre base (voir
    # core/instance_session.py::InstanceSession.db_slug pour l'usurpation que cela ferme).
    set_session_cookie(
        response, provider_key="local", subject=payload.identifier, email=payload.identifier,
        db_slug=slug,
    )
    response.set_cookie(
        "skolastix_db", slug, httponly=False, samesite="lax", path="/", secure=cookies_secure(),
    )
    return {"status": "success"}


def _refuse_on_demo_instance() -> None:
    """
    Instance de démonstration (`demo_instance`, voir specs/architecture.md §27.I) : les visiteurs
    partagent un même compte, le premier qui en changerait le mot de passe fermerait la démo à tous
    les autres. Vaut pour les trois routes de mot de passe et pour tous les comptes de la base.
    """
    if settings.demo_instance:
        raise HTTPException(status_code=403, detail=_("Les mots de passe ne peuvent pas être changés sur une instance de démonstration."))


class PasswordResetRequestPayload(BaseModel):
    identifier: str


@router.post("/password-reset/request")
@system_scoped("Réinitialisation de mot de passe : par nature accessible à qui ne peut PAS se connecter. Réponse générique, aucune donnée renvoyée.")
def password_reset_request(payload: PasswordResetRequestPayload, request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """
    Provider "local" uniquement (voir architecture.md §17.G) — toujours la même réponse générique,
    que l'identifiant corresponde à un compte réel ou non (énumération) : un email n'est envoyé QUE
    si un compte local correspondant existe vraiment, mais l'appelant ne peut jamais le déduire de
    la réponse HTTP elle-même.

    **Ni le contenu ni le temps de la réponse** ne doivent le trahir (audit d'architecture du
    2026-12-29, BACK-8) : le courriel part APRÈS la réponse (`BackgroundTasks`), sans quoi la
    réponse attendait le serveur de messagerie — quelques centaines de millisecondes — seulement
    quand le compte existe. Route `def` (exécutée par FastAPI dans un fil à part) : ses requêtes SQL
    ne bloquent plus la boucle d'événements du worker (voir tests/test_async_routes.py).

    Limitée en débit et JOURNALISÉE (elle ne l'était ni l'un ni l'autre) : sans quoi n'importe qui
    peut déclencher en boucle des envois vers l'adresse d'un utilisateur connu. Le dégât n'est pas
    tant le harcèlement que la mise en liste noire du domaine expéditeur par les fournisseurs de
    messagerie — durable, et pénible à réparer. Ici TOUTE demande est comptée, pas seulement celles
    qui aboutissent : distinguer les deux révélerait quels identifiants existent, exactement ce que
    la réponse générique s'attache à cacher.
    """
    _refuse_on_demo_instance()
    ip = client_ip(request)
    rate_limit.enforce("password_reset", f"{ip}|{payload.identifier}", ip=ip)
    rate_limit.record("password_reset", f"{ip}|{payload.identifier}")
    # WARNING, au format lu par fail2ban (deploy/fail2ban/skolastix-password-reset.conf, contrat
    # vérifié par tests/test_fail2ban_filter_contracts.py) — même traitement que les échecs de
    # connexion : une demande isolée est banale, une rafale ne l'est pas.
    # Empreinte de l'identifiant, jamais l'adresse elle-même (core/log_privacy.py, SEC-5 point 8).
    logger.warning(
        "Demande de réinitialisation de mot de passe depuis %s (empreinte de l'identifiant : %s)",
        ip, identifier_fingerprint(payload.identifier),
    )

    idp = db.query(UserIdentityProvider).filter(
        UserIdentityProvider.provider_key == "local",
        UserIdentityProvider.external_subject == payload.identifier,
    ).first()
    if idp:
        _, raw_token = PasswordResetToken.issue(db, idp.id, settings.auth.password_reset_ttl_minutes)
        db.commit()
        slug = db_registry.slug_for_session(db)
        reset_url = f"{settings.server.public_base_url}/password-reset/confirm?token={raw_token}&db={slug}"
        background_tasks.add_task(_send_reset_email_after_response, idp.external_subject, reset_url, payload.identifier)
    return {"status": "success"}


async def _send_reset_email_after_response(to_email: str, reset_url: str, identifier: str) -> None:
    """Tâche de fond de `password_reset_request` : la réponse est déjà partie, un échec d'envoi
    (SMTP mal configuré, indisponible) ne peut que finir au journal. Le jeton reste valable."""
    try:
        await send_password_reset_email(to_email, reset_url)
    except Exception:
        logger.exception(
            "Échec d'envoi de l'email de réinitialisation de mot de passe (empreinte de l'identifiant : %s)",
            identifier_fingerprint(identifier),
        )


class PasswordResetConfirmPayload(BaseModel):
    token: str
    new_password: str


@router.post("/password-reset/confirm")
@system_scoped("Suite de /password-reset/request : le jeton à usage unique EST l'authentification (voir PasswordResetToken.consume).")
def password_reset_confirm(payload: PasswordResetConfirmPayload, db: Session = Depends(get_db)):
    """Jeton invalide/expiré/déjà utilisé : un seul message générique (voir PasswordResetToken.consume,
    ne distingue jamais la raison précise — même principe d'énumération que /password-reset/request)."""
    _refuse_on_demo_instance()
    idp = PasswordResetToken.consume(db, payload.token)
    if idp is None:
        raise HTTPException(status_code=400, detail=_("Lien invalide ou expiré."))
    idp.set_local_password(db, payload.new_password)
    db.commit()
    return {"status": "success"}


class PasswordChangePayload(BaseModel):
    current_password: str
    new_password: str


@router.post("/password/change")
def password_change(
    payload: PasswordChangePayload,
    response: Response,
    user=Depends(current_db_user),
    db: Session = Depends(get_db),
    session=Depends(require_instance_session),
):
    """
    Changement de mot de passe par un utilisateur DÉJÀ connecté — contrairement à
    /password-reset/*, qui ne suppose aucune session (identifiant + jeton à usage unique en tenant
    lieu). Exempté du blocage `PASSWORD_CHANGE_REQUIRED` posé par `current_db_user` (voir
    database.py) : c'est justement la route qui permet d'en sortir, elle doit rester atteignable
    tant que le flag est posé.

    Bypass DÉLIBÉRÉ et ÉTROIT du moteur de droits (db.skolastix_user_id, voir models/base.py) : la
    plupart des utilisateurs (un enseignant, par ex.) n'ont aucun droit d'écriture sur
    user_identity_providers — ce n'est pas censé être le cas, changer SON PROPRE mot de passe doit
    rester possible quel que soit le profil de droits. La légitimité de cette écriture précise est
    déjà entièrement vérifiée par le code ci-dessous (idp.user_id == user.id, mot de passe actuel
    contrôlé) AVANT toute écriture. Le contournement passe par `sudo(db)` (core/system_mode.py) :
    la lecture de la connexion locale de l'utilisateur est elle aussi filtrée, depuis que les
    droits s'appliquent à toute lecture.
    """
    _refuse_on_demo_instance()
    from backend.app.core.system_mode import sudo

    # Mode système délibéré et étroit (voir la docstring) : la connexion locale de l'appelant
    # lui-même, mot de passe actuel vérifié avant toute écriture.
    with sudo(db) as sdb:
        idp = sdb.query(UserIdentityProvider).filter(
            UserIdentityProvider.provider_key == "local",
            UserIdentityProvider.user_id == user.id,
        ).first()
        if idp is None:
            raise HTTPException(status_code=400, detail=_("Aucun compte local associé à cet utilisateur."))
        if not idp.verify_password(sdb, payload.current_password):
            raise HTTPException(status_code=401, detail=_("Mot de passe actuel incorrect."))
        idp.set_local_password(sdb, payload.new_password)

    db.commit()

    # Changer son mot de passe révoque les sessions ouvertes (User.session_epoch) — y compris,
    # mécaniquement, CELLE-CI, puisque le contrôle porte sur l'horodatage de connexion. On réémet
    # donc le cookie de l'appelant avec un `logged_in_at` postérieur à la révocation : les autres
    # navigateurs sont déconnectés, celui qui vient de faire le geste continue. Sans cela,
    # l'utilisateur serait éjecté par sa propre action — et le parcours must_change_password
    # (voir current_db_user) deviendrait une impasse : il faut justement pouvoir continuer
    # immédiatement après. Effet de bord assumé : `last_login_at` avance (voir current_db_user),
    # ce qui est fidèle — il vient bien de se ré-authentifier en fournissant son mot de passe.
    set_session_cookie(
        response, provider_key=session.provider_key, subject=session.subject,
        first_name=session.first_name, last_name=session.last_name, email=session.email,
        db_slug=session.db_slug, email_verified=session.email_verified,
    )
    return {"status": "success"}


def safe_next(value: Optional[str], default: str = "/") -> str:
    """
    Destination après connexion (`next`), si c'est un chemin de CETTE application ; `default` sinon.
    Audit d'architecture du 2026-12-29, SEC-4 « redirection ouverte » : sans contrôle, un lien
    `…/oidc/login/…?next=https://site-piege.example` renvoyait l'utilisateur fraîchement connecté
    vers un site qui imite Skolastix et lui redemande son mot de passe.

    Règle unique, la même que `safeNext()` côté front (frontend/src/utils/safeNext.ts) : le chemin
    commence par `/`, mais ni par `//` ni par `/` suivi d'une barre oblique inverse (que les
    navigateurs lisent comme une adresse d'un autre site), et ne contient aucun caractère de contrôle (le navigateur retire tabulations et
    sauts de ligne : `/<tabulation>/site.example` deviendrait `//site.example`). Un schéma (`https:`,
    `javascript:`) ne peut donc pas y figurer en tête.
    """
    if not isinstance(value, str) or not value.startswith("/") or value.startswith(("//", "/\\")):
        return default
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in value):
        return default
    return value


# Clé de session (cookie signé de SessionMiddleware, déjà utilisé par Authlib pour l'état OIDC) où
# la destination attend le retour du fournisseur d'identité.
_OIDC_NEXT_SESSION_KEY = "oidc_next"


@router.get("/oidc/login/{provider_key}")
@system_scoped("Départ vers le fournisseur d'identité : c'est le point d'entrée de l'authentification elle-même.")
async def oidc_login(provider_key: str, request: Request, next: str = "/"):
    client = oauth.create_client(provider_key)
    if client is None:
        raise HTTPException(status_code=404, detail=_("Fournisseur d'identité inconnu."))
    # `next` reste dans la session, contrôlé, au lieu de voyager dans l'adresse de retour : collé
    # tel quel, sans encodage, un `next` contenant `&` y ajoutait des paramètres. L'adresse de retour
    # enregistrée chez le fournisseur reste ainsi fixe.
    request.session[_OIDC_NEXT_SESSION_KEY] = safe_next(next)
    redirect_uri = str(request.url_for("oidc_callback", provider_key=provider_key))
    return await client.authorize_redirect(request, redirect_uri)


@router.get("/oidc/callback/{provider_key}", name="oidc_callback")
@system_scoped("Retour du fournisseur d'identité : atteint par une redirection navigateur, qui ne peut porter ni session ni en-tête (voir docstring).")
async def oidc_callback(provider_key: str, request: Request, response: Response):
    """
    ⚠️ Non vérifié contre un vrai fournisseur OIDC (EduConnect n'est configuré qu'avec des
    paramètres fictifs dans instance.example.yaml, voir architecture.md) — implémentation Authlib
    standard (échange de code, validation id_token), à valider dès qu'un vrai fournisseur est
    disponible.

    Pas de dépendance `db`/`get_db` ici (contrairement à login_local) — délibéré, pas un oubli :
    ce callback opère au niveau INSTANCE, avant tout choix de base (voir architecture.md §17.F),
    donc n'a besoin de résoudre aucune base. Une version antérieure déclarait
    `db: Session = Depends(get_db)` sans jamais l'utiliser dans son corps — vestige qui exigeait
    l'en-tête X-Skolastix-Database (voir database.py::resolve_database) alors que ce callback est
    atteint par une redirection NAVIGATEUR classique (retour du fournisseur d'identité), qui ne
    peut porter aucun en-tête personnalisé. Corrigé : ce chemin est désormais réellement atteignable
    (voir architecture.md §9.I pour l'historique complet de ce correctif, trouvé en creusant le
    décalage last_login_at entre local et OIDC, pas par un test dédié).
    """
    client = oauth.create_client(provider_key)
    if client is None:
        raise HTTPException(status_code=404, detail=_("Fournisseur d'identité inconnu."))
    token = await client.authorize_access_token(request)
    claims = token.get("userinfo") or {}

    # claim_mapping (instance.yaml) : {nom_du_claim_fournisseur: notre_champ}, ex.
    # {"sub": "external_subject", "given_name": "first_name", ...} — voir claim_mapping_for.
    mapped = {our_field: claims.get(claim_key) for claim_key, our_field in claim_mapping_for(provider_key).items()}
    external_subject = mapped.get("external_subject")
    first_name = mapped.get("first_name")
    last_name = mapped.get("last_name")
    email = mapped.get("email")
    # Revendication standard `email_verified` (OpenID Connect Core § 5.1), ou le claim que
    # `claim_mapping` désigne pour elle ; `trust_email` (instance.yaml) pour un annuaire qui fait
    # autorité sans l'envoyer. Voir InstanceSession.email_verified.
    verified_claim = mapped["email_verified"] if "email_verified" in mapped else claims.get("email_verified")
    email_verified = bool(email) and (claim_is_true(verified_claim) or provider_trusts_email(provider_key))

    if not external_subject:
        raise HTTPException(status_code=400, detail=_("Le fournisseur d'identité n'a pas renvoyé d'identifiant exploitable."))

    set_session_cookie(response, provider_key=provider_key, subject=external_subject, first_name=first_name,
                       last_name=last_name, email=email, email_verified=email_verified)
    from starlette.responses import RedirectResponse
    # Revérifiée au retour : la session pourrait venir d'un ancien code, qui n'y rangeait rien.
    redirect = RedirectResponse(url=safe_next(request.session.pop(_OIDC_NEXT_SESSION_KEY, "/")))
    redirect.headers.update(response.headers)
    return redirect


class MasterLoginPayload(BaseModel):
    password: str


@router.post("/login/master")
@system_scoped("Authentification par mot de passe maître. N'ouvre que la console d'instance : current_db_user rejette explicitement cette identité sur toute route applicative.")
def login_master(payload: MasterLoginPayload, request: Request, response: Response):
    """
    Authentification par mot de passe maître pour la console d'administration (voir
    core/master_auth.py, architecture.md §19.A) — désactivée par défaut, jamais liée à une base. Ne
    donne accès qu'à `instance_router` (console) : `database.py::current_db_user` rejette
    explicitement cette identité fantôme pour toute route applicative.
    """
    from backend.app.core.master_auth import verify_master_password, MASTER_PROVIDER_KEY, MASTER_SUBJECT

    verify_master_password(request, payload.password)
    set_session_cookie(response, provider_key=MASTER_PROVIDER_KEY, subject=MASTER_SUBJECT)
    return {"status": "success"}


@router.post("/logout")
@system_scoped("Déconnecter quelqu'un de déjà déconnecté doit rester un no-op réussi, pas une 401 (voir docstring du module).")
def logout(request: Request, response: Response):
    """
    Efface le cookie de CE navigateur, et inscrit la session dans la liste des sessions révoquées
    (core/session_revocation.py, audit d'architecture SEC-5 point 5) : le même cookie, recopié
    ailleurs, ne sert plus. Sans session valide (déjà déconnecté, cookie expiré ou révoqué), seul le
    cookie est effacé.
    """
    session = read_session(request)
    if session is not None:
        revoke_session(session)
    clear_session_cookie(response)
    return {"status": "success"}


@router.post("/logout-everywhere")
def logout_everywhere(
    response: Response,
    user=Depends(current_db_user),
    session: InstanceSession = Depends(require_instance_session),
    db: Session = Depends(get_db),
):
    """
    « Me déconnecter de tous mes appareils » (menu du compte) : avance `User.session_epoch`, le
    mécanisme du changement de mot de passe, dans chaque base où cette identité a un compte. Toutes
    ses sessions ouvertes avant maintenant sont refusées, CELLE-CI comprise : contrairement au
    changement de mot de passe, le cookie n'est pas réémis, l'utilisateur se reconnecte. Refusé sur
    l'instance de démonstration, dont le compte est partagé par tous les visiteurs.
    """
    if settings.demo_instance:
        raise HTTPException(status_code=403, detail=_(
            "Le compte de démonstration est partagé : il ne peut pas être déconnecté de tous les appareils."))
    # Chaque base est écrite dans sa propre session (core/session_revocation.py), celle-ci comprise :
    # la transaction de la requête (qui a pu écrire `last_login_at`) est close d'abord, sans quoi
    # SQLite refuserait la seconde écriture.
    db.commit()
    revoke_all_sessions_of(session)
    clear_session_cookie(response)
    return {"status": "success"}
