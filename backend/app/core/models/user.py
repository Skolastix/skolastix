"""
Utilisateurs et fournisseurs d'identité (voir specs/, plan "Multi-SGBD, Multi-Base, Utilisateurs/
IDP, Droits, Console Admin"). `User` est le compte d'authentification, rattaché à au plus un
objet-personne (Teacher/NonTeachingStaff/Student/Parent, voir HasUserAccount ci-dessous) et à un ou
plusieurs `UserIdentityProvider` (une ligne par fournisseur d'identité utilisé pour se connecter).
"""
import re
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHash, VerifyMismatchError
from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String
from sqlalchemy import false as sa_false
from sqlalchemy import true as sa_true
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, CRUDMixin, constrains

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.core.models.access import ResGroup

# Argon2id (OWASP, argon2-cffi) : mémoire-difficile, résistant GPU/ASIC, sel et paramètres de coût
# gérés par la bibliothèque (jamais à gérer soi-même) — voir architecture.md, provider "local".
_password_hasher = PasswordHasher()
# Empreinte factice, calculée une fois au chargement : un identifiant inconnu (ou un compte local
# sans mot de passe) est vérifié contre elle, pour que la réponse prenne le même temps qu'un mauvais
# mot de passe sur un compte réel. Sans elle, l'absence de calcul Argon2 (des dizaines de
# millisecondes) trahissait l'existence du compte (audit d'architecture, SEC-4).
_DUMMY_PASSWORD_HASH = _password_hasher.hash("skolastix-compte-inexistant")


def normalize_email(value: str) -> str:
    """Adresse e-mail comparable : sans espaces autour, en minuscules. Sert au pré-appariement d'un
    compte « en attente » (database.py::current_db_user), écrit et lu sous cette forme."""
    return value.strip().lower()


def _burn_password_check(password: str) -> None:
    """Même coût qu'une vérification réelle, résultat ignoré (toujours un échec)."""
    try:
        _password_hasher.verify(_DUMMY_PASSWORD_HASH, password or "")
    except (VerifyMismatchError, InvalidHash):
        pass


def _validate_password_strength(password: str) -> None:
    """
    Politique de robustesse des mots de passe locaux (AuthConfig.password_min_length,
    core/config.py) : longueur minimale ET diversité de caractères — la longueur seule laisserait
    passer des mots de passe triviaux ("aaaaaaaa"). Point d'application UNIQUE
    (register_local_password/set_local_password ci-dessous) : tout appelant (reset par email,
    changement connecté, création du compte admin initial d'une base) passe forcément par l'un des
    deux, jamais de vérification dupliquée endpoint par endpoint.
    """
    from backend.app.core.config import settings

    min_length = settings.auth.password_min_length
    if len(password) < min_length:
        raise ValueError(_("Le mot de passe doit contenir au moins {min_length} caractères.", min_length=min_length))

    classes_present = sum([
        bool(re.search(r"[a-z]", password)),
        bool(re.search(r"[A-Z]", password)),
        bool(re.search(r"[0-9]", password)),
        bool(re.search(r"[^a-zA-Z0-9]", password)),
    ])
    if classes_present < 3:
        raise ValueError(
            _("Le mot de passe doit combiner au moins 3 des 4 catégories suivantes : majuscules, "
            "minuscules, chiffres, caractères spéciaux.")
        )


