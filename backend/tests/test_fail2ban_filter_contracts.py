"""
Vérifie que les lignes de log RÉELLEMENT générées par l'application correspondent aux filtres
fail2ban DÉPLOYÉS (`deploy/fail2ban/*.conf`) — voir architecture.md §16.F/§17.H/§19.A : la
protection anti-brute-force de Skolastix repose ENTIÈREMENT sur fail2ban (aucun verrouillage
applicatif, décision assumée et documentée). Un filtre qui cesse de matcher — parce que le message
de log a changé sans que quelqu'un pense à mettre à jour le fichier `.conf` correspondant — ne
produit AUCUNE erreur visible : fail2ban continue de tourner, ignore juste silencieusement les
tentatives. La dérive est totalement muette, c'est exactement ce que cette suite doit attraper.

Ce test lit les VRAIS fichiers `.conf` déployés (jamais une copie du regex dupliquée ici, qui
pourrait dériver indépendamment du filtre réel) et les confronte à de vraies lignes de log produites
en appelant le code applicatif (`verify_master_password`, `login_local`) tel quel — pas une
approximation du format, exactement le même `Formatter`/`Filter` que `main.py`.
"""
import asyncio
import configparser
import io
import logging
import re
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi import BackgroundTasks, HTTPException, Response
from sqlalchemy.orm import sessionmaker

from backend.app.core import master_auth
from backend.app.core.api.auth_endpoints import (
    LocalLoginPayload,
    PasswordResetRequestPayload,
    login_local,
    password_reset_request,
)
from backend.app.core.config import settings
from backend.app.core.log_context import DbContextFilter
from backend.app.core.log_privacy import identifier_fingerprint
from backend.app.core.models import User, UserIdentityProvider
from backend.app.core.models.base import Base
from backend.tests.db_test_utils import make_test_engine

FAIL2BAN_DIR = Path(__file__).resolve().parents[2] / "deploy" / "fail2ban"
# Même format que main.py::logging.basicConfig — un test qui utiliserait un format différent ne
# vérifierait rien de réel.
LOG_FORMAT = "%(asctime)s %(levelname)s [db=%(db_slug)s] %(name)s: %(message)s"
# <HOST> : substitution volontairement simplifiée (IPv4/IPv6 en chiffres/deux-points) — cette suite
# ne teste PAS la vraie substitution fail2ban elle-même (fail2ban n'est pas installé sur cette
# machine, voir architecture.md §19.A), seulement que le RESTE du motif matche du texte réel produit
# par l'application.
_HOST_PLACEHOLDER = r"(?P<host>[0-9a-fA-F:.]+)"


def _parse_filter(filename: str):
    path = FAIL2BAN_DIR / filename
    cp = configparser.ConfigParser()
    read = cp.read(path)
    assert read, f"filtre fail2ban introuvable : {path}"
    failregex = [
        line.replace("<HOST>", _HOST_PLACEHOLDER)
        for line in cp.get("Definition", "failregex").split("\n") if line.strip()
    ]
    ignore_raw = cp.get("Definition", "ignoreregex", fallback="")
    ignoreregex = [
        line.replace("<HOST>", _HOST_PLACEHOLDER)
        for line in ignore_raw.split("\n") if line.strip()
    ]
    return failregex, ignoreregex


@contextmanager
def _capture(logger_name: str):
    """Capture ce qu'un logger applicatif écrirait RÉELLEMENT en production — même `Formatter`,
    même `DbContextFilter` (voir main.py) — sans dépendre de l'état du logger RACINE (que d'autres
    fichiers de test peuvent muter, voir test_logging.py) ni du niveau effectif hérité (pytest peut
    l'avoir relevé, voir test_logging.py::test_a_log_call_formats_without_error_once_attached pour
    le même piège déjà rencontré)."""
    logger = logging.getLogger(logger_name)
    capture = io.StringIO()
    handler = logging.StreamHandler(capture)
    handler.setLevel(logging.WARNING)
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    handler.addFilter(DbContextFilter())
    original_level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.WARNING)
    try:
        yield capture
    finally:
        logger.removeHandler(handler)
        logger.setLevel(original_level)


