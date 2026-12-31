"""
Exécuteur des calculs serveur — voir architecture.md §9.J.

L'exécuteur est le chef de file des calculs : unique par instance (verrou de fichier), il tient la
file d'attente de toutes les bases, démarre un calcul quand une place se libère
(`max_concurrent_solves`), et sait où en est chacun (`SolverState`, dans SA mémoire). Le site ne
lui parle qu'à travers un client (`get_client()`), qui a deux réalisations :

- `server_executor: in_web` (défaut) : l'exécuteur vit dans le processus web, appelé directement.
  Un seul worker web : un deuxième refuse de démarrer, faute d'obtenir le verrou.
- `server_executor: separate` : l'exécuteur est un programme à part (`python -m
  backend.app.modules.timetable_solver.executor`), joint par un canal local (executor_channel.py).

La base ne reçoit que les CHANGEMENTS d'état (core/exclusive_mode.py) : demande (`request_solve`,
côté site), prise en charge avec pose du verrou (`claim_job`, côté exécuteur), fin du calcul. Rien
pendant le calcul.
"""
from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING, Callable, Iterable, Optional

from backend.app.core import db_registry, notifications
from backend.app.core.database import DEFAULT_DB_NAME
from backend.app.core.exclusive_mode import (
    JOB_QUEUED,
    cancel_queued_job,
    claim_job,
    clear_exclusive_mode,
    read_job,
    recover_job,
    request_job,
    user_display_name,
)
from backend.app.core.i18n import N_, _
from backend.app.core.runtime_files import FileLock, runtime_directory
from backend.app.modules.timetable_solver.models.config import solver_config
from backend.app.modules.timetable_solver.models.job_kinds import build_phases, total_steps
from backend.app.modules.timetable_solver.models.solver_orchestration import (
    SolverConfigurationError,
    SolverState,
    _run_job_phases,
)

if TYPE_CHECKING:
    from backend.app.modules.timetable_solver.models.executor_processes import CalculationSlots

logger = logging.getLogger(__name__)

# Notifications de fin de calcul (architecture.md § 32.E) : à celui qui l'a demandé, sur ses appareils
# abonnés, avec le nom de celui qui l'a arrêté s'il s'agit d'un autre (un administrateur de la base).
# Le calcul dans le navigateur (mode client) n'en passe pas par ici : l'onglet qui calcule prévient
# lui-même (frontend, services/pwa.ts).
notifications.register_event("solver_done", N_("Calcul terminé"))
notifications.register_event("solver_failed", N_("Calcul en échec"))
notifications.register_event("solver_stopped", N_("Calcul arrêté"))
_OUTCOME_EVENTS = {
    "done": ("solver_done", N_("{kind} : calcul terminé.")),
    "stopped": ("solver_stopped", N_("{kind} : calcul arrêté.")),
    "failed": ("solver_failed", N_("{kind} : le calcul a échoué.")),
    "interrupted": ("solver_failed", N_("{kind} : le calcul a été interrompu.")),
}
_KIND_LABELS = {
    "COURSE_PLACEMENT": N_("Placement automatique"),
    "CLASSROOM_ASSIGNMENT": N_("Attribution des salles"),
    "OPTIMIZE_COURSE_PLACEMENT": N_("Optimisation de l'emploi du temps"),
}


def _notify_job_end(session_for: Callable, slug: str) -> None:
    """Prévient le demandeur d'un calcul qui vient de finir (issue lue en base). Ne lève jamais."""
    if not notifications.is_enabled():
        return
    try:
        db = session_for(slug)
        try:
            job = read_job(db)
        finally:
            db.close()
        if not job:
            return
        requested_by = str(job.get("requested_by") or "")
        if not requested_by.isdigit() or job.get("outcome") not in _OUTCOME_EVENTS:
            return
        event, message = _OUTCOME_EVENTS[job["outcome"]]
        kind = _(_KIND_LABELS.get(job["kind"], N_("Calcul automatique")))
        text = _(message, kind=kind)
        # Arrêté par quelqu'un d'autre que l'auteur (un administrateur de la base, en recours) :
        # l'auteur apprend qui (audit d'architecture SEP-1 point 8).
        stopped_by = str(job.get("stop_requested_by") or "")
        if job["outcome"] == "stopped" and stopped_by and stopped_by != requested_by:
            db = session_for(slug)
            try:
                name = user_display_name(db, stopped_by)
            finally:
                db.close()
            if name:
                text = _("{kind} : calcul arrêté par {name}.", kind=kind, name=name)
        notifications.notify(slug, int(requested_by), event, "Skolastix", text,
                             "/timetable_root/timetable_viewer")
    except Exception:
        logger.exception("Notification de fin de calcul de « %s » impossible.", slug)

