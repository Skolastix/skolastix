"""
Session au niveau instance (voir architecture.md, "Architecture de routage HTTP" / specs/) : prouve
QUI l'utilisateur prétend être (identité vérifiée par un fournisseur — OIDC ou provider local),
indépendamment de toute base. Un cookie signé (itsdangerous), pas une table. Il porte un identifiant
de session tiré au hasard (`session_id`) : « Se déconnecter » l'inscrit dans la liste des sessions
révoquées, et le cookie recopié ne sert plus (core/session_revocation.py, audit d'architecture,
SEC-5 point 5). Un cookie sans identifiant (émis avant) est refusé : une reconnexion, une fois.

Durée de vie ABSOLUE (`auth.session_absolute_timeout_minutes`, 12 heures par défaut) : au-delà,
comptée depuis la connexion, il faut se reconnecter, même en restant actif.

Expiration par INACTIVITÉ (`auth.session_idle_timeout_minutes`, voir instance.example.yaml), pas
une durée fixe depuis la connexion : `require_instance_session` réémet le cookie (nouvel horodatage
signé) une fois que le jeton courant a plus de `_REFRESH_THRESHOLD_SECONDS` d'ancienneté — la
fenêtre glisse donc au fil de l'activité, et seule une période d'inactivité ininterrompue supérieure
au délai configuré force une reconnexion.

⚠️ Ne PAS réémettre à CHAQUE requête (une première version le faisait) : plusieurs requêtes
authentifiées peuvent être en vol au moment même où l'utilisateur clique sur "Se déconnecter"
(ex: chargement initial de la page encore en cours) — si l'une d'elles répond APRÈS que `/logout`
a supprimé le cookie, son propre `Set-Cookie` (un jeton encore valide) écraserait la suppression et
ressusciterait silencieusement la session. Trouvé par `frontend/e2e/auth.spec.ts` ("se déconnecter
efface la session..."), pas par un raisonnement a priori. En ne réémettant qu'après un seuil
(quelques minutes), un jeton tout juste émis à la connexion ne déclenche plus aucun `Set-Cookie`
lors des requêtes qui suivent immédiatement — la course ne peut plus se produire dans ce laps de
temps très court, tout en conservant un vrai comportement de fenêtre glissante sur la durée réelle
d'une session (le seuil est très petit devant `session_idle_timeout_minutes`, largement dominé).
"""
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from backend.app.core.config import settings
from backend.app.core.secret_key import instance_secret_key

COOKIE_NAME = "skolastix_session"
_REFRESH_THRESHOLD_SECONDS = 5 * 60

_SALT = "klepsydrix-instance-session"


class _LazySerializer:
    """Le signataire des cookies, construit au premier usage avec la clé de l'instance (voir
    core/secret_key.py) : importer ce module ne doit ni lire ni créer `run/secret_key`."""

    def _get(self) -> URLSafeTimedSerializer:
        return URLSafeTimedSerializer(instance_secret_key(), salt=_SALT)

    def dumps(self, obj):
        return self._get().dumps(obj)

    def loads(self, token, **kwargs):
        return self._get().loads(token, **kwargs)


_serializer = _LazySerializer()


def _max_age_seconds() -> int:
    # Lu à chaque appel (pas figé au chargement du module) — cohérent avec le reste de la config
    # (ex: master_auth.py lit settings.master_db_local_auth à chaque appel), pour qu'un changement
    # d'instance.yaml prenne effet dès le prochain redémarrage sans dépendre de l'ordre d'import.
    return settings.auth.session_idle_timeout_minutes * 60


def absolute_lifetime() -> timedelta:
    """Durée de vie absolue d'une session (`auth.session_absolute_timeout_minutes`), lue à chaque appel."""
    return timedelta(minutes=settings.auth.session_absolute_timeout_minutes)


def new_session_id() -> str:
    """Identifiant d'une session, tiré au hasard à chaque VRAIE connexion (128 bits)."""
    return secrets.token_urlsafe(16)


