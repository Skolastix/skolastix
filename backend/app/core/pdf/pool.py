"""
Pool d'impression : conversions HTML → PDF dans des processus séparés (voir architecture.md §22.J).

Ce que le pool apporte : plusieurs impressions EN MÊME TEMPS (une par processus), sans qu'aucun
thread du serveur ne soit bloqué pendant un rendu, et sans le verrou ni la garde du ramasse-miettes
du §22.H dans le processus du serveur. Ce qu'il n'apporte pas : une impression isolée n'est pas plus
rapide, ses pages restent dans un seul processus.

Le pool ne garde AUCUN état entre deux requêtes : il fonctionne tel quel avec plusieurs processus
uvicorn, chacun ayant le sien (contrairement à `SolverState`).

Choix de conception, chacun dicté par un mode de défaillance :

- **`spawn` partout, jamais `fork`.** Le processus du serveur contient des threads (uvicorn,
  résolutions) et parfois une JVM : en copier un par `fork` peut figer l'enfant sur un verrou pris
  par un thread qui n'existe pas chez lui. `spawn` démarre un interpréteur neuf ; c'est aussi la
  seule méthode sous Windows (version de bureau), donc un seul comportement à tester. Coût : environ
  0,3 s par processus, une fois à sa création.
- **Créé à la première impression**, pas au démarrage : une instance où personne n'imprime ne paie
  pas 100 à 200 Mo par processus.
- **File bornée** (`max_queue`) : au-delà, `PrintQueueFullError` (503) plutôt qu'une attente sans
  limite. Le délai (`timeout_seconds`) ne compte que la conversion elle-même : une place n'est
  demandée au pool qu'une fois un processus libre (sémaphore de la taille du pool).
- **Plantage d'un processus** : `ProcessPoolExecutor` passe alors en état « cassé » et toutes les
  conversions en cours échouent. Le pool est recréé pour les impressions suivantes, et chaque
  conversion touchée est relancée UNE fois, SEULE dans un processus neuf qui lui est réservé
  (`PrintEngineError` si elle échoue encore).
- **Délai dépassé** : impossible d'interrompre une tâche isolée dans un `ProcessPoolExecutor`. Les
  processus sont arrêtés et le pool recréé ; la conversion trop longue échoue
  (`PrintTimeoutError`), les autres conversions en cours sont relancées une fois, de la même façon.

Pourquoi l'essai de rattrapage est isolé : on ne sait pas QUELLE conversion a tué le processus,
`BrokenProcessPool` les touche toutes. Relancées ensemble dans le pool recréé, le document fautif
y replante (il plante à chaque fois) et casse ce nouveau pool, emportant le second et dernier essai
des conversions innocentes : elles échouaient en `PrintEngineError` sans y être pour rien, selon le
seul ordre dans lequel les processus neufs prenaient les tâches (défaut constaté par l'échec
intermittent de `test_a_crash_does_not_lose_the_other_conversions_in_progress`, une fois sur deux
lancé seul). Isolé, un second échec ne peut venir que de la conversion elle-même, ce que promet
`PrintEngineError`. Coût, rare : un processus démarré (et préchauffé) par conversion relancée ; ces
processus s'ajoutent un instant à ceux du pool, leur nombre reste borné par le sémaphore.

Tout se passe dans la boucle d'événements du serveur (un seul thread) : aucun verrou nécessaire
autour de l'état du pool.
"""
from __future__ import annotations

import asyncio
import logging
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

from backend.app.core.errors import AppError, declare_error_code
from backend.app.core.i18n import N_, _
from backend.app.core.pdf import worker

logger = logging.getLogger(__name__)


class PrintUnavailableError(AppError):
    """Impression impossible pour une raison passagère ou de fonctionnement du serveur — jamais
    une erreur de la demande elle-même. Le message est déjà traduit (voir core/i18n)."""


