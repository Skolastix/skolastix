"""
Gardes de configuration au démarrage (core/startup_checks.py) et refus du joker CORS
(core/config.py::ServerConfig). Le contrôle de la configuration du calcul a rejoint le module
timetable_solver (tests/test_solver_config.py).
Mécanismes distincts, réunis ici parce qu'ils protègent la même chose : une instance qui aurait
gardé une configuration incohérente ou de développement ne doit pas démarrer en silence.
"""
import logging

import pytest
from pydantic import ValidationError

from backend.app.core.config import DEMO_SECRET_KEY, ServerConfig, settings
from backend.app.core.startup_checks import ConfigurationError, assert_safe_configuration


@pytest.fixture(autouse=True)
def _restore_settings():
    """`settings` est un singleton process-wide (voir conftest.py::override_settings pour le même
    principe) — chaque test restaure ce qu'il a modifié."""
    original_secret = settings.secret_key
    original_server = settings.server
    original_master = settings.master_db_local_auth
    yield
    settings.secret_key = original_secret
    settings.server = original_server
    settings.master_db_local_auth = original_master


def _serve_on(url: str):
    settings.server = ServerConfig(public_base_url=url)


class TestDemoSecretKey:
    """Plus de clé de démonstration (audit d'architecture du 2026-12-29, SEC-5 point 3) : l'ancienne
    valeur, publique, n'est plus refusée mais IGNORÉE — une clé générée signe les sessions, que
    l'instance soit locale ou exposée. Voir aussi tests/test_secret_key.py."""

    @pytest.mark.parametrize("url", ["https://skolastix.exemple.fr", "http://localhost:3000", "http://0.0.0.0:8000"])
    def test_the_demo_value_starts_but_never_signs(self, url, caplog):
        from backend.app.core import secret_key

        settings.secret_key = DEMO_SECRET_KEY
        _serve_on(url)
        secret_key.reset_cache()
        try:
            with caplog.at_level(logging.WARNING, logger="backend.app.core.startup_checks"):
                assert_safe_configuration()  # ne lève pas
            assert secret_key.instance_secret_key() != DEMO_SECRET_KEY
        finally:
            secret_key.reset_cache()
        assert any("démonstration" in r.message for r in caplog.records)

    def test_an_unwritable_runtime_directory_stops_the_start(self, monkeypatch):
        from backend.app.core import secret_key

        settings.secret_key = None
        secret_key.reset_cache()

        def refuse(path):
            raise PermissionError("Permission non accordée")

        monkeypatch.setattr(secret_key, "_read_or_create", refuse)
        try:
            with pytest.raises(ConfigurationError, match="secret_key"):
                assert_safe_configuration()
        finally:
            secret_key.reset_cache()

    def test_a_real_secret_key_passes_anywhere(self):
        settings.secret_key = "une-vraie-cle-de-signature-tres-longue"
        _serve_on("https://skolastix.exemple.fr")

        assert_safe_configuration()  # ne lève rien


class TestMasterPasswordExposure:
    def test_warns_when_enabled_without_ip_allowlist_in_production(self, caplog):
        settings.secret_key = "une-vraie-cle-de-signature-tres-longue"
        _serve_on("https://skolastix.exemple.fr")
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
            ServerConfig(allowed_origins=["skolastix.exemple.fr"])

    def test_explicit_origins_are_accepted(self):
        config = ServerConfig(allowed_origins=["https://skolastix.exemple.fr", "http://localhost:3000"])
        assert len(config.allowed_origins) == 2
