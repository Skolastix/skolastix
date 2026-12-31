"""
Console d'instance : les deux failles critiques de l'audit d'architecture du 2026-12-29
(specs/archive/audit_architecture.md, SEC-1 et SEC-2), rejouées sur de VRAIES bases SQLite, dans un dossier
temporaire, à travers les routes HTTP (api/instance_endpoints.py).

- SEC-1 : l'administrateur d'une base A donne à son compte local l'identifiant de l'administrateur
  d'une base B, puis vise B dans la console (sauvegarde, restauration, suppression). Refusé : une
  identité locale ne vaut que dans la base où son mot de passe a été vérifié
  (instance_session.py::identity_valid_in), pour la console comme pour les données.
- SEC-2 : un nom de base inconnu ou hors motif, reçu d'une route, ne doit jamais ouvrir de
  connexion. Avant le correctif, `GET …/zz_fantome/modules` créait `zz_fantome.db`, un nom hors
  motif faisait ensuite échouer la liste des bases, et sur PostgreSQL un nom encodé déplaçait la
  connexion vers un autre hôte (db_registry.engine_for, config.py::build_database_url).

Les chemins légitimes qui créent une base (création, duplication, restauration, suppression) sont
rejoués eux aussi : ils doivent continuer de marcher avec un registre qui refuse les bases
inconnues.
"""
import pytest
from fastapi.testclient import TestClient

from backend.app.core import db_admin_ops, db_registry
from backend.app.core.config import DatabaseBackend, build_database_url, settings
from backend.app.core.db_registry import UnknownDatabaseError
from backend.app.core.instance_admin import identity_exists_in, is_db_admin
from backend.app.core.instance_session import InstanceSession, identity_valid_in, require_instance_session
from backend.app.core.master_auth import MASTER_PROVIDER_KEY, MASTER_SUBJECT
from backend.app.core.models import ResGroup, User, UserIdentityProvider
from backend.app.core.models.base import Base
from backend.app.main import app

BASE_A = "sec_base_a"
BASE_B = "sec_base_b"
ADMIN_B = "admin-b@b.fr"
FEDERATED_SUBJECT = "sub-admin-b"
SQLITE_HEADER = b"SQLite format 3\x00"


def _seed_admin(slug: str, provider_key: str, subject: str) -> None:
    """Un compte membre du groupe « Admin » dans la base `slug`."""
    db = db_registry.sessionmaker_for(slug)()
    try:
        user = User.create(db, {"first_name": "Admin", "last_name": slug, "email": f"{slug}@example.fr"})
        UserIdentityProvider.create(db, {"user_id": user.id, "provider_key": provider_key, "external_subject": subject})
        admin = db.query(ResGroup).filter(ResGroup.name == "Admin").first()
        if admin is None:
            ResGroup.create(db, {"name": "Admin", "user_ids": [user.id]})
        else:
            admin.update(db, {"user_ids": [*(u.id for u in admin.users), user.id]})
        db.commit()
    finally:
        db.close()


@pytest.fixture
def instance_dir(tmp_path, monkeypatch):
    """
    Instance SQLite à deux bases, A et B, dans un dossier temporaire. Le registre des bases est
    isolé (caches remplacés, moteurs fermés à la fin) : rien ne fuit vers les bases du dépôt.

    - A : son administrateur a RENOMMÉ son compte local en `admin-b@b.fr` (un PATCH générique
      autorisé à tout administrateur de base, étape 1 de la démonstration de l'audit) ;
    - B : son administrateur local `admin-b@b.fr`, et un administrateur fédéré.
    """
    monkeypatch.setattr(settings.database, "backend", DatabaseBackend.SQLITE)
    monkeypatch.setattr(settings.database, "directory", str(tmp_path))
    monkeypatch.setattr(db_registry, "_engines", {})
    monkeypatch.setattr(db_registry, "_verified", set())
    for slug in (BASE_A, BASE_B):
        db_admin_ops.create_database(slug)
        Base.metadata.create_all(bind=db_registry.engine_for(slug))
    _seed_admin(BASE_A, "local", ADMIN_B)
    _seed_admin(BASE_B, "local", ADMIN_B)
    _seed_admin(BASE_B, "educonnect", FEDERATED_SUBJECT)
    yield tmp_path
    for slug in list(db_registry._engines):
        db_registry.dispose(slug)


@pytest.fixture
def as_identity():
    """Fixe l'identité de la session d'instance (le cookie signé est testé ailleurs)."""
    def _set(session: InstanceSession) -> TestClient:
        app.dependency_overrides[require_instance_session] = lambda: session
        return TestClient(app)
    yield _set
    app.dependency_overrides.pop(require_instance_session, None)