LOCK_FILE = "solver_executor.lock"

# Reprise des bases au démarrage de l'exécuteur (§ 4.4). La suite de tests la coupe (conftest.py) :
# les bases du dossier configuré sont, en développement, celles du développeur.
recover_on_start = True


def _default_session(slug: str):
    # MODE SYSTÈME assumé : le calcul tourne détaché de la requête qui l'a demandé (voir
    # architecture.md §9.F) — plus de session HTTP, donc plus d'utilisateur courant. Le solveur doit
    # de toute façon voir TOUS les cours pour produire un emploi du temps cohérent : le restreindre
    # aux droits du demandeur produirait une solution fausse, pas une solution filtrée.
    # L'autorisation a eu lieu en amont, sur la route qui a enregistré la demande.
    return db_registry.sessionmaker_for(slug)()


class ExecutorAlreadyRunningError(SolverConfigurationError):
    """Le verrou de l'exécuteur est déjà tenu par un autre processus de cette instance."""


class SolveExecutor:
    """La file, les places de calcul et l'état des calculs d'une instance (§ 5.1).

    `session_for(slug)` ouvre une session sur une base (par défaut : le registre des bases) ;
    `list_slugs()` liste les bases à reprendre au démarrage. Les tests les remplacent pour travailler
    sur leur propre base.
    """

    def __init__(self, session_for: Optional[Callable] = None, list_slugs: Optional[Callable[[], Iterable[str]]] = None,
                 max_concurrent: Optional[int] = None, calculations: Optional[str] = None, lock_path=None):
        self._session_for = session_for or _default_session
        self._list_slugs = list_slugs or db_registry.known_slugs
        self.max_concurrent = max_concurrent or solver_config.max_concurrent_solves
        self.calculations = calculations or solver_config.server_calculations
        self._lock_path = lock_path
        self._lock = threading.RLock()
        self._queued: dict[str, dict] = {}     # demandes connues, en attente d'une place
        self._running: dict[str, object] = {}  # calculs en cours : slug -> thread ou place de calcul
        self._file_lock: Optional[FileLock] = None
        self._slots: Optional[CalculationSlots] = None  # processus de calcul (server_calculations: process)
        self.started = False

    # -- cycle de vie -------------------------------------------------------------------------

    def start(self, lock_timeout: float = 0.0, recover: bool = True) -> None:
        path = self._lock_path or (runtime_directory() / LOCK_FILE)
        lock = FileLock(path)
        if not lock.acquire(lock_timeout):
            raise ExecutorAlreadyRunningError(f"Un exécuteur des calculs tourne déjà pour cette instance (verrou {path}).")
        self._file_lock = lock
        SolverState._dispatch_paused = False
        if self.calculations == "process":
            from backend.app.modules.timetable_solver.models.executor_processes import CalculationSlots
            self._slots = CalculationSlots(self)
        self.started = True
        logger.info("Exécuteur des calculs démarré : %d place(s), calculs en %s.",
                    self.max_concurrent, "processus séparés" if self.calculations == "process" else "threads")
        if self.calculations == "process" and solver_config.engine == "timefold":
            logger.warning("Calculs en processus avec Timefold : une JVM par calcul, jusqu'à %d × %d Mo de tas Java.",
                           self.max_concurrent, solver_config.jvm_max_heap_mb)
        if recover:
            self.recover()

    def shutdown(self, timeout: float) -> bool:
        """Arrêt propre : les calculs en cours s'interrompent et enregistrent leur meilleure
        solution (SolverState.stop_all) ; les demandes en file restent demandées en base, pour le
        prochain démarrage."""
        stopped = SolverState.stop_all(timeout)
        with self._lock:
            for slug in list(self._queued):
                SolverState.dequeue(slug)
                SolverState.set_not_solving(slug)
            self._queued.clear()
        if self._slots is not None:
            self._slots.shutdown()
            self._slots = None
        if self._file_lock is not None:
            self._file_lock.release()
            self._file_lock = None
        self.started = False
        return stopped

    def recover(self) -> None:
        """Reprise au démarrage (§ 4.4) : un calcul resté « en cours » est le reste d'un exécuteur
        mort (verrou levé, issue `interrupted`) ; une demande en file est reprise, dans l'ordre des
        demandes."""
        found = []
        for slug in sorted(self._list_slugs()):
            try:
                db = self._session_for(slug)
                try:
                    job = recover_job(db)
                finally:
                    db.close()
            except Exception:
                logger.exception("Reprise de la base « %s » impossible.", slug)
                continue
            if job is not None and job["status"] == "interrupted":
                logger.warning("Base « %s » : calcul %s interrompu par l'arrêt brutal de l'exécuteur précédent "
                               "(verrou d'écriture levé, rien d'enregistré).", slug, job["kind"])
            elif job is not None:
                found.append((job["requested_at"], slug, job))
        with self._lock:
            for _order, slug, job in sorted(found, key=lambda item: (item[0] is None, item[0] or 0, item[1])):
                self._enqueue(slug, job)
        if found:
            logger.warning("Reprise de %d demande(s) de calcul restée(s) en file : %s.",
                           len(found), ", ".join(slug for _, slug, _ in found))
        self._dispatch()

    # -- ce que le site demande ---------------------------------------------------------------

    def wake(self, slug: str) -> None:
        """Une demande vient d'être enregistrée (ou annulée) en base pour `slug` : relire sa ligne."""
        db = self._session_for(slug)
        try:
            job = read_job(db)
        finally:
            db.close()
        with self._lock:
            queued_in_base = job is not None and job["status"] == JOB_QUEUED
            if queued_in_base and slug not in self._queued and slug not in self._running:
                assert job is not None  # queued_in_base le suppose
                self._enqueue(slug, job)
            elif not queued_in_base and slug in self._queued:
                self._forget_queued(slug)
        self._dispatch()

    def status(self, slug: str) -> dict:
        return SolverState.get_snapshot(slug)

    def stop(self, slug: str) -> bool:
        """« Arrêter » : annule une demande en file (en base, sans rien lire ni verrouiller), ou
        interrompt le calcul en cours (sa meilleure solution est enregistrée)."""
        with self._lock:
            if slug in self._running:
                SolverState.stop_solving(slug)
                return True
            known = slug in self._queued
        db = self._session_for(slug)
        try:
            cancel_queued_job(db)
        finally:
            db.close()
        if known:
            with self._lock:
                self._forget_queued(slug)
        return True

    def active_jobs(self) -> list:
        return SolverState.active_jobs()

    # -- file et places -------------------------------------------------------------------------

    def _enqueue(self, slug: str, job: dict) -> None:
        self._queued[slug] = job
        SolverState.enqueue(slug, kind=job["kind"], pipeline_total_steps=total_steps(job["kind"], job["params"]))

    def _forget_queued(self, slug: str) -> None:
        self._queued.pop(slug, None)
        SolverState.dequeue(slug)
        SolverState.set_not_solving(slug)

    def _dispatch(self) -> None:
        """Donne les places libres aux demandes les plus anciennes. La prise en charge passe la
        demande « en cours » et pose le verrou en base (claim_job) ; si elle n'est plus en file
        (annulée entre-temps), on passe à la suivante."""
        with self._lock:
            while self.started and not SolverState._dispatch_paused and len(self._running) < self.max_concurrent:
                slug = next((s for s in SolverState.queued_slugs() if s in self._queued), None)
                if slug is None:
                    return
                self._queued.pop(slug)
                SolverState.dequeue(slug)
                db = self._session_for(slug)
                try:
                    job = claim_job(db)
                except Exception:
                    logger.exception("Prise en charge du calcul de « %s » impossible.", slug)
                    job = None
                if job is None:
                    db.close()
                    SolverState.set_not_solving(slug)
                    continue
                SolverState.set_solving_status(slug)
                if self._slots is not None:
                    db.close()
                    self._running[slug] = self._slots.launch(slug, job)
                else:
                    self._running[slug] = self._launch_thread(slug, job, db)

    def _finished(self, slug: str) -> None:
        with self._lock:
            self._running.pop(slug, None)
        _notify_job_end(self._session_for, slug)
        # Une nouvelle demande pour cette base a pu arriver entre la fin du calcul en base et ce
        # point (son `wake` l'a vue encore en cours et l'a laissée) : relire la ligne la rattrape.
        try:
            self.wake(slug)
        except Exception:
            logger.exception("Relecture de la base « %s » après son calcul impossible.", slug)
            self._dispatch()

    # -- calcul dans un thread (server_calculations: thread) -----------------------------------

    def _launch_thread(self, slug: str, job: dict, db) -> threading.Thread:
        thread = threading.Thread(target=self._run_in_thread, args=(slug, job, db), name=f"solve-{slug}", daemon=True)
        thread.start()
        return thread

    def _run_in_thread(self, slug: str, job: dict, db) -> None:
        try:
            run_claimed_job(db, slug, job)
        except Exception:
            logger.exception("Calcul de « %s » en erreur.", slug)
        finally:
            self._finished(slug)


