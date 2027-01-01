"""
Canal local entre le site et l'exécuteur des calculs, en `server_executor: separate` — voir
architecture.md §9.J.

L'exécuteur écoute sur un canal de `multiprocessing.connection` (bibliothèque standard) : un socket
Unix sous Linux, un tube nommé sous Windows. Son adresse et une clé tirée au hasard à chaque
démarrage sont écrites dans `<run>/solver_executor.json`, lisible du seul compte du service. Un client
sans la clé est refusé à la connexion (authentification HMAC de la bibliothèque).

Les messages sont du JSON (`send_bytes`/`recv_bytes`), jamais des objets Python sérialisés par
pickle : même un client local qui aurait la clé ne peut rien faire exécuter à l'exécuteur. Une
connexion par message ; les messages sont rares et légers (un `/status` toutes les 3 s par onglet
ouvert sur un calcul), et ne font que lire la mémoire de l'exécuteur.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import sys
import threading
import time
from multiprocessing import AuthenticationError  # la même classe que multiprocessing.connection.AuthenticationError
from multiprocessing.connection import Client, Listener
from pathlib import Path
from typing import Optional

from backend.app.core.db_registry import SLUG_PATTERN
from backend.app.core.runtime_files import runtime_directory

logger = logging.getLogger(__name__)

CHANNEL_FILE = "solver_executor.json"
SOCKET_FILE = "solver_executor.sock"
MAX_MESSAGE_BYTES = 64 * 1024
REPLY_TIMEOUT_SECONDS = 2.0
OPERATIONS = ("ping", "status", "wake", "stop", "active_jobs")


class ExecutorUnavailableError(RuntimeError):
    """L'exécuteur des calculs ne répond pas (`server_executor: separate`)."""


def _channel_file() -> Path:
    return runtime_directory() / CHANNEL_FILE


