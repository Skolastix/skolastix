"""
Code exécuté DANS un processus d'impression (voir pool.py et architecture.md §22.J).

Ce module, et tout ce qu'il importe, doit rester léger : un processus d'impression ne charge que
son moteur — ni la base, ni la configuration, ni le registre des modules, ni la JVM de Timefold.
Il reçoit le moteur sous la forme "module:classe" (`ENGINES[nom]`), jamais un nom à résoudre en
relisant instance.yaml.
"""
import tempfile

from backend.app.core.pdf import PdfEngine, load_engine_spec

# Un moteur par processus, créé une fois : c'est tout l'intérêt de garder les processus ouverts.
_engine: PdfEngine | None = None
_engine_spec: str | None = None

# Document minimal converti au démarrage d'un processus : charge la bibliothèque et ses polices
# (fontconfig) avant la première vraie impression, qui ne paie donc pas ce coût.
_WARM_UP_HTML = "<html><body><p>Klepsydrix</p></body></html>"


def _engine_for(spec: str) -> PdfEngine:
    global _engine, _engine_spec
    if _engine is None or _engine_spec != spec:
        _engine = load_engine_spec(spec)
        _engine_spec = spec
    return _engine


def initialize(spec: str) -> None:
    """`initializer` du ProcessPoolExecutor : crée le moteur et le préchauffe. Une exception ici
    (bibliothèque native introuvable, par exemple) rend le pool inutilisable : chaque impression
    échoue alors avec un message explicite (voir pool.py), la cause est dans le journal d'erreurs
    du processus."""
    _engine_for(spec).convert(_WARM_UP_HTML, tempfile.gettempdir())


def convert(spec: str, html: str, base_url: str) -> bytes:
    return _engine_for(spec).convert(html, base_url)
