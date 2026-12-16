"""
Gardes de configuration au démarrage (core/startup_checks.py, solver/solver_orchestration.py::
assert_consistent_solver_configuration) et refus du joker CORS (core/config.py::ServerConfig).
Mécanismes distincts, réunis ici parce qu'ils protègent la même chose : une instance qui aurait
gardé une configuration incohérente ou de développement ne doit pas démarrer en silence.
"""
import logging
import pytest
from pydantic import ValidationError

from backend.app.core.config import DEMO_SECRET_KEY, ServerConfig, settings
from backend.app.core.startup_checks import ConfigurationError, assert_safe_configuration
from backend.app.solver.solver_orchestration import SolverConfigurationError, assert_consistent_solver_configuration


@pytest.fixture(autouse=True)
def _restore_settings():
    """`settings` est un singleton process-wide (voir conftest.py::override_settings pour le même
    principe) — chaque test restaure ce qu'il a modifié."""
    original_secret = settings.secret_key
    original_server = settings.server
    original_master = settings.master_db_local_auth
    original_solver_engine = settings.SOLVER_ENGINE
    original_solver_execution_mode = settings.SOLVER_EXECUTION_MODE
    yield
    settings.secret_key = original_secret
    settings.server = original_server
    settings.master_db_local_auth = original_master
    settings.SOLVER_ENGINE = original_solver_engine
    settings.SOLVER_EXECUTION_MODE = original_solver_execution_mode


def _serve_on(url: str):
    settings.server = ServerConfig(public_base_url=url)


class TestDemoSecretKey:
    def test_refuses_to_start_when_exposed(self):
        """La valeur de démonstration est publique (elle est dans le dépôt) : la connaître suffit à
        forger une session pour n'importe quelle identité, mot de passe maître compris."""
        settings.secret_key = DEMO_SECRET_KEY
        _serve_on("https://klepsydrix.exemple.fr")

        with pytest.raises(ConfigurationError, match="secret_key"):
            assert_safe_configuration()

    def test_is_tolerated_but_warned_about_on_a_local_host(self, caplog):
        settings.secret_key = DEMO_SECRET_KEY
        _serve_on("http://localhost:3000")

        with caplog.at_level(logging.WARNING, logger="backend.app.core.startup_checks"):
            assert_safe_configuration()  # ne lève pas : le poste de développement doit démarrer

        assert any("secret_key" in r.message for r in caplog.records)

    def test_a_real_secret_key_passes_anywhere(self):
        settings.secret_key = "une-vraie-cle-de-signature-tres-longue"
        _serve_on("https://klepsydrix.exemple.fr")

        assert_safe_configuration()  # ne lève rien


class TestMasterPasswordExposure:
    def test_warns_when_enabled_without_ip_allowlist_in_production(self, caplog):
        settings.secret_key = "une-vraie-cle-de-signature-tres-longue"
        _serve_on("https://klepsydrix.exemple.fr")
        settings.master_db_local_auth = type(settings.master_db_local_auth)(
            enabled=True, password_hash="$argon2id$peu-importe", ip_allowlist=[],
        )

        with caplog.at_level(logging.WARNING, logger="backend.app.core.startup_checks"):
            assert_safe_configuration()

        assert any("ip_allowlist" in r.message for r in caplog.records)


class TestAllowedOriginsValidation:
    def test_wildcard_is_refused(self):
        """Avec allow_credentials=True, Starlette renvoie l'ORIGINE APPELANTE au lieu de '*' —
        n'importe quel site pourrait lire l'API avec le cookie de session de la victime."""
        with pytest.raises(ValidationError, match=r"\*"):
            ServerConfig(allowed_origins=["*"])

    def test_origin_without_scheme_is_refused(self):
        with pytest.raises(ValidationError, match="schéma"):
            ServerConfig(allowed_origins=["klepsydrix.exemple.fr"])

    def test_explicit_origins_are_accepted(self):
        config = ServerConfig(allowed_origins=["https://klepsydrix.exemple.fr", "http://localhost:3000"])
        assert len(config.allowed_origins) == 2


class TestSolverExecutionModeConsistency:
    """Les endpoints génériques /api/solver/{kind}/problem+result (solver_endpoints.py) sont
    TOUJOURS SolverForge, quel que soit SOLVER_ENGINE — Timefold ne peut structurellement pas
    tourner en WASM. SOLVER_EXECUTION_MODE="client" avec SOLVER_ENGINE="timefold" servirait donc
    du SolverForge en douce pendant que le reste de l'application tourne sur Timefold : refusé au
    démarrage plutôt que laissé diverger silencieusement."""

    def test_refuses_client_mode_with_timefold_engine(self):
        settings.SOLVER_ENGINE = "timefold"
        settings.SOLVER_EXECUTION_MODE = "client"

        with pytest.raises(SolverConfigurationError, match="solverforge"):
            assert_consistent_solver_configuration()

    def test_client_mode_with_solverforge_engine_passes(self):
        settings.SOLVER_ENGINE = "solverforge"
        settings.SOLVER_EXECUTION_MODE = "client"

        assert_consistent_solver_configuration()  # ne lève rien

    def test_server_mode_passes_regardless_of_engine(self):
        settings.SOLVER_ENGINE = "timefold"
        settings.SOLVER_EXECUTION_MODE = "server"

        assert_consistent_solver_configuration()  # ne lève rien : aucun mode client en jeu