class User(Base):
    __tablename__ = "users"
    # Recherche par nom dans un filtre (access_control._name_search_clause, architecture.md § 15.AO) :
    # pas de colonne `name`, le nom d'usage est calculé.
    _rec_names_search = ["last_name", "first_name", "email"]
    # Jamais dupliqué seul (architecture.md § 15.AM) : un compte se crée, il ne se recopie pas (identifiants, accès).
    __copyable__ = False
    # Gestion des comptes/de la sécurité, orthogonale aux données de planning que le mode exclusif
    # protège (voir core/exclusive_mode.py::_check_exclusive_mode, architecture.md §16.G) — une
    # création/mise à jour de compte ne doit jamais être bloquée par une résolution en cours ailleurs.
    __exclusive_mode_exempt__ = True

    id: Mapped[int] = mapped_column(primary_key=True)
    last_name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Nom")})
    first_name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Prénom")})
    email: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Email")})
    # Désactivation d'un compte (local OU fédéré OIDC — voir database.py::current_db_user, seul
    # point traversé par les deux) sans le supprimer : conserve l'historique/les rattachements
    # (Teacher, cours, vœux...) tout en coupant l'accès. Jamais géré par un simple "supprimer
    # l'identité" (UserIdentityProvider) : un compte OIDC n'a pas de mot de passe à invalider, la
    # seule coupure possible est ici, au niveau du User.
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=sa_true(), info={"label": N_("Actif")})
    # Révocation des sessions DÉJÀ ouvertes (voir database.py::current_db_user). La session
    # instance est un cookie signé sans état serveur (core/instance_session.py) : rien ne permettait
    # de l'invalider avant son expiration — un mot de passe changé après une compromission laissait
    # l'intrus connecté aussi longtemps qu'il restait actif. Toute session dont l'horodatage de
    # connexion (`logged_in_at`, scellé dans le cookie) est ANTÉRIEUR à cette date est refusée.
    # Avancée par set_local_password (voir UserIdentityProvider) — jamais lue par l'IHM, d'où
    # `private` : elle ne doit ni être sérialisée ni être modifiable via l'API générique, sans quoi
    # elle deviendrait une arme (déconnecter n'importe qui) entre les mains de tout compte ayant le
    # droit d'écriture sur `users`.
    session_epoch: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True, info={"label": N_("Sessions invalidées avant"), "private": True},
    )
    # Langue de l'interface et des rapports (voir core/i18n) : vide = langue de l'instance. Choisie
    # par l'utilisateur lui-même depuis le menu de son compte (PUT /api/ui/preferences, limitée à
    # ce champ) : un compte ordinaire n'a pas le droit d'écrire dans `users`. Un compte existe par
    # base, la langue se règle donc dans chaque base. `private` : hors de l'API générique (ni lue
    # ni écrite par elle), seule la route dédiée y touche.
    language: Mapped[Optional[str]] = mapped_column(String(5), nullable=True, info={"label": N_("Langue"), "private": True})

    identity_providers: Mapped[list["UserIdentityProvider"]] = relationship(
        "UserIdentityProvider", back_populates="user", cascade="all, delete-orphan",
        foreign_keys="UserIdentityProvider.user_id",
        # foreign_keys explicite : depuis l'ajout des champs d'audit (voir base.py), TOUTE table
        # porte deux FK supplémentaires vers `users` (create_user_id/write_user_id). SQLAlchemy ne
        # peut donc plus déduire seul la jointure — l'ambiguïté est levée ici, jamais résolue par
        # hasard.
        info={"label": N_("Fournisseurs d'identité")},
    )
    # Chargés avec l'utilisateur, en une requête, avec leurs groupes impliqués niveau par niveau
    # (ResGroup.implied_groups) : la résolution des droits en a besoin à chaque requête (audit
    # d'architecture, BACK-8 point 3).
    groups: Mapped[list["ResGroup"]] = relationship("ResGroup", secondary="res_group_users", back_populates="users", lazy="selectin", info={"label": N_("Groupes")})

    # teacher, non_teaching_staff, student, parent (objet-personne rattaché au compte) : ajoutés par
    # le module qui définit ces personnes (modules/timetable_base/models/user_accounts.py).

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    def update(self, db: Session, vals: dict):
        """
        Deux garde-fous, vérifiés contre l'état AVANT délégation (donc contre l'ancienne valeur) :
        - l'email ne peut jamais être vidé une fois posé (canal de réinitialisation de mot de passe,
          voir auth_endpoints.py) — seul son remplacement par une autre valeur est permis.
        - si `group_ids` fait partie de la mise à jour (retrait possible du groupe "Admin"), le
          groupe Admin ne doit jamais se retrouver sans aucun membre après coup (voir
          access.py::_admin_group, même invariant que ResGroup.update/User.delete ci-dessous).
        """
        if 'email' in vals and not vals['email'] and self.email:
            raise ValueError(_("Impossible de supprimer l'adresse email d'un utilisateur."))

        # Capturé AVANT l'appel à super() : CRUDMixin.update() retire ("pop") les clés de relation
        # collection (dont group_ids) du dict `vals` PENDANT son propre traitement — vals étant
        # passé par référence, un test après coup verrait toujours 'group_ids' absent, qu'il ait
        # ou non fait partie de la requête initiale.
        group_ids_changed = 'group_ids' in vals

        instance = super().update(db, vals)

        if group_ids_changed:
            from backend.app.core.models.access import _admin_group
            admin_group = _admin_group(db)
            if admin_group is not None and not admin_group.users:
                raise ValueError(_("Impossible de retirer le dernier utilisateur du groupe Admin."))

        return instance

    def delete(self, db: Session):
        """Refuse de supprimer le dernier membre du groupe "Admin" — même invariant que
        ResGroup.update/User.update ci-dessus, pour le chemin "suppression du compte" (direct ou en
        cascade via HasUserAccount.delete, voir plus bas)."""
        from backend.app.core.models.access import _admin_group
        admin_group = _admin_group(db)
        if admin_group is not None and self in admin_group.users and len(admin_group.users) == 1:
            raise ValueError(_("Impossible de supprimer le dernier utilisateur du groupe Admin."))
        return super().delete(db)