def run_claimed_job(db, slug: str, job: dict, state=None) -> None:
    """Exécute une demande déjà prise en charge (verrou posé) : rebâtit ses phases, puis les
    exécute. Ferme `db`. Commun au calcul en thread et au processus de calcul."""
    state = state or SolverState
    try:
        phases = build_phases(job["kind"], job["params"])
    except Exception:
        logger.exception("Calcul « %s » de « %s » impossible à préparer.", job["kind"], slug)
        try:
            clear_exclusive_mode(db, outcome="failed")
        finally:
            db.close()
            state.set_not_solving(slug)
        return
    _run_job_phases(db, None, job["params"].get("school_id"), slug, job["kind"], phases, state=state)


# ---------------------------------------------------------------------------------------------
# L'exécuteur de ce processus (server_executor: in_web, ou le programme à part)
# ---------------------------------------------------------------------------------------------

_local: Optional[SolveExecutor] = None
_local_lock = threading.Lock()


def start_local_executor(lock_timeout: float = 0.0) -> SolveExecutor:
    """Démarre l'exécuteur de ce processus, une seule fois. En `in_web`, ne pas obtenir le verrou
    veut dire qu'un autre worker web de l'instance l'a déjà : refus explicite."""
    global _local
    with _local_lock:
        if _local is not None and _local.started:
            return _local
        executor = SolveExecutor()
        try:
            executor.start(lock_timeout=lock_timeout, recover=recover_on_start)
        except ExecutorAlreadyRunningError as error:
            if solver_config.server_executor == "in_web":
                raise SolverConfigurationError(
                    "timetable_solver.server_executor « in_web » n'accepte qu'un seul worker web, et un autre "
                    "processus de cette instance tient déjà l'exécuteur des calculs. Lancez uvicorn avec "
                    "--workers 1, ou passez server_executor à « separate » pour avoir plusieurs workers "
                    f"(architecture.md §9.J). Détail : {error}"
                ) from error
            raise
        _local = executor
        return executor


