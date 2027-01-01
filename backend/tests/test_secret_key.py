"""
Clé secrète de l'instance (core/secret_key.py) — audit d'architecture du 2026-12-29, SEC-5 point 3 :
plus de clé de démonstration. Absente de la configuration (ou égale à l'ancienne valeur publique),
elle est tirée au hasard au premier démarrage, rangée dans le répertoire d'exécution en 0600, puis
réutilisée.
"""
import os
import stat
import subprocess
import sys

import pytest

from backend.app.core import secret_key
from backend.app.core.config import DEMO_SECRET_KEY, settings


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("SKOLASTIX_RUNTIME_DIR", str(tmp_path))
    original = settings.secret_key
    secret_key.reset_cache()
    yield tmp_path
    settings.secret_key = original
    secret_key.reset_cache()


@pytest.mark.parametrize("configured", [None, "", "   ", DEMO_SECRET_KEY])
def test_a_missing_or_demo_key_is_replaced_by_a_generated_one(_isolated, configured):
    settings.secret_key = configured
    key = secret_key.instance_secret_key()

    assert key != DEMO_SECRET_KEY
    assert len(key) >= 60
    path = _isolated / "secret_key"
    assert path.read_text().strip() == key


@pytest.mark.skipif(os.name != "posix", reason="droits POSIX")
def test_the_generated_key_is_readable_by_the_service_account_only(_isolated):
    settings.secret_key = None
    secret_key.instance_secret_key()
    mode = stat.S_IMODE((_isolated / "secret_key").stat().st_mode)
    assert mode == 0o600


def test_the_generated_key_is_reused_after_a_restart(_isolated):
    settings.secret_key = None
    first = secret_key.instance_secret_key()
    secret_key.reset_cache()      # « redémarrage » : plus rien en mémoire
    assert secret_key.instance_secret_key() == first


def test_another_process_reuses_the_same_key(_isolated, tmp_path_factory):
    """Un second processus (autre worker, redémarrage du service) lit la clé rangée par le premier."""
    settings.secret_key = None
    first = secret_key.instance_secret_key()
    config = tmp_path_factory.mktemp("config") / "instance.yaml"
    config.write_text("language: fr\n")        # aucune secret_key
    env = {name: value for name, value in os.environ.items() if name.upper() != "SECRET_KEY"}
    env.update(SKOLASTIX_RUNTIME_DIR=str(_isolated), SKOLASTIX_CONFIG=str(config))
    code = "from backend.app.core.secret_key import instance_secret_key; print(instance_secret_key())"
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True, cwd=repo_root)
    assert result.stdout.strip() == first


def test_a_configured_key_is_used_as_is_and_nothing_is_written(_isolated):
    settings.secret_key = "une-vraie-cle-de-signature-tres-longue"
    assert secret_key.instance_secret_key() == "une-vraie-cle-de-signature-tres-longue"
    assert not (_isolated / "secret_key").exists()


@pytest.mark.skipif(os.name != "posix", reason="droits POSIX")
def test_a_key_file_readable_by_others_is_tightened(_isolated):
    path = _isolated / "secret_key"
    path.write_text("cle-existante-assez-longue\n")
    os.chmod(path, 0o644)
    settings.secret_key = None
    assert secret_key.instance_secret_key() == "cle-existante-assez-longue"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_an_empty_key_file_is_replaced(_isolated):
    path = _isolated / "secret_key"
    path.write_text("")
    os.chmod(path, 0o600)
    settings.secret_key = None
    key = secret_key.instance_secret_key()
    assert key and path.read_text().strip() == key
    assert [p.name for p in _isolated.iterdir()] == ["secret_key"]   # aucun fichier temporaire laissé


def test_sessions_are_signed_with_the_generated_key(_isolated):
    """Un cookie signé avec l'ancienne valeur de démonstration est refusé."""
    from fastapi import HTTPException, Response
    from itsdangerous import URLSafeTimedSerializer
    from starlette.requests import Request

    from backend.app.core import instance_session

    settings.secret_key = DEMO_SECRET_KEY
    forged = URLSafeTimedSerializer(DEMO_SECRET_KEY, salt=instance_session._SALT).dumps(
        {"provider_key": "__master__", "subject": "__master__"})
    request = Request({"type": "http", "headers": [(b"cookie", f"{instance_session.COOKIE_NAME}={forged}".encode())]})
    with pytest.raises(HTTPException) as raised:
        instance_session.require_instance_session(request, Response())
    assert raised.value.status_code == 401
