"""
Sessions révocables (audit d'architecture du 2026-12-29, SEC-5 point 5 ; architecture.md § 17.D).

La session reste un cookie signé (core/instance_session.py), mais elle porte désormais un
identifiant tiré au hasard (`InstanceSession.session_id`), et trois mécanismes la font tomber avant
son expiration naturelle :

1. **Liste des sessions révoquées, dans chaque base** (`revoked_sessions`). « Se déconnecter » y
   inscrit la session courante : le cookie recopié ailleurs (poste partagé, logiciel espion) ne sert
   plus. Une entrée disparaît d'elle-même quand la session qu'elle vise aurait de toute façon expiré
   (`logged_in_at` + `auth.session_absolute_timeout_minutes`) : chaque inscription purge les
   entrées échues, et le démarrage du serveur aussi, dans chaque base (`purge_at_startup`, appelée
   par main.py::lifespan) : une base où personne ne se déconnecte plus ne garde pas ses entrées
   indéfiniment. Une seule règle pour les deux (`purge_expired`) : une entrée dont la session vit
   encore n'est jamais supprimée. La table reste de la taille des déconnexions du dernier jour.

   **Pourquoi dans la base de l'établissement**, et pas dans un fichier ou un service de plus : la
   base est déjà partagée par toutes les copies du serveur (plusieurs workers uvicorn, et plusieurs
   machines avec PostgreSQL), et `current_db_user` y lit déjà l'identité à chaque requête. La
   vérification s'ajoute à CETTE lecture (une colonne `EXISTS` de plus), sans requête de plus.
   Une identité locale ne vaut que dans une base (`db_slug`) : la révocation y est inscrite. Une
   identité fédérée (OIDC) vaut dans toutes les bases où elle a un compte : la révocation est
   inscrite dans chacune (même parcours que le sélecteur de base, `databases_for_identity`).

2. **`User.session_epoch`**, mécanisme existant du changement de mot de passe : toute session
   ouverte avant cette date est refusée. « Me déconnecter de tous mes appareils » l'avance, dans
   chaque base où l'identité a un compte.

3. **Console d'instance : une date dans `run/console_session_epoch`.** Le mot de passe maître (et le
   droit de super-administrateur, qui vient d'`instance.yaml`) ne vit dans aucune base : il n'y a
   pas de table où inscrire sa session. Le plus simple : une date, comme `session_epoch`, écrite
   dans le répertoire d'exécution de l'instance (`run/`, déjà partagé par les copies du serveur,
   comme `run/secret_key`). Se déconnecter d'une session de console (mot de passe maître ou
   super-administrateur) l'avance : toutes les sessions de console ouvertes avant perdent leurs
   droits de console. Le mot de passe maître est un secret partagé, sans compte : fermer « sa »
   session, c'est fermer toutes les siennes. Un super-administrateur fédéré garde l'accès à ses
   bases ; il se reconnecte pour revenir à la console.

Une base inaccessible au moment de la déconnexion (mise à niveau en échec) est journalisée et
sautée : la déconnexion de ce navigateur réussit quand même.
"""
from __future__ import annotations

import logging
import os
import secrets
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Iterable, Optional, cast

from sqlalchemy import Column, DateTime, String, Table, delete, exists, inspect, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session, joinedload

from backend.app.core.instance_session import absolute_lifetime
from backend.app.core.models.base import Base

if TYPE_CHECKING:
    from backend.app.core.instance_session import InstanceSession
    from backend.app.core.models.user import UserIdentityProvider

logger = logging.getLogger(__name__)

# Table hors ORM, comme `exclusive_mode_state` et `push_subscriptions` : jamais exposée par l'API
# générique. Créée dans les bases existantes par la détection des ajouts du socle
# (modules/upgrade.py::detect_core_changes).
revoked_sessions = Table(
    "revoked_sessions",
    Base.metadata,
    # Identifiant de la session (InstanceSession.session_id), tiré au hasard à la connexion.
    Column("session_id", String(64), primary_key=True),
    # Instant de la connexion de la session révoquée : l'entrée devient inutile quand la session
    # aurait de toute façon expiré (durée de vie absolue), et elle est alors purgée.
    Column("logged_in_at", DateTime, nullable=False, index=True),
    Column("revoked_at", DateTime, nullable=False),
)

CONSOLE_EPOCH_FILE = "console_session_epoch"


def _utcnow_naive() -> datetime:
    # Colonnes DateTime sans fuseau, toujours écrites en UTC (même convention que session_epoch).
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------------------------------------
# Lecture : une session est-elle révoquée dans cette base ?
# ---------------------------------------------------------------------------------------------

