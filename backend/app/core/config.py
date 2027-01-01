import os
import re
from enum import Enum
from pathlib import Path
from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict, YamlConfigSettingsSource
from sqlalchemy.engine import URL

from backend.app.core.i18n import N_, _

# backend/app/core/config.py -> racine du dépôt (4 parents : core, app, backend, racine)
REPO_ROOT = Path(__file__).resolve().parents[3]


def instance_config_path() -> str:
    """Fichier de configuration de l'instance : `SKOLASTIX_CONFIG`, sinon l'ancien nom
    `KLEPSYDRIX_CONFIG` (serveurs installés avant le changement de nom, dont l'unité systemd le
    pose encore), sinon `instance.yaml` à la racine du dépôt."""
    return (os.environ.get("SKOLASTIX_CONFIG") or os.environ.get("KLEPSYDRIX_CONFIG")
            or str(REPO_ROOT / "instance.yaml"))


class DatabaseBackend(str, Enum):
    SQLITE = "sqlite"
    POSTGRESQL = "postgresql"


class DatabaseConfig(BaseModel):
    """
    Section `database:` de instance.yaml — voir instance.example.yaml. `directory` (SQLite) et
    `host` (PostgreSQL) ne sont obligatoires QUE pour le backend sélectionné, d'où la validation
    croisée ci-dessous plutôt que deux champs requis indépendamment.
    """
    backend: DatabaseBackend = DatabaseBackend.SQLITE
    directory: Optional[str] = None
    host: Optional[str] = None
    port: int = 5432
    user: Optional[str] = None
    password: Optional[str] = None
    database_prefix: str = "skolastix_"

    @model_validator(mode="after")
    def _check_backend_requirements(self) -> "DatabaseConfig":
        if self.backend == DatabaseBackend.SQLITE and not self.directory:
            raise ValueError(_("database.directory est obligatoire quand database.backend=sqlite."))
        if self.backend == DatabaseBackend.POSTGRESQL and not self.host:
            raise ValueError(_("database.host est obligatoire quand database.backend=postgresql."))
        return self

    # Lectures typées des deux champs que la validation ci-dessus exige selon le backend : à
    # n'appeler que sous ce backend (None ailleurs, d'où les deux champs Optional).
    @property
    def sqlite_directory(self) -> str:
        assert self.directory is not None, "database.directory n'est renseigné que sous SQLite"
        return self.directory

    @property
    def postgresql_host(self) -> str:
        assert self.host is not None, "database.host n'est renseigné que sous PostgreSQL"
        return self.host