class UserIdentityProvider(Base):
    __tablename__ = "user_identity_providers"
    # Jamais dupliqué seul (architecture.md § 15.AM) : une identité de connexion est propre à un compte.
    __copyable__ = False
    _unique = [
        ("uq_user_identity_provider_subject", ("provider_key", "external_subject"),
         N_("Cette identité de connexion est déjà rattachée à un compte.")),
    ]
    # Voir User.__exclusive_mode_exempt__ ci-dessus — couvre notamment last_login_at, mis à jour à
    # CHAQUE requête authentifiée (voir database.py::current_db_user), y compris pendant une
    # résolution automatique en cours sur cette même base.
    __exclusive_mode_exempt__ = True

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Utilisateur")})
    provider_key: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Fournisseur"), "placeholder": N_("ex: educonnect")})
    external_subject: Mapped[str] = mapped_column(String(255), nullable=False, info={"label": N_("Identifiant externe")})
    first_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, info={"label": N_("Première connexion")})
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, info={"label": N_("Dernière connexion")})
    params: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True, info={"label": N_("Paramètres")})
    # Provider "local" uniquement — jamais lu/écrit par l'API générique (voir generic.py,
    # info={"private": True}, architecture.md). Argon2id (argon2-cffi), jamais en clair.
    password_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, info={"private": True})
    # Provider "local" uniquement (comme password_hash) : force un changement de mot de passe à la
    # prochaine connexion (posé par un admin, ex: après création d'un compte ou incident de
    # sécurité) — bloqué jusque-là par current_db_user (voir database.py), sauf sur les routes de
    # changement de mot de passe elles-mêmes. Toujours purgé par set_local_password ci-dessous, quel
    # que soit le chemin qui pose effectivement un nouveau mot de passe (auto-service, reset par
    # email, ou admin) : la seule chose qui compte est qu'un nouveau mot de passe ait été choisi.
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa_false(),
        info={"label": N_("Doit changer son mot de passe à la prochaine connexion")},
    )

    user: Mapped["User"] = relationship("User", back_populates="identity_providers", foreign_keys=[user_id])

    @property
    def display_name(self) -> str:
        return f"{self.provider_key}:{self.external_subject}"

    @classmethod
    def register_local_password(cls, db: Session, user_id: int, external_subject: str, password: str) -> "UserIdentityProvider":
        """Crée la ligne d'identité du provider local (mot de passe) pour un User existant."""
        _validate_password_strength(password)
        return cls.create(db, {
            "user_id": user_id,
            "provider_key": "local",
            "external_subject": external_subject,
            "password_hash": _password_hasher.hash(password),
        })

    def verify_password(self, db: Session, password: str) -> bool:
        """
        Vérifie `password` contre `password_hash` sur CETTE identité déjà résolue — factorisé hors
        de `verify_local_password` ci-dessous pour être réutilisable par un appelant qui a déjà son
        `UserIdentityProvider` en main (ex: changement de mot de passe d'un utilisateur connecté,
        voir auth_endpoints.py, où l'identité vient de `current_db_user`, pas d'un identifiant saisi
        à vérifier depuis zéro).
        """
        if not self.password_hash:
            _burn_password_check(password)
            return False
        try:
            _password_hasher.verify(self.password_hash, password)
        except (VerifyMismatchError, InvalidHash):
            return False
        if _password_hasher.check_needs_rehash(self.password_hash):
            # Paramètres de coût augmentés depuis le dernier hachage (matériel plus rapide) :
            # ré-empreinte silencieuse à la prochaine vérification réussie, sans action utilisateur.
            self.update(db, {"password_hash": _password_hasher.hash(password)})
        return True

    @classmethod
    def verify_local_password(cls, db: Session, external_subject: str, password: str) -> Optional["UserIdentityProvider"]:
        """
        Vérifie un couple (identifiant, mot de passe) contre le provider local. Retourne la ligne
        d'identité en cas de succès (None sinon) — ne distingue jamais "identifiant inconnu" de
        "mot de passe incorrect" dans le message d'erreur côté appelant (énumération).
        """
        idp = db.query(cls).filter(cls.provider_key == "local", cls.external_subject == external_subject).first()
        if idp is None:
            _burn_password_check(password)   # temps constant, voir _DUMMY_PASSWORD_HASH
            return None
        if not idp.verify_password(db, password):
            return None
        return idp

    def set_local_password(self, db: Session, password: str) -> "UserIdentityProvider":
        _validate_password_strength(password)
        # Toute pose d'un nouveau mot de passe RÉVOQUE les sessions déjà ouvertes (voir
        # User.session_epoch) : c'est le geste que fait quelqu'un qui pense s'être fait voler ses
        # identifiants, et il serait vide de sens s'il laissait l'intrus connecté. Vaut pour les
        # trois chemins (auto-service, lien reçu par email, changement connecté) — y compris celui
        # de l'utilisateur lui-même, qui se retrouvera déconnecté de ses AUTRES navigateurs.
        # ⚠️ DateTime naïve en base, toujours écrite en UTC (même convention que last_login_at,
        # password_reset_token.py::_as_utc) : la comparaison côté database.py réattache tzinfo.
        self.user.update(db, {"session_epoch": datetime.now(timezone.utc).replace(tzinfo=None)})
        # Purge systématique de must_change_password : toute pose effective d'un nouveau mot de
        # passe (auto-service, reset par email, ou ici) satisfait l'obligation, quel que soit le
        # chemin emprunté — voir la colonne ci-dessus pour le détail.
        return self.update(db, {"password_hash": _password_hasher.hash(password), "must_change_password": False})


