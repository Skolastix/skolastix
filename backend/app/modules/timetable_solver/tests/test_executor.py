"""
Exécuteur des calculs serveur (executor.py) et état des travaux en base (core/exclusive_mode.py) —
voir architecture.md §9.J.

Chaque test travaille sur ses propres bases SQLite (une par « établissement », dans tmp_path), qui
n'ont que la table `exclusive_mode_state` : le calcul factice `TEST_SCRIPTED`
(executor_test_kinds.py) ne lit ni n'écrit aucune donnée. Les bases du développeur ne sont jamais
touchées.
"""
import threading
import time

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.exclusive_mode import (
    cancel_queued_job,
    claim_job,
    exclusive_mode_state,
    read_job,
    recover_job,
    request_job,
)
from backend.app.core.runtime_files import FileLock

pytestmark = pytest.mark.requires_modules("timetable_solver")


def wait_until(predicate, timeout=10.0, message="condition jamais atteinte"):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError(message)


class Bases:
    """Plusieurs bases SQLite d'établissement, chacune avec sa seule table exclusive_mode_state."""

    def __init__(self, directory, slugs):
        self.engines = {}
        self.statements = []
        for slug in slugs:
            engine = create_engine(f"sqlite:///{directory / (slug + '.db')}", connect_args={"check_same_thread": False})
            exclusive_mode_state.create(engine)

            @event.listens_for(engine, "before_cursor_execute")
            def _record(conn, cursor, statement, parameters, context, executemany, _slug=slug):
                self.statements.append((_slug, statement))

            self.engines[slug] = engine
        self.makers = {slug: sessionmaker(bind=engine) for slug, engine in self.engines.items()}

    def session(self, slug):
        return self.makers[slug]()

    def slugs(self):
        return list(self.engines)

    def job(self, slug):
        db = self.session(slug)
        try:
            return read_job(db)
        finally:
            db.close()

    def lock_active(self, slug):
        db = self.session(slug)
        try:
            return bool(db.execute(select(exclusive_mode_state.c.exclusive_active)).scalar())
        finally:
            db.close()

    def request(self, slug, **params):
        db = self.session(slug)
        try:
            return request_job(db, "TEST_SCRIPTED", {"school_id": None, **params}, user="7")
        finally:
            db.close()

    def writes(self, slug):
        return [s for name, s in self.statements if name == slug and s.lstrip().upper().startswith(("UPDATE", "INSERT", "DELETE"))]

    def dispose(self):
        for engine in self.engines.values():
            engine.dispose()


@pytest.fixture
def bases(tmp_path):
    created = Bases(tmp_path, ["college-a", "college-b", "college-c"])
    yield created
    created.dispose()


@pytest.fixture
def make_executor(tmp_path, bases):
    """Fabrique d'exécuteurs sur ces bases, arrêtés en fin de test. Verrou dans tmp_path."""
    from backend.app.modules.timetable_solver.models.executor import SolveExecutor
    from backend.app.modules.timetable_solver.models.solver_orchestration import SolverState

    created = []

    def _make(max_concurrent=1, calculations="thread", start=True, recover=True):
        executor = SolveExecutor(session_for=bases.session, list_slugs=bases.slugs, max_concurrent=max_concurrent,
                                 calculations=calculations, lock_path=tmp_path / "executor.lock")
        created.append(executor)
        if start:
            executor.start(recover=recover)
        return executor

    yield _make
    for executor in created:
        if executor.started:
            executor.shutdown(timeout=10)
    for slug in bases.slugs():
        SolverState.dequeue(slug)
        SolverState.set_not_solving(slug)
    SolverState._dispatch_paused = False


def submit(bases, executor, slug, **params):
    assert bases.request(slug, **params) is True
    executor.wake(slug)


# --- Écritures conditionnelles en base (core/exclusive_mode.py) ----------------------------------

def test_a_second_request_is_refused_while_one_is_queued_or_running(bases):
    assert bases.request("college-a") is True
    assert bases.request("college-a") is False  # déjà en file
    db = bases.session("college-a")
    try:
        assert claim_job(db)["kind"] == "TEST_SCRIPTED"
    finally:
        db.close()
    assert bases.request("college-a") is False  # en cours
    assert bases.job("college-a")["status"] == "running"