class ServerConfig(BaseModel):
    """Section `server:` — topologie réseau/déploiement (voir architecture.md §20.C)."""
    # Clés inconnues conservées (sans effet) : un module peut y relire un ancien réglage qu'il a
    # repris, comme `shutdown_solver_timeout_seconds` (voir core/modules/instance_config.py).
    model_config = ConfigDict(extra="allow")
    # Origines autorisées à appeler l'API (CORS) — voir architecture.md.
    allowed_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @field_validator("allowed_origins")
    @classmethod
    def _forbid_wildcard_origin(cls, value: list[str]) -> list[str]:
        """
        `"*"` est REFUSÉ, pas seulement déconseillé. `CORSMiddleware` est monté avec
        `allow_credentials=True` (main.py, indispensable : toute l'authentification repose sur un
        cookie) ; or dans cette combinaison Starlette ne renvoie pas `Access-Control-Allow-Origin:
        *` — il RENVOIE L'ORIGINE APPELANTE (`starlette/middleware/cors.py`, "If credentials are
        allowed, then we must respond with the specific origin instead of '*'"). N'importe quel
        site pourrait alors lire l'API avec le cookie de session de la victime : cela annulerait
        d'un coup les trois protections anti-CSRF de l'application (SameSite, préflight sur
        l'en-tête X-Skolastix-Database, corps JSON obligatoire — voir core/csrf.py).

        Une origine sans schéma est refusée dans la foulée : le navigateur compare `Origin` octet
        par octet, `skolastix.exemple.fr` ne correspondrait donc à rien et l'entrée ne ferait
        qu'entretenir l'illusion d'être configurée.
        """
        for entry in value:
            if entry.strip() == "*":
                raise ValueError(
                    _("server.allowed_origins: '*' est refusé — combiné à allow_credentials, il "
                    "autorise n'importe quel site à appeler l'API avec le cookie de session de "
                    "l'utilisateur. Listez explicitement les origines de l'IHM.")
                )
            if not entry.startswith(("http://", "https://")):
                raise ValueError(
                    _("server.allowed_origins: « {entry} » doit inclure le schéma (ex: https://{entry}) — le navigateur compare l'en-tête Origin tel quel.", entry=entry)
                )
        return value
    # Adresses/CIDR des reverse proxies de confiance (voir core/master_auth.py::_client_ip) — vide
    # par défaut (aucun changement de comportement tant que non configuré explicitement). Une fois
    # un reverse proxy externe en place devant l'appli (§20.C), request.client.host devient l'IP DU
    # PROXY, jamais celle du client réel : sans cette liste, ip_allowlist (master_db_local_auth)
    # deviendrait inefficace (soit toujours refusé, soit toujours accepté selon ce qu'on y met).
    trusted_proxies: list[str] = []
    # Plafond de taille d'un corps de requête, en mégaoctets (voir core/upload_limits.py) —
    # s'applique à TOUT envoi : champs binaires génériques (photo d'enseignant, fichier STS-web,
    # transmis en base64 dans le corps JSON) comme n'importe quel futur endpoint. 25 Mo couvre
    # largement une photo ou un flux STS d'établissement.
    max_upload_mb: int = 25
    # Dérogation pour la restauration d'une base (api/instance_endpoints.py) : une sauvegarde
    # d'établissement pèse légitimement des centaines de mégaoctets, contrairement à tout le reste.
    max_restore_upload_mb: int = 500
    # URL absolue publique de CETTE instance (frontend) — nécessaire pour construire un lien
    # cliquable dans un email (une URL relative n'a aucun sens hors du navigateur), voir
    # core/mailer.py. Dev : le frontend Vite local ; prod : le nom de domaine réel derrière le
    # reverse proxy (§20.C), sans slash final.
    public_base_url: str = "http://localhost:3000"
    # Dossier `frontend/dist` (sortie de `vite build`) servi PAR CE PROCESS, en plus de l'API, dans
    # TOUS les déploiements compilés : serveur de production (Caddy ne fait que le HTTPS, la
    # compression et le relais, voir deploy/reverse-proxy/Caddyfile.example) comme distribution
    # Windows autonome (desktop/). Une seule implémentation des règles de l'IHM (repli SPA, cache,
    # types MIME, CSP), donc un seul chemin à tester par release — voir core/spa.py. Par défaut,
    # `frontend/dist` du dépôt ; à changer seulement si l'IHM compilée vit ailleurs (la
    # distribution Windows le fait). En développement, l'IHM est servie par Vite (port 3000) :
    # ce dossier n'y est pas lu, sauf en ouvrant directement le port du backend.
    frontend_dist: str = str(REPO_ROOT / "frontend" / "dist")


class LoggingConfig(BaseModel):
    """
    Section `logging:` — dossier des journaux applicatifs (plan_migration_multi_solver.md §3.3,
    point 2). Vide par défaut : logs sur la sortie standard uniquement (comportement historique,
    redirigés par start_services.sh / systemd). Renseigné, un fichier `skolastix.log` tournant y
    est AJOUTÉ (la sortie standard reste active) — la distribution Windows autonome le pointe vers
    `%LOCALAPPDATA%\\Skolastix\\logs`, hors du dossier applicatif que les mises à jour remplacent.
    """
    directory: Optional[str] = None
    # Rotation : taille max d'un fichier avant bascule, et nombre d'anciens fichiers conservés.
    max_bytes: int = 5 * 1024 * 1024
    backup_count: int = 5


