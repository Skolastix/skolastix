"""
Autorisation de la console d'administration d'instance (voir architecture.md §19) : super-admin
(paire nommée `super_admins` OU mot de passe maître, voir master_auth.py) vs. admin d'une base
précise (membre du groupe "Admin" DANS cette base — voir access_control.py).
"""
import logging

from fastapi import Depends, HTTPException

from backend.app.core.config import settings
from backend.app.core.instance_session import InstanceSession, identity_valid_in, require_instance_session
from backend.app.core.master_auth import MASTER_PROVIDER_KEY
from backend.app.core.i18n import _

logger = logging.getLogger(__name__)


def is_super_admin(session: InstanceSession) -> bool:
    """Mot de passe maître (sa session révoquée est déjà refusée par require_instance_session), ou
    paire nommée de `super_admins`, sauf si une déconnexion de la console a eu lieu depuis sa
    connexion (core/session_revocation.py : le droit vient d'instance.yaml, pas d'une base, et se
    révoque donc par la date de la console)."""
    if session.provider_key == MASTER_PROVIDER_KEY:
        return True
    if not any(
        pair.provider_key == session.provider_key and pair.subject == session.subject
        for pair in settings.super_admins
    ):
        return False
    from backend.app.core.session_revocation import console_session_revoked

    return not console_session_revoked(session)


def require_super_admin(session: InstanceSession = Depends(require_instance_session)) -> InstanceSession:
    if not is_super_admin(session):
        raise HTTPException(status_code=403, detail=_("Réservé aux super-administrateurs."))
    return session


def is_db_admin(session: InstanceSession, slug: str) -> bool:
    """
    Appartenance au groupe "Admin" DANS la base `slug` pour cette identité — ouvre une session
    dédiée sur cette base (indépendante de la base éventuellement déjà résolue pour la requête en
    cours, puisque la console d'administration n'a par nature aucune base "courante").

    `identity_valid_in` d'abord, sans rien ouvrir : une identité locale ne compte que dans la base
    où son mot de passe a été vérifié (SEC-1 de l'audit d'architecture), le mot de passe maître
    dans aucune (il donne un accès super-admin, jamais une appartenance de groupe locale).
    """
    if not identity_valid_in(session, slug):
        return False
    from backend.app.core import db_registry
    from backend.app.core.access_control import resolve_effective_group_objects
    from backend.app.core.session_revocation import lookup_identity

    # MODE SYSTÈME assumé : autorisation de PORTÉE INSTANCE, évaluée sur une base qui n'est pas
    # celle de la requête en cours (la console d'administration n'en a aucune). L'utilisateur n'y
    # est par définition pas encore résolu — c'est ce que cette fonction cherche à établir. Lecture
    # seule, limitée aux identités et aux groupes.
    # Session révoquée dans cette base (déconnexion, changement de mot de passe) : plus aucun droit
    # de console sur elle (core/session_revocation.py).
    db = db_registry.sessionmaker_for(slug)()
    try:
        idp, revoked = lookup_identity(db, session, table_may_be_missing=True)
        if not idp or revoked:
            return False
        return any(g.name == "Admin" for g in resolve_effective_group_objects(idp.user))
    finally:
        db.close()


def _checked_in_each(session: InstanceSession, slugs, check) -> list[str]:
    """
    Bases de `slugs` où `check(session, slug)` est vrai. Une base illisible (fichier vide ou
    abîmé, base d'une version incompatible…) est journalisée et écartée, pas propagée : une seule
    base en panne ne doit pas rendre la liste entière inaccessible — c'est par cette liste que
    passent la console et le sélecteur de base des comptes fédérés (SEC-2 de l'audit
    d'architecture : une base fantôme y provoquait une erreur 500 pour tous).
    """
    allowed = []
    for slug in slugs:
        try:
            if check(session, slug):
                allowed.append(slug)
        except Exception:  # noqa: BLE001 - une base en panne n'empêche pas de lister les autres
            logger.exception("Base %s illisible : écartée de la liste", slug)
    return allowed