def test_claim_puts_the_job_running_and_locks_in_a_single_update(bases):
    bases.request("college-a")
    before = len(bases.writes("college-a"))
    db = bases.session("college-a")
    try:
        job = claim_job(db)
    finally:
        db.close()
    assert job["requested_by"] == "7"
    assert len(bases.writes("college-a")) == before + 1
    assert bases.job("college-a")["status"] == "running"
    assert bases.lock_active("college-a") is True


def test_a_cancelled_request_cannot_be_claimed(bases):
    bases.request("college-a")
    db = bases.session("college-a")
    try:
        assert cancel_queued_job(db) is True
        assert claim_job(db) is None
        assert cancel_queued_job(db) is False  # plus rien en file
    finally:
        db.close()
    job = bases.job("college-a")
    assert (job["status"], job["outcome"]) == ("idle", "stopped")
    assert bases.lock_active("college-a") is False


def test_recover_interrupts_a_running_job_and_keeps_a_queued_one(bases):
    bases.request("college-a")
    db = bases.session("college-a")
    try:
        claim_job(db)
        assert recover_job(db)["status"] == "interrupted"
        assert recover_job(db) is None  # plus rien à reprendre
    finally:
        db.close()
    job = bases.job("college-a")
    assert (job["status"], job["outcome"]) == ("idle", "interrupted")
    assert bases.lock_active("college-a") is False

    bases.request("college-b")
    db = bases.session("college-b")
    try:
        assert recover_job(db)["status"] == "queued"
    finally:
        db.close()
    assert bases.job("college-b")["status"] == "queued"


# --- L'exécuteur ---------------------------------------------------------------------------------

def test_requests_wait_for_a_free_slot_in_request_order(bases, make_executor):
    executor = make_executor(max_concurrent=1)
    for slug in ("college-a", "college-b", "college-c"):
        submit(bases, executor, slug)

    wait_until(lambda: executor.status("college-a")["status"] == "SOLVING")
    assert executor.status("college-b")["status"] == "QUEUED"
    assert (executor.status("college-b")["queue_position"], executor.status("college-b")["queue_length"]) == (1, 2)
    assert executor.status("college-c")["queue_position"] == 2
    assert bases.job("college-b")["status"] == "queued"
    assert bases.lock_active("college-b") is False  # en file : la base reste modifiable

    executor.stop("college-a")
    wait_until(lambda: executor.status("college-b")["status"] == "SOLVING")
    assert executor.status("college-c")["queue_position"] == 1
    assert bases.job("college-a")["outcome"] == "stopped"


def test_the_capacity_is_respected(bases, make_executor):
    executor = make_executor(max_concurrent=2)
    for slug in ("college-a", "college-b", "college-c"):
        submit(bases, executor, slug)
    wait_until(lambda: [executor.status(s)["status"] for s in bases.slugs()] == ["SOLVING", "SOLVING", "QUEUED"])


def test_stopping_a_queued_request_cancels_it_in_base(bases, make_executor):
    executor = make_executor(max_concurrent=1)
    submit(bases, executor, "college-a")
    submit(bases, executor, "college-b")
    wait_until(lambda: executor.status("college-a")["status"] == "SOLVING")

    executor.stop("college-b")

    assert executor.status("college-b")["status"] == "NOT_SOLVING"
    job = bases.job("college-b")
    assert (job["status"], job["outcome"]) == ("idle", "stopped")
    assert bases.lock_active("college-b") is False


def test_stopping_a_running_calculation_records_its_solution_and_releases_the_lock(bases, make_executor, tmp_path):
    executor = make_executor()
    marker = tmp_path / "written"
    submit(bases, executor, "college-a", marker=str(marker))
    wait_until(lambda: executor.status("college-a")["status"] == "SOLVING")
    assert bases.lock_active("college-a") is True

    started = time.monotonic()
    executor.stop("college-a")
    wait_until(lambda: executor.status("college-a")["status"] == "NOT_SOLVING")

    assert time.monotonic() - started < 2  # arrêt immédiat, pas de relecture périodique
    assert marker.exists()  # meilleure solution écrite
    job = bases.job("college-a")
    assert (job["status"], job["outcome"]) == ("idle", "stopped")
    assert bases.lock_active("college-a") is False


def test_a_finished_calculation_is_done_and_rotates_the_write_token(bases, make_executor):
    executor = make_executor()
    db = bases.session("college-a")
    try:
        from backend.app.core.exclusive_mode import get_write_token
        token = get_write_token(db)
    finally:
        db.close()
    submit(bases, executor, "college-a", duration=0.1)
    wait_until(lambda: bases.job("college-a")["status"] == "idle")
    assert bases.job("college-a")["outcome"] == "done"
    db = bases.session("college-a")
    try:
        assert get_write_token(db) != token
    finally:
        db.close()