def _lines(capture: io.StringIO):
    return [line for line in capture.getvalue().splitlines() if line.strip()]


def _matches_one_of(line: str, patterns) -> bool:
    return any(re.match(p, line) for p in patterns)


class _FakeClient:
    def __init__(self, host):
        self.host = host


class _FakeRequest:
    def __init__(self, host):
        self.client = _FakeClient(host)
        self.headers = {}


test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture(autouse=True)
def _reset_master_settings():
    original = settings.master_db_local_auth
    yield
    settings.master_db_local_auth = original


class TestMasterAuthFilterContract:
    """deploy/fail2ban/skolastix-master-auth.conf — les 3 lignes d'échec + la ligne de succès."""

    def test_failed_password_line_matches_failregex(self):
        failregex, _ = _parse_filter("skolastix-master-auth.conf")
        password_hash = master_auth._password_hasher.hash("correct-horse-battery-staple")
        settings.master_db_local_auth = type(settings.master_db_local_auth)(enabled=True, password_hash=password_hash)

        with _capture("backend.app.core.master_auth") as capture:
            with pytest.raises(HTTPException):
                master_auth.verify_master_password(_FakeRequest("203.0.113.42"), "wrong-password")

        lines = _lines(capture)
        assert len(lines) == 1
        assert _matches_one_of(lines[0], failregex), f"ne matche aucune failregex : {lines[0]!r}"

    def test_ip_not_allowed_line_matches_failregex(self):
        failregex, _ = _parse_filter("skolastix-master-auth.conf")
        password_hash = master_auth._password_hasher.hash("correct-horse-battery-staple")
        settings.master_db_local_auth = type(settings.master_db_local_auth)(
            enabled=True, password_hash=password_hash, ip_allowlist=["10.0.0.0/8"],
        )

        with _capture("backend.app.core.master_auth") as capture:
            with pytest.raises(HTTPException):
                master_auth.verify_master_password(_FakeRequest("203.0.113.42"), "whatever")

        lines = _lines(capture)
        assert len(lines) == 1
        assert _matches_one_of(lines[0], failregex), f"ne matche aucune failregex : {lines[0]!r}"

    def test_missing_password_hash_line_matches_failregex(self):
        failregex, _ = _parse_filter("skolastix-master-auth.conf")
        settings.master_db_local_auth = type(settings.master_db_local_auth)(enabled=True, password_hash=None)

        with _capture("backend.app.core.master_auth") as capture:
            with pytest.raises(HTTPException):
                master_auth.verify_master_password(_FakeRequest("203.0.113.42"), "whatever")

        lines = _lines(capture)
        assert len(lines) == 1
        assert _matches_one_of(lines[0], failregex), f"ne matche aucune failregex : {lines[0]!r}"

    def test_success_line_matches_ignoreregex_and_never_failregex(self):
        """Le piège que ce filtre doit éviter à tout prix : bannir un super-admin légitime après
        une connexion RÉUSSIE (voir architecture.md §19.A)."""
        failregex, ignoreregex = _parse_filter("skolastix-master-auth.conf")
        password_hash = master_auth._password_hasher.hash("correct-horse-battery-staple")
        settings.master_db_local_auth = type(settings.master_db_local_auth)(enabled=True, password_hash=password_hash)

        with _capture("backend.app.core.master_auth") as capture:
            master_auth.verify_master_password(_FakeRequest("203.0.113.42"), "correct-horse-battery-staple")

        lines = _lines(capture)
        assert len(lines) == 1
        assert _matches_one_of(lines[0], ignoreregex), f"ne matche pas ignoreregex : {lines[0]!r}"
        assert not _matches_one_of(lines[0], failregex), f"matche failregex à tort : {lines[0]!r}"