def _person_models() -> list:
    models, stack = [], list(HasUserAccount.__subclasses__())
    while stack:
        cls = stack.pop(0)
        if getattr(cls, "__tablename__", None) and cls not in models:
            models.append(cls)
        stack.extend(cls.__subclasses__())
    return models


if TYPE_CHECKING:
    # Pour mypy, le mixin hérite de CRUDMixin : ses `super().create/update/delete` délèguent au
    # CRUDMixin du modèle (voir la docstring). À l'exécution il reste un simple mixin, déclaré
    # AVANT `Base` dans les bases du modèle-personne.
    _UserAccountBase = CRUDMixin
else:
    _UserAccountBase = object


class HasUserAccount(_UserAccountBase):
    """
    Mixin pour un modèle-personne relié à un compte `User` (Teacher, NonTeachingStaff, Student,
    Parent — voir architecture.md). Le modèle qui l'utilise doit déclarer :
    - `user_id` : FK optionnelle vers `users.id`, `ondelete="RESTRICT"`, `unique=True`
    - `user` : relationship("User")
    - `first_name`/`last_name`/`email` : mêmes noms que sur `User` (utilisés tels quels par la
      synchro ci-dessous)
    Déclarer AVANT `Base` dans les bases de la classe (`class Teacher(HasUserAccount, Base)`) pour
    que `super().update()`/`super().delete()` délèguent correctement à `CRUDMixin`.
    """
    # Champs synchronisés vers le User rattaché — filtré par sous-classe : Student, par exemple,
    # ne porte pas de colonne email (contact via son tuteur/ses parents), donc n'en synchronise pas.
    _USER_MIRROR_FIELDS_CANDIDATES = ("first_name", "last_name", "email")

    if TYPE_CHECKING:
        # Déclarés par chaque modèle-personne (voir ci-dessus) ; nommés ici pour mypy seulement.
        user_id: Mapped[Optional[int]]
        user: Mapped[Optional["User"]]

    @classmethod
    def _user_mirror_fields(cls):
        return [f for f in cls._USER_MIRROR_FIELDS_CANDIDATES if hasattr(cls, f)]

    @constrains("user_id")
    def _check_user_not_already_linked(self, db: Session):
        """Un `User` ne peut être pointé que par AU PLUS un objet-personne (toutes classes confondues)."""
        if not self.user_id:
            return
        # Tous les modèles-personnes, quel que soit le module qui les définit : les sous-classes de
        # ce mixin (aucune liste écrite ici, voir architecture.md § 28).
        for model in _person_models():
            if model is self.__class__:
                continue
            existing = db.query(model).filter(model.user_id == self.user_id).first()
            if existing:
                raise ValueError(
                    _("Cet utilisateur est déjà rattaché à {name} #{id} — un même compte utilisateur ne peut être rattaché qu'à un seul enregistrement.", name=model.__name__, id=existing.id)
                )

    def _sync_user_account(self, db: Session, vals: dict, mirror_fields: list):
        # Ne propage jamais None : certaines colonnes source (ex: Teacher.first_name) sont
        # nullable alors que User.first_name ne l'est pas — un champ non renseigné côté
        # objet-personne ne doit pas écraser une valeur déjà connue côté User.
        if getattr(db, "_syncing_user_account", False):
            return
        if not self.user_id or not any(f in vals for f in mirror_fields):
            return
        to_sync = {f: v for f in mirror_fields if (v := getattr(self, f)) is not None}
        if not to_sync:
            return
        from backend.app.core.system_mode import ambient, sudo

        ambient(db)._syncing_user_account = True
        try:
            # Recopier nom, prénom et email de la personne vers SON compte est une conséquence de
            # l'écriture sur la personne, déjà autorisée, pas de la gestion des comptes : sans cela,
            # un profil sans droit sur `users` (Gestionnaire, core/modules/security.py) ne pourrait
            # plus corriger le nom d'un enseignant rattaché à un compte. D'où le mode système, étroit :
            # seuls ces champs, et seulement ce compte (identifiant, pas l'objet).
            with sudo(db) as sdb:
                user = sdb.get(User, self.user_id)
                # Clé étrangère vers users.id (ondelete RESTRICT), vérifiée à l'écriture : le compte
                # rattaché existe ; le mode système ne filtre rien.
                assert user is not None, f"compte {self.user_id} introuvable"
                user.update(sdb, to_sync)
        finally:
            ambient(db)._syncing_user_account = False

    @classmethod
    def create(cls, db: Session, vals: dict):
        """Même synchro qu'update() ci-dessous, pour la création (symétrie délibérée)."""
        instance = super().create(db, vals)
        instance._sync_user_account(db, vals, cls._user_mirror_fields())
        return instance

    def update(self, db: Session, vals: dict):
        """Synchro nom/prénom/email vers le User rattaché (sens unique : l'objet-personne écrase le User)."""
        instance = super().update(db, vals)
        instance._sync_user_account(db, vals, self._user_mirror_fields())
        return instance

    def delete(self, db: Session):
        """Supprimer l'objet-personne supprime son compte User (jamais l'inverse)."""
        user = self.user
        result = super().delete(db)
        if user:
            user.delete(db)
        return result