def test_nothing_is_written_in_base_while_calculating(bases, make_executor):
    """La progression vit dans la mémoire de l'exécuteur : entre la prise en charge et la fin du
    calcul, aucune écriture (le calcul factice n'a pas de résultat à écrire)."""
    executor = make_executor()
    submit(bases, executor, "college-a")
    wait_until(lambda: executor.status("college-a")["progress"] is not None)
    writes_while_running = len(bases.writes("college-a"))
    for _ in range(20):
        executor.status("college-a")
        time.sleep(0.02)
    assert len(bases.writes("college-a")) == writes_while_running
    assert executor.status("college-a")["progress"] == {"hard_score": 0, "medium_score": -1, "soft_score": -5}


def test_a_request_and_its_calculation_cost_only_one_write_more_than_before(bases, make_executor):
    """Demande (nouvelle), prise en charge (était `enter_exclusive_mode`), fin (inchangée) : trois
    écritures sur la ligne du verrou, plus la création de la ligne à la toute première demande."""
    db = bases.session("college-a")
    try:
        from backend.app.core.exclusive_mode import get_write_token
        get_write_token(db)  # la ligne existe déjà, comme sur toute base en service
    finally:
        db.close()
    executor = make_executor()
    before = len(bases.writes("college-a"))
    submit(bases, executor, "college-a", duration=0.1)
    wait_until(lambda: bases.job("college-a")["status"] == "idle")
    assert len(bases.writes("college-a")) - before == 3


def test_a_queued_request_survives_a_restart(bases, make_executor):
    first = make_executor(max_concurrent=1)
    submit(bases, first, "college-a")
    submit(bases, first, "college-b")
    wait_until(lambda: first.status("college-a")["status"] == "SOLVING")
    first.shutdown(timeout=10)
    assert bases.job("college-b")["status"] == "queued"

    second = make_executor(max_concurrent=1)
    wait_until(lambda: second.status("college-b")["status"] == "SOLVING")


def test_a_calculation_killed_with_its_executor_is_interrupted_at_the_next_start(bases, make_executor):
    bases.request("college-a")
    db = bases.session("college-a")
    try:
        claim_job(db)  # un exécuteur l'avait prise en charge, puis est mort
    finally:
        db.close()
    make_executor()
    job = bases.job("college-a")
    assert (job["status"], job["outcome"]) == ("idle", "interrupted")
    assert bases.lock_active("college-a") is False


def test_a_calculation_in_error_releases_the_lock(bases, make_executor):
    executor = make_executor()
    submit(bases, executor, "college-a", script="raise")
    wait_until(lambda: bases.job("college-a")["status"] == "idle")
    assert bases.job("college-a")["outcome"] == "failed"
    assert bases.lock_active("college-a") is False
    assert executor.status("college-a")["status"] == "NOT_SOLVING"

    submit(bases, executor, "college-b", script="fail_build")
    wait_until(lambda: bases.job("college-b")["status"] == "idle")
    assert bases.job("college-b")["outcome"] == "failed"
    assert bases.lock_active("college-b") is False


def test_a_pipeline_shows_its_steps(bases, make_executor):
    executor = make_executor()
    submit(bases, executor, "college-a", total_steps=2, duration=0.2)
    wait_until(lambda: executor.status("college-a")["pipeline_step"] == 2)
    assert executor.status("college-a")["pipeline_total_steps"] == 2


def test_only_one_executor_per_instance(bases, make_executor, tmp_path):
    from backend.app.modules.timetable_solver.models.executor import ExecutorAlreadyRunningError
    make_executor()
    with pytest.raises(ExecutorAlreadyRunningError):
        make_executor()