class SmtpConfig(BaseModel):
    """
    Section `smtp:` — connexion sortante pour l'envoi d'emails (réinitialisation de mot de passe,
    voir architecture.md §17.G, core/mailer.py). Absente ou incomplète = envoi IMPOSSIBLE, erreur
    explicite levée au moment de l'envoi — jamais de repli silencieux (ex: journaliser le lien à la
    place enverrait un signal dangereux si oublié actif en production).
    """
    host: Optional[str] = None
    port: int = 587
    user: Optional[str] = None
    password: Optional[str] = None
    from_address: Optional[str] = None
    # STARTTLS (port 587, cas courant) si vrai ; SSL implicite (port 465) si faux. Un seul des deux
    # gérés pour l'instant — pas de besoin identifié d'un mode "aucun chiffrement".
    use_tls: bool = True


class PushConfig(BaseModel):
    """
    Notifications Web Push (architecture.md § 32.E). Sans `vapid_private_key`, elles sont coupées
    (cas par défaut, et de la version Windows) ; elles le sont toujours sur une instance de
    démonstration. Clé privée P-256 en base64url, à générer une fois pour toute l'instance :
    `python -m backend.app.core.notifications.keys`. La changer invalide tous les abonnements.
    """
    vapid_private_key: Optional[str] = None
    # Contact de l'émetteur, transmis aux services de notification (RFC 8292) : `mailto:…` ou une
    # adresse https ; à défaut, server.public_base_url.
    subject: Optional[str] = None
    # Services de notification des navigateurs auxquels le serveur accepte d'envoyer (audit
    # d'architecture, SEC-4 « SSRF », voir core/outbound.py) : un abonnement vers tout autre hôte
    # est refusé à l'enregistrement, et ignoré à l'envoi. Nom exact, ou `*.domaine` pour ses
    # sous-domaines. La liste couvre Chrome (et Edge sous Android), Firefox, Safari et Edge.
    allowed_hosts: list[str] = Field(default_factory=lambda: [
        "fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com", "*.notify.windows.com",
    ])


class PrintingConfig(BaseModel):
    """
    Section `printing:` — impression PDF (voir architecture.md §22.J). `engine` désigne le moteur
    qui convertit en PDF le HTML préparé par le serveur ; seuls les moteurs déclarés dans
    `core/pdf::ENGINES` sont acceptés, et un nom inconnu empêche le démarrage plutôt que de faire
    échouer la première impression.
    """
    engine: str = "weasyprint"
    # Processus d'impression (core/pdf/pool.py). 0 = conversion dans le processus du serveur,
    # une à la fois (comportement historique). "auto" = nombre de cœurs moins un, entre 1 et 4 :
    # un cœur reste au serveur. Créés à la première impression seulement (100 à 200 Mo chacun). La
    # version de bureau en impose 1 sauf réglage explicite (desktop/…/instance_config.py).
    workers: Union[int, Literal["auto"]] = "auto"
    # Durée maximale d'une conversion, attente dans la file non comprise. Au-delà, les processus
    # d'impression sont arrêtés et recréés.
    timeout_seconds: int = 300
    # Impressions acceptées EN PLUS de celles en cours ; au-delà, refus immédiat (503) plutôt
    # qu'une attente sans limite.
    max_queue: int = 20
    # Un processus d'impression est remplacé après ce nombre de conversions (fuites de mémoire
    # des bibliothèques natives, Pango notamment).
    max_tasks_per_worker: int = 50

    @field_validator("workers")
    @classmethod
    def _non_negative_workers(cls, value):
        if value != "auto" and value < 0:
            raise ValueError(_("printing.workers : entier positif ou nul, ou « auto »."))
        return value

    @field_validator("timeout_seconds", "max_tasks_per_worker")
    @classmethod
    def _strictly_positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError(_("printing : timeout_seconds et max_tasks_per_worker doivent valoir au moins 1."))
        return value

    @field_validator("max_queue")
    @classmethod
    def _non_negative_queue(cls, value: int) -> int:
        if value < 0:
            raise ValueError(_("printing.max_queue : entier positif ou nul."))
        return value

    def resolved_workers(self) -> int:
        """Nombre réel de processus d'impression (« auto » résolu selon la machine)."""
        if self.workers == "auto":
            return max(1, min(4, (os.cpu_count() or 2) - 1))
        return self.workers

    @field_validator("engine")
    @classmethod
    def _known_engine(cls, value: str) -> str:
        from backend.app.core.pdf import ENGINES

        if value not in ENGINES:
            raise ValueError(f"printing.engine : moteur PDF inconnu « {value} » (disponibles : {', '.join(sorted(ENGINES))}).")
        return value


