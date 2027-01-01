"""
Mode exclusif : empêche toute écriture en base pendant qu'une résolution automatique du solveur
est en cours (voir solver.py::_run_job_phases) — sans ça, un utilisateur pourrait modifier
des données (ex: contraintes d'un enseignant) sur lesquelles le solveur travaille déjà, ou voir
son écriture silencieusement écrasée par le résultat du solveur à la fin.

État stocké en base (pas seulement en mémoire, comme SolverState) : ce serveur applicatif pourra
un jour cohabiter avec plusieurs bases différentes sur une même instance Python/Java (voir
architecture.md) — le verrou doit donc vivre avec la base qu'il protège, pas dans un singleton
process-wide qui n'aurait aucun sens dès qu'il y aura plusieurs bases dans le même process.

Volontairement PAS un SystemSetting : ce n'est pas un paramètre utilisateur, et SystemSetting est
exposé tel quel via l'API générique (n'importe qui pourrait le modifier/supprimer depuis l'écran
de paramètres système). `exclusive_mode_state` est une Table SQLAlchemy Core, PAS une classe ORM
dérivée de Base : generic.py découvre ses ressources via Base.registry.mappers (uniquement les
classes ORM mappées), qui n'inclut jamais une Table Core brute — cette table reste donc invisible
à /api/generic/* sans qu'il faille de liste d'exclusion explicite à maintenir.

**Travail de fond** (colonnes `job_*`, voir architecture.md §9.J) :
la même ligne porte aussi l'état du travail qui tient ce verrou — demandé (`queued`), en cours
(`running`), au repos (`idle`). Le socle ne sait rien du solveur : `job_kind` et `job_params` sont
ceux du module qui demande le travail (aujourd'hui timetable_solver), qui les relit pour le lancer.
Seuls les CHANGEMENTS d'état passent par la base, et toujours par un `UPDATE … WHERE` conditionnel
(compare-and-set) : correct entre processus, sous SQLite comme sous PostgreSQL. La progression d'un
calcul (score, temps écoulé, phase, place dans la file) n'y est jamais écrite : elle vit dans la
mémoire de l'exécuteur. Passer « en cours » pose le verrou dans le même `UPDATE`, et la fin du
calcul le lève dans le commit de ses résultats : jamais de calcul en cours sans verrou, ni
l'inverse, et pas une écriture de plus qu'avant pendant le calcul.

**Calcul dans le navigateur, avec un bail** (colonnes `lease_*`, audit d'architecture SEP-1,
architecture.md §9.J) : le même verrou protège un calcul fait dans le navigateur (mode client). Le
navigateur le prend avant de lire le problème (`claim_lease`, `job_kind` préfixé `client:`), reçoit
un identifiant de bail qu'il présente à chaque appel, le renouvelle toutes les 60 s
(`renew_lease`) et enregistre son résultat en levant le verrou dans le commit du résultat
(`settle_lease`), ou le rend sur un échec (`release_lease`). Le bail échoit 3 minutes après son
dernier renouvellement, mais l'expiration est PARESSEUSE : un bail échu reste à son titulaire tant
que personne n'a besoin de la base. Seuls la prise d'un autre calcul (`reclaim_stale_lease`, appelée
par `request_job` et `claim_lease`) et une écriture confirmée par l'utilisateur (garde-fou
`before_flush` ci-dessous, drapeau `take_over_stale_solve`) le reprennent, par un `UPDATE`
conditionnel ; une écriture non confirmée reçoit `StaleSolveLeaseError` (409 `SOLVE_LEASE_STALE`).
Une lecture (`/status`) ne reprend jamais rien. Un onglet qui retrouve son bail sait donc que
personne n'a écrit entre-temps — c'est ce qui permet de reprendre un calcul après la fermeture de
son onglet (`resume_lease`, nouvel identifiant de bail). L'identifiant et l'issue du dernier bail
terminé (`last_lease_*`) permettent de répondre « déjà enregistré » à un résultat renvoyé deux fois
(réponse perdue), et de dire à l'auteur d'un bail repris qui l'a repris et quand.
"""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import JSON, Boolean, Column, DateTime, Integer, String, Table, event, insert, select, text, update
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session
from sqlalchemy.sql import Executable

from backend.app.core.errors import AppError, declare_error_code
from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, execute_dml

_ROW_ID = 1