@pytest.fixture(autouse=True)
def _no_named_super_admin(monkeypatch):
    monkeypatch.setattr(settings, "super_admins", [])


LOCAL_ADMIN_OF_A = InstanceSession(provider_key="local", subject=ADMIN_B, db_slug=BASE_A)
LOCAL_ADMIN_OF_B = InstanceSession(provider_key="local", subject=ADMIN_B, db_slug=BASE_B)
FEDERATED_ADMIN_OF_B = InstanceSession(provider_key="educonnect", subject=FEDERATED_SUBJECT)
FEDERATED_STRANGER = InstanceSession(provider_key="educonnect", subject="quelqu-un")
MASTER = InstanceSession(provider_key=MASTER_PROVIDER_KEY, subject=MASTER_SUBJECT)


def _restore_payload(content: bytes, confirm: str) -> dict:
    import base64
    return {"confirm": confirm, "file": {"filename": "s.db", "data_base64": base64.b64encode(content).decode("ascii")}}


def _files(directory) -> set[str]:
    return {p.name for p in directory.iterdir()}


class TestIdentityValidIn:
    """La règle unique, partagée par current_db_user et la console."""

    def test_a_local_identity_is_valid_only_in_its_own_database(self):
        assert identity_valid_in(LOCAL_ADMIN_OF_A, BASE_A) is True
        assert identity_valid_in(LOCAL_ADMIN_OF_A, BASE_B) is False

    def test_a_local_identity_without_database_is_valid_nowhere(self):
        assert identity_valid_in(InstanceSession(provider_key="local", subject=ADMIN_B), BASE_A) is False

    def test_a_federated_identity_is_not_bound_to_a_database(self):
        assert identity_valid_in(FEDERATED_ADMIN_OF_B, BASE_A) is True
        assert identity_valid_in(FEDERATED_ADMIN_OF_B, BASE_B) is True

    def test_the_master_password_is_valid_in_no_database(self):
        assert identity_valid_in(MASTER, BASE_A) is False


class TestSec1LocalIdentityOfAnotherDatabase:
    """Démonstration de l'audit : l'administrateur de A, renommé `admin-b@b.fr`, vise B."""

    def test_the_backup_of_the_other_database_is_refused(self, instance_dir, as_identity):
        response = as_identity(LOCAL_ADMIN_OF_A).get(f"/api/instance/admin/databases/{BASE_B}/backup")

        assert response.status_code == 403  # 200 et 5,2 Mo avant le correctif

    def test_the_restore_of_the_other_database_is_refused(self, instance_dir, as_identity):
        before = (instance_dir / f"{BASE_B}.db").read_bytes()

        response = as_identity(LOCAL_ADMIN_OF_A).post(
            f"/api/instance/admin/databases/{BASE_B}/restore", json=_restore_payload(SQLITE_HEADER, BASE_B),
        )

        assert response.status_code == 403
        assert (instance_dir / f"{BASE_B}.db").read_bytes() == before

    def test_the_deletion_of_the_other_database_is_refused(self, instance_dir, as_identity):
        response = as_identity(LOCAL_ADMIN_OF_A).delete(f"/api/instance/admin/databases/{BASE_B}?confirm={BASE_B}")

        assert response.status_code == 403
        assert (instance_dir / f"{BASE_B}.db").exists()

    def test_the_other_database_is_not_listed(self, instance_dir, as_identity):
        response = as_identity(LOCAL_ADMIN_OF_A).get("/api/instance/admin/databases")

        assert response.status_code == 200
        assert response.json()["databases"] == [BASE_A]

    def test_the_checks_themselves_refuse_without_opening_the_database(self, instance_dir):
        assert is_db_admin(LOCAL_ADMIN_OF_A, BASE_B) is False
        assert identity_exists_in(LOCAL_ADMIN_OF_A, BASE_B) is False

    def test_the_genuine_local_admin_still_administers_its_own_database(self, instance_dir, as_identity):
        client = as_identity(LOCAL_ADMIN_OF_A)

        backup = client.get(f"/api/instance/admin/databases/{BASE_A}/backup")

        assert backup.status_code == 200
        assert backup.content.startswith(SQLITE_HEADER)
        assert client.get("/api/instance/admin/databases").json()["databases"] == [BASE_A]
        assert as_identity(LOCAL_ADMIN_OF_B).get(f"/api/instance/admin/databases/{BASE_B}/backup").status_code == 200

    def test_a_federated_admin_keeps_its_behaviour(self, instance_dir, as_identity):
        client = as_identity(FEDERATED_ADMIN_OF_B)

        assert client.get(f"/api/instance/admin/databases/{BASE_B}/backup").status_code == 200
        assert client.get(f"/api/instance/admin/databases/{BASE_A}/backup").status_code == 403
        assert client.get("/api/instance/admin/databases").json()["databases"] == [BASE_B]