class AuthConfig(BaseModel):
    """Section `auth:` — règles métier d'authentification transverses, pas propres à un fournisseur
    précis (voir identity_providers pour ça)."""
    password_reset_ttl_minutes: int = 60
    # Robustesse minimale d'un mot de passe local (UserIdentityProvider._validate_password_strength,
    # models/user.py) : longueur ET diversité de caractères, jamais la longueur seule — voir ce
    # validateur pour le détail de la règle de diversité.
    password_min_length: int = 8
    # Durée maximale d'INACTIVITÉ avant qu'une session instance (core/instance_session.py) expire —
    # pas une durée fixe depuis la connexion : chaque requête authentifiée valide fait glisser la
    # fenêtre (voir instance_session.py::require_instance_session).
    # Ramené de 30 jours à 12 heures : une fenêtre d'un mois sur un poste partagé d'établissement
    # (salle des professeurs, poste de vie scolaire) était la plus grande exposition résiduelle de
    # l'authentification. 12 h couvre confortablement une journée de travail sans jamais enjamber la
    # nuit. Les sessions sont aussi révocables (core/session_revocation.py).
    session_idle_timeout_minutes: int = 60 * 12
    # Durée de vie ABSOLUE d'une session, comptée depuis la connexion : au-delà, il faut se
    # reconnecter, même en restant actif (audit d'architecture, SEC-5 point 5). La fenêtre
    # d'inactivité ci-dessus glisse ; celle-ci non : un cookie volé ne sert jamais plus longtemps.
    # 12 heures : une journée de travail, jamais la nuit. Une instance où chacun travaille sur son
    # propre poste peut l'allonger (par exemple 7 jours, 10080), en gardant l'inactivité courte.
    session_absolute_timeout_minutes: int = 60 * 12

    @field_validator("session_idle_timeout_minutes", "session_absolute_timeout_minutes")
    @classmethod
    def _positive_session_duration(cls, value: int) -> int:
        if value < 1:
            raise ValueError(_("auth : session_idle_timeout_minutes et session_absolute_timeout_minutes doivent valoir au moins 1."))
        return value

    # Limitation de débit applicative sur les points d'entrée d'authentification (voir
    # core/rate_limit.py) : nombre de tentatives RETENUES par fenêtre glissante et par clé
    # (IP + identifiant visé). 0 désactive complètement le mécanisme — à ne faire que si fail2ban
    # est réellement déployé ET vérifié, puisqu'il ne resterait plus aucune limite applicative.
    # Ne compte que les ÉCHECS pour les connexions : un utilisateur légitime ne s'auto-bloque pas.
    # Compteurs propres à chaque worker : plafonds multipliés par le nombre de workers (4 au plus
    # avec le paquet). Fenêtre d'une heure (15 minutes avant le 2026-12-30, décision de
    # l'utilisateur, audit BACK-8) : voir core/rate_limit.py et architecture.md §17.H.
    rate_limit_attempts: int = 10
    rate_limit_window_minutes: int = 60
    # Deux compteurs de plus pour la connexion locale (audit d'architecture, SEC-4), même fenêtre :
    # - par ADRESSE IP, tous comptes confondus : arrête la « pulvérisation » (un mot de passe courant
    #   essayé sur mille comptes, qui ne touchait jamais deux fois le même compteur). Plus large que
    #   le compteur par compte : un établissement sort souvent par une seule adresse ;
    # - par COMPTE (base + identifiant), toutes adresses confondues : protège un compte visé depuis
    #   plusieurs adresses. Revers assumé : au-delà, le compte est bloqué pour tout le monde le temps
    #   de la fenêtre, titulaire compris.
    rate_limit_attempts_per_ip: int = 50
    rate_limit_attempts_per_account: int = 20
    # Créer automatiquement un compte (sans aucun droit) pour une identité FÉDÉRÉE inconnue de la
    # base qu'elle vient de désigner — voir database.py::current_db_user. Faux par défaut : c'est
    # l'administrateur de l'établissement qui déclare ses utilisateurs (ou le pré-appariement par
    # email à la création de la base). À passer à vrai sur une instance mono-établissement fédérée,
    # où tout porteur d'une identité valide du fournisseur est effectivement légitime.
    auto_provision_users: bool = False


