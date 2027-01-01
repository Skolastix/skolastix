import importlib.util

import pytest

from backend.app.core.config import settings
from backend.tests.db_test_utils import is_postgres_backend, make_test_engine

# --- Timefold optionnel ---------------------------------------------------------------------------
# Le moteur Timefold n'est installé qu'à la demande (backend/requirements-with-timefold.txt,
# `./install.sh --with-timefold`). Sans lui, les tests qui en ont besoin (tests différentiels Rust vs
# Timefold, orchestration via l'adaptateur Timefold…) sont marqués « skipped » au lieu d'échouer, et
# le reste de la suite tourne normalement.
#
# Repéré au plus juste, à l'exécution : un test n'est concerné que s'il a RÉELLEMENT échoué faute du
# module `timefold` (ou `jpype`, sa dépendance). Et seulement si Timefold est absent de cet
# environnement : là où il est installé, aucun échec n'est jamais transformé en skip.
_TIMEFOLD_MODULES = {"timefold", "jpype", "_jpype"}


def _timefold_installed() -> bool:
    try:
        return importlib.util.find_spec("timefold") is not None
    except ImportError:
        return False


TIMEFOLD_INSTALLED = _timefold_installed()


def _caused_by_missing_timefold(exc) -> bool:
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, ModuleNotFoundError) and (exc.name or "").split(".")[0] in _TIMEFOLD_MODULES:
            return True
        exc = exc.__cause__ or exc.__context__
    return False


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if (not TIMEFOLD_INSTALLED and report.failed and call.excinfo is not None
            and _caused_by_missing_timefold(call.excinfo.value)):
        report.outcome = "skipped"
        report.longrepr = (str(item.path), item.location[1] or 0,
                           "Timefold non installé (./install.sh --with-timefold)")

# Jamais de mise à niveau automatique des bases depuis la suite de tests : les tests qui démarrent
# l'application réelle (TestClient en contexte, donc son cycle de vie) vérifient les bases du dossier
# configuré — en développement, celles du développeur. Lancée avec une autre liste de modules (passage
# « sans les modules extraits »), la suite les aurait mises à niveau dans un sens puis dans l'autre.
# Les tests de la mise à niveau tournent dans leurs propres processus, avec leur propre configuration.
settings.auto_upgrade = False

# Conversions PDF dans le processus des tests, une à la fois, comme `printing.workers: 0` : un pool
# de processus par test qui imprime ralentirait toute la suite et survivrait d'un test à l'autre. Le
# pool a ses propres tests (test_pdf_pool.py, et test_api.py qui le réactive explicitement).
settings.printing.workers = 0

# Fichiers de fonctionnement (verrou de l'exécuteur des calculs, adresse de son canal) dans un dossier
# propre à cette session de tests : un serveur de développement qui tourne à côté tient le verrou de
# l'instance du dépôt, et la suite ne doit jamais ni le lui prendre, ni l'attendre. Variable
# d'environnement plutôt que réglage : les processus que les tests démarrent en héritent. Les types
# de calcul factices des tests de l'exécuteur (executor_test_kinds.py) ne sont reconnus qu'ici.
import os as _os
import tempfile as _tempfile

_os.environ["SKOLASTIX_RUNTIME_DIR"] = _tempfile.mkdtemp(prefix="skolastix-run-")
_os.environ["SKOLASTIX_TEST_JOB_KINDS"] = "1"


@pytest.fixture(scope="session", autouse=True)
def override_settings():
    # Résolutions courtes pour toute la suite — seulement si le module du calcul est chargé : sans
    # lui, importer son code chargerait quand même ses assistants.
    from backend.app.core.modules import module_manifest
    if module_manifest("timetable_solver") is not None:
        from backend.app.modules.timetable_solver.models.config import solver_config
        solver_config.time_limit_seconds = 2
        # Pas de reprise des bases au démarrage de l'exécuteur : celles du dossier configuré sont, en
        # développement, celles du développeur (même raison que auto_upgrade ci-dessus). Les tests
        # de l'exécuteur la font sur leur propre base.
        from backend.app.modules.timetable_solver.models import executor
        executor.recover_on_start = False


@pytest.fixture(scope="session", autouse=True)
def _clean_postgres_test_database():
    """
    Filet de sécurité pour SKOLASTIX_TEST_DB_BACKEND=postgres uniquement : purge les tables au
    début de la session, au cas où une exécution précédente aurait été interrompue avant son
    drop_all (chaque fichier de test isole déjà correctement ses propres tests via drop_all en
    scope="function" — voir db_test_utils.py — ceci ne couvre que l'état laissé par un crash).
    """
    if not is_postgres_backend():
        return
    from backend.app.core.models.base import Base
    engine = make_test_engine()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    """
    Les compteurs de limitation de débit (core/rate_limit.py) vivent dans la mémoire du process :
    sans remise à zéro, un test qui enchaîne des échecs de connexion ferait échouer le SUIVANT en
    429, selon l'ordre d'exécution. Même principe que override_settings ci-dessus pour le singleton
    `settings`.
    """
    from backend.app.core import rate_limit
    rate_limit.reset_all()
    yield
    rate_limit.reset_all()


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "requires_modules(*names): le test a besoin de ces modules (ignoré si l'instance de test ne les charge pas)",
    )


def pytest_collection_modifyitems(config, items):
    """
    Marqueur `requires_modules` (voir architecture.md § 28.D) : un test dont les données de départ
    utilisent des champs d'un module n'a de sens que si ce module est chargé — la suite se lance
    aussi sans les modules extraits.
    """
    import backend.app.core.models  # noqa: F401
    from backend.app.core.modules import loaded_modules

    loaded = {m.name for m in loaded_modules()}
    for item in items:
        for mark in item.iter_markers("requires_modules"):
            missing = sorted(set(mark.args) - loaded)
            if missing:
                item.add_marker(pytest.mark.skip(reason=f"Module(s) non chargé(s) : {', '.join(missing)}"))


_REQUIRES_MODULES_RE = __import__("re").compile(r'^pytestmark = pytest\.mark\.requires_modules\(([^)]*)\)', __import__("re").MULTILINE)


def pytest_ignore_collect(collection_path, config):
    """
    Un fichier de tests dont le marqueur `requires_modules` (au niveau du module) n'est pas
    satisfait n'est même pas importé : ses imports peuvent viser des classes de ces modules.
    """
    path = str(collection_path)
    if not path.endswith(".py") or "/tests/" not in path:
        return None
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return None
    match = _REQUIRES_MODULES_RE.search(text)
    if not match:
        return None
    required = {name.strip().strip("'\"") for name in match.group(1).split(",") if name.strip()}
    import backend.app.core.models  # noqa: F401
    from backend.app.core.modules import loaded_modules

    if required - {m.name for m in loaded_modules()}:
        return True
    return None