class TestSec2DatabaseNameValidatedBeforeAnyConnection:
    """Un nom inconnu ou hors motif n'ouvre jamais de connexion, donc ne crée jamais de fichier."""

    PROBES = [
        "zz_fantome",                 # nom valide mais inconnu : créait zz_fantome.db
        "a%20b%20c",                  # hors motif : apparaissait ensuite dans la liste, qui plantait
        "x%3Fhost%3D203.0.113.9",     # PostgreSQL : redirigeait la connexion vers un autre hôte
        "timetable",                  # base par défaut, absente de cette instance
    ]

    @pytest.mark.parametrize("probe", PROBES)
    def test_any_authenticated_session_gets_a_403_and_no_database(self, instance_dir, as_identity, probe):
        before = _files(instance_dir)

        response = as_identity(FEDERATED_STRANGER).get(f"/api/instance/admin/databases/{probe}/modules")

        # 403 comme pour une base existante qu'on n'administre pas : pas de sondage des noms.
        assert response.status_code == 403
        assert _files(instance_dir) == before
        assert set(db_registry._engines) <= {BASE_A, BASE_B}

    @pytest.mark.parametrize("probe", PROBES)
    def test_the_super_admin_gets_a_404_and_no_database(self, instance_dir, as_identity, probe):
        before = _files(instance_dir)
        client = as_identity(MASTER)

        for response in (
            client.get(f"/api/instance/admin/databases/{probe}/modules"),
            client.get(f"/api/instance/admin/databases/{probe}/backup"),
            client.delete(f"/api/instance/admin/databases/{probe}?confirm={probe}"),
        ):
            assert response.status_code == 404
        assert _files(instance_dir) == before
        assert set(db_registry._engines) <= {BASE_A, BASE_B}

    def test_the_admin_of_another_database_cannot_create_one_either(self, instance_dir, as_identity):
        before = _files(instance_dir)

        response = as_identity(LOCAL_ADMIN_OF_A).get("/api/instance/admin/databases/zz_fantome/modules")

        assert response.status_code == 403
        assert _files(instance_dir) == before

    @pytest.mark.parametrize("name", ["zz_fantome", "a b c", "../evil", "base\n", "x?host=203.0.113.9", ""])
    def test_the_registry_itself_refuses_an_unknown_or_invalid_name(self, instance_dir, name):
        """Dernier rempart : une route qui oublierait son contrôle ne crée toujours rien."""
        before = _files(instance_dir)

        with pytest.raises(UnknownDatabaseError):
            db_registry.engine_for(name)
        with pytest.raises(UnknownDatabaseError):
            db_registry.sessionmaker_for(name)

        assert _files(instance_dir) == before
        assert name not in db_registry._engines

    def test_the_registry_error_is_a_404_not_a_500(self):
        from backend.app.core.errors import AppError

        error = UnknownDatabaseError("x")
        assert isinstance(error, AppError) and error.status == 404 and error.code == "NOT_FOUND"
        assert "x" not in error.message  # le nom reçu n'est jamais cité

    def test_the_database_list_survives_a_phantom_and_an_invalid_file(self, instance_dir, as_identity):
        """Bases déjà fabriquées par l'attaque avant le correctif : un fichier vide au nom valide, un
        fichier au nom hors motif. La liste ne doit plus planter, ni pour la console ni pour le
        sélecteur de base des comptes fédérés."""
        (instance_dir / "zz_fantome.db").touch()
        (instance_dir / "a b c.db").touch()

        assert "a b c" not in db_registry.known_slugs()

        super_admin = as_identity(MASTER).get("/api/instance/admin/databases")
        assert super_admin.status_code == 200
        assert super_admin.json()["databases"] == [BASE_A, BASE_B, "zz_fantome"]

        federated = as_identity(FEDERATED_ADMIN_OF_B)
        listed = federated.get("/api/instance/admin/databases")
        assert listed.status_code == 200
        assert listed.json()["databases"] == [BASE_B]
        selector = federated.get("/api/instance/my-databases")
        assert selector.status_code == 200
        assert [d["slug"] for d in selector.json()["databases"]] == [BASE_B]

    def test_a_deleted_database_cannot_be_reopened_by_its_name(self, instance_dir, as_identity):
        client = as_identity(MASTER)

        assert client.delete(f"/api/instance/admin/databases/{BASE_A}?confirm={BASE_A}").status_code == 200

        assert not (instance_dir / f"{BASE_A}.db").exists()
        assert client.get(f"/api/instance/admin/databases/{BASE_A}/backup").status_code == 404
        assert not (instance_dir / f"{BASE_A}.db").exists()


