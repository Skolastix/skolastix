"""
Lancement idempotent (plan §3.3, point 6) : un seul serveur par session utilisateur.

Verrou = verrou SYSTÈME posé sur un fichier ouvert (`msvcrt.locking` / `fcntl.flock`), jamais la
simple présence d'un fichier : le système le libère de lui-même à la mort du process, même brutale
(plantage, fermeture de session) — aucun verrou orphelin à nettoyer au démarrage suivant.

Un second lancement (raccourci recliqué, déverrouillage de session, entrée Run + clic manuel)
trouve le verrou pris, lit `instance.json` (port/URL de l'instance active) et se contente d'ouvrir
le navigateur sur l'application déjà en cours — jamais un conflit de port dans les logs.
"""
import json
import os
import socket
import time
from pathlib import Path
from typing import Optional


class InstanceLock:
    def __init__(self, path: Path):
        self.path = path
        self._fh = None

    def try_acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        self._fh = fh
        return True

    def acquire(self, timeout: float = 0.0, interval: float = 0.25) -> bool:
        deadline = time.monotonic() + timeout
        while True:
            if self.try_acquire():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(interval)

    def release(self) -> None:
        if self._fh is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                self._fh.seek(0)
                try:
                    msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            else:
                import fcntl
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
        finally:
            self._fh.close()
            self._fh = None


def port_is_free(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if os.name == "nt":
            # Sous Windows, SO_REUSEADDR permettrait de « réussir » un bind par-dessus un socket
            # actif : SO_EXCLUSIVEADDRUSE répond exactement à « quelqu'un écoute-t-il déjà ? ».
            sock.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", -5), 1)
        else:
            # Sous Linux/macOS, SO_REUSEADDR n'autorise PAS à doubler un socket en écoute — il
            # ignore seulement les connexions TIME_WAIT d'une instance tout juste arrêtée, comme le
            # fait uvicorn lui-même. Sans lui, un redémarrage immédiat se croirait en conflit.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
        return True


def write_instance_info(path: Path, port: int, url: str, version: str) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"pid": os.getpid(), "port": port, "url": url, "version": version}), encoding="utf-8")
    os.replace(tmp, path)


def read_instance_info(path: Path) -> Optional[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def clear_instance_info(path: Path) -> None:
    try:
        info = read_instance_info(path)
        if info and info.get("pid") == os.getpid():
            path.unlink()
    except OSError:
        pass


def wait_for_pid_exit(pid: int, timeout: float) -> bool:
    """Attend la fin d'un process (le lanceur précédent, avant une bascule de version)."""
    deadline = time.monotonic() + timeout
    if os.name == "nt":
        import ctypes
        SYNCHRONIZE = 0x00100000
        handle = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, pid)
        if not handle:
            return True  # déjà terminé (ou inaccessible : rien à attendre)
        try:
            remaining_ms = max(0, int((deadline - time.monotonic()) * 1000))
            WAIT_OBJECT_0 = 0
            return ctypes.windll.kernel32.WaitForSingleObject(handle, remaining_ms) == WAIT_OBJECT_0
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            pass
        time.sleep(0.2)
    return False