def listed_clause(session_id: str):
    """`EXISTS` de la session dans la liste des révoquées, à ajouter à une requête existante."""
    return exists().where(revoked_sessions.c.session_id == session_id)


def revoked_by_epoch(session: "InstanceSession", user) -> bool:
    """Session ouverte avant `User.session_epoch` (changement de mot de passe, « Me déconnecter de
    tous mes appareils »). Comparée à `logged_in_at`, l'instant du VRAI parcours de connexion,
    jamais recalculé par les réémissions de la fenêtre glissante."""
    epoch = user.session_epoch
    return epoch is not None and session.logged_in_at < _as_utc(epoch)


def lookup_identity(db: Session, session: "InstanceSession", *, table_may_be_missing: bool = False
                    ) -> tuple[Optional["UserIdentityProvider"], bool]:
    """
    L'identité de la session dans cette base (avec son compte), et si la session y est révoquée
    (inscrite dans `revoked_sessions`, ou ouverte avant `session_epoch`). UNE requête : la liste
    des révoquées est lue par une colonne `EXISTS` de la lecture de l'identité, que
    `current_db_user` faisait déjà.

    `table_may_be_missing` : pour la console d'instance, qui ouvre des bases sans passer par leur
    mise à niveau (une base dont la mise à niveau a échoué doit rester restaurable) ; la liste est
    alors lue seulement si la table existe.
    """
    from backend.app.core.models.user import User, UserIdentityProvider

    with_list = not table_may_be_missing or inspect(db.get_bind()).has_table(revoked_sessions.name)
    columns = [UserIdentityProvider]
    if with_list:
        columns.append(listed_clause(session.session_id).label("listed"))
    row = db.query(*columns).options(
        joinedload(UserIdentityProvider.user).lazyload(User.groups),
    ).filter(
        UserIdentityProvider.provider_key == session.provider_key,
        UserIdentityProvider.external_subject == session.subject,
    ).first()
    if row is None:
        return None, False
    idp, listed = (row[0], bool(row[1])) if with_list else (row[0], False)
    return idp, listed or revoked_by_epoch(session, idp.user)


def is_listed(db: Session, session_id: str) -> bool:
    """La session est-elle dans la liste de cette base ? (chemin rare : identité encore inconnue
    de la base, avant le pré-appariement ou la création automatique d'un compte.)"""
    return bool(db.execute(select(listed_clause(session_id))).scalar())


# ---------------------------------------------------------------------------------------------
# Console d'instance : une date dans run/
# ---------------------------------------------------------------------------------------------

def _console_epoch_path():
    from backend.app.core.runtime_files import runtime_directory

    return runtime_directory() / CONSOLE_EPOCH_FILE


def console_epoch() -> Optional[datetime]:
    try:
        text = _console_epoch_path().read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    try:
        return _as_utc(datetime.fromisoformat(text))
    except ValueError:
        # Fichier abîmé : on ne sait plus quand il a été écrit. Prudence : toute session de console
        # ouverte avant maintenant est refusée (une reconnexion suffit).
        logger.warning("%s illisible : sessions de console à rouvrir.", _console_epoch_path())
        return datetime.now(timezone.utc)


def advance_console_epoch() -> None:
    """Toute session de console ouverte avant maintenant perd ses droits de console. Écriture
    atomique (fichier temporaire puis `os.replace`) : une autre copie du serveur ne lit jamais un
    fichier à moitié écrit."""
    path = _console_epoch_path()
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    temporary.write_text(datetime.now(timezone.utc).isoformat() + "\n", encoding="utf-8")
    os.replace(temporary, path)


def console_session_revoked(session: "InstanceSession") -> bool:
    epoch = console_epoch()
    return epoch is not None and session.logged_in_at < epoch


# ---------------------------------------------------------------------------------------------
# Écriture : se déconnecter, se déconnecter de tous ses appareils
# ---------------------------------------------------------------------------------------------

def _open_base(slug: str) -> Session:
    from backend.app.core import db_registry

    # MODE SYSTÈME assumé, comme la console d'instance (instance_admin.py) : la révocation porte sur
    # la session elle-même, pas sur une donnée de l'utilisateur.
    return db_registry.sessionmaker_for(slug)()


def bases_of(session: "InstanceSession") -> list[str]:
    """Bases où cette session donne accès à un compte : la sienne pour une identité locale, toutes
    celles où elle a un compte pour une identité fédérée, aucune pour le mot de passe maître."""
    from backend.app.core.instance_admin import databases_for_identity

    return databases_for_identity(session)


