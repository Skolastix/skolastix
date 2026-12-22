"""
Réglages d'instance du calcul automatique (models/config.py, section `timetable_solver:`
d'instance.yaml) et contrôle de leur cohérence au démarrage
(solver_orchestration.py::assert_consistent_solver_configuration).
"""
import pytest

from backend.app.core.config import settings
from backend.app.core.modules.instance_config import module_config
from backend.app.modules.timetable_solver.models.config import LEGACY_NAMES, SolverConfig, solver_config
from backend.app.modules.timetable_solver.models.solver_orchestration import (
    SolverConfigurationError,
    assert_consistent_solver_configuration,
)


@pytest.fixture(autouse=True)
def _restore_solver_config():
    """`solver_config` est un singleton du process — chaque test restaure ce qu'il a modifié."""
    original = solver_config.model_copy()
    yield
    for field in SolverConfig.model_fields:
        setattr(solver_config, field, getattr(original, field))


@pytest.fixture
def instance_yaml(monkeypatch):
    """Simule le contenu d'instance.yaml (les clés hors du socle, telles que Settings les garde)."""
    def apply(top_level: dict, server: dict | None = None):
        monkeypatch.setattr(settings, "__pydantic_extra__", dict(top_level))
        monkeypatch.setattr(settings.server, "__pydantic_extra__", dict(server or {}))
    for name in list(__import__("os").environ):
        if name.upper().startswith(("SOLVER_", "TIMETABLE_SOLVER__")):
            monkeypatch.delenv(name)
    return apply


def test_every_setting_keeps_its_former_name():
    """Une installation existante n'a rien à réécrire : chaque réglage garde son ancien nom. Sauf
    ceux apparus après le passage à la section `timetable_solver:`, qui n'en ont jamais eu
    (architecture.md §9.J)."""
    born_in_the_section = {"server_executor", "server_calculations"}
    assert set(LEGACY_NAMES) == set(SolverConfig.model_fields) - born_in_the_section


def test_section_is_read(instance_yaml):
    instance_yaml({"timetable_solver": {"engine": "timefold", "execution_mode": "server", "time_limit_seconds": 42}})
    config = module_config("timetable_solver", SolverConfig, LEGACY_NAMES)
    assert (config.engine, config.execution_mode, config.time_limit_seconds) == ("timefold", "server", 42)


def test_former_names_are_still_read(instance_yaml):
    instance_yaml(
        {"SOLVER_ENGINE": "timefold", "SOLVER_TIME_LIMIT_SECONDS": 60, "SOLVER_JVM_MAX_HEAP_MB": 1024},
        server={"shutdown_solver_timeout_seconds": 30},
    )
    config = module_config("timetable_solver", SolverConfig, LEGACY_NAMES)
    assert config.engine == "timefold"
    assert config.time_limit_seconds == 60
    assert config.jvm_max_heap_mb == 1024
    assert config.shutdown_timeout_seconds == 30
    assert config.unimproved_time_limit_seconds == 10  # défaut


def test_section_wins_over_former_name(instance_yaml):
    instance_yaml({"SOLVER_ENGINE": "timefold", "timetable_solver": {"engine": "solverforge"}})
    assert module_config("timetable_solver", SolverConfig, LEGACY_NAMES).engine == "solverforge"


def test_environment_wins_over_instance_yaml(instance_yaml, monkeypatch):
    instance_yaml({"timetable_solver": {"time_limit_seconds": 42, "engine": "timefold"}})
    monkeypatch.setenv("TIMETABLE_SOLVER__TIME_LIMIT_SECONDS", "7")
    monkeypatch.setenv("SOLVER_ENGINE", "solverforge")  # ancien nom, en variable d'environnement
    config = module_config("timetable_solver", SolverConfig, LEGACY_NAMES)
    assert config.time_limit_seconds == 7
    assert config.engine == "solverforge"