class SuperAdminPair(BaseModel):
    """
    Un élément de `super_admins:` (instance.yaml) — identité nommée, individuellement attribuable
    (contrairement au mot de passe maître, voir `MasterAuthConfig` ci-dessous).

    `provider_key: local` est REFUSÉ ici, volontairement — pas une simple précaution : un admin
    d'une base quelconque (droit `create`/`write` complet sur `user_identity_providers`, comme tout
    modèle, pour le groupe "Admin") peut créer LUI-MÊME un compte local avec n'importe quel
    `external_subject` de son choix, y compris une valeur qui correspond à une paire `super_admins`
    configurée ailleurs — `login_local` ne fixe la session qu'avec l'identifiant saisi, sans jamais
    retenir DANS QUELLE base il a été vérifié (voir `database.py`/`auth_endpoints.py`). Une paire
    `super_admins` en `local` serait donc usurpable par n'importe quel admin de base, sur toute
    l'instance. Un fournisseur OIDC fédéré n'a pas ce problème (le `sub` est émis par le fournisseur
    externe, hors de portée d'un admin de base Skolastix) — seul `local` est concerné.
    """
    provider_key: str
    subject: str

    @field_validator("provider_key")
    @classmethod
    def _forbid_local_provider(cls, value: str) -> str:
        if value == "local":
            raise ValueError(
                _("super_admins: provider_key 'local' est refusé (usurpable par n'importe quel admin "
                "de base, voir SuperAdminPair) — utiliser un fournisseur OIDC fédéré, ou le mot de "
                "passe maître (master_db_local_auth) si aucun OIDC n'est encore actif.")
            )
        return value


class MasterAuthConfig(BaseModel):
    """
    Section `master_db_local_auth:` — authentification par mot de passe maître pour la console
    d'administration (voir architecture.md §19.A) : nécessaire quand aucun fournisseur OIDC fédéré
    n'est actif sur l'instance — ce qui inclut le cas où "local" est le seul provider (par nature lié
    à UNE base précise, voir §17.F, et de toute façon refusé dans `super_admins`, voir
    `SuperAdminPair`) : aucun super-admin ne pourrait sinon jamais s'authentifier au niveau instance.
    **Désactivée par défaut** (`enabled: false`). Sur une instance SANS OIDC fédéré, c'est la voie
    normale et permanente vers le statut super-admin, pas juste un filet de secours ponctuel — rien
    à redésactiver. Sur une instance AVEC un OIDC fédéré actif (au moins une paire `super_admins`
    fonctionnelle), redésactiver reste recommandé : un second point d'entrée permanent affaiblirait
    l'authentification fédérée déjà en place.
    """
    enabled: bool = False
    password_hash: Optional[str] = None  # Argon2id — jamais en clair, voir instance.example.yaml
    ip_allowlist: list[str] = []


