"""
Droits appliqués à TOUTE lecture de l'ORM, et mode système temporaire (`sudo`) — voir
architecture.md § 18.M et specs/archive/plan_import_export.md § 3 (lot 0).

**Le manque comblé.** Jusqu'ici, le moteur de droits n'était appliqué que par `CRUDMixin.read()` et
`count()`. Suivre une relation (`course.teacher.email`), un `related_field`, un champ `@exposed`,
les listes `_ids` de `sqla_to_dict` ou le corps d'un RPC lisaient sans filtre. Odoo, lui, applique
ses règles à toute lecture.

**Le mécanisme.** Un écouteur `do_orm_execute`, posé une seule fois ici, ajoute
`with_loader_criteria(modèle, clause)` à chaque `SELECT` de l'ORM dès que la session porte un
utilisateur (`db.skolastix_user_id`, posé par `database.py::current_db_user`). Les clauses sont
celles du moteur de droits (`access_control.compile_domain`), calculées une fois par requête et
par utilisateur (`read_rules`). Un utilisateur sans aucune restriction de lecture ne reçoit aucun
critère : rien ne change pour lui, et rien ne lui coûte.

**Many2one non lisible : une erreur, comme Odoo.** Quand la clé étrangère est renseignée mais que
la cible est filtrée, SQLAlchemy renverrait `None`, qu'on prendrait pour « pas de valeur ». Le même
écouteur reconnaît le chargement d'un many2one et lève `AccessDeniedError` (403).

**`sudo(db)` : le mode système, porté par une SECONDE session.** Dans Odoo, le mode sudo est porté
par chaque enregistrement (son environnement). Dans SQLAlchemy, une ligne correspond à un seul
objet par session : un simple drapeau sur la session échoue dans les deux sens (le critère de
filtrage accompagne un objet chargé en mode utilisateur, et une collection chargée en mode système
reste ensuite visible). `sudo(db)` donne donc, à un utilisateur restreint, une seconde session sans
utilisateur ouverte sur la MÊME connexion : même transaction (elle voit les écritures non validées,
un rollback annule aussi les siennes), cache séparé (rien de ce qu'elle charge n'arrive dans la
session de l'utilisateur). Deux règles : on n'échange pas d'objets entre les deux sessions,
seulement des identifiants ; si `sudo` a écrit, la session de l'utilisateur est rafraîchie à la
sortie.

Pour un utilisateur SANS restriction de lecture (l'administrateur), le filtre ne fait rien : `sudo`
suspend simplement l'utilisateur sur la même session, sans seconde session ni surcoût. Le code qui
utilise `sudo` s'écrit de la même façon dans les deux cas (`with sudo(db) as sdb:`, des
identifiants plutôt que des objets).
"""
from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
from typing import Iterator, Optional, Protocol, cast

from sqlalchemy import event, false, or_
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session, with_loader_criteria
from sqlalchemy.orm.interfaces import MANYTOONE
from sqlalchemy.sql import ColumnElement

# Clés de `Session.info`.
_RULES = "skolastix_read_rules"            # (user_id, {classe: clause}) — critères de lecture
_SYSTEM_SESSION = "skolastix_system_session"  # seconde session, pour la transaction en cours
_PARENT = "skolastix_parent_session"       # sur la seconde session : la session de l'utilisateur
_STALE = "skolastix_system_stale"          # l'utilisateur a écrit depuis la dernière synchro
_WROTE = "skolastix_system_wrote"          # la seconde session a écrit pendant le bloc en cours

# Option d'exécution : lecture explicitement système sur la session de l'utilisateur (ex. relire
# l'enregistrement qu'il vient de créer). Réservée au socle.
SYSTEM_READ = "skolastix_system_read"

# Attributs d'une Session neuve : tout le reste (drapeaux ambiants `db._syncing_…`,
# langue…) est recopié sur la seconde session à chaque entrée dans
# `sudo`, pour qu'une garde de réentrance posée par l'appelant soit vue par le code système.
_SESSION_BASELINE: Optional[frozenset] = None
_NEVER_COPIED = {"skolastix_user_id", "skolastix_audit_user_id"}