def test_unknown_key_in_section_is_refused(instance_yaml):
    instance_yaml({"timetable_solver": {"engin": "timefold"}})
    with pytest.raises(ValueError, match="engin"):
        module_config("timetable_solver", SolverConfig, LEGACY_NAMES)


class TestSolverExecutionModeConsistency:
    """Les routes génériques /api/solver/{kind}/problem+result (solver_routes.py) sont TOUJOURS
    SolverForge, quel que soit `engine` — Timefold ne peut structurellement pas tourner en WASM.
    `execution_mode: client` avec `engine: timefold` servirait donc du SolverForge en douce pendant
    que le reste de l'application tourne sur Timefold : refusé au démarrage plutôt que laissé
    diverger silencieusement."""

    def test_refuses_client_mode_with_timefold_engine(self):
        solver_config.engine = "timefold"
        solver_config.execution_mode = "client"

        with pytest.raises(SolverConfigurationError, match="solverforge"):
            assert_consistent_solver_configuration()

    def test_client_mode_with_solverforge_engine_passes(self):
        solver_config.engine = "solverforge"
        solver_config.execution_mode = "client"

        assert_consistent_solver_configuration()  # ne lève rien

    def test_server_mode_passes_regardless_of_engine(self):
        solver_config.engine = "timefold"
        solver_config.execution_mode = "server"

        assert_consistent_solver_configuration()  # ne lève rien : aucun mode client en jeu


class TestDemoInstanceRequiresClientMode:
    """Instance de démonstration publique (specs/architecture.md §27.I) : le calcul tourne dans le
    navigateur du visiteur, jamais sur le serveur."""

    def test_refuses_server_mode_on_a_demo_instance(self, monkeypatch):
        monkeypatch.setattr(settings, "demo_instance", True)
        solver_config.engine = "solverforge"
        solver_config.execution_mode = "server"

        with pytest.raises(SolverConfigurationError, match="demo_instance"):
            assert_consistent_solver_configuration()

    def test_client_mode_passes_on_a_demo_instance(self, monkeypatch):
        monkeypatch.setattr(settings, "demo_instance", True)
        solver_config.engine = "solverforge"
        solver_config.execution_mode = "client"

        assert_consistent_solver_configuration()  # ne lève rien


class TestServerSolveRefusedInClientMode:
    """En mode client, le serveur ne calcule pas : l'interface lance le calcul dans le navigateur.
    Une requête forgée qui appellerait directement un des RPC de lancement est refusée au point de
    passage commun (executor.py::request_solve), avant toute écriture."""

    def test_request_solve_is_refused_in_client_mode(self):
        from backend.app.modules.timetable_solver.models.executor import request_solve
        solver_config.execution_mode = "client"

        with pytest.raises(ValueError, match="navigateur"):
            request_solve("base_inexistante", "COURSE_PLACEMENT", {"school_id": None})

    def test_each_start_rpc_goes_through_the_refusal(self, monkeypatch):
        from backend.app.core import db_registry
        from backend.app.modules.timetable_solver.wizards.classroom_assignment import WizardClassroomAssignment
        from backend.app.modules.timetable_solver.wizards.course_placement import WizardCoursePlacement
        from backend.app.modules.timetable_solver.wizards.optimize_timetable import WizardOptimizeTimetable
        solver_config.execution_mode = "client"
        monkeypatch.setattr(db_registry, "slug_for_session", lambda db: "base_inexistante")
        db = object()  # aucune base : le refus passe avant tout accès

        for call in (
            lambda: WizardCoursePlacement.rpc_start_course_placement(None, db),
            lambda: WizardClassroomAssignment.rpc_start_classroom_assignment(None, db, optimize_target="DIVISION"),
            lambda: WizardOptimizeTimetable.rpc_start_optimize(None, db, 10, 5, False),
        ):
            with pytest.raises(ValueError, match="navigateur"):
                call()