def cookies_secure() -> bool:
    """
    Drapeau `Secure` de TOUS les cookies posés par l'application (session instance, base courante,
    session Authlib — voir main.py) : déduit de `server.public_base_url` plutôt que configuré à
    part, pour qu'il n'y ait rien de plus à penser au déploiement. En dev, `public_base_url` vaut
    son défaut `http://localhost:3000` → False, comportement inchangé ; en production ce champ
    porte déjà le vrai domaine en https (il sert à construire les liens de réinitialisation de mot
    de passe, inutilisables sinon) → True, et le cookie de session cesse de circuler en clair.
    """
    return settings.server.public_base_url.lower().startswith("https://")


@dataclass
class InstanceSession:
    provider_key: str
    subject: str
    # Horodatage du VRAI parcours de connexion (soumission du formulaire local, ou retour du
    # fournisseur OIDC) — fixé UNE SEULE FOIS par set_session_cookie, jamais recalculé lors des
    # réémissions par glissement de la fenêtre d'inactivité (voir require_instance_session, qui le
    # reporte tel quel). Lu par database.py::current_db_user pour décider si `last_login_at` (par
    # base, sur UserIdentityProvider) doit avancer — le même mécanisme sert local ET OIDC, qui
    # n'ont donc plus besoin d'un traitement séparé chacun de leur côté (voir architecture.md §9.I).
    # Défaut (instant présent) utilisé UNIQUEMENT par les appelants qui construisent une
    # InstanceSession sans passer par require_instance_session/set_session_cookie (ex: les tests
    # qui exercent une autre logique que le suivi de connexion) — le chemin réel passe toujours
    # explicitement par require_instance_session, qui la fixe/reporte lui-même.
    logged_in_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    # Base dans laquelle l'identité a RÉELLEMENT été vérifiée — renseigné UNIQUEMENT pour le
    # provider local (`login_local`), None pour OIDC et pour le mot de passe maître, qui
    # s'authentifient au niveau instance, avant tout choix de base (voir architecture.md §17.F).
    #
    # ⚠️ Sans ce champ, une identité locale était une identité d'INSTANCE : le cookie ne portait
    # que (provider_key="local", subject=identifiant saisi), et `database.py::current_db_user`
    # allait rechercher ce couple dans la base désignée par l'en-tête X-Skolastix-Database, choisi
    # librement par l'appelant. Un admin d'une base quelconque (droit `create` sur
    # `user_identity_providers`, normal pour le groupe "Admin") pouvait donc s'y créer un compte
    # local portant l'identifiant d'un utilisateur d'une AUTRE base, s'y connecter, puis changer
    # d'en-tête pour devenir cet utilisateur-là, avec tous ses droits. C'est exactement le
    # raisonnement déjà écrit pour `super_admins` (voir config.py::SuperAdminPair), dont la
    # conclusion n'avait été tirée que pour les super-admins, pas pour les comptes ordinaires.
    # Le cookie étant signé (itsdangerous), ce slug n'est pas falsifiable par le client.
    db_slug: str | None = None
    # Connus au moment de la connexion (claims OIDC, ou None pour le provider local) — utilisés
    # UNIQUEMENT pour peupler un User nouvellement auto-créé sur une base qui ne le connaît pas
    # encore (voir database.py::current_db_user) ; jamais resynchronisés sur les requêtes suivantes.
    first_name: str | None = None
    last_name: str | None = None
    email: str | None = None
    # Le fournisseur se porte-t-il garant de `email` ? Vrai seulement si sa revendication
    # `email_verified` vaut vrai, ou s'il est déclaré `trust_email: true` dans instance.yaml (voir
    # config.py::IdentityProviderConfig) ; calculé une fois, au retour du fournisseur
    # (auth_endpoints.py::oidc_callback). Seule une adresse garantie peut promouvoir un compte « en
    # attente » (database.py::current_db_user) : chez un fournisseur où l'on déclare son adresse sans
    # la prouver, quiconque déclarait celle de l'administrateur désigné d'une base prenait sa place
    # (audit d'architecture du 2026-12-29, SEC-5). Faux pour le provider local et pour un cookie
    # émis avant ce champ (une reconnexion suffit).
    email_verified: bool = False
    # Identifiant de la session (voir la docstring du module) : fixé à la connexion, reporté tel
    # quel par les réémissions de la fenêtre glissante, inscrit dans la liste des sessions révoquées
    # à la déconnexion (core/session_revocation.py). Tiré au hasard pour une InstanceSession
    # construite à la main (tests).
    session_id: str = field(default_factory=new_session_id)