def test_in_web_refuses_a_second_web_worker(monkeypatch, tmp_path):
    """`server_executor: in_web` : un deuxième worker web de la même instance ne trouve pas le
    verrou libre et refuse de démarrer, avec un message qui dit quoi faire."""
    from backend.app.modules.timetable_solver.models import executor as executor_module
    from backend.app.modules.timetable_solver.models.solver_orchestration import SolverConfigurationError
    monkeypatch.setenv("SKOLASTIX_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(executor_module, "_local", None)
    held = FileLock(tmp_path / executor_module.LOCK_FILE)
    assert held.acquire()
    try:
        with pytest.raises(SolverConfigurationError, match="--workers 1"):
            executor_module.start_local_executor(lock_timeout=0.2)
    finally:
        held.release()


def test_shutdown_keeps_queued_requests_and_starts_nothing_more(bases, make_executor):
    executor = make_executor(max_concurrent=1)
    submit(bases, executor, "college-a")
    submit(bases, executor, "college-b")
    wait_until(lambda: executor.status("college-a")["status"] == "SOLVING")
    assert executor.shutdown(timeout=10) is True
    time.sleep(0.2)
    assert bases.job("college-a")["outcome"] == "stopped"
    assert bases.job("college-b")["status"] == "queued"
    assert bases.lock_active("college-b") is False


def test_file_lock_is_exclusive_between_holders(tmp_path):
    first, second = FileLock(tmp_path / "x.lock"), FileLock(tmp_path / "x.lock")
    assert first.acquire()
    assert second.acquire(timeout=0.1) is False
    first.release()
    assert second.acquire()
    second.release()


def test_concurrent_requests_from_two_threads_start_a_single_calculation(bases, make_executor):
    """Deux clics simultanés (deux workers, ou deux onglets) : une seule demande passe."""
    results = []
    barrier = threading.Barrier(2)

    def _click():
        barrier.wait()
        results.append(bases.request("college-a"))

    threads = [threading.Thread(target=_click) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == [False, True]


# --- Un processus par calcul (server_calculations: process) — cases B et D ----------------------

@pytest.fixture
def make_process_executor(tmp_path, bases):
    """Exécuteur dont les calculs tournent dans des processus de calcul : sa fabrique de sessions
    doit passer à ces processus (executor_test_service.session_factory)."""
    from backend.app.modules.timetable_solver.models.executor import SolveExecutor
    from backend.app.modules.timetable_solver.models.solver_orchestration import SolverState
    from backend.app.modules.timetable_solver.tests.executor_test_service import session_factory

    created = []

    def _make(max_concurrent=2):
        executor = SolveExecutor(session_for=session_factory(tmp_path), list_slugs=bases.slugs,
                                 max_concurrent=max_concurrent, calculations="process",
                                 lock_path=tmp_path / "executor.lock")
        created.append(executor)
        executor.start()
        return executor

    yield _make
    for executor in created:
        if executor.started:
            executor.shutdown(timeout=20)
    for slug in bases.slugs():
        SolverState.dequeue(slug)
        SolverState.set_not_solving(slug)
    SolverState._dispatch_paused = False


def test_process_calculations_run_outside_the_executor(bases, make_process_executor, tmp_path):
    import os
    executor = make_process_executor()
    marker = tmp_path / "written"
    submit(bases, executor, "college-a", marker=str(marker), duration=0.2)
    wait_until(lambda: bases.job("college-a")["status"] == "idle", timeout=60)
    assert bases.job("college-a")["outcome"] == "done"
    pids = {int(line) for line in marker.read_text().split()}
    assert pids and os.getpid() not in pids


def test_a_crashing_calculation_takes_only_itself_down(bases, make_process_executor):
    executor = make_process_executor(max_concurrent=2)
    submit(bases, executor, "college-a")
    wait_until(lambda: executor.status("college-a")["progress"] is not None, timeout=60)

    submit(bases, executor, "college-b", script="crash")
    wait_until(lambda: bases.job("college-b")["status"] == "idle", timeout=60)
    assert bases.job("college-b")["outcome"] == "failed"
    assert bases.lock_active("college-b") is False
    assert executor.status("college-a")["status"] == "SOLVING"  # l'autre calcul continue

    submit(bases, executor, "college-b", duration=0.1)  # la place est de nouveau disponible
    wait_until(lambda: bases.job("college-b")["outcome"] == "done", timeout=60)


def test_a_killed_calculation_process_releases_its_lock(bases, make_process_executor):
    import os
    import signal
    executor = make_process_executor(max_concurrent=2)
    submit(bases, executor, "college-a")
    submit(bases, executor, "college-b")
    wait_until(lambda: all(executor.status(s)["progress"] is not None for s in ("college-a", "college-b")), timeout=60)

    os.kill(executor._running["college-a"].process.pid, signal.SIGKILL)

    wait_until(lambda: bases.job("college-a")["status"] == "idle", timeout=30)
    assert bases.job("college-a")["outcome"] == "failed"
    assert bases.lock_active("college-a") is False
    assert executor.status("college-a")["status"] == "NOT_SOLVING"
    assert executor.status("college-b")["status"] == "SOLVING"


def test_stopping_a_process_calculation_goes_through_its_pipe(bases, make_process_executor, tmp_path):
    executor = make_process_executor()
    marker = tmp_path / "written"
    submit(bases, executor, "college-a", marker=str(marker))
    wait_until(lambda: executor.status("college-a")["progress"] is not None, timeout=60)

    started = time.monotonic()
    executor.stop("college-a")
    wait_until(lambda: bases.job("college-a")["status"] == "idle", timeout=30)
    assert time.monotonic() - started < 3
    assert bases.job("college-a")["outcome"] == "stopped"
    assert marker.exists()


def test_a_stop_during_preparation_is_not_lost(bases, make_process_executor):
    """« Arrêter » cliqué avant que le moteur ait rendu sa poignée (processus encore en train de
    démarrer) : transmis au processus, appliqué dès que la poignée existe."""
    executor = make_process_executor()
    submit(bases, executor, "college-a")
    executor.stop("college-a")
    wait_until(lambda: bases.job("college-a")["status"] == "idle", timeout=60)
    assert bases.job("college-a")["outcome"] == "stopped"


def test_process_calculations_report_like_threads(bases, make_process_executor):
    executor = make_process_executor()
    submit(bases, executor, "college-a", total_steps=2, duration=0.3)
    wait_until(lambda: executor.status("college-a")["pipeline_step"] == 2, timeout=60)
    snapshot = executor.status("college-a")
    assert snapshot["pipeline_total_steps"] == 2
    assert snapshot["kind"] == "TEST_SCRIPTED"


def test_shutdown_stops_every_process_calculation_cleanly(bases, make_process_executor, tmp_path):
    executor = make_process_executor(max_concurrent=2)
    markers = {slug: tmp_path / f"{slug}.written" for slug in ("college-a", "college-b")}
    for slug, marker in markers.items():
        submit(bases, executor, slug, marker=str(marker))
    wait_until(lambda: all(executor.status(s)["progress"] is not None for s in markers), timeout=60)
    processes = [slot.process for slot in executor._running.values()]

    assert executor.shutdown(timeout=20) is True

    for slug, marker in markers.items():
        assert bases.job(slug)["outcome"] == "stopped"
        assert marker.exists()
    for process in processes:
        process.join(10)
        assert not process.is_alive()


def test_a_calculation_process_is_replaced_after_its_quota(bases, make_process_executor, tmp_path, monkeypatch):
    """Chaque processus de calcul est remplacé après RECYCLE_AFTER calculs (mémoire bornée) ; entre
    deux, il est gardé (pas de redémarrage de Python ni de JVM à chaque calcul)."""
    from backend.app.modules.timetable_solver.models import executor_processes
    monkeypatch.setattr(executor_processes, "RECYCLE_AFTER", 2)
    executor = make_process_executor(max_concurrent=1)
    marker = tmp_path / "written"
    for _ in range(3):
        submit(bases, executor, "college-a", marker=str(marker), duration=0.05)
        wait_until(lambda: bases.job("college-a")["status"] == "idle", timeout=60)
    first, second, third = (int(line) for line in marker.read_text().split())
    assert first == second != third


def test_a_request_arriving_while_the_previous_calculation_winds_up_is_not_lost(bases, make_executor, tmp_path):
    """La fin d'un calcul repasse la base au repos AVANT que l'exécuteur ne libère sa place : une
    demande arrivée dans cet intervalle trouve la base « encore en cours » côté exécuteur. Elle est
    rattrapée à la libération de la place, au lieu d'attendre le prochain démarrage."""
    executor = make_executor()
    marker = tmp_path / "written"
    submit(bases, executor, "college-a", duration=0.05, marker=str(marker))
    wait_until(lambda: bases.job("college-a")["status"] == "idle" and "college-a" not in executor._running)
    with executor._lock:  # la place n'est pas encore libérée
        executor._running["college-a"] = object()
    submit(bases, executor, "college-a", duration=0.05, marker=str(marker))
    assert bases.job("college-a")["status"] == "queued"
    assert executor.status("college-a")["status"] == "NOT_SOLVING"  # pas encore vue
    executor._finished("college-a")
    wait_until(lambda: len(marker.read_text().split()) == 2)  # le second calcul a bien eu lieu
    wait_until(lambda: bases.job("college-a")["status"] == "idle")