class TestLocalLoginFilterContract:
    """deploy/fail2ban/skolastix-local-login.conf"""

    def _make_local_account(self, db, identifier="a@example.fr", password="CorrectHorse8!"):
        user = User.create(db, {"first_name": "A", "last_name": "Local", "email": identifier})
        UserIdentityProvider.register_local_password(db, user.id, identifier, password)
        db.commit()

    def test_failed_login_line_matches_failregex(self, db_session):
        failregex, _ = _parse_filter("skolastix-local-login.conf")
        self._make_local_account(db_session)

        with _capture("backend.app.core.api.auth_endpoints") as capture:
            with pytest.raises(HTTPException):
                login_local(
                    LocalLoginPayload(identifier="a@example.fr", password="wrong"),
                    _FakeRequest("203.0.113.42"), Response(), db_session,
                )

        lines = _lines(capture)
        assert len(lines) == 1
        assert _matches_one_of(lines[0], failregex), f"ne matche aucune failregex : {lines[0]!r}"

    def test_successful_login_produces_no_matchable_line(self, db_session):
        """Rien à ignorer côté fail2ban pour la connexion locale (contrairement au mot de passe
        maître) : un succès n'est simplement jamais journalisé — voir login_local."""
        self._make_local_account(db_session)

        with _capture("backend.app.core.api.auth_endpoints") as capture:
            login_local(
                LocalLoginPayload(identifier="a@example.fr", password="CorrectHorse8!"),
                _FakeRequest("203.0.113.42"), Response(), db_session,
            )

        assert _lines(capture) == []


class TestPasswordResetFilterContract:
    """
    deploy/fail2ban/skolastix-password-reset.conf — le risque couvert ici n'est pas l'intrusion
    mais l'abus d'envoi (voir le filtre, et auth_endpoints.py::password_reset_request) : une rafale
    de demandes fait classer le domaine expéditeur en indésirable, ce qui casse ensuite TOUS les
    emails de l'instance, liens de réinitialisation légitimes compris.
    """

    def _demandes(self, capture):
        """Ne retient que les lignes de DEMANDE : un envoi d'email en échec (SMTP fictif en test,
        voir instance.yaml) journalise en plus, sans rapport avec ce filtre."""
        return [line for line in _lines(capture) if "Demande de réinitialisation" in line]

    def test_request_line_matches_failregex(self, db_session):
        failregex, _ = _parse_filter("skolastix-password-reset.conf")

        with _capture("backend.app.core.api.auth_endpoints") as capture:
            password_reset_request(
                PasswordResetRequestPayload(identifier="inconnu@example.fr"),
                _FakeRequest("203.0.113.42"),
                BackgroundTasks(),
                db_session,
            )

        lignes = self._demandes(capture)
        assert len(lignes) == 1
        assert _matches_one_of(lignes[0], failregex), f"ne matche aucune failregex : {lignes[0]!r}"

    def test_an_unknown_identifier_is_logged_exactly_like_a_real_one(self, db_session, monkeypatch):
        """Distinguer les deux dans le journal publierait la liste des identifiants valides à qui
        lit ce fichier — exactement ce que la réponse HTTP générique s'attache à cacher."""
        user = User.create(db_session, {"first_name": "A", "last_name": "Local", "email": "connu@example.fr"})
        UserIdentityProvider.register_local_password(db_session, user.id, "connu@example.fr", "CorrectHorse8!")
        db_session.commit()
        # Aucun envoi réel : le SMTP de dev est fictif (voir instance.yaml), la tentative coûterait
        # une résolution DNS et ajouterait une trace sans rapport avec ce que ce test vérifie.
        async def _noop(*args, **kwargs):
            return None
        monkeypatch.setattr("backend.app.core.api.auth_endpoints.send_password_reset_email", _noop)

        with _capture("backend.app.core.api.auth_endpoints") as capture:
            for identifier in ("connu@example.fr", "inconnu@example.fr"):
                tasks = BackgroundTasks()
                password_reset_request(PasswordResetRequestPayload(identifier=identifier), _FakeRequest("203.0.113.42"), tasks, db_session)
                asyncio.run(tasks())

        connu, inconnu = self._demandes(capture)
        # Horodatages retirés : seul le CONTENU du message doit être indiscernable.
        message = lambda ligne: ligne.split("WARNING", 1)[1]
        assert (message(connu).replace(identifier_fingerprint("connu@example.fr"), "X")
                == message(inconnu).replace(identifier_fingerprint("inconnu@example.fr"), "X"))


