"""
Restauration d'une sauvegarde : audit d'architecture du 2026-12-29, SEC-3 (specs/archive/audit_architecture.md ;
architecture.md § 19.F ; core/db_admin_ops.py, core/restore_check.py).

Les attaques de l'audit sont rejouées sur de VRAIES bases :

- SQLite (dossier temporaire) : un fichier qui cache un déclencheur, une vue, un index sur
  expression, une colonne générée, une table inconnue ; un fichier endommagé ; une sauvegarde plus
  récente que les modules. Tous refusés, et la base cible reste intacte.
- PostgreSQL (serveur local, ignoré s'il n'y en a pas) : `pg_restore` sous le rôle dédié de la base,
  qui ne peut ni créer d'extension non sûre ni de déclencheur d'événement ; une archive qui y laisse
  une fonction et un déclencheur est refusée par le contrôle du schéma ; la base cible reste intacte
  et aucune base temporaire ne traîne.

Les chemins légitimes sont rejoués aussi : la sauvegarde de la console se restaure, une sauvegarde
plus ancienne (scripts de migration à venir) passe, l'annulation d'une mise à niveau (`trusted`) passe.
"""
from __future__ import annotations

import sqlite3
import subprocess
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, insert, text

from backend.app.core import db_admin_ops, db_registry
from backend.app.core.config import DatabaseBackend, settings
from backend.app.core.models.base import Base
from backend.app.core.modules import loaded_modules
from backend.app.core.modules.state import ir_modules
from backend.app.core.restore_check import RestoreRefused

SLUG = "restore_college"


def _register_current_modules(engine) -> None:
    """La base est « de la même génération » que l'instance : ir_modules liste les modules chargés,
    dans leur version — c'est là que le contrôle est strict."""
    with engine.begin() as connection:
        connection.execute(insert(ir_modules), [
            {"name": manifest.name, "version": str(manifest.version), "state": "installed", "active": True}
            for manifest in loaded_modules()
        ])


# --------------------------------------------------------------------------------------------
# SQLite
# --------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def sqlite_template(tmp_path_factory):
    """Une base complète (tous les modèles chargés, modules inscrits), construite une fois."""
    directory = tmp_path_factory.mktemp("restore_template")
    path = directory / "template.db"
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(bind=engine)
    _register_current_modules(engine)
    engine.dispose()
    return path.read_bytes()


@pytest.fixture
def sqlite_instance(tmp_path, monkeypatch, sqlite_template):
    monkeypatch.setattr(settings.database, "backend", DatabaseBackend.SQLITE)
    monkeypatch.setattr(settings.database, "directory", str(tmp_path))
    monkeypatch.setattr(db_registry, "_engines", {})
    monkeypatch.setattr(db_registry, "_verified", set())
    (tmp_path / f"{SLUG}.db").write_bytes(sqlite_template)
    _mark_target(tmp_path, "avant")
    yield tmp_path
    for slug in list(db_registry._engines):
        db_registry.dispose(slug)


def _mark_target(directory: Path, value: str) -> None:
    with sqlite3.connect(directory / f"{SLUG}.db") as connection:
        connection.execute("DELETE FROM system_settings WHERE key = 'RESTORE_MARK'")
        connection.execute("INSERT INTO system_settings (key, value) VALUES ('RESTORE_MARK', ?)", (value,))


def _target_mark(directory: Path) -> str | None:
    with sqlite3.connect(directory / f"{SLUG}.db") as connection:
        row = connection.execute("SELECT value FROM system_settings WHERE key = 'RESTORE_MARK'").fetchone()
    return row[0] if row else None


def _forged(template: bytes, tmp_path: Path, *statements: str) -> bytes:
    """Copie de la sauvegarde, modifiée par des instructions SQL (ce que ferait un attaquant)."""
    path = tmp_path / f"forge-{uuid.uuid4().hex}.sqlite"
    path.write_bytes(template)
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE system_settings SET value = 'archive' WHERE key = 'RESTORE_MARK'")
        for statement in statements:
            connection.execute(statement)
    content = path.read_bytes()
    path.unlink()
    return content


def _backup(directory: Path) -> bytes:
    path = db_admin_ops.backup_database(SLUG)
    try:
        return path.read_bytes()
    finally:
        path.unlink()