class AmbientSession(Protocol):
    """
    Attributs que le socle pose sur une `Session` SQLAlchemy ordinaire : l'utilisateur courant
    (`database.py::current_db_user`), l'auteur des écritures faites en mode système, la langue de
    la requête, les gardes de réentrance (`_syncing_…`). Pas de sous-classe de `Session` : les
    sessions naissent de `sessionmaker`, de `Session(bind=…)` (seconde session ci-dessous) et
    `_copy_ambient_flags` recopie ces attributs par `vars()`. Une session neuve ne les a pas : on
    les lit par `getattr(db, nom, None)`, on les écrit par `ambient(db).nom = …`, typé.
    """
    skolastix_user_id: Optional[int]
    skolastix_audit_user_id: Optional[int]
    klepsydrix_language: Optional[str]
    _syncing_user_account: bool


def ambient(db: Session) -> AmbientSession:
    """La même session, vue avec ses attributs ambiants (voir `AmbientSession`) pour les écrire."""
    return cast(AmbientSession, db)


def current_user_id(db: Session) -> Optional[int]:
    return getattr(db, "skolastix_user_id", None)


# --------------------------------------------------------------------------------------------------
# Critères de lecture
# --------------------------------------------------------------------------------------------------

def read_rules(db: Session) -> dict:
    """
    {classe du modèle: clause} pour chaque modèle que l'utilisateur courant ne peut pas lire en
    entier — `false()` s'il ne peut rien en lire. Dictionnaire vide : aucune restriction (ou mode
    système). Calculé une fois par session et par utilisateur, oublié dès qu'une écriture touche
    les comptes ou les droits (voir `_forget_rules_after_rights_change`).
    """
    user_id = current_user_id(db)
    if user_id is None:
        return {}
    cached = db.info.get(_RULES)
    if cached is not None and cached[0] == user_id:
        return cached[1]
    rules = _compute_read_rules(db, user_id)
    db.info[_RULES] = (user_id, rules)
    return rules


def _compute_read_rules(db: Session, user_id: int) -> dict:
    from backend.app.core.access_control import compile_domain, current_user, resolve_effective_groups
    from backend.app.core.models.access import IrModelAccess
    from backend.app.core.models.base import Base

    # Lu par la seconde session : l'utilisateur, ses groupes et les lignes de droits ne doivent ni
    # être filtrés par les règles qu'on est justement en train de calculer, ni atterrir dans le
    # cache de la session de l'utilisateur (un consultant ne lit pas les tables de droits).
    sdb = system_session(db)
    user = current_user(db)
    group_ids = resolve_effective_groups(user) if user is not None else set()
    domains_by_table: dict[str, list] = defaultdict(list)
    if group_ids:
        rows = sdb.query(IrModelAccess.model, IrModelAccess.domain).filter(
            IrModelAccess.group_id.in_(group_ids),
            IrModelAccess.perm_read == True,  # noqa: E712 (comparaison SQLAlchemy)
        ).all()
        for table, domain in rows:
            domains_by_table[table].append(domain)

    rules: dict[type, ColumnElement[bool]] = {}
    for mapper in Base.registry.mappers:
        cls = mapper.class_
        table = getattr(cls, "__tablename__", None)
        if table is None:
            continue
        domains = domains_by_table.get(table)
        if not domains:
            rules[cls] = false()
            continue
        clauses = [compile_domain(cls, domain, user) for domain in domains]
        if any(clause is None for clause in clauses):
            continue  # une ligne sans domaine lève toute restriction (OR entre les lignes)
        rules[cls] = or_(*clauses)
    return rules


def forget_read_rules(db: Session) -> None:
    """À appeler après une écriture des droits qui ne passe pas par l'ORM (SQL brut)."""
    parent = db.info.get(_PARENT)
    for session in (db, parent):
        if session is None:
            continue
        session.info.pop(_RULES, None)
        sdb = session.info.get(_SYSTEM_SESSION)
        for holder in (session, sdb):
            if holder is not None and holder.info.pop("skolastix_current_user", None) is not None and holder is sdb:
                sdb.expire_all()