class PrintQueueFullError(PrintUnavailableError):
    """Trop d'impressions en attente (503) : SEUL cas passager, que l'interface présente comme une
    simple information (« réessayez dans un instant »)."""
    code = declare_error_code("PRINT_QUEUE_FULL", 503, N_("Trop d'impressions en cours : réessayez dans un instant."))


class PrintTimeoutError(PrintUnavailableError):
    """Conversion plus longue que `printing.timeout_seconds` (504) : la relancer échouerait de la
    même façon, ce n'est donc pas un 503."""
    code = declare_error_code("PRINT_TIMEOUT", 504, N_("La génération du document a pris trop de temps."))


class PrintEngineError(PrintUnavailableError):
    """Le processus d'impression a échoué deux fois de suite sur cette conversion (500)."""
    code = declare_error_code("PRINT_ENGINE_ERROR", 500, N_("L'impression a échoué."))


class PrintPool:
    def __init__(
        self, engine_spec: str, workers: int, timeout_seconds: float, max_queue: int, max_tasks_per_worker: int,
    ):
        if workers < 1:
            raise ValueError(_("PrintPool : au moins un processus."))
        self.engine_spec = engine_spec
        self.workers = workers
        self.timeout_seconds = timeout_seconds
        self.max_queue = max_queue
        self.max_tasks_per_worker = max_tasks_per_worker
        self._executor: ProcessPoolExecutor | None = None
        # Incrémentée à chaque recréation : une conversion qui constate une panne ne recrée le pool
        # que s'il s'agit encore de celui qu'elle a utilisé (une autre l'a peut-être déjà fait).
        self._generation = 0
        self._slots: asyncio.Semaphore | None = None
        self._admitted = 0  # conversions en cours + en attente d'un processus

    # --- Cycle de vie ---------------------------------------------------------------------------

    def _new_executor(self, workers: int, max_tasks_per_worker: int | None) -> ProcessPoolExecutor:
        return ProcessPoolExecutor(
            max_workers=workers,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=worker.initialize,
            initargs=(self.engine_spec,),
            max_tasks_per_child=max_tasks_per_worker,
        )

    def _current_executor(self) -> tuple[ProcessPoolExecutor, int]:
        if self._executor is None:
            self._executor = self._new_executor(self.workers, self.max_tasks_per_worker)
            self._generation += 1
            logger.info("Pool d'impression démarré : %d processus (%s).", self.workers, self.engine_spec)
        return self._executor, self._generation

    def _discard(self, generation: int, kill: bool) -> None:
        """Abandonne le pool `generation` s'il est encore le pool courant ; `kill` arrête ses
        processus (délai dépassé) au lieu de les laisser finir."""
        if self._executor is None or generation != self._generation:
            return
        executor, self._executor = self._executor, None
        _stop(executor, kill)

    def shutdown(self) -> None:
        """Arrêt du serveur : les conversions en cours sont abandonnées."""
        if self._executor is not None:
            self._discard(self._generation, kill=True)

    # --- Conversion -----------------------------------------------------------------------------

    async def convert(self, html: str, base_url: str) -> bytes:
        from backend.app.core.i18n import _

        if self._admitted >= self.workers + self.max_queue:
            raise PrintQueueFullError(_("Trop d'impressions en cours : réessayez dans un instant."))
        if self._slots is None:
            self._slots = asyncio.Semaphore(self.workers)
        self._admitted += 1
        try:
            async with self._slots:
                return await self._convert_with_retry(html, base_url)
        finally:
            self._admitted -= 1

    async def _convert_with_retry(self, html: str, base_url: str) -> bytes:
        from backend.app.core.i18n import _

        # Premier essai, dans le pool partagé.
        executor, generation = self._current_executor()
        try:
            return await self._run(executor, html, base_url)
        except TimeoutError:
            logger.warning("Impression abandonnée après %s s : processus d'impression recréés.", self.timeout_seconds)
            self._discard(generation, kill=True)
            raise PrintTimeoutError(_("Le document a pris trop de temps à générer."))
        except RuntimeError as error:
            # Deux cas, et seulement ceux-là : BrokenProcessPool (qui HÉRITE de RuntimeError),
            # ou pool déjà arrêté par une autre conversion entre-temps (« cannot schedule new
            # futures after shutdown »). Toute autre RuntimeError est un bug : elle remonte.
            if not isinstance(error, BrokenProcessPool) and "after shutdown" not in str(error):
                raise
            self._discard(generation, kill=False)
            logger.warning("Processus d'impression interrompu (%s) : nouvel essai.", error)

        # Second et dernier essai, SEUL dans un processus réservé (voir l'en-tête du module) : ni
        # une autre conversion ne peut l'interrompre, ni lui en interrompre une autre.
        # Pas de `max_tasks_per_child` : il ferait remplacer le processus après sa seule tâche, par
        # le thread interne de ProcessPoolExecutor, en concurrence avec l'arrêt ci-dessous (TypeError
        # dans ce thread, Python 3.12).
        executor = self._new_executor(workers=1, max_tasks_per_worker=None)
        converted = False
        try:
            pdf = await self._run(executor, html, base_url)
            converted = True
            return pdf
        except TimeoutError:
            logger.warning("Impression abandonnée après %s s (nouvel essai).", self.timeout_seconds)
            raise PrintTimeoutError(_("Le document a pris trop de temps à générer."))
        except BrokenProcessPool as error:
            logger.error("Impression impossible : le processus d'impression a échoué deux fois (%s).", error)
            raise PrintEngineError(_("La génération du document a échoué."))
        finally:
            # Processus à usage unique : il s'arrête de lui-même après une réussite, il est tué
            # sinon (délai dépassé, requête abandonnée).
            _stop(executor, kill=not converted)

    async def _run(self, executor: ProcessPoolExecutor, html: str, base_url: str) -> bytes:
        future = asyncio.get_running_loop().run_in_executor(executor, worker.convert, self.engine_spec, html, base_url)
        return await asyncio.wait_for(future, self.timeout_seconds)


