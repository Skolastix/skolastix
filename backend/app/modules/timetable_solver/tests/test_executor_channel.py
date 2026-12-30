"""
Exécuteur à part (`server_executor: separate`) et son canal local (executor_channel.py) — voir
architecture.md §9.J.

L'exécuteur tourne dans un AUTRE processus (`spawn`), sur des bases SQLite de test ; ce processus-ci
joue le site, qui ne lui parle que par le canal. Le dossier des fichiers de fonctionnement (verrou,
adresse du canal) est propre à chaque test.
"""
import json
import multiprocessing
import os
import signal
import time
from multiprocessing.connection import Client

import pytest
from sqlalchemy import create_engine

from backend.app.core.exclusive_mode import claim_job, exclusive_mode_state, read_job, request_job
from backend.app.modules.timetable_solver.tests import executor_test_service as service

pytestmark = pytest.mark.requires_modules("timetable_solver")

SLUGS = ["college-a", "college-b"]


def wait_until(predicate, timeout=20.0, message="condition jamais atteinte"):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError(message)


@pytest.fixture
def instance(tmp_path, monkeypatch):
    """Bases de test et dossier de fonctionnement propres au test (hérité par les processus)."""
    bases = tmp_path / "bases"
    bases.mkdir()
    for slug in SLUGS:
        engine = create_engine(f"sqlite:///{bases / (slug + '.db')}")
        exclusive_mode_state.create(engine)
        engine.dispose()
    run = tmp_path / "run"
    run.mkdir()
    monkeypatch.setenv("SKOLASTIX_RUNTIME_DIR", str(run))
    return bases


class ExecutorProcess:
    def __init__(self, bases, max_concurrent=1, calculations="thread"):
        context = multiprocessing.get_context("spawn")
        self.ready, self.stop_event = context.Event(), context.Event()
        self.process = context.Process(target=service.serve, args=(
            str(bases), SLUGS, max_concurrent, calculations, self.ready, self.stop_event))
        # Pas `daemon` : comme le vrai exécuteur, il doit pouvoir démarrer ses processus de calcul.
        self.process.start()
        assert self.ready.wait(60), "l'exécuteur n'a pas démarré"

    def stop(self):
        self.stop_event.set()
        self.process.join(30)

    def kill(self):
        os.kill(self.process.pid, signal.SIGKILL)
        self.process.join(10)


@pytest.fixture
def executors():
    started = []

    def _start(bases, **kwargs):
        started.append(ExecutorProcess(bases, **kwargs))
        return started[-1]

    yield _start
    for executor in started:
        if executor.process.is_alive():
            executor.stop()
        if executor.process.is_alive():
            executor.kill()


def job(bases, slug):
    db = service.open_session(str(bases), slug)
    try:
        return read_job(db)
    finally:
        db.close()


def submit(bases, slug, **params):
    assert service.request_and_wake(str(bases), slug, params) is True


def remote():
    from backend.app.modules.timetable_solver.models.executor_channel import RemoteClient
    return RemoteClient()


def test_status_and_stop_reach_the_executor_in_another_process(instance, executors):
    executors(instance)
    submit(instance, "college-a")
    wait_until(lambda: remote().status("college-a")["status"] == "SOLVING")
    wait_until(lambda: remote().status("college-a")["progress"] is not None)
    assert remote().active_jobs() == [("college-a", "SOLVING", "TEST_SCRIPTED")]

    remote().stop("college-a")
    wait_until(lambda: job(instance, "college-a")["status"] == "idle")
    assert job(instance, "college-a")["outcome"] == "stopped"
    assert remote().status("college-a")["status"] == "NOT_SOLVING"


def test_two_web_workers_share_one_queue_and_its_capacity(instance, executors):
    """Deux « workers web » (deux processus) demandent chacun un calcul : un seul exécuteur, une
    seule place — le second attend, et chaque worker voit le même état."""
    executors(instance, max_concurrent=1)
    context = multiprocessing.get_context("spawn")
    with context.Pool(2) as workers:
        results = [workers.apply_async(service.request_and_wake, (str(instance), slug, {})) for slug in SLUGS]
        assert [result.get(60) for result in results] == [True, True]
    wait_until(lambda: sorted(remote().status(s)["status"] for s in SLUGS) == ["QUEUED", "SOLVING"])
    queued = next(s for s in SLUGS if remote().status(s)["status"] == "QUEUED")
    assert remote().status(queued)["queue_position"] == 1


def test_a_client_without_the_key_is_refused(instance, executors):
    executors(instance)
    channel = json.loads((instance.parent / "run" / "solver_executor.json").read_text())
    with pytest.raises(Exception):
        Client(channel["address"], family=channel["family"], authkey=b"pas la bonne clef")
    assert remote().status("college-a")["status"] == "NOT_SOLVING"  # l'exécuteur sert toujours


def test_only_json_messages_are_accepted(instance, executors):
    import pickle
    executors(instance)
    channel = json.loads((instance.parent / "run" / "solver_executor.json").read_text())

    def _raw(payload: bytes) -> dict:
        connection = Client(channel["address"], family=channel["family"], authkey=bytes.fromhex(channel["authkey"]))
        try:
            connection.send_bytes(payload)
            return json.loads(connection.recv_bytes())
        finally:
            connection.close()

    assert _raw(pickle.dumps({"op": "status", "slug": "college-a"}))["ok"] is False
    assert _raw(b'{"op": "status", "slug": "../../etc"}')["ok"] is False
    assert _raw(b'{"op": "shutdown"}')["ok"] is False
    assert _raw(b'{"op": "ping"}') == {"ok": True, "result": "pong"}


