"""
Tests du pool d'impression (backend/app/core/pdf/pool.py) — voir architecture.md §22.J.

Les processus d'impression sont de vrais processus (`spawn`) : ces tests vérifient le
comportement réel en cas de plantage, de délai dépassé ou de file pleine, avec un moteur de test
piloté par commandes (pdf_test_engines.py). Un pool neuf par test : son sémaphore appartient à la
boucle d'événements qui l'a créé.
"""
import asyncio
import time

import pytest

from backend.app.core.pdf import ENGINES
from backend.app.core.pdf.pool import (
    PrintEngineError,
    PrintPool,
    PrintQueueFullError,
    PrintTimeoutError,
)
from backend.tests.pdf_test_engines import SPEC


def _pool(**overrides) -> PrintPool:
    options = dict(engine_spec=SPEC, workers=2, timeout_seconds=30, max_queue=5, max_tasks_per_worker=50)
    options.update(overrides)
    return PrintPool(**options)


def _run(pool: PrintPool, coroutine):
    try:
        return asyncio.run(coroutine)
    finally:
        pool.shutdown()


def test_real_weasyprint_conversion_through_the_pool(tmp_path):
    pool = _pool(engine_spec=ENGINES["weasyprint"], workers=1)
    pdf = _run(pool, pool.convert("<html><body><p>Bonjour</p></body></html>", str(tmp_path)))
    assert pdf.startswith(b"%PDF-")


def test_print_process_loads_nothing_from_the_application():
    """La garantie qui rend le §22.H caduc dans un processus d'impression : ni base, ni
    configuration, ni JVM n'y sont chargées, même lancé depuis un serveur qui les a toutes."""
    pool = _pool(workers=1)
    loaded = _run(pool, pool.convert("modules:", "")).decode().split()
    for heavy in ("sqlalchemy", "jpype", "jinja2", "fastapi", "backend.app.core.config", "backend.app.core.models"):
        assert heavy not in loaded, f"{heavy} chargé dans le processus d'impression"


def test_conversions_run_in_parallel():
    pool = _pool(workers=2)

    async def scenario():
        await asyncio.gather(pool.convert("echo:a", ""), pool.convert("echo:b", ""))  # démarrage des processus
        started = time.perf_counter()
        results = await asyncio.gather(pool.convert("sleep:1", ""), pool.convert("sleep:1", ""))
        return time.perf_counter() - started, results

    elapsed, results = _run(pool, scenario())
    assert elapsed < 1.8, f"deux conversions d'1 s ont pris {elapsed:.2f} s : pas de parallélisme"
    assert len({result.split(b"|")[1] for result in results}) == 2  # deux processus différents


def test_queue_full_is_refused_immediately():
    pool = _pool(workers=1, max_queue=1)

    async def scenario():
        running = asyncio.create_task(pool.convert("sleep:1", ""))
        waiting = asyncio.create_task(pool.convert("sleep:0", ""))
        await asyncio.sleep(0)  # les deux sont admises (une en cours, une en file)
        with pytest.raises(PrintQueueFullError):
            await pool.convert("echo:de trop", "")
        await asyncio.gather(running, waiting)

    _run(pool, scenario())


def test_timeout_kills_the_conversion_and_the_pool_recovers():
    pool = _pool(workers=1, timeout_seconds=1)

    async def scenario():
        await pool.convert("echo:démarrage", "")
        started = time.perf_counter()
        with pytest.raises(PrintTimeoutError):
            await pool.convert("sleep:30", "")
        assert time.perf_counter() - started < 5
        return await pool.convert("echo:après", "")

    assert _run(pool, scenario()).startswith(b"%PDF-apr")


def test_crash_is_retried_once_in_a_new_process(tmp_path):
    pool = _pool(workers=1)
    pdf = _run(pool, pool.convert(f"crash-once:{tmp_path / 'marker'}", ""))
    assert pdf == b"%PDF-recovered"


def test_repeated_crash_fails_cleanly_and_the_pool_recovers():
    pool = _pool(workers=1)

    async def scenario():
        with pytest.raises(PrintEngineError):
            await pool.convert("crash-always:", "")
        return await pool.convert("echo:après", "")

    assert _run(pool, scenario()).startswith(b"%PDF-apr")


def test_a_crash_does_not_lose_the_other_conversions_in_progress():
    """Un processus qui meurt « casse » tout le ProcessPoolExecutor : les autres conversions en
    cours doivent être relancées, pas perdues."""
    pool = _pool(workers=2)

    async def scenario():
        await asyncio.gather(pool.convert("echo:a", ""), pool.convert("echo:b", ""))
        survivor = asyncio.create_task(pool.convert("sleep:1", ""))
        await asyncio.sleep(0.2)
        with pytest.raises(PrintEngineError):
            await pool.convert("crash-always:", "")
        return await survivor

    assert _run(pool, scenario()).startswith(b"%PDF-slept")


def test_processes_are_recycled_after_max_tasks():
    pool = _pool(workers=1, max_tasks_per_worker=2)

    async def scenario():
        return [await pool.convert(f"echo:{index}", "") for index in range(4)]

    pids = {result.split(b"|")[1] for result in _run(pool, scenario())}
    assert len(pids) == 2