def administrable_databases(session: InstanceSession) -> list[str]:
    """Bases que cette identité peut administrer : toutes si super-admin, sinon celles où elle est
    membre du groupe "Admin". ⚠️ O(n) sessions ouvertes (une par base découverte) pour un admin
    non-super — acceptable pour des dizaines de bases, à surveiller au-delà (voir architecture.md).
    Une identité locale n'ouvre que sa propre base (voir is_db_admin)."""
    from backend.app.core import db_registry

    all_slugs = sorted(db_registry.known_slugs())
    if is_super_admin(session):
        return all_slugs
    return _checked_in_each(session, all_slugs, is_db_admin)


def identity_exists_in(session: InstanceSession, slug: str) -> bool:
    """
    Cette identité a-t-elle un compte dans la base `slug` ? Pendant de `is_db_admin` sans la
    condition d'appartenance au groupe "Admin" — sert au sélecteur de base (voir
    `databases_for_identity`), qui répond à « où puis-je travailler ? », pas « où suis-je admin ? ».
    Même garde que `is_db_admin` : `identity_valid_in`, avant d'ouvrir quoi que ce soit.
    """
    if not identity_valid_in(session, slug):
        return False
    from backend.app.core import db_registry
    from backend.app.core.session_revocation import lookup_identity

    # MODE SYSTÈME assumé, même raison que is_db_admin ci-dessus : question de portée instance
    # posée à une base qui n'est pas celle de la requête. Lecture seule d'une seule ligne, dont on
    # ne renvoie qu'un booléen — jamais de donnée applicative.
    # Une session révoquée dans cette base n'y a plus de compte à proposer.
    db = db_registry.sessionmaker_for(slug)()
    try:
        idp, revoked = lookup_identity(db, session, table_may_be_missing=True)
        return idp is not None and not revoked
    finally:
        db.close()


def databases_for_identity(session: InstanceSession) -> list[str]:
    """
    Bases proposées au sélecteur (`GET /api/instance/my-databases`).

    ⚠️ Remplace l'ancienne route PUBLIQUE `GET /api/instance/databases`, qui renvoyait la liste
    brute de tous les établissements hébergés à n'importe quel anonyme. Cette route était née d'une
    contrainte réelle (voir architecture.md §17.F : le mot de passe du provider local vit dans UNE
    base, il faut donc l'avoir choisie avant de pouvoir s'authentifier) — mais la contrainte ne
    portait que sur le FORMULAIRE de connexion, où la base est un champ SAISI, connu de
    l'utilisateur par ailleurs. Rien n'obligeait à publier la liste.

    Trois cas, tous fermés par construction :
    - identité locale : elle ne vaut que dans la base où son mot de passe a été vérifié
      (`db_slug`, voir instance_session.py) — la liste ne peut donc contenir qu'elle ;
    - identité fédérée : les bases où un compte existe réellement, une session ouverte par base
      (même coût O(n) qu'`administrable_databases`, même limite assumée) ;
    - mot de passe maître : rien. Cette identité fantôme est refusée sur toute donnée applicative
      (voir database.py::current_db_user) ; lui proposer une base serait une impasse.
    """
    from backend.app.core import db_registry

    if session.provider_key == MASTER_PROVIDER_KEY:
        return []
    if session.provider_key == "local":
        return [session.db_slug] if session.db_slug and db_registry.is_known_slug(session.db_slug) else []
    return _checked_in_each(session, sorted(db_registry.known_slugs()), identity_exists_in)


def require_admin_of(slug: str, session: InstanceSession = Depends(require_instance_session)) -> InstanceSession:
    """
    Garde des routes de la console qui visent une base (sauvegarde, restauration, suppression,
    modules). Le nom est validé AVANT toute connexion (SEC-2 de l'audit d'architecture) : un nom
    hors motif ou inconnu n'ouvre jamais de moteur, donc ne crée jamais de fichier.

    Réponse selon l'appelant : 404 pour un super-administrateur, qui voit de toute façon toutes les
    bases ; 403 pour tout autre, exactement comme pour une base existante qu'il n'administre pas —
    sans quoi n'importe quelle session pourrait sonder les noms de bases de l'instance.
    """
    from backend.app.core import db_registry

    known = db_registry.is_known_slug(slug)
    if is_super_admin(session):
        if not known:
            raise HTTPException(status_code=404, detail=_("Base introuvable."))
        return session
    if not known or not is_db_admin(session, slug):
        raise HTTPException(status_code=403, detail=_("Vous n'êtes pas administrateur de la base « {slug} ».", slug=slug))
    return session