exclusive_mode_state = Table(
    "exclusive_mode_state",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("exclusive_active", Boolean, nullable=False, default=False),
    Column("exclusive_user", String(100), nullable=True),
    Column("exclusive_started_at", DateTime, nullable=True),
    Column("exclusive_ended_at", DateTime, nullable=True),
    Column("write_token", String(36), nullable=False),
    # Travail de fond (voir la docstring du fichier). `job_status` : idle / queued / running.
    Column("job_status", String(20), nullable=False, default="idle", server_default=text("'idle'")),
    Column("job_kind", String(50), nullable=True),
    Column("job_params", JSON, nullable=True),
    Column("job_requested_at", DateTime, nullable=True),
    Column("job_requested_by", String(100), nullable=True),
    # Issue du dernier travail : done, stopped, failed, interrupted.
    Column("job_outcome", String(20), nullable=True),
    # Qui a demandé l'arrêt du calcul en cours (identifiant d'utilisateur) : l'auteur, ou un
    # administrateur de la base en recours ; nommé dans la notification de fin de calcul.
    Column("job_stop_requested_by", String(100), nullable=True),
    # Bail d'un calcul fait dans le navigateur (voir la docstring du fichier). Heures en UTC, sans
    # fuseau (`utcnow`). Toutes ces colonnes sont facultatives : ajoutées aux bases existantes par
    # la détection des ajouts du socle (modules/upgrade.py::detect_core_changes).
    Column("lease_id", String(36), nullable=True),
    Column("lease_expires_at", DateTime, nullable=True),
    Column("lease_renewed_at", DateTime, nullable=True),
    # Dernier bail terminé : identifiant, issue (done, stopped, failed, interrupted), et, s'il a été
    # repris par quelqu'un d'autre, par qui et quand.
    Column("last_lease_id", String(36), nullable=True),
    Column("last_lease_outcome", String(20), nullable=True),
    Column("last_lease_taken_by", String(100), nullable=True),
    Column("last_lease_taken_at", DateTime, nullable=True),
)

JOB_IDLE, JOB_QUEUED, JOB_RUNNING = "idle", "queued", "running"

# Bail d'un calcul fait dans le navigateur : échéance 3 minutes après le dernier renouvellement,
# renouvelé toutes les 60 s (deux renouvellements manqués passent sans dommage).
LEASE_SECONDS = 180
LEASE_RENEW_SECONDS = 60
# `job_kind` d'un calcul fait dans le navigateur : `client:COURSE_PLACEMENT`, etc.
CLIENT_KIND_PREFIX = "client:"
# Issues d'un bail dont le résultat a été enregistré (un renvoi reçoit « déjà enregistré »).
SAVED_OUTCOMES = ("done", "stopped")


