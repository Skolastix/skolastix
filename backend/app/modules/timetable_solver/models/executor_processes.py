"""
Un processus par place de calcul (`timetable_solver.server_calculations: process`) — voir
architecture.md §9.J.

L'exécuteur garde la file, la prise en charge (verrou posé en base) et l'état en mémoire
(`SolverState`) ; chaque calcul tourne dans un processus de calcul, pour qu'un plantage du moteur
(code natif Rust, JVM) n'emporte que lui.

- Processus démarrés par `spawn` partout (jamais `fork`, mêmes raisons que le pool d'impression,
  architecture.md §22.J), à la première demande, puis gardés : un calcul suivant ne repaie ni le
  démarrage de Python ni, pour Timefold, celui de la JVM. Chacun est remplacé après
  RECYCLE_AFTER calculs, pour borner la mémoire qui grossit.
- Pas de `ProcessPoolExecutor` : quand l'un de ses processus meurt, il déclare tout le pool cassé et
  fait échouer tous les calculs en cours — exactement ce que ce mode doit éviter. Chaque place a son
  processus (`multiprocessing.Process`) et deux tubes PRIVÉS : ordres (exécuteur → calcul : lancer,
  arrêter, quitter) et événements (calcul → exécuteur : phase, score, fin). Aucun autre programme ne
  peut s'y connecter, contrairement au canal du site (executor_channel.py).
- Arrêt : l'ordre `stop` part aussitôt par le tube, un thread du processus appelle
  `terminate_early()`. Plantage : le tube se ferme, l'exécuteur le voit aussitôt, lève le verrou de
  la base (sans nouveau jeton), note `failed`, remplace le processus ; les autres calculs continuent.
"""
from __future__ import annotations

import logging
import multiprocessing
import os
import queue
import signal
import threading
import time
from typing import Optional

from backend.app.core.exclusive_mode import clear_exclusive_mode
from backend.app.modules.timetable_solver.models.solver_orchestration import SolverState

logger = logging.getLogger(__name__)

RECYCLE_AFTER = 20
PROGRESS_INTERVAL_SECONDS = 1.0


class _ProcessHandle:
    """Ce que `SolverState` garde comme poignée d'arrêt d'un calcul en processus : `terminate_early`
    transmet l'arrêt par le tube. Enregistrée dès la prise en charge, pour qu'un « Arrêter » cliqué
    pendant la préparation du calcul ne se perde pas."""

    def __init__(self, slot: "_Slot"):
        self._slot = slot

    def terminate_early(self):
        self._slot.send({"type": "stop"})


class _Slot:
    """Une place de calcul et son processus."""

    def __init__(self, owner: "CalculationSlots", index: int):
        self._owner = owner
        self.index = index
        context = multiprocessing.get_context("spawn")
        command_reader, self._commands = context.Pipe(duplex=False)
        self._events, event_writer = context.Pipe(duplex=False)
        self.process = context.Process(
            target=calculation_process_main, args=(command_reader, event_writer, owner.session_for),
            name=f"skolastix-calcul-{index}", daemon=True,
        )
        self.process.start()
        command_reader.close()
        event_writer.close()
        self._send_lock = threading.Lock()
        self.busy_slug: Optional[str] = None
        self.jobs_done = 0
        self.alive = True
        self._monitor = threading.Thread(target=self._watch, name=f"skolastix-calcul-{index}-suivi", daemon=True)
        self._monitor.start()

    def send(self, message: dict) -> None:
        with self._send_lock:
            try:
                self._commands.send(message)
            except (OSError, ValueError):
                pass  # processus déjà mort : le suivi s'en occupe

    def run(self, slug: str, job: dict) -> None:
        self.busy_slug = slug
        state = SolverState._for(slug)
        with state.lock:
            state.active_solver = _ProcessHandle(self)
        self.send({"type": "run", "slug": slug, "job": job})

    def _watch(self) -> None:
        while True:
            try:
                event = self._events.recv()
            except (EOFError, OSError):
                break
            kind = event.get("type")
            slug = event.get("slug")
            if kind == "solving":
                SolverState.set_solving(slug, _ProcessHandle(self), time_limit_seconds=event.get("limit"),
                                        kind=event["kind"], pipeline_step=event["step"],
                                        pipeline_total_steps=event["total"], stop_rule=event.get("stop_rule"))
            elif kind == "progress":
                SolverState.set_progress(slug, *event["scores"])
            elif kind == "metrics":
                SolverState.set_metrics(slug, event["metrics"])
            elif kind == "failed":
                SolverState.mark_failed(slug)
            elif kind == "finished":
                if event.get("release_lock"):
                    self._release_lock(slug)
                self.busy_slug = None
                self.jobs_done += 1
                SolverState.set_not_solving(slug)
                self._owner.finished(self, slug)
        self._died()

    def _release_lock(self, slug: str) -> None:
        try:
            db = self._owner.session_for(slug)
            try:
                clear_exclusive_mode(db, outcome="failed")
            finally:
                db.close()
        except Exception:
            logger.exception("Verrou de « %s » impossible à lever.", slug)

    def _died(self) -> None:
        self.alive = False
        slug, self.busy_slug = self.busy_slug, None
        if slug is None:
            self._owner.retired(self)
            return
        self.process.join(5)
        logger.error("Processus de calcul de « %s » mort en cours de calcul (code %s) : verrou levé, calcul en échec.",
                     slug, self.process.exitcode)
        self._release_lock(slug)
        SolverState.set_not_solving(slug)
        self._owner.retired(self)
        self._owner.finished(self, slug)

    def retire(self, wait: float = 5.0) -> None:
        self.send({"type": "exit"})
        self.process.join(wait)
        if self.process.is_alive():
            self.process.terminate()
            self.process.join(2)


