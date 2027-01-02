"""
Tests de `weasyprint_gc_guard()` (core/pdf/weasyprint_engine.py) — voir architecture.md §22.H.

Le plantage qu'elle prévient (collecte Python lancée par le thread Java de JPype pendant qu'un rendu
est dans Pango) est une course : un test qui tenterait de la provoquer serait lent et probabiliste.
On vérifie plutôt, de façon déterministe, chacune des propriétés dont dépend le correctif.
"""
import ctypes
import gc
import threading
import time
import weakref

from backend.app.core.pdf.weasyprint_engine import weasyprint_gc_guard

# Exactement l'appel que fait JPype depuis son thread Java (JPGarbageCollection::triggered).
_PyGC_Collect = ctypes.pythonapi.PyGC_Collect
_PyGC_Collect.restype = ctypes.c_ssize_t


class _Cycle:
    def __init__(self):
        self.me = self


def test_gc_disabled_inside_and_restored_after():
    assert gc.isenabled()
    with weasyprint_gc_guard():
        assert not gc.isenabled()
        with weasyprint_gc_guard():  # réentrant sur un même thread
            assert not gc.isenabled()
        assert not gc.isenabled()  # la sortie imbriquée ne réactive pas le GC
    assert gc.isenabled()


def test_gc_left_disabled_if_it_was_disabled_before():
    gc.disable()
    try:
        with weasyprint_gc_guard():
            pass
        assert not gc.isenabled()
    finally:
        gc.enable()


def test_pygc_collect_from_another_thread_waits_for_the_end_of_the_render():
    """C'est ce qui neutralise la collecte déclenchée par JPype, depuis son thread Java, après chaque
    GC Java. Jusqu'en Python 3.13, `PyGC_Collect()` ne fait rien GC désactivé ; depuis 3.14 il
    collecte quand même, et c'est le callback de la garde qui le fait attendre."""
    garbage = _Cycle()
    ref = weakref.ref(garbage)
    del garbage
    collector = threading.Thread(target=_PyGC_Collect)
    with weasyprint_gc_guard():
        collector.start()
        collector.join(0.3)
        assert ref() is not None  # rien n'a été collecté pendant le rendu
    collector.join(5)
    assert not collector.is_alive()  # la collecte en attente est repartie à la sortie
    gc.collect()
    assert ref() is None


def test_a_collection_on_the_rendering_thread_itself_does_not_wait():
    """Le thread du rendu n'attend pas sa propre sortie de la garde (ce serait un interblocage)."""
    garbage = _Cycle()
    ref = weakref.ref(garbage)
    del garbage
    with weasyprint_gc_guard():
        gc.collect()
        assert ref() is None


def test_entry_waits_for_a_collection_already_running_on_another_thread():
    """Une collecte en cours peut relâcher le GIL dans un destructeur (cffi le fait pour chaque
    appel natif, g_object_unref compris) : le rendu ne doit pas démarrer avant qu'elle finisse."""
    in_finalizer = threading.Event()
    finalizer_done = threading.Event()

    class SlowFinalizer(_Cycle):
        def __del__(self):
            in_finalizer.set()
            time.sleep(0.3)  # relâche le GIL, comme un appel cffi
            finalizer_done.set()

    def collect_on_other_thread():
        SlowFinalizer()
        gc.collect()

    collector = threading.Thread(target=collect_on_other_thread)
    collector.start()
    try:
        assert in_finalizer.wait(5)
        with weasyprint_gc_guard():
            assert finalizer_done.is_set()
    finally:
        collector.join(5)


def test_renders_are_serialized_across_threads():
    inside = threading.Event()
    release = threading.Event()
    second_entered = threading.Event()

    def first():
        with weasyprint_gc_guard():
            inside.set()
            release.wait(5)

    def second():
        with weasyprint_gc_guard():
            second_entered.set()

    t1 = threading.Thread(target=first)
    t1.start()
    assert inside.wait(5)
    t2 = threading.Thread(target=second)
    t2.start()
    try:
        assert not second_entered.wait(0.2)
    finally:
        release.set()
        t1.join(5)
        t2.join(5)
    assert second_entered.is_set()
    assert gc.isenabled()