def set_session_cookie(
    response: Response, provider_key: str, subject: str,
    first_name: str | None = None, last_name: str | None = None, email: str | None = None,
    logged_in_at: datetime | None = None, db_slug: str | None = None, email_verified: bool = False,
    session_id: str | None = None,
) -> None:
    """
    `logged_in_at` et `session_id` : ne les passer QUE pour reporter les valeurs d'une session
    existante (réémission par glissement, voir require_instance_session) — laissés à None (défaut)
    partout ailleurs, un VRAI login (login_local, oidc_callback, login_master, changement de mot de
    passe) ouvre ainsi toujours une nouvelle session, datée de l'instant présent.

    `db_slug` : OBLIGATOIRE pour le provider local (voir InstanceSession.db_slug), interdit de fait
    pour les autres (rien à y mettre — ils ne s'authentifient contre aucune base).
    """
    if logged_in_at is None:
        logged_in_at = datetime.now(timezone.utc)
    if session_id is None:
        session_id = new_session_id()
    token = _serializer.dumps({
        "provider_key": provider_key, "subject": subject,
        "first_name": first_name, "last_name": last_name, "email": email,
        "logged_in_at": logged_in_at.isoformat(), "db_slug": db_slug,
        "email_verified": email_verified, "sid": session_id,
    })
    # Le navigateur oublie le cookie à la première des deux échéances : inactivité, ou fin de la
    # durée de vie absolue (le serveur refuse de toute façon au-delà, voir require_instance_session).
    remaining = absolute_lifetime() - (datetime.now(timezone.utc) - logged_in_at)
    max_age = max(0, min(_max_age_seconds(), int(remaining.total_seconds())))
    response.set_cookie(
        COOKIE_NAME, token, max_age=max_age, httponly=True, samesite="lax", path="/",
        secure=cookies_secure(),
    )


def clear_session_cookie(response: Response) -> None:
    # Mêmes attributs qu'à la pose (samesite/secure) : un navigateur qui ne les retrouve pas peut
    # considérer qu'il s'agit d'un AUTRE cookie et laisser l'original en place.
    response.delete_cookie(COOKIE_NAME, path="/", samesite="lax", secure=cookies_secure())


def _not_authenticated() -> HTTPException:
    return HTTPException(status_code=401, detail={"code": "NOT_AUTHENTICATED"})


def _decode_session(token: str | None) -> tuple[InstanceSession, datetime]:
    """Le cookie décodé et vérifié (signature, inactivité, identifiant, durée de vie absolue,
    console révoquée), avec l'instant de sa signature ; 401 `NOT_AUTHENTICATED` sinon. La liste
    des sessions révoquées d'une base, elle, est lue avec l'identité (database.py::current_db_user)."""
    if not token:
        raise _not_authenticated()
    try:
        data, issued_at = _serializer.loads(token, max_age=_max_age_seconds(), return_timestamp=True)
    except (BadSignature, SignatureExpired):
        raise _not_authenticated()
    # Cookie émis avant l'identifiant de session (audit d'architecture, SEC-5 point 5) : il ne
    # pourrait jamais être révoqué. Refusé, comme un cookie local sans `db_slug` ci-dessous : une
    # reconnexion, une seule fois, au déploiement de cette version.
    session_id = data.get("sid")
    if not isinstance(session_id, str) or not session_id:
        raise _not_authenticated()
    # `logged_in_at` absent : cookie émis avant l'introduction de ce champ — repli sur l'horodatage
    # de signature itsdangerous (`issued_at`), une approximation raisonnable pour une session déjà
    # en cours (pas pire que l'ancien comportement, qui n'avait aucune notion de "date de login").
    logged_in_at = datetime.fromisoformat(data["logged_in_at"]) if "logged_in_at" in data else issued_at
    session = InstanceSession(
        provider_key=data["provider_key"], subject=data["subject"], logged_in_at=logged_in_at,
        db_slug=data.get("db_slug"),
        first_name=data.get("first_name"), last_name=data.get("last_name"), email=data.get("email"),
        email_verified=data.get("email_verified") is True, session_id=session_id,
    )
    # Cookie local émis AVANT l'introduction de `db_slug` : impossible de savoir dans quelle base
    # le mot de passe avait été vérifié, donc impossible d'appliquer le contrôle de
    # `current_db_user` — on refuse plutôt que de laisser passer (une reconnexion, une seule fois,
    # au déploiement de cette version). Volontairement différent du repli permissif retenu pour
    # `logged_in_at` : là-bas un champ manquant ne coûtait qu'une approximation d'horodatage, ici
    # il rouvrirait exactement la faille que ce champ ferme.
    if session.provider_key == "local" and session.db_slug is None:
        raise _not_authenticated()
    # Durée de vie ABSOLUE, comptée depuis la vraie connexion : la fenêtre d'inactivité glisse, pas
    # elle. Un cookie volé ne sert donc jamais plus longtemps que ce délai.
    if datetime.now(timezone.utc) - session.logged_in_at >= absolute_lifetime():
        raise _not_authenticated()
    # Mot de passe maître : aucune base où inscrire la session ; sa déconnexion avance une date
    # d'instance (core/session_revocation.py). Lue ici seulement pour lui : zéro coût pour les autres.
    from backend.app.core.master_auth import MASTER_PROVIDER_KEY
    if session.provider_key == MASTER_PROVIDER_KEY:
        from backend.app.core.session_revocation import console_session_revoked
        if console_session_revoked(session):
            raise _not_authenticated()
    return session, issued_at