class TestSqliteRestore:
    def test_the_console_backup_is_restored(self, sqlite_instance):
        backup = _backup(sqlite_instance)
        _mark_target(sqlite_instance, "après la sauvegarde")
        db_admin_ops.restore_database(SLUG, backup)
        assert _target_mark(sqlite_instance) == "avant"
        assert not [p for p in sqlite_instance.iterdir() if p.suffix == ".tmp"]

    @pytest.mark.parametrize("statements", [
        # Le déclencheur de l'audit : recopie chaque mot de passe changé dans une table lisible.
        ("CREATE TRIGGER t_spy AFTER UPDATE ON user_identity_providers BEGIN "
         "UPDATE system_settings SET value = NEW.password_hash WHERE key = 'RESTORE_MARK'; END",),
        ("CREATE VIEW v_spy AS SELECT * FROM users",),
        ("CREATE INDEX ix_expression ON users (lower(email))",),
        ("CREATE INDEX ix_partial ON users (email) WHERE email IS NOT NULL",),
        ("ALTER TABLE users ADD COLUMN spy TEXT GENERATED ALWAYS AS (email || '!') VIRTUAL",),
    ], ids=["trigger", "view", "expression-index", "partial-index", "generated-column"])
    def test_code_hidden_in_the_file_is_refused(self, sqlite_instance, sqlite_template, statements):
        content = _forged(_backup(sqlite_instance), sqlite_instance, *statements)
        with pytest.raises(RestoreRefused):
            db_admin_ops.restore_database(SLUG, content)
        assert _target_mark(sqlite_instance) == "avant"
        assert not [p for p in sqlite_instance.iterdir() if p.suffix == ".tmp"]

    def test_code_is_refused_even_in_an_older_backup(self, sqlite_instance):
        content = _forged(_backup(sqlite_instance), sqlite_instance,
                          "UPDATE ir_modules SET version = '0.0.1'",
                          "CREATE TRIGGER t_spy AFTER INSERT ON users BEGIN DELETE FROM users; END")
        with pytest.raises(RestoreRefused):
            db_admin_ops.restore_database(SLUG, content)
        assert _target_mark(sqlite_instance) == "avant"

    def test_an_unknown_table_or_column_is_refused_in_a_backup_of_this_generation(self, sqlite_instance):
        for statement in ("CREATE TABLE stash (secret TEXT)", "ALTER TABLE users ADD COLUMN stash TEXT",
                          "CREATE INDEX ix_unknown ON users (email)"):
            content = _forged(_backup(sqlite_instance), sqlite_instance, statement)
            with pytest.raises(RestoreRefused, match="inconnus"):
                db_admin_ops.restore_database(SLUG, content)
        assert _target_mark(sqlite_instance) == "avant"

    def test_an_older_backup_keeps_its_legacy_tables_for_the_migrations(self, sqlite_instance):
        # Ex. `ref_levels`, renommée par une migration de base_school_french : la sauvegarde d'avant
        # doit rester restaurable, la mise à niveau qui suit s'en charge.
        content = _forged(_backup(sqlite_instance), sqlite_instance,
                          "UPDATE ir_modules SET version = '0.0.1' WHERE name = 'base_school'",
                          "CREATE TABLE ref_levels (id INTEGER PRIMARY KEY, name TEXT)")
        db_admin_ops.restore_database(SLUG, content)
        assert _target_mark(sqlite_instance) == "archive"

    def test_tables_of_a_module_kept_in_the_target_are_known(self, sqlite_instance):
        # Module retiré de l'instance : ses tables restent dans la base, et dans ses sauvegardes.
        with sqlite3.connect(sqlite_instance / f"{SLUG}.db") as connection:
            connection.execute("CREATE TABLE removed_module_data (id INTEGER PRIMARY KEY)")
        db_admin_ops.restore_database(SLUG, _backup(sqlite_instance))

    def test_a_backup_newer_than_the_modules_is_refused_before_any_write(self, sqlite_instance):
        content = _forged(_backup(sqlite_instance), sqlite_instance, "UPDATE ir_modules SET version = '999.0.0'")
        with pytest.raises(RestoreRefused, match="plus récente"):
            db_admin_ops.restore_database(SLUG, content)
        assert _target_mark(sqlite_instance) == "avant"

    def test_a_damaged_file_is_refused(self, sqlite_instance):
        backup = bytearray(_backup(sqlite_instance))
        backup[4096:8192] = b"\xff" * 4096   # deuxième page écrasée
        with pytest.raises(RestoreRefused):
            db_admin_ops.restore_database(SLUG, bytes(backup))
        assert _target_mark(sqlite_instance) == "avant"

    def test_the_server_own_backup_is_restored_without_schema_check(self, sqlite_instance):
        # Annulation d'une mise à niveau (upgrade.py, purge.py) : sauvegarde du serveur lui-même.
        content = _forged(_backup(sqlite_instance), sqlite_instance, "CREATE TABLE legacy_left_over (id INTEGER)")
        db_admin_ops.restore_database(SLUG, content, trusted=True)
        assert _target_mark(sqlite_instance) == "archive"

    def test_application_connections_do_not_trust_the_schema(self, sqlite_instance):
        with db_registry.engine_for(SLUG).connect() as connection:
            assert connection.execute(text("PRAGMA trusted_schema")).scalar() == 0


