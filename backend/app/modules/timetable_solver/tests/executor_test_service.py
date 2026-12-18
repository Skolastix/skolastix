"""
Outils des tests de l'exécuteur à part et des processus de calcul : un exécuteur servi par le canal
local dans un AUTRE processus (démarré par `spawn`), sur des bases SQLite de test qui n'ont que la
table `exclusive_mode_state`. Tout ce qui passe à un autre processus est défini au niveau du module,
pour être importable par lui.
"""
import functools
import threading
from pathlib import Path

_engines = {}
_engines_lock = threading.Lock()


def open_session(directory: str, slug: str):
    """Session sur la base de test `slug` de `directory` — un moteur par processus et par base."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    key = (directory, slug)
    with _engines_lock:
        if key not in _engines:
            engine = create_engine(f"sqlite:///{Path(directory) / (slug + '.db')}", connect_args={"check_same_thread": False})
            _engines[key] = sessionmaker(bind=engine)
    return _engines[key]()


def session_factory(directory) -> functools.partial:
    """Fabrique de sessions transmissible à un processus de calcul (picklable)."""
    return functools.partial(open_session, str(directory))


def serve(directory: str, slugs: list, max_concurrent: int, calculations: str, ready, stop) -> None:
    """Cible d'un processus : exécuteur + canal sur les bases de test, jusqu'à `stop`."""
    from backend.app.modules.timetable_solver.models.executor import SolveExecutor
    from backend.app.modules.timetable_solver.models.executor_channel import ChannelServer
    executor = SolveExecutor(session_for=session_factory(directory), list_slugs=lambda: list(slugs),
                             max_concurrent=max_concurrent, calculations=calculations)
    executor.start(recover=True)
    channel = ChannelServer(executor)
    channel.start()
    ready.set()
    stop.wait()
    channel.stop()
    executor.shutdown(timeout=10)


def request_and_wake(directory: str, slug: str, params: dict) -> bool:
    """Cible d'un processus « worker web » : enregistre une demande puis réveille l'exécuteur."""
    from backend.app.core.exclusive_mode import request_job
    from backend.app.modules.timetable_solver.models.executor_channel import call
    db = open_session(directory, slug)
    try:
        accepted = request_job(db, "TEST_SCRIPTED", {"school_id": None, **params}, user="w")
    finally:
        db.close()
    if accepted:
        call("wake", slug)
    return accepted