def utcnow() -> datetime:
    """Heure UTC sans fuseau, celle des colonnes du bail (publique : lue aussi par les routes du
    calcul pour le délai de silence d'un bail) : les colonnes `DateTime` du bail sont comparées en SQL, et un
    paramètre avec fuseau comparé à une colonne sans fuseau dépendrait, sous PostgreSQL, du fuseau
    de la session."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ExclusiveModeActiveError(AppError):
    """
    Levée par le garde-fou before_flush ci-dessous quand une écriture ORM est tentée pendant le
    mode exclusif, hors de la session du solveur lui-même. Code `SOLVE_IN_PROGRESS`, HTTP 423
    (Locked), plutôt que le 400 générique.
    """
    code = declare_error_code("SOLVE_IN_PROGRESS", 423, N_("Un calcul est en cours sur cette base : les modifications "
                                                         "sont suspendues jusqu'à sa fin."))


class StaleSolveLeaseError(ExclusiveModeActiveError):
    """
    Écriture tentée pendant un calcul fait dans le navigateur dont le bail est échu (l'onglet ne
    donne plus de nouvelles) : elle peut reprendre le bail, ce qui annule ce calcul, mais seulement
    avec l'accord de l'utilisateur. 409 `SOLVE_LEASE_STALE` (error_handlers.py) ; l'interface
    demande confirmation puis rejoue la requête avec l'en-tête `X-Skolastix-Take-Over-Solve`
    (database.py::get_db pose alors `take_over_stale_solve` sur la session).
    """
    code = declare_error_code("SOLVE_LEASE_STALE", 409, N_("Un calcul ne donne plus de nouvelles : enregistrer "
                                                         "maintenant l'annulera."))


def _ensure_row(db: "Session | Connection"):
    """Crée la ligne si elle n'existe pas encore. Deux requêtes peuvent la créer en même temps
    (deux clics, deux workers, sur une base neuve) : « INSERT … ON CONFLICT DO NOTHING » (SQLite
    et PostgreSQL), pour que la seconde ne fasse rien au lieu d'échouer.

    La ligne est créée avec la table (`_create_row_with_table`) et, pour une base plus ancienne, à
    sa mise à niveau (`row_missing`, modules/upgrade.py) : la lecture du jeton d'écriture, faite à
    chaque requête, ne la vérifie plus (audit d'architecture, BACK-8 point 3). Les écritures de la
    ligne (demande d'un calcul, bail…) gardent ce filet, une requête de plus sur un geste rare."""
    existing = db.execute(select(exclusive_mode_state.c.id).where(exclusive_mode_state.c.id == _ROW_ID)).first()
    if existing is None:
        values = {"id": _ROW_ID, "exclusive_active": False, "write_token": str(uuid.uuid4())}
        dialect = (db.get_bind() if isinstance(db, Session) else db).dialect.name
        statement: Executable
        if dialect == "sqlite":
            from sqlalchemy.dialects.sqlite import insert as sqlite_insert
            statement = sqlite_insert(exclusive_mode_state).values(**values).on_conflict_do_nothing(index_elements=["id"])
        elif dialect == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as postgresql_insert
            statement = postgresql_insert(exclusive_mode_state).values(**values).on_conflict_do_nothing(index_elements=["id"])
        else:
            db.execute(insert(exclusive_mode_state).values(**values))
            return
        db.execute(statement)


@event.listens_for(exclusive_mode_state, "after_create")
def _create_row_with_table(target, connection: Connection, **kwargs) -> None:
    """La ligne unique naît avec la table : base neuve (`create_all`), ou table ajoutée à une base
    existante par la mise à niveau (core/modules/schema.py::add_missing_schema)."""
    _ensure_row(connection)


def row_missing(connection: Connection) -> bool:
    """Table présente sans sa ligne (base créée avant que la ligne ne naisse avec la table, et
    jamais encore servie) : détecté comme un ajout du socle, la mise à niveau la crée
    (`ensure_row`)."""
    return connection.execute(select(exclusive_mode_state.c.id).where(_row())).first() is None


def ensure_row(connection: Connection) -> None:
    """Crée la ligne si elle manque (mise à niveau d'une base, modules/upgrade.py::apply_plan)."""
    _ensure_row(connection)


def _row():
    return exclusive_mode_state.c.id == _ROW_ID


def request_job(db: Session, kind: str, params: dict, user: Optional[str] = None) -> bool:
    """
    Demande un travail de fond : passe la ligne de `idle` à `queued`, seulement si elle était au
    repos. Faux si un travail est déjà demandé ou en cours sur cette base (deuxième clic, ou
    autre worker web) : l'appelant ne fait rien, comme avant. Commit dédié : la demande doit être
    visible de l'exécuteur, qui peut vivre dans un autre processus.
    """
    _ensure_row(db)

    def queue():
        return db.execute(update(exclusive_mode_state).where(_row(), exclusive_mode_state.c.job_status == JOB_IDLE).values(
            job_status=JOB_QUEUED, job_kind=kind, job_params=params,
            job_requested_at=datetime.now(timezone.utc), job_requested_by=user, job_stop_requested_by=None,
        )).rowcount == 1

    # Un calcul fait dans le navigateur dont le bail est échu cède la place (expiration paresseuse) —
    # tenté seulement si la base est occupée : pas une écriture de plus dans le cas courant.
    accepted = queue() or (reclaim_stale_lease(db, by_user=user) and queue())
    db.commit()
    return accepted


def cancel_queued_job(db: Session) -> bool:
    """Annule une demande encore en file (`queued` → `idle`) : aucune donnée lue, aucun verrou
    posé. Faux si la demande n'était plus en file (déjà prise en charge, ou rien de demandé)."""
    result = execute_dml(db, update(exclusive_mode_state).where(_row(), exclusive_mode_state.c.job_status == JOB_QUEUED).values(
        job_status=JOB_IDLE, job_outcome="stopped",
    ))
    db.commit()
    return result.rowcount == 1


def read_job(db: Session) -> Optional[dict]:
    """État du travail de fond de cette base, ou None si la ligne n'existe pas encore."""
    row = db.execute(select(exclusive_mode_state).where(_row())).first()
    db.commit()  # lecture seule : ne garde pas de transaction ouverte (SQLite verrouillerait le fichier)
    if row is None:
        return None
    return {
        "status": row.job_status, "kind": row.job_kind, "params": row.job_params or {},
        "requested_at": row.job_requested_at, "requested_by": row.job_requested_by,
        "outcome": row.job_outcome, "exclusive_active": bool(row.exclusive_active),
        "stop_requested_by": row.job_stop_requested_by,
        "lease_id": row.lease_id, "lease_expires_at": row.lease_expires_at, "lease_renewed_at": row.lease_renewed_at,
        "last_lease_id": row.last_lease_id, "last_lease_outcome": row.last_lease_outcome,
        "last_lease_taken_by": row.last_lease_taken_by, "last_lease_taken_at": row.last_lease_taken_at,
    }


def claim_job(db: Session) -> Optional[dict]:
    """
    Prise en charge par l'exécuteur : `queued` → `running` ET pose du verrou d'écriture, dans le
    MÊME `UPDATE` (jamais de calcul en cours sans verrou, ni l'inverse). Remplace l'ancien
    `enter_exclusive_mode`, dont il garde la règle : commit immédiat, le verrou doit être visible
    des autres sessions dès cet instant, pas seulement à la fin du calcul. Rend la demande prise
    en charge ({kind, params, requested_by}), ou None si elle n'était plus en file (annulée
    entre-temps) : l'exécuteur passe alors à la suivante.

    La condition porte aussi sur `job_requested_at` : une demande annulée puis relancée entre la
    lecture et l'`UPDATE` ne peut pas être prise en charge avec les paramètres de la précédente.
    """
    job = read_job(db)
    if job is None or job["status"] != JOB_QUEUED:
        return None
    result = execute_dml(db, update(exclusive_mode_state).where(
        _row(), exclusive_mode_state.c.job_status == JOB_QUEUED,
        exclusive_mode_state.c.job_requested_at == job["requested_at"],
    ).values(
        job_status=JOB_RUNNING, job_outcome=None, job_stop_requested_by=None,
        exclusive_active=True, exclusive_user=job["requested_by"] or "admin",
        exclusive_started_at=datetime.now(timezone.utc), exclusive_ended_at=None,
    ))
    db.commit()
    if result.rowcount != 1:
        return None
    return job


def exit_exclusive_mode_and_rotate_token(db: Session, outcome: str = "done") -> str:
    """
    NE COMMIT PAS elle-même : appelée juste avant le commit final qui persiste aussi les résultats
    du solveur (voir _run_job_phases), pour que sortie du mode exclusif + rotation du jeton +
    écriture des résultats forment une seule transaction atomique. Un crash entre deux commits
    séparés laisserait sinon un jeton périmé pointer vers des données pourtant déjà changées (ou,
    à l'inverse, un jeton fraîchement roté alors que les données n'ont en réalité pas bougé).
    """
    _ensure_row(db)
    new_token = str(uuid.uuid4())
    db.execute(update(exclusive_mode_state).where(exclusive_mode_state.c.id == _ROW_ID).values(
        exclusive_active=False, exclusive_ended_at=datetime.now(timezone.utc), write_token=new_token,
        job_status=JOB_IDLE, job_outcome=outcome,
    ))
    return new_token


def clear_exclusive_mode(db: Session, outcome: str = "failed"):
    """
    Lève le mode exclusif SANS toucher au jeton d'écriture : les données n'ont pas changé, aucune
    raison d'invalider les navigateurs déjà à jour. Le travail repasse au repos, avec son issue
    (`failed` par défaut, `interrupted` à la reprise). Trois appelants :
    - La reprise au démarrage de l'exécuteur (recover_job ci-dessous) : un travail resté « en
      cours » ne peut être que le reste d'un exécuteur mort, puisqu'il est unique.
    - Un processus de calcul mort en cours de route (exécuteur, `server_calculations: process`).
    - Le chemin d'erreur de _run_job_phases : une exception pendant la résolution fait
      échouer le commit final qui aurait normalement levé le mode exclusif via
      exit_exclusive_mode_and_rotate_token — sans ce rattrapage, une résolution en erreur
      laisserait le mode exclusif bloqué jusqu'au prochain redémarrage du process.
    Commit dédié, comme claim_job : doit être visible immédiatement.
    """
    _ensure_row(db)
    db.execute(update(exclusive_mode_state).where(exclusive_mode_state.c.id == _ROW_ID).values(
        exclusive_active=False, exclusive_user=None, exclusive_started_at=None, exclusive_ended_at=None,
        job_status=JOB_IDLE, job_outcome=outcome,
    ))
    db.commit()


def recover_job(db: Session) -> Optional[dict]:
    """
    Reprise au démarrage de l'exécuteur (et de lui seul — jamais d'un worker web, qui ne sait pas
    si un calcul tourne ailleurs). Un travail « en cours », ou un verrou resté posé, est le reste
    d'un exécuteur mort : verrou levé sans nouveau jeton, issue `interrupted` — rendu avec le statut
    « interrupted », pour que l'exécuteur le journalise. Une demande en file est rendue telle quelle,
    pour être calculée : elle survit au redémarrage.
    """
    job = read_job(db)
    if job is None:
        return None
    if job["lease_id"]:
        # Calcul fait dans le navigateur : l'exécuteur n'y est pour rien, et son bail a sa propre
        # échéance (expiration paresseuse) — le lever ici jetterait un calcul toujours vivant.
        return None
    if job["status"] == JOB_RUNNING or job["exclusive_active"]:
        clear_exclusive_mode(db, outcome="interrupted")
        return {**job, "status": "interrupted"}
    if job["status"] == JOB_QUEUED:
        return job
    return None


# ---------------------------------------------------------------------------------------------
# Bail d'un calcul fait dans le navigateur (voir la docstring du fichier)
# ---------------------------------------------------------------------------------------------

def _lease_is(lease_id: str):
    return exclusive_mode_state.c.lease_id == lease_id


def _end_lease_values(outcome: str, now: datetime) -> dict:
    """Valeurs communes à toute fin de bail : retour au repos, verrou levé, dernier bail noté."""
    return dict(
        exclusive_active=False, exclusive_user=None, exclusive_started_at=None, exclusive_ended_at=now,
        job_status=JOB_IDLE, job_outcome=outcome,
        last_lease_id=exclusive_mode_state.c.lease_id, last_lease_outcome=outcome,
        last_lease_taken_by=None, last_lease_taken_at=None,
        lease_id=None, lease_expires_at=None, lease_renewed_at=None,
    )


def reclaim_stale_lease(db: Session, by_user: Optional[str] = None) -> bool:
    """
    Reprend un bail échu (expiration paresseuse) : le calcul fait dans le navigateur est
    interrompu (issue `interrupted`), le verrou levé, sans nouveau jeton (les données n'ont pas
    changé). Note qui l'a repris et quand, pour l'auteur du calcul. `UPDATE` conditionnel : rien
    si le bail a été renouvelé entre-temps, ou s'il n'y en a pas. NE COMMIT PAS : la reprise part
    dans la transaction de celui qui en a besoin (son écriture, ou sa prise de calcul).
    """
    now = utcnow()
    values = _end_lease_values("interrupted", now)
    values.update(last_lease_taken_by=by_user, last_lease_taken_at=now)
    result = execute_dml(db, update(exclusive_mode_state).where(
        _row(), exclusive_mode_state.c.job_status == JOB_RUNNING,
        exclusive_mode_state.c.lease_id.is_not(None), exclusive_mode_state.c.lease_expires_at <= now,
    ).values(**values))
    return result.rowcount == 1


def claim_lease(db: Session, kind: str, params: dict, user: Optional[str] = None) -> Optional[str]:
    """
    Prise du verrou par le navigateur, AVANT de lire le problème : même `UPDATE` conditionnel que
    la prise en charge d'un calcul serveur (`claim_job`), qui passe le travail « en cours » et pose
    le verrou d'un seul geste, plus un bail. Un bail échu est repris au passage (même commit). Rend
    l'identifiant du bail, ou None si un calcul (serveur ou navigateur) est déjà demandé ou en
    cours. Commit dédié : le verrou doit être visible des autres sessions tout de suite.
    """
    _ensure_row(db)
    lease_id = str(uuid.uuid4())

    def claim():
        now = utcnow()
        return db.execute(update(exclusive_mode_state).where(_row(), exclusive_mode_state.c.job_status == JOB_IDLE).values(
            job_status=JOB_RUNNING, job_kind=CLIENT_KIND_PREFIX + kind, job_params=params,
            job_requested_at=datetime.now(timezone.utc), job_requested_by=user, job_outcome=None, job_stop_requested_by=None,
            exclusive_active=True, exclusive_user=user or "admin",
            exclusive_started_at=datetime.now(timezone.utc), exclusive_ended_at=None,
            lease_id=lease_id, lease_expires_at=now + timedelta(seconds=LEASE_SECONDS), lease_renewed_at=now,
        )).rowcount == 1

    claimed = claim() or (reclaim_stale_lease(db, by_user=user) and claim())
    db.commit()
    return lease_id if claimed else None


def renew_lease(db: Session, lease_id: str) -> bool:
    """
    Renouvellement : une seule petite écriture, qui repousse l'échéance, à condition que le bail
    soit toujours celui-là — même échu, s'il n'a pas été repris (expiration paresseuse). Le jeton
    d'écriture n'est pas touché. Faux si le bail a été repris ou rendu (`SOLVE_LEASE_LOST`).
    """
    now = utcnow()
    result = execute_dml(db, update(exclusive_mode_state).where(
        _row(), _lease_is(lease_id), exclusive_mode_state.c.job_status == JOB_RUNNING,
    ).values(lease_expires_at=now + timedelta(seconds=LEASE_SECONDS), lease_renewed_at=now))
    db.commit()
    return result.rowcount == 1


def resume_lease(db: Session, lease_id: str) -> Optional[str]:
    """
    Reprise d'un calcul après la fermeture de son onglet (audit d'architecture SEP-1 point 7) : le
    navigateur qui a gardé la sauvegarde du calcul présente l'ancien bail ; s'il est toujours là
    (même échu : expiration paresseuse, donc personne n'a écrit ni lancé de calcul entre-temps), il
    est remplacé par un NOUVEL identifiant, avec une échéance repoussée de 3 minutes. `UPDATE`
    conditionnel sur l'ancien identifiant : de deux reprises simultanées du même bail, une seule
    réussit — l'autre trouve un bail qui n'est plus le sien. L'ancien identifiant ne vaut plus rien :
    un onglet qui le présenterait encore (renouvellement, résultat) reçoit `SOLVE_LEASE_LOST`. Le
    jeton d'écriture n'est pas touché (les données n'ont pas changé). Rend le nouvel identifiant, ou
    None si le bail a été repris, rendu ou déjà repris par une autre reprise. Commit dédié.
    """
    new_lease_id = str(uuid.uuid4())
    now = utcnow()
    result = execute_dml(db, update(exclusive_mode_state).where(
        _row(), _lease_is(lease_id), exclusive_mode_state.c.job_status == JOB_RUNNING,
    ).values(lease_id=new_lease_id, lease_expires_at=now + timedelta(seconds=LEASE_SECONDS), lease_renewed_at=now))
    db.commit()
    return new_lease_id if result.rowcount == 1 else None


def mark_lease_stale(db: Session, lease_id: str) -> bool:
    """
    Fermeture de la page (`pagehide`, `navigator.sendBeacon`) : le bail est marqué échu tout de
    suite, SANS être rendu — le premier qui a besoin de la base le reprend sans attendre l'échéance
    de 3 minutes ; tant que personne ne le reprend, il reste à son auteur.
    """
    result = execute_dml(db, update(exclusive_mode_state).where(
        _row(), _lease_is(lease_id), exclusive_mode_state.c.job_status == JOB_RUNNING,
    ).values(lease_expires_at=utcnow()))
    db.commit()
    return result.rowcount == 1


def release_lease(db: Session, lease_id: str, outcome: str = "failed") -> bool:
    """
    Rend le verrou sans résultat (échec, abandon, moteur périmé) : retour au repos, sans nouveau
    jeton — un résultat intermédiaire déjà enregistré par ce bail a changé le jeton au moment de
    son enregistrement (`settle_lease`). Faux si le bail n'était plus là (déjà rendu ou repris).
    """
    result = execute_dml(db, update(exclusive_mode_state).where(_row(), _lease_is(lease_id)).values(
        **_end_lease_values(outcome, utcnow())))
    db.commit()
    return result.rowcount == 1


def settle_lease(db: Session, lease_id: str, final: bool = True, outcome: str = "done",
                 params: Optional[dict] = None) -> bool:
    """
    Enregistrement d'un résultat sous bail, à appeler APRÈS `write_back` et avant LE commit qui
    persiste le résultat (comme `exit_exclusive_mode_and_rotate_token` à la fin de
    `_run_job_phases`) : NE COMMIT PAS. `final` : le verrou est levé, le jeton change, le bail
    devient « dernier bail terminé » avec son issue. Sinon (pipeline « Optimiser », placement d'une
    sélection en deux passes) : le bail est gardé et renouvelé pour le calcul suivant, et le jeton
    change déjà, puisque les données ont changé. Faux si le bail n'est plus là : l'appelant annule
    alors sa transaction (rollback) — rien n'est écrit. `params` (bail gardé) : nouveaux réglages du
    travail, où l'appelant note l'étape enregistrée (un renvoi de la même étape n'est pas rejoué).
    """
    now = utcnow()
    if final:
        values = _end_lease_values(outcome, now)
        values["write_token"] = str(uuid.uuid4())
    else:
        values = dict(write_token=str(uuid.uuid4()), lease_expires_at=now + timedelta(seconds=LEASE_SECONDS), lease_renewed_at=now)
        if params is not None:
            values["job_params"] = params
    result = execute_dml(db, update(exclusive_mode_state).where(
        _row(), _lease_is(lease_id), exclusive_mode_state.c.job_status == JOB_RUNNING,
    ).values(**values))
    return result.rowcount == 1


def lease_status(db: Session, lease_id: str, job: Optional[dict] = None) -> str:
    """
    Où en est un bail présenté par le navigateur : `current` (toujours à lui), `saved` (c'est le
    dernier bail terminé, et son résultat a été enregistré : un renvoi reçoit « déjà enregistré »),
    ou `lost` (repris, rendu, ou inconnu). `job` : la ligne déjà lue (`read_job`), pour ne pas la
    relire.
    """
    job = job if job is not None else read_job(db)
    if job is None or not lease_id:
        return "lost"
    if job["lease_id"] == lease_id and job["status"] == JOB_RUNNING:
        return "current"
    if job["last_lease_id"] == lease_id and job["last_lease_outcome"] in SAVED_OUTCOMES:
        return "saved"
    return "lost"


def lease_is_stale(job: Optional[dict], now: Optional[datetime] = None) -> bool:
    """Le calcul en cours est-il un calcul navigateur dont le bail est échu (sans être repris) ?"""
    if not job or not job.get("lease_id") or job.get("lease_expires_at") is None:
        return False
    return job["lease_expires_at"] <= (now or utcnow())


def record_stop_request(db: Session, user: Optional[str]) -> None:
    """Note qui demande l'arrêt du calcul serveur en cours ou en file (nommé dans la notification
    de fin de calcul). Ne touche à rien d'autre ; commit dédié."""
    _ensure_row(db)
    db.execute(update(exclusive_mode_state).where(
        _row(), exclusive_mode_state.c.job_status.in_((JOB_QUEUED, JOB_RUNNING)),
    ).values(job_stop_requested_by=user))
    db.commit()


def user_display_name(db: Session, user_id: Optional[str]) -> Optional[str]:
    """Nom d'usage (« Prénom Nom ») d'un compte de la base, d'après l'identifiant gardé dans la
    ligne du verrou ; None si inconnu. Lecture Core sur la table `users` : utilisable depuis le
    garde-fou `before_flush`, sans rien ajouter à la session."""
    if not user_id or not str(user_id).isdigit():
        return None
    from backend.app.core.models.user import User
    users = User.__table__
    row = db.execute(select(users.c.first_name, users.c.last_name).where(users.c.id == int(user_id))).first()
    if row is None:
        return None
    return f"{row.first_name} {row.last_name}".strip() or None


def is_exclusive_mode_active(db: Session) -> bool:
    row = db.execute(select(exclusive_mode_state.c.exclusive_active).where(exclusive_mode_state.c.id == _ROW_ID)).first()
    return bool(row and row[0])


def get_write_token(db: Session) -> Optional[str]:
    """
    Jeton d'écriture courant (database.py::check_write_token, à CHAQUE requête des routes
    applicatives), ou None si la ligne n'existe pas. Une seule lecture, sur la connexion de la
    session, sans passer par l'ORM et SANS commit (audit d'architecture, BACK-8 point 3) : un commit
    au milieu de la requête expirait tous les objets de la session, et l'utilisateur et ses
    groupes, déjà chargés pour les droits, étaient relus à l'identique juste après (6 requêtes en
    double par requête). La ligne existe dès la création de la base (`_create_row_with_table`).
    """
    row = db.connection().execute(select(exclusive_mode_state.c.write_token).where(_row())).first()
    return row[0] if row else None


@event.listens_for(Session, "before_flush")
def _check_exclusive_mode(session, flush_context, instances):
    """
    Garde-fou global, au niveau SESSION (pas par instance comme les listeners before_insert/
    update/delete de base.py) : contrairement à ceux-ci, le mode exclusif doit bloquer TOUTE
    écriture ORM quel que soit son origine, y compris un futur code qui n'utiliserait pas
    CRUDMixin. La session du solveur lui-même échappe à ce contrôle via un simple flag posé sur
    sa propre session (session.info), le même principe que les flags _via_crud_mixin_* existants
    — jamais une vérification de rôle/utilisateur, juste "est-ce la session qui a légitimement le
    droit d'écrire pendant SA PROPRE fenêtre de mode exclusif".

    Écritures EXEMPTÉES par MODÈLE (`__exclusive_mode_exempt__ = True`, voir models/user.py,
    models/access.py, models/password_reset_token.py) : le mode exclusif protège les données de
    PLANNING dont le solveur dépend (cours, contraintes, préférences...) — pas la gestion des
    comptes/de la sécurité (connexion, jeton de réinitialisation, appartenance à un groupe), qui
    doit continuer à fonctionner normalement PENDANT une résolution (ex: le simple fait de
    consulter /status met à jour last_login_at à chaque requête, voir database.py::
    current_db_user — bloquer cette écriture cassait le polling de statut lui-même, trouvé en
    conditions réelles). Exemption tout ou rien PAR FLUSH, pas par écriture individuelle : si les
    objets en attente sont TOUS exemptés, le flush entier passe ; dès qu'UN SEUL objet ne l'est
    pas (ex: une écriture mêlée touchant aussi une donnée de planning), le blocage habituel
    s'applique à tout le flush — plus sûr que de trier écriture par écriture.
    """
    if session.info.get("bypass_exclusive_mode"):
        return
    pending = list(session.new) + list(session.dirty) + list(session.deleted)
    if not pending:
        return
    if all(getattr(obj, "__exclusive_mode_exempt__", False) for obj in pending):
        return
    row = session.execute(select(
        exclusive_mode_state.c.exclusive_active, exclusive_mode_state.c.lease_id,
        exclusive_mode_state.c.lease_expires_at, exclusive_mode_state.c.lease_renewed_at,
        exclusive_mode_state.c.job_requested_by,
    ).where(_row())).first()
    if not (row and row.exclusive_active):
        return
    # Calcul fait dans le navigateur dont le bail est échu (expiration paresseuse) : l'écriture le
    # reprend, ce qui annule ce calcul — seulement si l'utilisateur l'a confirmé. La reprise part
    # dans la transaction de cette écriture : si elle échoue, le bail reste à son auteur.
    if row.lease_id and row.lease_expires_at is not None and row.lease_expires_at <= utcnow():
        if session.info.get("take_over_stale_solve"):
            if reclaim_stale_lease(session, by_user=_session_user(session)):
                return
        else:
            name = user_display_name(session, row.job_requested_by) or _("un autre utilisateur")
            silent_minutes = max(1, round((utcnow() - (row.lease_renewed_at or row.lease_expires_at)).total_seconds() / 60))
            raise StaleSolveLeaseError(_(
                "Le calcul de {name} ne donne plus de nouvelles depuis {minutes} min. Continuer "
                "annulera ce calcul.", name=name, minutes=silent_minutes,
            ))
    raise ExclusiveModeActiveError(
        _("Une résolution automatique est en cours : aucune écriture n'est autorisée tant qu'elle n'est pas terminée.")
    )


def _session_user(session) -> Optional[str]:
    """Identifiant de l'utilisateur de la requête (posé par database.py::current_db_user), ou None
    en mode système."""
    user_id = getattr(session, "skolastix_user_id", None)
    return str(user_id) if user_id is not None else None