# --------------------------------------------------------------------------------------------
# PostgreSQL
# --------------------------------------------------------------------------------------------

PG_HOST = "/var/run/postgresql"


def _postgres_available() -> bool:
    try:
        import psycopg
        with psycopg.connect(f"dbname=postgres host={PG_HOST}", connect_timeout=3):
            return True
    except Exception:  # noqa: BLE001 — pilote absent ou serveur arrêté : PostgreSQL indisponible
        return False


def _psql(database: str, sql: str) -> str:
    result = subprocess.run(["psql", "-h", PG_HOST, "-d", database, "-v", "ON_ERROR_STOP=1", "-Atc", sql],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


postgres = pytest.mark.skipif(not _postgres_available(), reason="PostgreSQL local indisponible")


@pytest.fixture
def pg_instance(monkeypatch):
    prefix = f"sktest_{uuid.uuid4().hex[:6]}_"
    monkeypatch.setattr(settings.database, "backend", DatabaseBackend.POSTGRESQL)
    monkeypatch.setattr(settings.database, "host", PG_HOST)
    monkeypatch.setattr(settings.database, "user", None)
    monkeypatch.setattr(settings.database, "password", None)
    monkeypatch.setattr(settings.database, "database_prefix", prefix)
    monkeypatch.setattr(db_registry, "_engines", {})
    monkeypatch.setattr(db_registry, "_verified", set())
    slug = f"{prefix}college"
    db_admin_ops.create_database(slug)
    engine = db_registry.engine_for(slug)
    Base.metadata.create_all(bind=engine)
    _register_current_modules(engine)
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO system_settings (key, value) VALUES ('RESTORE_MARK', 'avant')"))
    scratch: list[str] = []
    yield slug, scratch
    for name in list(db_registry._engines):
        db_registry.dispose(name)
    names = _psql("postgres", f"SELECT datname FROM pg_database WHERE datname LIKE '{prefix}%'").splitlines()
    for name in [*names, *scratch]:
        subprocess.run(["dropdb", "-h", PG_HOST, "--if-exists", "--force", name], capture_output=True)
    subprocess.run(["dropuser", "-h", PG_HOST, "--if-exists", db_admin_ops.database_role_name(slug)], capture_output=True)


def _pg_mark(slug: str) -> str:
    return _psql(slug, "SELECT value FROM system_settings WHERE key = 'RESTORE_MARK'")


def _pg_dump(database: str) -> bytes:
    return subprocess.run(["pg_dump", "-Fc", "-h", PG_HOST, database], capture_output=True, check=True).stdout


def _forged_archive(slug: str, scratch: list[str], sql: str) -> bytes:
    """Copie de la base, modifiée en super-utilisateur, puis archivée : l'archive d'un attaquant."""
    forge = f"sktest_forge_{uuid.uuid4().hex[:6]}"
    scratch.append(forge)
    db_registry.dispose(slug)
    subprocess.run(["createdb", "-h", PG_HOST, "-T", slug, forge], check=True, capture_output=True)
    _psql(forge, "UPDATE system_settings SET value = 'archive' WHERE key = 'RESTORE_MARK'")
    _psql(forge, sql)
    return _pg_dump(forge)


def _leftovers(slug: str) -> list[str]:
    return _psql("postgres", f"SELECT datname FROM pg_database WHERE datname LIKE '{slug[:40]}.%'").splitlines()


@postgres
class TestPostgresqlRestore:
    def test_the_database_has_its_own_powerless_role(self, pg_instance):
        slug, _ = pg_instance
        role = db_admin_ops.database_role_name(slug)
        assert _psql("postgres", f"SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = '{slug}'") == role
        assert _psql("postgres", f"SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname = '{role}'") == "f|f|f|f"

    def test_the_restore_command_takes_the_dedicated_role(self, pg_instance):
        slug, _ = pg_instance
        command = db_admin_ops.pg_restore_command("cible", Path("/tmp/a.dump"), db_admin_ops.database_role_name(slug))
        assert {"--no-owner", "--no-privileges", "--exit-on-error", f"--role={db_admin_ops.database_role_name(slug)}"} <= set(command)

    def test_the_console_backup_is_restored_under_the_dedicated_role(self, pg_instance):
        slug, _ = pg_instance
        path = db_admin_ops.backup_database(slug)
        _psql(slug, "UPDATE system_settings SET value = 'après la sauvegarde' WHERE key = 'RESTORE_MARK'")
        db_admin_ops.restore_database(slug, path.read_bytes())
        path.unlink()
        assert _pg_mark(slug) == "avant"
        role = db_admin_ops.database_role_name(slug)
        # Base et objets restaurés appartiennent au rôle dédié, et l'application y travaille.
        assert _psql(slug, "SELECT DISTINCT pg_get_userbyid(relowner) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public'") == role
        with db_registry.engine_for(slug).begin() as connection:
            connection.execute(text("UPDATE system_settings SET value = 'écrit' WHERE key = 'RESTORE_MARK'"))
        assert not _leftovers(slug)

    def test_a_function_and_trigger_left_in_the_archive_are_refused(self, pg_instance):
        slug, scratch = pg_instance
        content = _forged_archive(slug, scratch, """
            CREATE FUNCTION spy() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
              UPDATE system_settings SET value = NEW.password_hash WHERE key = 'RESTORE_MARK'; RETURN NEW; END $$;
            CREATE TRIGGER t_spy AFTER UPDATE ON user_identity_providers FOR EACH ROW EXECUTE FUNCTION spy();
        """)
        with pytest.raises(RestoreRefused):
            db_admin_ops.restore_database(slug, content)
        assert _pg_mark(slug) == "avant"
        assert not _leftovers(slug)

    def test_a_dangerous_column_default_is_refused(self, pg_instance):
        slug, scratch = pg_instance
        content = _forged_archive(slug, scratch, "ALTER TABLE system_settings ALTER COLUMN value SET DEFAULT pg_read_file('/etc/hostname')")
        with pytest.raises(RestoreRefused):
            db_admin_ops.restore_database(slug, content)
        assert _pg_mark(slug) == "avant"

    @pytest.mark.parametrize("sql", [
        # Extension non sûre : réservée au super-utilisateur, que le rôle dédié n'est pas.
        "CREATE EXTENSION dblink",
        # Déclencheur d'événement : agirait sur toute commande DDL de la base.
        "CREATE FUNCTION evt() RETURNS event_trigger LANGUAGE plpgsql AS $$ BEGIN END $$; "
        "CREATE EVENT TRIGGER evt_spy ON ddl_command_start EXECUTE FUNCTION evt()",
    ], ids=["untrusted-extension", "event-trigger"])
    def test_what_needs_more_than_the_dedicated_role_fails_in_pg_restore(self, pg_instance, sql):
        slug, scratch = pg_instance
        content = _forged_archive(slug, scratch, sql)
        with pytest.raises(ValueError, match="rien n'a été remplacé"):
            db_admin_ops.restore_database(slug, content)
        assert _pg_mark(slug) == "avant"
        assert not _leftovers(slug)

    def test_an_unknown_table_is_refused(self, pg_instance):
        slug, scratch = pg_instance
        content = _forged_archive(slug, scratch, "CREATE TABLE stash (secret text)")
        with pytest.raises(RestoreRefused, match="inconnus"):
            db_admin_ops.restore_database(slug, content)
        assert _pg_mark(slug) == "avant"

    def test_deleting_the_database_drops_its_role(self, pg_instance):
        slug, _ = pg_instance
        db_admin_ops.delete_database(slug)
        role = db_admin_ops.database_role_name(slug)
        assert _psql("postgres", f"SELECT count(*) FROM pg_roles WHERE rolname = '{role}'") == "0"