def read_session(request: Request) -> InstanceSession | None:
    """La session du cookie si elle est valide, None sinon — sans lever (déconnexion)."""
    try:
        return _decode_session(request.cookies.get(COOKIE_NAME))[0]
    except HTTPException:
        return None


def require_instance_session(request: Request, response: Response) -> InstanceSession:
    session, issued_at = _decode_session(request.cookies.get(COOKIE_NAME))
    # Fenêtre glissante, mais throttlée (voir docstring du module) : ne réémet le cookie que si le
    # jeton courant a plus de _REFRESH_THRESHOLD_SECONDS d'ancienneté. `logged_in_at` et
    # `session_id` sont reportés TELS QUELS (jamais recalculés ici) — un glissement n'est pas une
    # reconnexion.
    age = datetime.now(timezone.utc) - issued_at
    if age > timedelta(seconds=_REFRESH_THRESHOLD_SECONDS):
        set_session_cookie(
            response, provider_key=session.provider_key, subject=session.subject,
            first_name=session.first_name, last_name=session.last_name, email=session.email,
            logged_in_at=session.logged_in_at, db_slug=session.db_slug,
            email_verified=session.email_verified, session_id=session.session_id,
        )
    return session


def identity_valid_in(session: InstanceSession, slug: str) -> bool:
    """
    Cette identité peut-elle être recherchée dans la base `slug` ? Règle UNIQUE, appliquée partout
    où une identité d'instance rencontre une base : données applicatives
    (database.py::current_db_user) et console d'instance (instance_admin.py::is_db_admin,
    identity_exists_in, donc administrable_databases, databases_for_identity et require_admin_of).

    - identité locale : seulement dans la base où son mot de passe a été vérifié (`db_slug`). Son
      identifiant est choisi librement par l'administrateur de n'importe quelle base, il ne prouve
      rien ailleurs ;
    - identité fédérée (OIDC) : partout, son `subject` est émis par un tiers, hors de portée d'un
      administrateur de base ;
    - mot de passe maître : nulle part. Il ouvre la console en super-administrateur, jamais un
      compte d'une base.

    Pourquoi une seule fonction : la règle de la liaison locale avait été écrite dans
    `current_db_user` seulement. La console, qui faisait sa propre recherche, l'ignorait — un
    administrateur d'une base A qui donnait à son compte local l'identifiant de l'administrateur
    d'une base B obtenait la sauvegarde, la restauration et la suppression de B (audit
    d'architecture du 2026-12-29, SEC-1).
    """
    from backend.app.core.master_auth import MASTER_PROVIDER_KEY

    if session.provider_key == MASTER_PROVIDER_KEY:
        return False
    if session.provider_key == "local":
        return session.db_slug is not None and session.db_slug == slug
    return True
