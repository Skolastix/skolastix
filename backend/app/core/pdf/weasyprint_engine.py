"""
Moteur WeasyPrint (voir architecture.md §22.A pour le choix, §22.H pour la garde, §22.J pour
l'interface). Bibliothèque standard et WeasyPrint seulement : ce module doit pouvoir être importé
seul dans un processus d'impression, sans rien charger de l'application.
"""
import gc
import threading
from contextlib import contextmanager

# --- Garde WeasyPrint / ramasse-miettes -----------------------------------------------------------
# WeasyPrint appelle Pango, fontconfig et HarfBuzz par cffi, qui RELÂCHE LE GIL pendant chaque appel
# natif ; et il confie la libération de ces objets natifs au ramasse-miettes Python (`ffi.gc(...,
# g_object_unref)`, `FcConfigDestroy`…). Si une collecte tourne sur un AUTRE thread pendant qu'un
# rendu est dans Pango, ces destructeurs s'exécutent en parallèle d'appels Pango/fontconfig, qui ne
# sont pas thread-safe : corruption du tas, glibc avorte le process (« double free or corruption »,
# « free(): invalid next size » → « Fatal Python error: Aborted », sans hs_err de la JVM).
#
# Déclencheur en pratique : la JVM de Timefold. JPype (org.jpype.ref.JPypeReferenceQueue) garde une
# PhantomReference « sentinelle » ; à CHAQUE GC Java, son thread worker Java la récupère, prend le GIL
# et appelle `PyGC_Collect()` (JPGarbageCollection::triggered, _jpype). Dès qu'une résolution
# Timefold a démarré la JVM dans le process (tests, ou serveur avec `SOLVER_ENGINE: timefold`), des
# collectes Python arrivent donc à tout moment sur ce thread Java, y compris en plein rendu PDF. Sans
# JPype, le même cas existe en théorie (collecte automatique sur un autre thread du pool d'uvicorn),
# mais n'a jamais été observé.
#
# Parade : tout le travail WeasyPrint passe par `weasyprint_gc_guard()`, qui sérialise les rendus
# (Pango/fontconfig ne supportent pas non plus deux rendus simultanés) et désactive le ramasse-miettes
# le temps du rendu — `gc.disable()` neutralise aussi `PyGC_Collect()`, qui ne fait rien quand le GC
# est désactivé (contrairement à `gc.collect()`, que personne n'appelle ici). Une collecte déjà EN
# COURS à l'entrée (elle peut avoir relâché le GIL dans un destructeur cffi) est attendue avant de
# rendre la main, grâce au suivi par `gc.callbacks` ci-dessous. Reproduction et diagnostic :
# architecture.md §22, « Rendu PDF et ramasse-miettes ».
_weasyprint_lock = threading.RLock()
_weasyprint_depth = 0
_gc_state = threading.Condition(threading.RLock())
_gc_collecting = False


def _track_gc(phase: str, info: dict) -> None:
    global _gc_collecting
    with _gc_state:
        _gc_collecting = phase == "start"
        if not _gc_collecting:
            _gc_state.notify_all()


gc.callbacks.append(_track_gc)


@contextmanager
def weasyprint_gc_guard():
    """
    À utiliser autour de TOUT usage de WeasyPrint (import compris : il charge fontconfig), et y
    libérer aussi les objets WeasyPrint (Document, pages) : un objet Pango relâché hors de la garde
    pourrait l'être pendant le rendu d'un autre thread. Réentrant sur un même thread.
    """
    global _weasyprint_depth
    with _weasyprint_lock:
        outermost = _weasyprint_depth == 0
        gc_was_enabled = gc.isenabled()
        _weasyprint_depth += 1
        try:
            if outermost:
                gc.disable()
                with _gc_state:
                    _gc_state.wait_for(lambda: not _gc_collecting)
            yield
        finally:
            _weasyprint_depth -= 1
            if outermost and gc_was_enabled:
                gc.enable()


class WeasyPrintEngine:
    """Conversion dans le processus appelant, sous `weasyprint_gc_guard()` : le document
    intermédiaire est créé ET libéré dans la garde."""

    name = "weasyprint"

    def convert(self, html: str, base_url: str) -> bytes:
        with weasyprint_gc_guard():
            from weasyprint import HTML

            return HTML(string=html, base_url=base_url).write_pdf()
