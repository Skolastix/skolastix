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
"""
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import JSON, Table, Column, Integer, Boolean, String, DateTime, select, update, insert, event, text
from sqlalchemy.orm import Session
from backend.app.core.models.base import Base
from backend.app.core.i18n import _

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
)

JOB_IDLE, JOB_QUEUED, JOB_RUNNING = "idle", "queued", "running"


class ExclusiveModeActiveError(Exception):
    """
    Levée par le garde-fou before_flush ci-dessous quand une écriture ORM est tentée pendant le
    mode exclusif, hors de la session du solveur lui-même. Capturée par generic.py pour répondre
    HTTP 423 (Locked) plutôt que le 400 générique.
    """
    pass


def _ensure_row(db: Session):
    """Crée la ligne si elle n'existe pas encore. Deux requêtes peuvent la créer en même temps
    (deux clics, deux workers, sur une base neuve) : « INSERT … ON CONFLICT DO NOTHING » (SQLite
    et PostgreSQL), pour que la seconde ne fasse rien au lieu d'échouer."""
    existing = db.execute(select(exclusive_mode_state.c.id).where(exclusive_mode_state.c.id == _ROW_ID)).first()
    if existing is None:
        values = {"id": _ROW_ID, "exclusive_active": False, "write_token": str(uuid.uuid4())}
        dialect = db.get_bind().dialect.name
        if dialect == "sqlite":
            from sqlalchemy.dialects.sqlite import insert as dialect_insert
        elif dialect == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as dialect_insert
        else:
            db.execute(insert(exclusive_mode_state).values(**values))
            return
        db.execute(dialect_insert(exclusive_mode_state).values(**values).on_conflict_do_nothing(index_elements=["id"]))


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
    result = db.execute(update(exclusive_mode_state).where(_row(), exclusive_mode_state.c.job_status == JOB_IDLE).values(
        job_status=JOB_QUEUED, job_kind=kind, job_params=params,
        job_requested_at=datetime.now(timezone.utc), job_requested_by=user,
    ))
    db.commit()
    return result.rowcount == 1


def cancel_queued_job(db: Session) -> bool:
    """Annule une demande encore en file (`queued` → `idle`) : aucune donnée lue, aucun verrou
    posé. Faux si la demande n'était plus en file (déjà prise en charge, ou rien de demandé)."""
    result = db.execute(update(exclusive_mode_state).where(_row(), exclusive_mode_state.c.job_status == JOB_QUEUED).values(
        job_status=JOB_IDLE, job_outcome="stopped",
    ))
    db.commit()
    return result.rowcount == 1


def read_job(db: Session) -> Optional[dict]:
    """État du travail de fond de cette base, ou None si la ligne n'existe pas encore."""
    row = db.execute(select(
        exclusive_mode_state.c.job_status, exclusive_mode_state.c.job_kind, exclusive_mode_state.c.job_params,
        exclusive_mode_state.c.job_requested_at, exclusive_mode_state.c.job_requested_by,
        exclusive_mode_state.c.job_outcome, exclusive_mode_state.c.exclusive_active,
    ).where(_row())).first()
    db.commit()  # lecture seule : ne garde pas de transaction ouverte (SQLite verrouillerait le fichier)
    if row is None:
        return None
    return {
        "status": row.job_status, "kind": row.job_kind, "params": row.job_params or {},
        "requested_at": row.job_requested_at, "requested_by": row.job_requested_by,
        "outcome": row.job_outcome, "exclusive_active": bool(row.exclusive_active),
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
    result = db.execute(update(exclusive_mode_state).where(
        _row(), exclusive_mode_state.c.job_status == JOB_QUEUED,
        exclusive_mode_state.c.job_requested_at == job["requested_at"],
    ).values(
        job_status=JOB_RUNNING, job_outcome=None,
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
    if job["status"] == JOB_RUNNING or job["exclusive_active"]:
        clear_exclusive_mode(db, outcome="interrupted")
        return {**job, "status": "interrupted"}
    if job["status"] == JOB_QUEUED:
        return job
    return None


def is_exclusive_mode_active(db: Session) -> bool:
    row = db.execute(select(exclusive_mode_state.c.exclusive_active).where(exclusive_mode_state.c.id == _ROW_ID)).first()
    return bool(row and row[0])


def get_write_token(db: Session) -> str:
    _ensure_row(db)
    db.commit()
    row = db.execute(select(exclusive_mode_state.c.write_token).where(exclusive_mode_state.c.id == _ROW_ID)).first()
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
    if is_exclusive_mode_active(session):
        raise ExclusiveModeActiveError(
            _("Une résolution automatique est en cours : aucune écriture n'est autorisée tant qu'elle n'est pas terminée.")
        )