class TestPostgresUrlIsBuiltByComponents:
    """`URL.create` : le nom de base n'est jamais qu'un nom de base (analyse hors ligne, sans
    connexion — l'audit l'avait faite de la même façon)."""

    @pytest.fixture
    def postgres_settings(self, monkeypatch):
        monkeypatch.setattr(settings.database, "backend", DatabaseBackend.POSTGRESQL)
        monkeypatch.setattr(settings.database, "host", "db.interne")
        monkeypatch.setattr(settings.database, "port", 5432)
        monkeypatch.setattr(settings.database, "user", "skolastix")
        monkeypatch.setattr(settings.database, "password", "p@ss/w:rd")

    def _connect_args(self, url) -> dict:
        from sqlalchemy import create_engine
        engine = create_engine(url)
        try:
            return engine.dialect.create_connect_args(url)[1]
        finally:
            engine.dispose()

    def test_an_encoded_name_no_longer_redirects_the_connection(self, postgres_settings):
        args = self._connect_args(build_database_url("x?host=203.0.113.9"))

        assert args["host"] == "db.interne"
        assert args["dbname"] == "x?host=203.0.113.9"

    def test_a_password_with_reserved_characters_is_kept_intact(self, postgres_settings):
        args = self._connect_args(build_database_url("skolastix_college"))

        assert args["password"] == "p@ss/w:rd"
        assert args["user"] == "skolastix"
        assert args["dbname"] == "skolastix_college"

    def test_a_unix_socket_host_is_passed_as_such(self, postgres_settings, monkeypatch):
        monkeypatch.setattr(settings.database, "host", "/var/run/postgresql")

        args = self._connect_args(build_database_url("skolastix_college"))

        assert args["host"] == "/var/run/postgresql"
        assert args["dbname"] == "skolastix_college"


class TestLegitimateDatabaseCreationPaths:
    """Création, duplication, restauration et suppression par la console : elles créent ou
    remplacent une base, et doivent continuer de marcher avec un registre qui refuse les bases
    inconnues (la base est créée physiquement d'abord, puis ouverte)."""

    def test_create_duplicate_restore_delete(self, instance_dir, as_identity):
        client = as_identity(MASTER)

        created = client.post("/api/instance/admin/databases", json={
            "slug": "sec_nouvelle", "admin_email": "direction@example.fr", "label": "Nouvelle",
        })
        assert created.status_code == 200, created.text
        assert (instance_dir / "sec_nouvelle.db").stat().st_size > 0
        listed = client.get("/api/instance/admin/databases").json()
        assert "sec_nouvelle" in listed["databases"]
        assert listed["labels"]["sec_nouvelle"] == "Nouvelle"

        duplicated = client.post("/api/instance/admin/databases/sec_nouvelle/duplicate", json={
            "new_slug": "sec_copie", "label": "Copie",
        })
        assert duplicated.status_code == 200, duplicated.text
        assert client.get("/api/instance/admin/databases").json()["labels"]["sec_copie"] == "Copie"

        backup = client.get("/api/instance/admin/databases/sec_nouvelle/backup")
        assert backup.status_code == 200
        restored = client.post(
            "/api/instance/admin/databases/sec_copie/restore", json=_restore_payload(backup.content, "sec_copie"),
        )
        assert restored.status_code == 200, restored.text
        assert client.get("/api/instance/admin/databases").json()["labels"]["sec_copie"] == "Nouvelle"
        assert client.get("/api/instance/admin/databases/sec_copie/modules").status_code == 200

        assert client.delete("/api/instance/admin/databases/sec_copie?confirm=sec_copie").status_code == 200
        assert not (instance_dir / "sec_copie.db").exists()
        assert "sec_copie" not in client.get("/api/instance/admin/databases").json()["databases"]

    def test_an_invalid_name_is_refused_at_creation(self, instance_dir, as_identity):
        before = _files(instance_dir)

        response = as_identity(MASTER).post("/api/instance/admin/databases", json={
            "slug": "base\n", "admin_email": "direction@example.fr",
        })

        assert response.status_code == 400
        assert _files(instance_dir) == before

    def test_an_existing_database_is_never_overwritten_at_creation(self, instance_dir):
        with pytest.raises(FileExistsError):
            db_admin_ops.create_database(BASE_A)