@event.listens_for(Session, "after_flush")
def _forget_rules_after_rights_change(session, flush_context):
    from backend.app.core.models.access import IrModelAccess, ResGroup
    from backend.app.core.models.user import User

    touched = list(session.new) + list(session.dirty) + list(session.deleted)
    if any(isinstance(obj, (IrModelAccess, ResGroup, User)) for obj in touched):
        forget_read_rules(session)
    if touched:
        if _PARENT in session.info:
            session.info[_WROTE] = True
        else:
            session.info[_STALE] = True


@event.listens_for(Session, "do_orm_execute")
def _apply_read_rules(state):
    if not state.is_select or state.execution_options.get(SYSTEM_READ):
        return
    session = state.session
    if current_user_id(session) is None:
        return
    rules = read_rules(session)
    if not rules:
        return

    prop = getattr(state.loader_strategy_path, "prop", None) if state.is_relationship_load else None
    if prop is not None:
        # Chargement d'une relation : seule la cible est interrogée.
        target = prop.mapper.class_
        clause = _rule_for(rules, target)
        if clause is None:
            return
        state.statement = state.statement.options(
            with_loader_criteria(target, clause, include_aliases=True, propagate_to_loaders=False)
        )
        # Chargement à la demande d'un many2one (`objet.relation`) : une cible illisible est une
        # erreur. Un chargement groupé (`selectinload`, export) laisse vides les cibles illisibles
        # au lieu de faire échouer toute la requête.
        if prop.direction is MANYTOONE and state.lazy_loaded_from is not None:
            frozen = state.invoke_statement().freeze()
            if not frozen.data:
                from backend.app.core.i18n import _
                from backend.app.core.models.base import AccessDeniedError
                raise AccessDeniedError(_("Droit « {operation} » refusé sur {tablename}.",
                                          operation="read", tablename=target.__tablename__))
            return frozen()
        return

    state.statement = state.statement.options(*(
        with_loader_criteria(cls, clause, include_aliases=True, propagate_to_loaders=False)
        for cls, clause in rules.items()
    ))


def _rule_for(rules: dict, cls) -> object:
    for klass in cls.__mro__:
        if klass in rules:
            return rules[klass]
    return None


# --------------------------------------------------------------------------------------------------
# Mode système : sudo(db)
# --------------------------------------------------------------------------------------------------

def system_session(db: Session) -> Session:
    """
    La seconde session de `db` : sans utilisateur, sur la même connexion, donc dans la même
    transaction. Créée au premier besoin, gardée jusqu'à la fin de la transaction de `db`.
    Préférer `sudo(db)`, qui la synchronise ; celle-ci sert aux lectures internes du socle.
    """
    existing = db.info.get(_SYSTEM_SESSION)
    if existing is not None:
        return existing
    sdb = Session(bind=db.connection(), autoflush=True)
    sdb.info[_PARENT] = db
    user_id = current_user_id(db)
    if user_id is not None:
        # Champs d'audit (base.py::stamp_audit_fields) : une écriture système faite pour le compte
        # de l'utilisateur garde son auteur — comme `sudo()` chez Odoo, qui conserve `env.uid`.
        ambient(sdb).skolastix_audit_user_id = user_id
    db.info[_SYSTEM_SESSION] = sdb
    return sdb


@event.listens_for(Session, "after_transaction_end")
def _discard_system_session(session, transaction):
    if transaction.parent is not None:
        return
    sdb = session.info.pop(_SYSTEM_SESSION, None)
    session.info.pop(_STALE, None)
    if sdb is not None:
        sdb.close()


def _copy_ambient_flags(db: Session, sdb: Session) -> None:
    global _SESSION_BASELINE
    if _SESSION_BASELINE is None:
        # Attributs propres à SQLAlchemy : ceux d'une session neuve, plus tout nom défini par la
        # classe — dont les propriétés mémoïsées comme `info`, qui n'apparaissent dans `vars()`
        # qu'après le premier accès (les recopier ferait partager le même `info` aux deux sessions).
        _SESSION_BASELINE = frozenset(vars(Session())) | frozenset(dir(Session))
    for name, value in vars(db).items():
        if name not in _SESSION_BASELINE and name not in _NEVER_COPIED:
            setattr(sdb, name, value)


def is_restricted(db: Session) -> bool:
    """Vrai si la session porte un utilisateur dont au moins une lecture est filtrée."""
    return bool(read_rules(db))