class CalculationSlots:
    """Les processus de calcul d'un exécuteur."""

    def __init__(self, executor):
        self._executor = executor
        self.session_for = executor._session_for
        self._lock = threading.Lock()
        self._slots: list[_Slot] = []
        self._next_index = 0

    def launch(self, slug: str, job: dict) -> _Slot:
        with self._lock:
            slot = next((s for s in self._slots if s.alive and s.busy_slug is None), None)
            if slot is None:
                self._next_index += 1
                slot = _Slot(self, self._next_index)
                self._slots.append(slot)
        slot.run(slug, job)
        return slot

    def finished(self, slot: _Slot, slug: str) -> None:
        if slot.alive and slot.jobs_done >= RECYCLE_AFTER:
            with self._lock:
                if slot in self._slots:
                    self._slots.remove(slot)
            threading.Thread(target=slot.retire, daemon=True).start()
        self._executor._finished(slug)

    def retired(self, slot: _Slot) -> None:
        with self._lock:
            if slot in self._slots:
                self._slots.remove(slot)

    def shutdown(self) -> None:
        with self._lock:
            slots, self._slots = list(self._slots), []
        for slot in slots:
            slot.retire()

    def pids(self) -> list:
        with self._lock:
            return [slot.process.pid for slot in self._slots if slot.alive]


# ---------------------------------------------------------------------------------------------
# Côté processus de calcul
# ---------------------------------------------------------------------------------------------

class _Relay:
    """Tient, dans le processus de calcul, le rôle de `SolverState` pour `_run_job_phases` : renvoie
    phase et score à l'exécuteur par le tube, et reçoit l'ordre d'arrêt."""

    def __init__(self, events):
        self._events = events
        self._lock = threading.Lock()
        self._handle = None
        self._stop = False
        self._last_progress = 0.0

    def reset(self) -> None:
        with self._lock:
            self._handle, self._stop, self._last_progress = None, False, 0.0

    def _send(self, message: dict) -> None:
        with self._lock:
            self._events.send(message)

    def stop(self) -> None:
        with self._lock:
            self._stop = True
            handle = self._handle
        if handle is not None:
            try:
                handle.terminate_early()
            except Exception:  # noqa: BLE001 — arrêt au mieux : le calcul a pu finir entre-temps, l'exécuteur continue
                pass

    def set_solving(self, slug, solver, time_limit_seconds=None, kind=None, pipeline_step=1, pipeline_total_steps=None,
                    stop_rule=None):
        with self._lock:
            self._handle = solver
            stop = self._stop
        if stop:
            try:
                solver.terminate_early()
            except Exception:  # noqa: BLE001 — arrêt au mieux : le calcul a pu finir entre-temps, l'exécuteur continue
                pass
        self._send({"type": "solving", "slug": slug, "kind": kind, "step": pipeline_step,
                    "total": pipeline_total_steps or 1, "limit": time_limit_seconds, "stop_rule": stop_rule})

    def set_progress(self, slug, *scores) -> None:
        now = time.monotonic()
        if self._last_progress and now - self._last_progress < PROGRESS_INTERVAL_SECONDS:
            return
        self._last_progress = now
        self._send({"type": "progress", "slug": slug, "scores": list(scores)})

    def set_metrics(self, slug, metrics) -> None:
        # Déjà espacées par le moteur (au plus toutes les 2 s) : relayées telles quelles.
        self._send({"type": "metrics", "slug": slug, "metrics": metrics})

    def mark_failed(self, slug) -> None:
        self._send({"type": "failed", "slug": slug})

    def is_stop_requested(self, slug) -> bool:
        with self._lock:
            return self._stop

    def set_not_solving(self, slug) -> None:
        with self._lock:
            self._handle = None


def calculation_process_main(commands, events, session_for) -> None:
    """Boucle d'un processus de calcul : attend un calcul, l'exécute, recommence."""
    # Ctrl+C dans un terminal, ou SIGTERM envoyé à tout le groupe : c'est l'exécuteur qui arrête ses
    # calculs proprement (meilleure solution enregistrée), jamais le signal.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    import backend.app.core.models  # noqa: F401  (modèles de tous les modules chargés)
    from backend.app.modules.timetable_solver.models.executor import run_claimed_job

    relay = _Relay(events)
    jobs: "queue.Queue" = queue.Queue()

    def _listen():
        while True:
            try:
                message = commands.recv()
            except (EOFError, OSError):
                # L'exécuteur est mort sans prévenir (un arrêt normal envoie « exit » d'abord). Le
                # nouvel exécuteur marquera ce calcul interrompu et lèvera son verrou : continuer
                # puis écrire des résultats dans une base redevenue modifiable serait pire que tout
                # perdre. Sortie immédiate, sans rien écrire.
                os._exit(3)
            if message["type"] == "stop":
                relay.stop()
            elif message["type"] == "run":
                jobs.put(message)
            elif message["type"] == "exit":
                jobs.put(None)
                return

    threading.Thread(target=_listen, name="ordres", daemon=True).start()
    while True:
        message = jobs.get()
        if message is None:
            return
        slug, job = message["slug"], message["job"]
        relay.reset()
        release_lock = False
        try:
            db = session_for(slug)
        except Exception:
            # Sans session, le calcul n'a pas pu lever lui-même le verrou posé à la prise en charge.
            logging.getLogger(__name__).exception("Base « %s » injoignable depuis le processus de calcul.", slug)
            release_lock = True
        else:
            try:
                run_claimed_job(db, slug, job, state=relay)
            except Exception:
                logging.getLogger(__name__).exception("Calcul de « %s » en erreur.", slug)
        relay._send({"type": "finished", "slug": slug, "release_lock": release_lock})