def _insert_ignoring_duplicate(db: Session, values: dict) -> None:
    # « INSERT … ON CONFLICT DO NOTHING » (SQLite et PostgreSQL) : deux déconnexions de la même
    # session (double clic, deux onglets) ne font pas échouer la seconde.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(postgresql.insert(revoked_sessions).values(**values).on_conflict_do_nothing())
    else:
        db.execute(sqlite.insert(revoked_sessions).values(**values).on_conflict_do_nothing())


def purge_expired(db: Session, now: Optional[datetime] = None) -> int:
    """
    Supprime de la liste de cette base les entrées devenues inutiles : celles dont la session a été
    ouverte avant maintenant moins la durée de vie absolue (`auth.session_absolute_timeout_minutes`,
    réglage courant). Ces sessions seraient de toute façon refusées (instance_session.py) ; une
    entrée dont la session vit encore n'est jamais supprimée. Rend le nombre d'entrées supprimées.

    LA règle de purge, appelée à chaque déconnexion (`record_revocation`) et au démarrage du serveur
    (`purge_at_startup`). Idempotente : plusieurs workers qui démarrent ensemble la passent chacun,
    sans dommage. Ne valide pas : l'appelant commite.
    """
    cutoff = (now or _utcnow_naive()) - absolute_lifetime()
    # Un DELETE rend un CursorResult (porteur de `rowcount`), typé Result par Session.execute.
    result = cast(CursorResult, db.execute(delete(revoked_sessions).where(revoked_sessions.c.logged_in_at < cutoff)))
    return max(result.rowcount or 0, 0)


def record_revocation(db: Session, session: "InstanceSession") -> None:
    """Inscrit la session dans la liste de cette base, et purge les entrées échues."""
    now = _utcnow_naive()
    logged_in_at = session.logged_in_at.astimezone(timezone.utc).replace(tzinfo=None)
    _insert_ignoring_duplicate(db, {
        "session_id": session.session_id, "logged_in_at": logged_in_at, "revoked_at": now,
    })
    purge_expired(db, now)


def purge_at_startup(slugs: Iterable[str]) -> None:
    """
    Démarrage du serveur (main.py::lifespan) : purge des entrées échues dans chacune de ces bases
    (celles que la mise à niveau vient de déclarer prêtes), même règle que la déconnexion
    (`purge_expired`). Une base en panne est journalisée et sautée : le démarrage continue.
    """
    for slug in slugs:
        try:
            db = _open_base(slug)
        except Exception:  # noqa: BLE001 - une base inaccessible n'empêche pas le démarrage
            logger.exception("Base %s : purge des sessions révoquées impossible", slug)
            continue
        try:
            purged = purge_expired(db)
            db.commit()
            if purged:
                logger.info("Base %s : %d session(s) révoquée(s) échue(s) retirée(s) de la liste", slug, purged)
        except Exception:  # noqa: BLE001 - une base en panne n'empêche pas le démarrage
            db.rollback()
            logger.exception("Base %s : purge des sessions révoquées impossible", slug)
        finally:
            db.close()


def _for_each_base(session: "InstanceSession", action) -> None:
    for slug in bases_of(session):
        db = _open_base(slug)
        try:
            action(db)
            db.commit()
        except Exception:  # noqa: BLE001 - une base en panne n'empêche pas de déconnecter ce navigateur
            db.rollback()
            logger.exception("Base %s : révocation de session non enregistrée", slug)
        finally:
            db.close()


def _is_console_session(session: "InstanceSession") -> bool:
    from backend.app.core.instance_admin import is_super_admin

    return is_super_admin(session)


def revoke_session(session: "InstanceSession") -> None:
    """« Se déconnecter » : cette session ne sert plus nulle part, même recopiée."""
    console = _is_console_session(session)
    _for_each_base(session, lambda db: record_revocation(db, session))
    if console:
        advance_console_epoch()


def revoke_all_sessions_of(session: "InstanceSession") -> None:
    """« Me déconnecter de tous mes appareils » : toutes les sessions de cette identité, celle-ci
    comprise, ouvertes avant maintenant (`User.session_epoch`, dans chaque base où elle a un
    compte)."""
    from backend.app.core.models.user import UserIdentityProvider

    console = _is_console_session(session)

    def advance_epoch(db: Session) -> None:
        idp = db.query(UserIdentityProvider).filter(
            UserIdentityProvider.provider_key == session.provider_key,
            UserIdentityProvider.external_subject == session.subject,
        ).first()
        if idp is not None:
            idp.user.update(db, {"session_epoch": _utcnow_naive()})

    _for_each_base(session, advance_epoch)
    if console:
        advance_console_epoch()