@contextmanager
def sudo(db: Session) -> Iterator[Session]:
    """
    Mode système, comme `self.sudo()` chez Odoo : ni filtre de lecture, ni contrôle de droits.

        with sudo(db) as sdb:   # justification écrite exigée (test_system_mode_sessions.py)
            conflicts = sdb.scalars(select(Course).where(...)).all()

    - Session sans utilisateur (mode système) : renvoie `db` tel quel.
    - Utilisateur sans restriction de lecture : suspend l'utilisateur sur `db` le temps du bloc
      (le filtre ne faisait rien pour lui ; seuls les contrôles d'écriture tombent).
    - Utilisateur restreint : renvoie la seconde session, synchronisée à l'entrée (écritures de
      l'utilisateur envoyées en base) ; à la sortie, ses écritures sont envoyées et, s'il y en a
      eu, la session de l'utilisateur est rafraîchie.

    Imbrication permise : un `sudo` dans un `sudo` renvoie la même session.
    """
    user_id = current_user_id(db)
    if user_id is None:
        yield db
        return

    if not is_restricted(db):
        previous_audit = getattr(db, "skolastix_audit_user_id", None)
        ambient(db).skolastix_user_id = None
        ambient(db).skolastix_audit_user_id = user_id
        try:
            yield db
        finally:
            ambient(db).skolastix_user_id = user_id
            ambient(db).skolastix_audit_user_id = previous_audit
        return

    db.flush()
    sdb = system_session(db)
    if db.info.pop(_STALE, False):
        sdb.expire_all()
    _copy_ambient_flags(db, sdb)
    sdb.info[_WROTE] = False
    yield sdb
    sdb.flush()
    if sdb.info.pop(_WROTE, False):
        db.expire_all()
        db.info.pop(_STALE, None)


def system_copy(sdb: Session, record):
    """L'objet `record` vu par la session `sdb` (lui-même si `sdb` est sa session)."""
    from sqlalchemy.orm import object_session

    if record is None or object_session(record) is sdb:
        return record
    return sdb.get(type(record), record.id)


def is_system_object(obj) -> bool:
    """Vrai pour un objet chargé par la seconde session d'une requête (voir generic.py)."""
    from sqlalchemy.orm import object_session

    session = object_session(obj)
    return session is not None and _PARENT in session.info


def prefetch_for_serialization(db: Session, records: list) -> None:
    """
    Avant de sérialiser une liste pour un utilisateur restreint : charge en une requête par
    relation les copies système des lignes et les cibles de leurs champs liés. Les champs liés
    (D11) et les noms affichés sont lus en mode système, ligne par ligne ; sans ce préchargement,
    ce serait une lecture système par ligne affichée. Sans effet pour un utilisateur sans
    restriction, ni pour un modèle sans champ lié.
    """
    if not records or not hasattr(records[0], "__mapper__") or not is_restricted(db):
        return
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    cls = type(records[0])
    relations = {
        getattr(cls, name).relation_name for name in getattr(cls, "_fields", [])
        if hasattr(getattr(cls, name, None), "relation_name")
    }
    # Seules les vraies relations de l'ORM se préchargent : un champ lié peut passer par une
    # propriété Python, que `selectinload` refuse (ArgumentError, donc erreur 500 de la liste pour
    # un utilisateur restreint, audit BACK-5 — c'était le cas de `constraint_record` de Teacher et
    # Division, devenu une relation, audit GEN-6). Une telle propriété est simplement lue ligne
    # par ligne à la sérialisation.
    orm_relations = set(sa_inspect(cls).relationships.keys())
    options = [selectinload(getattr(cls, relation)) for relation in sorted(relations & orm_relations)]
    ids = [record.id for record in records if getattr(record, "id", None) is not None]
    # Mode système délibéré : préchargement des lectures système que la sérialisation fera de
    # toute façon (champs liés, noms affichés) ; rien n'est renvoyé d'ici.
    with sudo(db) as sdb:
        copies = sdb.scalars(select(cls).where(cls.id.in_(ids)).options(*options)).all()
        # Le cache d'identité de SQLAlchemy est faible : la seconde session garde ces objets le
        # temps de la transaction, sans quoi ils disparaîtraient avant d'être relus.
        sdb.info.setdefault("skolastix_prefetched", []).extend(copies)