def _write_private(path: Path, content: str) -> None:
    """Écriture atomique, lisible du seul propriétaire (la clé du canal y est)."""
    temporary = path.with_name(path.name + ".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(content)
    os.replace(temporary, path)


class ChannelServer:
    """Côté exécuteur : accepte les connexions et répond aux messages du site."""

    def __init__(self, executor):
        self._executor = executor
        self._listener: Optional[Listener] = None
        self._address = None
        self._family = None
        self._authkey = b""
        self._closing = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        directory = runtime_directory()
        self._authkey = secrets.token_bytes(32)
        if sys.platform == "win32":
            digest = hashlib.sha256(str(directory).encode()).hexdigest()[:16]
            self._family, self._address = "AF_PIPE", rf"\\.\pipe\skolastix-solver-{digest}-{os.getpid()}"
        else:
            socket_path = directory / SOCKET_FILE
            # L'exécuteur tient le verrou de l'instance : un socket restant est celui d'un exécuteur mort.
            socket_path.unlink(missing_ok=True)
            self._family, self._address = "AF_UNIX", str(socket_path)
        self._listener = Listener(self._address, family=self._family, authkey=self._authkey)
        if self._family == "AF_UNIX":
            os.chmod(self._address, 0o600)
        _write_private(_channel_file(), json.dumps({
            "family": self._family, "address": self._address, "authkey": self._authkey.hex(), "pid": os.getpid(),
        }))
        self._thread = threading.Thread(target=self._serve, name="solver-channel", daemon=True)
        self._thread.start()
        logger.info("Canal de l'exécuteur des calculs ouvert (%s).", self._address)

    def stop(self) -> None:
        if self._listener is None:
            return
        self._closing.set()
        # accept() est bloquant : une connexion de courtoisie le réveille pour qu'il voie la fermeture.
        try:
            connection = Client(self._address, family=self._family, authkey=self._authkey)
            connection.send_bytes(b'{"op": "ping"}')
            connection.close()
        except OSError:
            pass
        if self._thread is not None:
            self._thread.join(5)
        self._listener.close()
        self._listener = None
        try:
            channel = _channel_file()
            if json.loads(channel.read_text(encoding="utf-8")).get("pid") == os.getpid():
                channel.unlink()
        except (OSError, ValueError):
            pass
        if self._family == "AF_UNIX":
            Path(self._address).unlink(missing_ok=True)

    def _serve(self) -> None:
        listener = self._listener
        # Fil lancé par start(), une fois le Listener créé ; stop() marque la fermeture avant de le
        # fermer puis de l'effacer, et la boucle s'arrête dès qu'elle la voit.
        assert listener is not None
        while not self._closing.is_set():
            try:
                connection = listener.accept()
            except (AuthenticationError, EOFError, OSError) as error:
                if self._closing.is_set():
                    return
                logger.warning("Connexion refusée sur le canal de l'exécuteur : %s", error)
                continue
            if self._closing.is_set():
                connection.close()
                return
            threading.Thread(target=self._handle, args=(connection,), daemon=True).start()

    def _handle(self, connection) -> None:
        try:
            if not connection.poll(REPLY_TIMEOUT_SECONDS):
                return
            try:
                reply = {"ok": True, "result": self.answer(connection.recv_bytes(MAX_MESSAGE_BYTES))}
            except (ValueError, KeyError, TypeError) as error:
                reply = {"ok": False, "error": f"message refusé : {error}"}
            except Exception as error:  # noqa: BLE001 - l'erreur va au client, l'exécuteur continue
                logger.exception("Message du canal en erreur.")
                reply = {"ok": False, "error": str(error)}
            connection.send_bytes(json.dumps(reply, default=str).encode("utf-8"))
        except (EOFError, OSError):
            pass
        finally:
            connection.close()

    def answer(self, raw: bytes):
        message = json.loads(raw.decode("utf-8"))
        if not isinstance(message, dict) or message.get("op") not in OPERATIONS:
            raise ValueError("opération inconnue")
        operation = message["op"]
        if operation == "ping":
            return "pong"
        if operation == "active_jobs":
            return [list(job) for job in self._executor.active_jobs()]
        slug = message.get("slug")
        if not isinstance(slug, str) or not SLUG_PATTERN.match(slug):
            raise ValueError("nom de base invalide")
        if operation == "status":
            return self._executor.status(slug)
        if operation == "wake":
            self._executor.wake(slug)
            return None
        return self._executor.stop(slug)


_last_warning = 0.0


def _warn_unavailable(error) -> None:
    global _last_warning
    now = time.monotonic()
    if now - _last_warning > 60:
        _last_warning = now
        logger.error("Exécuteur des calculs injoignable (timetable_solver.server_executor « separate ») : %s. "
                     "Le service de calcul est-il démarré ? (python -m backend.app.modules.timetable_solver.executor)",
                     error)


def call(operation: str, slug: Optional[str] = None):
    """Envoie un message à l'exécuteur et rend sa réponse. ExecutorUnavailableError s'il ne
    répond pas (pas démarré, mort, ou muet plus de REPLY_TIMEOUT_SECONDS)."""
    try:
        channel = json.loads(_channel_file().read_text(encoding="utf-8"))
        connection = Client(channel["address"], family=channel["family"], authkey=bytes.fromhex(channel["authkey"]))
    except (OSError, ValueError, KeyError, EOFError, AuthenticationError) as error:
        raise ExecutorUnavailableError(str(error) or type(error).__name__) from error
    try:
        connection.send_bytes(json.dumps({"op": operation, "slug": slug}).encode("utf-8"))
        if not connection.poll(REPLY_TIMEOUT_SECONDS):
            raise ExecutorUnavailableError(f"pas de réponse en {REPLY_TIMEOUT_SECONDS:.0f} s")
        reply = json.loads(connection.recv_bytes(MAX_MESSAGE_BYTES).decode("utf-8"))
    except (OSError, EOFError, ValueError) as error:
        raise ExecutorUnavailableError(str(error) or type(error).__name__) from error
    finally:
        connection.close()
    if not reply.get("ok"):
        raise RuntimeError(reply.get("error", "erreur de l'exécuteur"))
    return reply.get("result")


_STATUS_FROM_BASE = {"queued": "QUEUED", "running": "SOLVING"}


def _status_from_base(slug: str, db, job: Optional[dict] = None) -> dict:
    """Ce que dit la base, sans progression : repli quand l'exécuteur ne répond pas, et état d'un
    calcul fait dans le navigateur (sa progression reste dans l'onglet qui calcule). `kind` sans
    son préfixe `client:`. `job` : la ligne déjà lue, pour ne pas la relire."""
    from backend.app.core.exclusive_mode import CLIENT_KIND_PREFIX, read_job
    if job is None:
        job = read_job(db) if db is not None else None
    status = _STATUS_FROM_BASE.get(job["status"], "NOT_SOLVING") if job else "NOT_SOLVING"
    kind = job["kind"] if job and status != "NOT_SOLVING" else None
    if kind and kind.startswith(CLIENT_KIND_PREFIX):
        kind = kind[len(CLIENT_KIND_PREFIX):]
    return {
        "status": status, "progress": None, "elapsed_seconds": None, "time_limit_seconds": None,
        "queue_position": None, "queue_length": 0, "kind": kind,
        "pipeline_step": 1, "pipeline_total_steps": 1,
    }


class RemoteClient:
    """Le site parle à l'exécuteur à part (`server_executor: separate`), par le canal."""

    def status(self, slug: str, db=None) -> dict:
        try:
            return call("status", slug)
        except ExecutorUnavailableError as error:
            _warn_unavailable(error)
            return _status_from_base(slug, db)

    def wake(self, slug: str) -> None:
        # Exécuteur injoignable : la demande reste « en file » en base, il la prendra à son démarrage.
        try:
            call("wake", slug)
        except ExecutorUnavailableError as error:
            _warn_unavailable(error)

    def stop(self, slug: str, db=None) -> bool:
        try:
            return call("stop", slug)
        except ExecutorUnavailableError as error:
            _warn_unavailable(error)
            # Une demande encore en file s'annule sans lui, en base. Un calcul en cours, non : sa
            # poignée d'arrêt vit dans l'exécuteur. Jamais de faux « annulée ».
            if db is not None:
                from backend.app.core.exclusive_mode import cancel_queued_job
                if cancel_queued_job(db):
                    return True
            raise

    def active_jobs(self) -> list:
        return [tuple(job) for job in call("active_jobs")]