def test_without_executor_the_site_answers_from_the_base_and_never_fakes_a_stop(instance):
    from backend.app.modules.timetable_solver.models.executor_channel import ExecutorUnavailableError
    db = service.open_session(str(instance), "college-a")
    try:
        request_job(db, "TEST_SCRIPTED", {"school_id": None})
        remote().wake("college-a")  # injoignable : la demande reste en file
        assert remote().status("college-a", db=db)["status"] == "QUEUED"
        assert remote().stop("college-a", db=db) is True  # en file : annulée en base
        assert read_job(db)["status"] == "idle"

        request_job(db, "TEST_SCRIPTED", {"school_id": None})
        claim_job(db)
        assert remote().status("college-a", db=db)["status"] == "SOLVING"
        with pytest.raises(ExecutorUnavailableError):
            remote().stop("college-a", db=db)  # en cours : impossible sans l'exécuteur
    finally:
        db.close()


def test_a_request_made_while_the_executor_is_down_runs_when_it_starts(instance, executors):
    db = service.open_session(str(instance), "college-a")
    try:
        request_job(db, "TEST_SCRIPTED", {"school_id": None})
    finally:
        db.close()
    executors(instance)
    wait_until(lambda: remote().status("college-a")["status"] == "SOLVING")


def test_a_killed_executor_is_replaced_and_its_calculation_marked_interrupted(instance, executors):
    first = executors(instance)
    submit(instance, "college-a")
    wait_until(lambda: remote().status("college-a")["status"] == "SOLVING")
    first.kill()
    with pytest.raises(Exception):
        remote().active_jobs()

    executors(instance)  # le système a libéré le verrou du mort
    wait_until(lambda: job(instance, "college-a")["status"] == "idle")
    assert job(instance, "college-a")["outcome"] == "interrupted"
    assert job(instance, "college-a")["exclusive_active"] is False


def test_stopping_the_executor_records_the_best_solution(instance, executors, tmp_path):
    executor = executors(instance)
    marker = tmp_path / "written"
    submit(instance, "college-a", marker=str(marker))
    wait_until(lambda: remote().status("college-a")["status"] == "SOLVING")
    executor.stop()
    assert executor.process.exitcode == 0
    assert marker.exists()
    assert job(instance, "college-a")["outcome"] == "stopped"


def test_the_service_refuses_to_run_while_the_executor_lives_in_the_site(monkeypatch):
    from backend.app.modules.timetable_solver.models.config import solver_config
    from backend.app.modules.timetable_solver.models.executor_service import main
    monkeypatch.setattr(solver_config, "server_executor", "in_web")
    assert main() == 2


def test_check_tells_whether_the_separate_executor_is_configured(monkeypatch, capsys):
    """`--check` (ExecCondition du service de calcul, nombre de workers de `skolastix serve`) : 0 avec
    `separate`, 1 avec `in_web` ; rien n'est démarré."""
    from backend.app.modules.timetable_solver.models.config import solver_config
    from backend.app.modules.timetable_solver.models.executor_service import main
    monkeypatch.setattr(solver_config, "server_executor", "separate")
    assert main(["--check"]) == 0
    monkeypatch.setattr(solver_config, "server_executor", "in_web")
    assert main(["--check"]) == 1
    assert "separate" in capsys.readouterr().out


def test_case_d_separate_executor_with_calculation_processes(instance, executors, tmp_path):
    """Case D : exécuteur à part ET un processus par calcul. Un plantage n'emporte que son calcul ;
    l'arrêt passe du site à l'exécuteur, puis de l'exécuteur au processus de calcul."""
    executors(instance, max_concurrent=2, calculations="process")
    marker = tmp_path / "written"
    submit(instance, "college-a", marker=str(marker))
    wait_until(lambda: remote().status("college-a")["progress"] is not None, timeout=60)

    submit(instance, "college-b", script="crash")
    wait_until(lambda: job(instance, "college-b")["status"] == "idle", timeout=60)
    assert job(instance, "college-b")["outcome"] == "failed"
    assert remote().status("college-a")["status"] == "SOLVING"

    remote().stop("college-a")
    wait_until(lambda: job(instance, "college-a")["status"] == "idle", timeout=30)
    assert job(instance, "college-a")["outcome"] == "stopped"
    assert marker.exists()


def _children(pid: int) -> list:
    children = []
    for entry in os.listdir("/proc"):
        if entry.isdigit():
            try:
                with open(f"/proc/{entry}/stat") as handle:
                    if int(handle.read().rsplit(")", 1)[1].split()[1]) == pid:
                        children.append(int(entry))
            except (OSError, IndexError, ValueError):
                pass
    return children


@pytest.mark.skipif(not os.path.isdir("/proc"), reason="liste des processus lue dans /proc")
def test_a_calculation_orphaned_by_a_killed_executor_stops_without_writing(instance, executors, tmp_path):
    """Exécuteur tué net (case D) : son processus de calcul sort aussitôt, sans écrire de résultat —
    le nouvel exécuteur marque le calcul interrompu et lève le verrou ; un orphelin qui écrirait
    ensuite dans une base redevenue modifiable serait pire que tout perdre."""
    first = executors(instance, calculations="process")
    marker = tmp_path / "written"
    submit(instance, "college-a", marker=str(marker))
    wait_until(lambda: remote().status("college-a")["progress"] is not None, timeout=60)
    calculation = [pid for pid in _children(first.process.pid) if pid != first.process.pid]
    assert calculation

    first.kill()

    def _gone():
        return all(not os.path.exists(f"/proc/{pid}") or open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[0] == "Z"
                   for pid in calculation)
    wait_until(_gone, timeout=15)
    assert not marker.exists()
    executors(instance)
    wait_until(lambda: job(instance, "college-a")["outcome"] == "interrupted")