class TestNoIdentifierInSecurityLogs:
    """Audit d'architecture, SEC-5 point 8 : l'identifiant saisi (une adresse e-mail) n'est plus
    écrit dans les journaux, seulement son empreinte courte (core/log_privacy.py)."""

    def test_failed_login_logs_the_fingerprint_not_the_address(self, db_session):
        with _capture("backend.app.core.api.auth_endpoints") as capture:
            with pytest.raises(HTTPException):
                login_local(
                    LocalLoginPayload(identifier="Personne@Example.fr", password="wrong"),
                    _FakeRequest("203.0.113.42"), Response(), db_session,
                )
        (line,) = _lines(capture)
        assert "personne@example.fr" not in line.lower() and "@" not in line
        assert f"empreinte de l'identifiant : {identifier_fingerprint('personne@example.fr')})" in line

    def test_reset_request_logs_the_fingerprint_not_the_address(self, db_session):
        with _capture("backend.app.core.api.auth_endpoints") as capture:
            password_reset_request(
                PasswordResetRequestPayload(identifier="personne@example.fr"),
                _FakeRequest("203.0.113.42"), BackgroundTasks(), db_session,
            )
        (line,) = [l for l in _lines(capture) if "Demande de réinitialisation" in l]
        assert "@" not in line
        assert identifier_fingerprint("personne@example.fr") in line

    def test_fingerprint_is_short_stable_normalized_and_keyed(self, monkeypatch):
        from backend.app.core import secret_key

        first = identifier_fingerprint("  Personne@Example.fr ")
        assert len(first) == 8 and int(first, 16) >= 0
        assert first == identifier_fingerprint("personne@example.fr")  # mêmes tentatives reliées
        assert first != identifier_fingerprint("autre@example.fr")
        # Clé de l'instance : une autre clé donne une autre empreinte (pas d'inversion par
        # dictionnaire d'adresses sans la clé).
        monkeypatch.setattr(secret_key, "instance_secret_key", lambda: "une-autre-cle")
        assert identifier_fingerprint("personne@example.fr") != first


@pytest.mark.parametrize("filename, message", [
    ("skolastix-local-login.conf",
     "Échec de connexion locale depuis 203.0.113.42 (base : timetable, empreinte de l'identifiant : 3fa9c21b)"),
    ("skolastix-password-reset.conf",
     "Demande de réinitialisation de mot de passe depuis 203.0.113.42 (empreinte de l'identifiant : 3fa9c21b)"),
    # Ancien format (adresse en clair, avant le 2026-12-30) : les lignes déjà écrites restent lues.
    ("skolastix-local-login.conf",
     "Échec de connexion locale depuis 203.0.113.42 (base : timetable, identifiant : a@example.fr)"),
    ("skolastix-password-reset.conf",
     "Demande de réinitialisation de mot de passe depuis 203.0.113.42 (identifiant : a@example.fr)"),
])
@pytest.mark.parametrize("logger_name", ["backend.app.core.api.auth_endpoints", "backend.app.api.auth_endpoints"])
def test_filters_accept_current_and_former_logger_name(filename, message, logger_name):
    """Les routes de connexion vivaient dans `backend/app/api/` jusqu'au 22 décembre 2026 (déplacées
    dans `core/api/`) : le nom du logger, écrit dans chaque ligne, a changé. Les filtres acceptent les
    deux, pour que les lignes écrites avant la mise à jour restent lues. Un filtre installé avant doit
    être recopié : l'ancien ne reconnaît pas le nouveau nom (voir superadmin_doc.md)."""
    failregex, _ = _parse_filter(filename)
    line = f"2026-12-22 10:00:00,000 WARNING [db=timetable] {logger_name}: {message}"
    assert _matches_one_of(line, failregex), line


def test_auth_logger_name_is_the_one_tested():
    from backend.app.core.api import auth_endpoints
    assert auth_endpoints.logger.name == "backend.app.core.api.auth_endpoints"