class IdentityProviderConfig(BaseModel):
    """
    Un élément de la section `identity_providers:` de instance.yaml (niveau instance, pas par
    base — voir architecture.md). `protocol` détermine comment `params` est interprété :
    - "oidc" : `server_metadata_url`, `client_id`, `client_secret`, `scopes`, `claim_mapping`
      (voir Authlib, backend/app/core/oidc.py).
    - "local_password" : aucun paramètre — les identifiants vivent dans `user_identity_providers`
      de chaque base (voir UserIdentityProvider.verify_local_password).

    `trust_email` (OIDC, faux par défaut) : l'adresse renvoyée par ce fournisseur fait autorité même
    sans la revendication `email_verified` — un annuaire académique qui n'émet que des adresses
    qu'il gère lui-même, par exemple. Sans ce réglage, seule une adresse dont le fournisseur affirme
    l'avoir vérifiée (`email_verified: true`) peut promouvoir un compte « en attente » (voir
    database.py::current_db_user et l'audit d'architecture du 2026-12-29, SEC-5). À ne JAMAIS
    activer pour un fournisseur où chacun déclare l'adresse de son choix.
    """
    key: str
    label: str
    logo: Optional[str] = None
    active: bool = True
    protocol: str
    params: dict = {}
    trust_email: bool = False


# Ancienne valeur de démonstration de `secret_key`, publique (elle est dans le dépôt et dans de
# vieux instance.yaml) : elle ne signe plus JAMAIS rien. Trouvée dans la configuration, elle est
# traitée comme une clé absente (voir core/secret_key.py, audit d'architecture du 2026-12-29, SEC-5).
DEMO_SECRET_KEY = "klepsydrix-dev-secret-change-me"

_ENV_PLACEHOLDER = re.compile(r"^\$\{env:([A-Za-z_][A-Za-z0-9_]*)\}$")


def _substitute_env_placeholders(value):
    """
    Convention `${env:NOM_VAR}` dans instance.yaml (voir instance.example.yaml) : permet de
    référencer un secret via une variable d'environnement plutôt que de l'écrire en clair dans le
    fichier de configuration. Récursif sur les dicts/listes pour couvrir toute section future
    (SMTP, clients OIDC...) sans code supplémentaire à écrire pour chacune.
    """
    if isinstance(value, str):
        match = _ENV_PLACEHOLDER.match(value)
        return os.environ.get(match.group(1)) if match else value
    if isinstance(value, dict):
        return {k: _substitute_env_placeholders(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_substitute_env_placeholders(v) for v in value]
    return value


class _YamlSourceWithEnvSubstitution(YamlConfigSettingsSource):
    def __call__(self):
        return _substitute_env_placeholders(super().__call__())


class Settings(BaseSettings):
    PROJECT_NAME: str = "Skolastix"
    # Langue de l'instance (voir core/i18n) : celle d'un utilisateur qui n'en a pas choisi.
    language: str = "fr"
    API_V1_STR: str = "/api"

    database: DatabaseConfig = DatabaseConfig(backend=DatabaseBackend.SQLITE, directory=str(REPO_ROOT))
    server: ServerConfig = ServerConfig()
    logging: LoggingConfig = LoggingConfig()
    identity_providers: list[IdentityProviderConfig] = [
        # Libellé par défaut marqué (N_) et traduit à la sortie (auth_endpoints.list_providers) ; un
        # libellé écrit dans instance.yaml par l'administrateur s'affiche tel quel.
        IdentityProviderConfig(key="local", label=N_("Compte local"), protocol="local_password", active=True),
    ]
    super_admins: list[SuperAdminPair] = []
    master_db_local_auth: MasterAuthConfig = MasterAuthConfig()
    smtp: SmtpConfig = SmtpConfig()
    push: PushConfig = PushConfig()
    printing: PrintingConfig = PrintingConfig()
    auth: AuthConfig = AuthConfig()
    # Signe les cookies de session instance (itsdangerous, voir core/instance_session.py) :
    # quiconque la connaît peut forger une session pour n'importe qui. Ne jamais la lire ici
    # directement : `core/secret_key.py::instance_secret_key()` donne la clé réellement utilisée.
    # Absente (ou `${env:...}` sans variable, ou l'ancienne valeur de démonstration) : une clé est
    # tirée au hasard au premier démarrage et rangée dans `run/secret_key` (0600).
    secret_key: Optional[str] = None

    # Instance de démonstration ouverte au public, avec un compte partagé (voir
    # specs/architecture.md §27.I) : bandeau d'avertissement, aucun changement ni réinitialisation
    # de mot de passe, aucun envoi d'email, calcul dans le navigateur imposé, pages non indexées.
    demo_instance: bool = False

    # Modules chargés par cette instance (voir specs/archive/plan_modularite.md § 5.2, architecture.md § 28) —
    # valable pour toutes les bases servies, lu une seule fois au démarrage. Les modules dont ils
    # dépendent sont chargés d'office. `modules_paths` : dossiers supplémentaires où chercher des
    # modules (dépôts tiers), en plus de backend/app/modules/.
    modules: Optional[list[str]] = None
    modules_paths: list[str] = []
    # Mise à niveau automatique des bases en retard sur les modules (au démarrage, ou au premier
    # accès d'une base créée ou restaurée ensuite). `false` : une base en retard répond « base à
    # mettre à niveau » jusqu'à `python -m backend.app.core.modules sync --db <base>`.
    auto_upgrade: bool = True

    # Réglages des modules : chaque module lit sa section (`timetable_solver:`…), conservée parmi
    # les clés inconnues (extra="allow" ci-dessous) — voir core/modules/instance_config.py. Les
    # anciens réglages SOLVER_* du premier niveau y restent aussi, relus par timetable_solver.

    model_config = SettingsConfigDict(
        yaml_file=instance_config_path(),
        env_file=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"),
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="allow",
    )

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings):
        # Priorité : arguments explicites > variables d'environnement > instance.yaml > .env
        # (le .env ne porte plus AUCUNE variable applicative — les réglages du solveur ont rejoint
        # instance.yaml, section `timetable_solver:` ; aucun backend/.env n'existe
        # plus par défaut dans ce dépôt. La source dotenv reste câblée ci-dessous, à sa priorité
        # la plus basse, pour une éventuelle surcharge locale ponctuelle — jamais nécessaire tant
        # qu'instance.yaml/une vraie variable d'environnement suffit).
        return (
            init_settings,
            env_settings,
            _YamlSourceWithEnvSubstitution(settings_cls),
            dotenv_settings,
        )


