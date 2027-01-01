"""
Fichiers de fonctionnement d'une instance (verrous, adresse d'un canal local) et verrou de fichier
portable — voir architecture.md §9.J.

Le répertoire est `run/`, à côté du fichier de configuration de l'instance (`SKOLASTIX_CONFIG`,
sinon `instance.yaml` à la racine du dépôt) : un par instance, inscriptible par le compte du service
(la version de bureau garde son `instance.yaml` dans ses données utilisateur). La variable
`SKOLASTIX_RUNTIME_DIR` le remplace : la suite de tests s'en sert pour ne jamais toucher aux verrous
d'un serveur de développement qui tourne à côté.

Un verrou de fichier plutôt qu'un verrou en base : le système le libère tout seul quand le processus
qui le tient meurt, même tué sans préavis — ce qu'aucun verrou en base ne sait faire.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import BinaryIO, Optional

from backend.app.core.config import instance_config_path


def runtime_directory() -> Path:
    override = os.environ.get("SKOLASTIX_RUNTIME_DIR")
    if override:
        directory = Path(override)
    else:
        config_file = Path(instance_config_path())
        directory = config_file.expanduser().resolve().parent / "run"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


class FileLock:
    """Verrou exclusif sur un fichier, tenu tant que l'objet le garde ouvert.

    `fcntl.flock` sous Linux et macOS, `msvcrt.locking` sous Windows : un verrou consultatif entre
    processus, libéré par le système à la mort du processus. Pas réentrant : un même processus ne
    doit prendre un verrou donné qu'une fois (ce que garantissent ses appelants, qui gardent l'objet).
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self._handle: Optional[BinaryIO] = None

    @property
    def held(self) -> bool:
        return self._handle is not None

    def acquire(self, timeout: float = 0.0) -> bool:
        """Essaie de prendre le verrou, en réessayant jusqu'à `timeout` secondes. Vrai si pris."""
        if self._handle is not None:
            return True
        deadline = time.monotonic() + timeout
        while True:
            handle = open(self.path, "a+b")
            if _try_lock(handle):
                self._handle = handle
                return True
            handle.close()
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.1)

    def release(self) -> None:
        handle, self._handle = self._handle, None
        if handle is None:
            return
        try:
            _unlock(handle)
        finally:
            handle.close()


def _try_lock(handle) -> bool:
    if sys.platform == "win32":
        import msvcrt
        try:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
    import fcntl
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(handle) -> None:
    if sys.platform == "win32":
        import msvcrt
        try:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        return
    import fcntl
    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def lock_holder_alive(path: Path) -> bool:
    """Vrai si un autre processus tient le verrou `path`, faux sinon (sonde sans le garder)."""
    probe = FileLock(path)
    if probe.acquire(0):
        probe.release()
        return False
    return True