def local_executor() -> Optional[SolveExecutor]:
    return _local if _local is not None and _local.started else None


def shutdown_local_executor(timeout: float) -> bool:
    global _local
    with _local_lock:
        executor, _local = _local, None
    if executor is None or not executor.started:
        return True
    return executor.shutdown(timeout)


class LocalClient:
    """Le site parle à l'exécuteur de son propre processus (`server_executor: in_web`)."""

    def __init__(self, executor: SolveExecutor):
        self._executor = executor

    def status(self, slug: str, db=None) -> dict:
        return self._executor.status(slug)

    def wake(self, slug: str) -> None:
        self._executor.wake(slug)

    def stop(self, slug: str, db=None) -> bool:
        return self._executor.stop(slug)

    def active_jobs(self) -> list:
        return self._executor.active_jobs()


def get_client():
    """Le client de l'exécuteur, selon `server_executor`."""
    if solver_config.server_executor == "separate":
        from backend.app.modules.timetable_solver.models.executor_channel import RemoteClient
        return RemoteClient()
    return LocalClient(start_local_executor())


def _requester(db) -> Optional[str]:
    user_id = getattr(db, "skolastix_user_id", None)
    return str(user_id) if user_id is not None else None


def request_solve(slug: str, kind: str, params: dict, db=None) -> bool:
    """Côté site : enregistre la demande en base (`idle` → `queued`, la seule écriture de plus
    qu'avant), puis prévient l'exécuteur. Faux, sans rien faire, si un calcul est déjà demandé ou
    en cours sur cette base — même dans un autre worker.

    En `execution_mode: client`, le serveur ne calcule pas : l'interface lance le calcul dans le
    navigateur (solver.ts::rpcOverride) et n'arrive jamais ici. Seule une requête forgée à la main
    y arriverait, et ferait tourner le calcul sur le serveur qu'on a justement voulu épargner
    (instance de démonstration publique, specs/architecture.md §27.I). Point de passage unique des
    trois lancements (placement, salles, optimisation)."""
    if solver_config.execution_mode == "client":
        raise ValueError(_("Le calcul automatique se lance depuis le navigateur sur cette instance (mode client) : le serveur ne calcule pas."))
    slug = slug or DEFAULT_DB_NAME
    own_session = db is None
    if own_session:
        db = _default_session(slug)
    try:
        if kind in ("COURSE_PLACEMENT", "OPTIMIZE_COURSE_PLACEMENT"):
            # Services de demi-pension non conformes à la grille : le calcul ne démarre pas
            # (spec.md §0ter, « Modification de la grille horaire »).
            from backend.app.modules.timetable_base.models.half_board import assert_half_board_services_conform
            assert_half_board_services_conform(db)
        accepted = request_job(db, kind, params, user=_requester(db))
    finally:
        if own_session:
            db.close()
    if accepted:
        get_client().wake(slug)
    return accepted