settings = Settings()


def build_database_url(db_name: str) -> URL:
    """
    Construit l'URL SQLAlchemy d'une base nommée `db_name`, selon `settings.database.backend`.
    Appelée par le registre des bases (db_registry.engine_for, qui a déjà validé le nom) et pour la
    base de maintenance PostgreSQL (`postgres`).

    `URL.create` plutôt qu'une chaîne assemblée (audit d'architecture du 2026-12-29, SEC-2) : chaque
    composant y reste à sa place. Concaténé, un nom de base comme `x?host=203.0.113.9` déplaçait la
    connexion vers un hôte arbitraire, avec les identifiants du rôle applicatif ; un mot de passe
    contenant `@` ou `/` cassait l'URL. Ici, le nom n'est jamais qu'un nom de base.
    """
    cfg = settings.database
    if cfg.backend == DatabaseBackend.SQLITE:
        directory = Path(cfg.sqlite_directory).expanduser()
        # Un chemin relatif est résolu contre la racine du dépôt, pas le répertoire courant du
        # process (indéterminé selon comment/où le serveur ou pytest sont lancés) — reproduit le
        # comportement de l'ancienne config (DATABASE_URL=sqlite:///./timetable.db).
        if not directory.is_absolute():
            directory = REPO_ROOT / directory
        path = directory.resolve() / f"{db_name}.db"
        return URL.create("sqlite", database=str(path))

    # PostgreSQL : host commençant par "/" = connexion par socket local (peer/ident), sinon TCP.
    host = cfg.postgresql_host
    if host.startswith("/"):
        return URL.create(
            "postgresql+psycopg", username=cfg.user or None, password=cfg.password or None,
            database=db_name, query={"host": host},
        )
    return URL.create(
        "postgresql+psycopg", username=cfg.user or None, password=cfg.password or None,
        host=host, port=cfg.port, database=db_name,
    )