def _stop(executor: ProcessPoolExecutor, kill: bool) -> None:
    """Arrête `executor` sans attendre ; `kill` arrête aussi ses processus au lieu de les laisser
    finir leur tâche en cours."""
    if kill:
        # Pas d'API publique avant Python 3.14 (terminate_workers) : `_processes` est le
        # dictionnaire {pid: Process} tenu par ProcessPoolExecutor.
        for process in list((getattr(executor, "_processes", None) or {}).values()):
            process.terminate()
    executor.shutdown(wait=False, cancel_futures=True)


_pool: PrintPool | None = None


def get_pool() -> PrintPool | None:
    """Pool de l'instance, ou None si `printing.workers` vaut 0 (conversion dans le serveur)."""
    global _pool
    from backend.app.core.config import settings
    from backend.app.core.pdf import ENGINES

    workers = settings.printing.resolved_workers()
    if workers == 0:
        return None
    if _pool is None:
        _pool = PrintPool(
            engine_spec=ENGINES[settings.printing.engine],
            workers=workers,
            timeout_seconds=settings.printing.timeout_seconds,
            max_queue=settings.printing.max_queue,
            max_tasks_per_worker=settings.printing.max_tasks_per_worker,
        )
    return _pool


def shutdown_pool() -> None:
    if _pool is not None:
        _pool.shutdown()


async def convert_pdf(html: str, base_url: str) -> bytes:
    """
    Point d'entrée de l'endpoint d'impression : par le pool s'il y en a un, sinon dans un thread
    du serveur avec le moteur de l'instance (comportement historique, une conversion à la fois
    sous la garde du §22.H). Dans les deux cas, la boucle d'événements reste libre.
    """
    pool = get_pool()
    if pool is not None:
        return await pool.convert(html, base_url)
    from starlette.concurrency import run_in_threadpool

    from backend.app.core.pdf import get_engine

    return await run_in_threadpool(get_engine().convert, html, base_url)
