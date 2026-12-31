"""
Mise à niveau des bases existantes par les modules (voir specs/archive/plan_modularite.md § 5.4 et 5.6,
architecture.md § 28.C) — critère du lot 2 : une base créée avant un module est mise à niveau, en
SQLite ET en PostgreSQL, sans rejouer son installation.

Chaque étape tourne dans un processus séparé (la liste des modules est figée pour un processus),
avec sa propre configuration d'instance, sur une copie du module de test `demo_upgrade` dont on fait
varier la version d'une étape à l'autre.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
import yaml

from backend.app.core.modules import ModuleError
from backend.app.core.modules.instance_file import available_modules, ensure_modules_line, ensure_setting
from backend.app.core.modules.manifest import read_manifest
from backend.app.core.modules.upgrade import compute_plan

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "module_fixtures"


def _postgres_available() -> bool:
    try:
        import psycopg
        with psycopg.connect("dbname=postgres host=/var/run/postgresql", connect_timeout=3):
            return True
    except Exception:  # noqa: BLE001 — pilote absent ou serveur arrêté : PostgreSQL indisponible
        return False


STEP_SCRIPT = r'''
import json, sys
from sqlalchemy import inspect, text
command = json.loads(sys.argv[1])
from backend.app.core import db_registry, db_admin_ops
result = {}
slug = command["slug"]
if command["action"] == "create":
    db_admin_ops.create_database(slug)
    from backend.app.core.init_db import init_prod_data
    init_prod_data(slug=slug)
elif command["action"] == "make_legacy":
    # Base d'avant les modules : ni table ir_modules, ni colonne module ; une saisie
    # d'administrateur et un réglage supprimé par l'établissement, qui doivent survivre.
    engine = db_registry.engine_for(slug)
    with engine.begin() as c:
        c.execute(text("DROP TABLE ir_modules"))
        c.execute(text("ALTER TABLE ir_model_access DROP COLUMN module"))
        c.execute(text("ALTER TABLE res_groups DROP COLUMN module"))
        c.execute(text("DELETE FROM system_settings WHERE key = 'GROUP_NAME_SEPARATOR'"))
        c.execute(text("INSERT INTO res_groups (name, is_system_generated) VALUES ('Vie scolaire', false)"))
        gid = c.execute(text("SELECT id FROM res_groups WHERE name = 'Vie scolaire'")).scalar()
        c.execute(text("INSERT INTO ir_model_access (model, group_id, perm_read, perm_write, perm_create, perm_unlink, is_system_generated) VALUES ('students', :g, true, false, false, false, false)"), {"g": gid})
elif command["action"] == "ensure":
    # Chemin du serveur (démarrage, première requête) : verrou compris — une mise à niveau qui
    # échoue ne doit ni bloquer le processus ni laisser la base modifiée.
    from backend.app.core.modules.upgrade import DatabaseUnavailable, ensure_database_ready
    try:
        ensure_database_ready(slug)
        result["error"] = None
    except DatabaseUnavailable as unavailable:
        result["error"] = unavailable.code
elif command["action"] == "upgrade":
    from backend.app.core.modules.upgrade import upgrade_database
    try:
        plan = upgrade_database(slug)
        result["needed"] = plan.needed
        result["legacy"] = plan.legacy
    except Exception as error:
        result["error"] = str(error)
engine = db_registry.engine_for(slug)
with engine.connect() as c:
    tables = set(inspect(c).get_table_names())
    result["tables"] = sorted(t for t in tables if t.startswith("demo_") or t == "ir_modules")
    result["material_columns"] = [col["name"] for col in inspect(c).get_columns("materials")]
    if "ir_modules" in tables:
        result["ir_modules"] = [list(r) for r in c.execute(text("SELECT name, version, state FROM ir_modules ORDER BY name"))]
    has_module = "module" in [col["name"] for col in inspect(c).get_columns("ir_model_access")]
    cols = "a.id, g.name, a.model, a.perm_read, a.perm_write, a.perm_create, a.perm_unlink, a.domain" + (", a.module" if has_module else "")
    result["rights"] = [list(r) for r in c.execute(text(f"SELECT {cols} FROM ir_model_access a JOIN res_groups g ON g.id = a.group_id ORDER BY a.id"))]
    result["settings"] = [list(r) for r in c.execute(text("SELECT id, key FROM system_settings ORDER BY id"))]
    result["implied"] = [list(r) for r in c.execute(text("SELECT g.name, i.name FROM res_group_implied x JOIN res_groups g ON g.id = x.group_id JOIN res_groups i ON i.id = x.implied_group_id"))]
    if "demo_gadgets" in tables:
        result["gadgets"] = [list(r) for r in c.execute(text("SELECT code, label FROM demo_gadgets ORDER BY code"))]
        result["logs"] = [r[0] for r in c.execute(text("SELECT event FROM demo_upgrade_logs ORDER BY id"))]
db_registry.dispose(slug)
print("RESULT=" + json.dumps(result, ensure_ascii=False, default=str))
'''


class Instance:
    """Une instance de test : dossier de travail, configuration, copie du module demo_upgrade."""

    def __init__(self, root: Path, backend: str):
        self.root = root
        self.backend = backend
        self.modules_dir = root / "modules"
        shutil.copytree(FIXTURES / "demo_upgrade", self.modules_dir / "demo_upgrade")
        (root / "db").mkdir()
        self.prefix = f"klepsydrix_t{uuid.uuid4().hex[:8]}_"
        self.config_path = root / "instance.yaml"
        self.set_version("1.0.0")

    def set_version(self, version: str) -> None:
        module = self.modules_dir / "demo_upgrade"
        manifest = module / "__manifest__.py"
        manifest.write_text(manifest.read_text(encoding="utf-8").replace(
            next(line for line in manifest.read_text(encoding="utf-8").splitlines() if '"version"' in line),
            f'    "version": "{version}",',
        ), encoding="utf-8")
        source = FIXTURES / "demo_upgrade" / "migrations"
        target = module / "migrations"
        shutil.rmtree(target)
        target.mkdir()
        (target / "__init__.py").write_text("", encoding="utf-8")
        for child in source.iterdir():
            if child.is_dir() and child.name.startswith("v") and tuple(map(int, child.name[1:].split("_"))) <= tuple(map(int, version.split("."))):
                shutil.copytree(child, target / child.name)

    def configure(self, modules: list[str]) -> None:
        config = yaml.safe_load((REPO_ROOT / "instance.example.yaml").read_text(encoding="utf-8")) or {}
        if self.backend == "sqlite":
            config["database"] = {"backend": "sqlite", "directory": str(self.root / "db")}
        else:
            config["database"] = {"backend": "postgresql", "host": "/var/run/postgresql", "user": os.environ.get("USER", "ubuntu"),
                                  "database_prefix": self.prefix}
        config["secret_key"] = "tests-only-not-a-secret"
        config["modules"] = modules
        config["modules_paths"] = [str(self.modules_dir)]
        config.pop("logging", None)
        self.config_path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")

    @property
    def slug(self) -> str:
        return "college" if self.backend == "sqlite" else f"{self.prefix}college"

    def run(self, action: str, modules: list[str]) -> dict:
        self.configure(modules)
        process = subprocess.run(
            [sys.executable, "-c", STEP_SCRIPT, json.dumps({"action": action, "slug": self.slug})],
            cwd=REPO_ROOT, capture_output=True, text=True, env={**os.environ, "SKOLASTIX_CONFIG": str(self.config_path)},
            timeout=120,
        )
        lines = [line for line in process.stdout.splitlines() if line.startswith("RESULT=")]
        assert process.returncode == 0 and lines, process.stdout[-3000:] + process.stderr[-6000:]
        return json.loads(lines[-1][len("RESULT="):])

    def cli(self, arguments: list[str], modules: list[str]) -> subprocess.CompletedProcess:
        """La commande `python -m backend.app.core.modules …`, avec la configuration de cette instance."""
        self.configure(modules)
        return subprocess.run(
            [sys.executable, "-m", "backend.app.core.modules", *arguments],
            cwd=REPO_ROOT, capture_output=True, text=True, env={**os.environ, "SKOLASTIX_CONFIG": str(self.config_path)},
            timeout=120,
        )

    def drop(self) -> None:
        if self.backend == "postgresql":
            subprocess.run(["dropdb", "-h", "/var/run/postgresql", "--if-exists", self.slug], capture_output=True)
            # Rôle dédié créé avec la base (db_admin_ops.create_database, SEC-3).
            from backend.app.core.db_admin_ops import database_role_name
            subprocess.run(["dropuser", "-h", "/var/run/postgresql", "--if-exists", database_role_name(self.slug)], capture_output=True)


BASE = ["timetable_base"]
WITH_DEMO = ["timetable_base", "demo_upgrade"]


@pytest.fixture(params=["sqlite", "postgresql"])
def instance(request, tmp_path):
    if request.param == "postgresql" and not _postgres_available():
        pytest.skip("PostgreSQL local indisponible")
    created = Instance(tmp_path, request.param)
    yield created
    created.drop()


def _strip_module(rights: list) -> list:
    return [row[:8] for row in rights]


class TestLegacyDatabase:
    def test_legacy_database_is_registered_without_reinstalling(self, instance):
        instance.run("create", BASE)
        before = instance.run("make_legacy", BASE)
        assert "ir_modules" not in before["tables"]

        after = instance.run("upgrade", BASE)
        assert after.get("error") is None and after["needed"] and after["legacy"]
        # Inscrite en 1.0.0, puis mise à niveau jusqu'à la version courante du bloc ; base_school,
        # extrait du bloc (lot 8), est inscrit sans installation.
        block_version = str(read_manifest(REPO_ROOT / "backend" / "app" / "modules" / "timetable_base").version)
        school_version = str(read_manifest(REPO_ROOT / "backend" / "app" / "modules" / "base_school").version)
        assert after["ir_modules"] == [["base_school", school_version, "installed"], ["timetable_base", block_version, "installed"]]
        # Aucune installation rejouée : le réglage supprimé par l'établissement le reste.
        assert after["settings"] == before["settings"]
        assert "GROUP_NAME_SEPARATOR" not in [key for _, key in after["settings"]]
        # Droits repris en place : mêmes lignes, mêmes identifiants, désormais marquées de leur module ;
        # la saisie d'administrateur n'est pas touchée.
        assert _strip_module(after["rights"]) == _strip_module(before["rights"])
        admin_rows = [row for row in after["rights"] if row[1] == "Vie scolaire"]
        assert admin_rows and admin_rows[0][8] is None
        assert all(row[8] in ("core", "base_school", "timetable_base") for row in after["rights"] if row[1] != "Vie scolaire")

        again = instance.run("upgrade", BASE)
        assert again["needed"] is False


class TestModuleLifecycle:
    def test_add_upgrade_remove_readd_and_failure(self, instance):
        instance.run("create", BASE)

        # Ajout du module à une base existante : table, colonne (unique), données, post_install, droits.
        added = instance.run("upgrade", WITH_DEMO)
        assert added.get("error") is None
        assert {"demo_gadgets", "demo_upgrade_logs"} <= set(added["tables"])
        assert "demo_serial" in added["material_columns"]
        assert added["gadgets"] == [["G1", "Premier"], ["G2", "Second"]]
        assert added["logs"] == ["post_install"]
        assert ["demo_upgrade", "1.0.0", "installed"] in added["ir_modules"]
        demo_rights = [row for row in added["rights"] if row[2] == "demo_gadgets"]
        assert [(row[1], row[3:7], row[8]) for row in demo_rights] == [
            ("Admin", [True, True, True, True], "demo_upgrade"),
            ("Gestionnaire", [True, True, True, True], "demo_upgrade"),
            ("Démo", [True, True, True, False], "demo_upgrade"),
        ] or sorted((row[1], row[8]) for row in demo_rights) == [
            ("Admin", "demo_upgrade"), ("Démo", "demo_upgrade"), ("Gestionnaire", "demo_upgrade"),
        ]
        assert not [row for row in demo_rights if row[1] == "Consultation"]
        assert ["Démo", "Consultation"] in added["implied"]

        # Nouvelle version : scripts pre_ et post_ joués une fois, avec la version de départ.
        instance.set_version("1.1.0")
        upgraded = instance.run("upgrade", WITH_DEMO)
        assert upgraded.get("error") is None
        assert upgraded["logs"] == ["post_install", "pre 1.1.0 from 1.0.0", "post 1.1.0 from 1.0.0"]
        assert ["demo_upgrade", "1.1.0", "installed"] in upgraded["ir_modules"]

        # Retrait : droits retirés, la règle d'origine revient ; tables et données restent.
        removed = instance.run("upgrade", BASE)
        assert ["demo_upgrade", "1.1.0", "removed"] in removed["ir_modules"]
        assert not [row for row in removed["rights"] if row[8] == "demo_upgrade"]
        assert removed["gadgets"] == upgraded["gadgets"]

        # Retour : mise à niveau, pas seconde installation.
        readded = instance.run("upgrade", WITH_DEMO)
        assert readded["logs"] == upgraded["logs"]
        assert ["demo_upgrade", "1.1.0", "installed"] in readded["ir_modules"]

        # Échec d'une migration, par le chemin du serveur : pas de blocage, base restaurée.
        instance.set_version("1.2.0")
        ensured = instance.run("ensure", WITH_DEMO)
        assert ensured["error"] == "DATABASE_UPGRADE_FAILED"
        assert ["demo_upgrade", "1.1.0", "installed"] in ensured["ir_modules"]
        assert ensured["logs"] == readded["logs"]

        # Même échec par la commande sync : base restaurée dans son état précédent.
        failed = instance.run("upgrade", WITH_DEMO)
        assert "Échec volontaire" in failed["error"]
        assert ["demo_upgrade", "1.1.0", "installed"] in failed["ir_modules"]
        assert failed["logs"] == readded["logs"]


class TestPurge:
    """Purge d'un module retiré (core/modules/purge.py, architecture.md § 28.N)."""

    def test_purge_removes_what_the_module_brought(self, instance):
        instance.run("create", BASE)
        added = instance.run("upgrade", WITH_DEMO)
        assert {"demo_serial", "demo_gadget_id"} <= set(added["material_columns"])
        assert "DEMO_UPGRADE_SETTING" in [key for _, key in added["settings"]]
        purge = ["purge", "demo_upgrade", "--db", instance.slug, "--yes"]

        # Refusée tant que l'instance charge le module, puis tant que la base n'a pas constaté son retrait.
        loaded = instance.cli(purge, WITH_DEMO)
        assert loaded.returncode == 1 and "chargé par l'instance" in loaded.stderr
        not_synced = instance.cli(purge, BASE)
        assert not_synced.returncode == 1 and "synchronisez" in not_synced.stderr

        removed = instance.run("upgrade", BASE)
        assert ["demo_upgrade", "1.0.0", "removed"] in removed["ir_modules"]

        # Sans --yes : compte rendu seulement.
        dry = instance.cli(purge[:-1], BASE)
        assert dry.returncode == 0, dry.stderr
        assert "demo_gadgets" in dry.stdout and "materials.demo_gadget_id" in dry.stdout and "Rien n'a été supprimé" in dry.stdout
        assert set(instance.run("upgrade", BASE)["tables"]) >= {"demo_gadgets", "demo_upgrade_logs"}

        done = instance.cli(purge, BASE)
        assert done.returncode == 0, done.stdout + done.stderr
        assert "Purge faite" in done.stdout
        after = instance.run("upgrade", BASE)
        assert after["tables"] == ["ir_modules"]
        assert not {"demo_serial", "demo_gadget_id"} & set(after["material_columns"])
        assert [row for row in after["ir_modules"] if row[0] == "demo_upgrade"] == []
        assert not [row for row in after["rights"] if row[1] == "Démo" or row[2] == "demo_gadgets"]
        assert not [pair for pair in after["implied"] if "Démo" in pair]
        assert "DEMO_UPGRADE_SETTING" not in [key for _, key in after["settings"]]
        # Rien d'autre n'a bougé : mêmes droits et mêmes paramètres que sans le module.
        assert _strip_module(after["rights"]) == _strip_module(removed["rights"])
        assert after["settings"] == [row for row in removed["settings"] if row[1] != "DEMO_UPGRADE_SETTING"]

        # Un retour est une installation neuve.
        back = instance.run("upgrade", WITH_DEMO)
        assert back["logs"] == ["post_install"]
        assert ["demo_upgrade", "1.0.0", "installed"] in back["ir_modules"]

    def test_without_columns_keeps_everything_else(self):
        from backend.app.core.modules.purge import _without_columns

        sql = (
            'CREATE TABLE materials (\n\tid INTEGER NOT NULL, \n\tcode VARCHAR(20), \n\tlabel VARCHAR(50) DEFAULT \'a,b\', \n'
            '\tPRIMARY KEY (id), \n\tUNIQUE (code), \n\tFOREIGN KEY(gadget_id) REFERENCES demo_gadgets (id)\n'
            '\t, gadget_id INTEGER REFERENCES "demo_gadgets" ("id") ON DELETE SET NULL, demo_serial VARCHAR(30))'
        )
        result = _without_columns(sql, "materials", {"gadget_id", "demo_serial"})
        assert "gadget_id" not in result and "demo_serial" not in result
        assert "label VARCHAR(50) DEFAULT 'a,b'" in result and "PRIMARY KEY (id)" in result and "UNIQUE (code)" in result


class TestPlanAndConfig:
    def _manifest(self, tmp_path, name, version, extracted_from=None, depends=()):
        path = tmp_path / name
        path.mkdir()
        data = {"name": name, "version": version, "depends": list(depends)}
        if extracted_from:
            data["extracted_from"] = extracted_from
        (path / "__manifest__.py").write_text(repr(data), encoding="utf-8")
        (path / "__init__.py").write_text("", encoding="utf-8")
        return read_manifest(path)

    def test_extracted_module_is_registered_without_install(self, tmp_path):
        from packaging.version import Version
        block = self._manifest(tmp_path, "timetable_base", "1.1.0")
        french = self._manifest(tmp_path, "timetable_french", "1.0.0", {"module": "timetable_base", "version": "1.1.0"})
        plan = compute_plan({"timetable_base": (Version("1.0.0"), "installed")}, [block, french])
        assert [m.name for m in plan.registered_only] == ["timetable_french"]
        assert not plan.new
        assert [(m.name, str(v)) for m, v in plan.upgraded] == [("timetable_base", "1.0.0")]
        # Base créée après l'extraction : installation normale.
        plan = compute_plan({"timetable_base": (Version("1.1.0"), "installed")}, [block, french])
        assert [m.name for m in plan.new] == ["timetable_french"]

    def test_downgrade_is_refused(self, tmp_path):
        from packaging.version import Version
        block = self._manifest(tmp_path, "timetable_base", "1.0.0")
        with pytest.raises(ModuleError, match="plus récente"):
            compute_plan({"timetable_base": (Version("1.2.0"), "installed")}, [block])

    def test_example_config_lists_every_module(self):
        listed = yaml.safe_load((REPO_ROOT / "instance.example.yaml").read_text(encoding="utf-8"))["modules"]
        assert sorted(listed) == sorted(m.name for m in available_modules())

    def test_ensure_config_adds_line_once_then_only_extracted_modules(self, tmp_path):
        modules_dir = tmp_path / "mods"
        modules_dir.mkdir()
        self._manifest(modules_dir, "timetable_base", "1.0.0")
        config = tmp_path / "instance.yaml"
        config.write_text("# ma configuration\ndatabase:\n  backend: sqlite\n", encoding="utf-8")
        ensure_modules_line(config, modules_dir)
        data = yaml.safe_load(config.read_text(encoding="utf-8"))
        assert data["modules"] == ["timetable_base"] and "# ma configuration" in config.read_text(encoding="utf-8")

        self._manifest(modules_dir, "timetable_french", "1.0.0", {"module": "timetable_base", "version": "1.1.0"})
        self._manifest(modules_dir, "councils", "1.0.0")
        messages = ensure_modules_line(config, modules_dir)
        data = yaml.safe_load(config.read_text(encoding="utf-8"))
        assert data["modules"] == ["timetable_base", "timetable_french"]
        assert any("councils" in m and "non ajouté" in m for m in messages)

        # L'administrateur retire le module extrait : il n'est jamais remis.
        config.write_text(config.read_text(encoding="utf-8").replace("  - timetable_french\n", "", 1), encoding="utf-8")
        ensure_modules_line(config, modules_dir)
        assert yaml.safe_load(config.read_text(encoding="utf-8"))["modules"] == ["timetable_base"]

    def test_ensure_setting_adds_an_absent_setting_and_never_touches_a_present_one(self, tmp_path):
        """Défaut du paquet qui change (deploy/deb/postinst, BACK-8) : ajouté à une configuration qui
        n'en dit rien, à la fin de sa section, commentaires conservés ; une valeur écrite par
        l'administrateur, quelle qu'elle soit, reste la sienne."""
        config = tmp_path / "instance.yaml"
        template = (REPO_ROOT / "deploy" / "deb" / "instance.template.yaml").read_text(encoding="utf-8")
        before = template.replace("  server_executor: separate\n", "")
        assert "server_executor" not in yaml.safe_load(before)["timetable_solver"]
        config.write_text(before, encoding="utf-8")
        message = ensure_setting(config, "timetable_solver.server_executor", "separate", "Ajouté par la mise à jour.")
        text = config.read_text(encoding="utf-8")
        assert message and yaml.safe_load(text)["timetable_solver"] == {
            "engine": "solverforge", "execution_mode": "client", "server_executor": "separate"}
        assert "  # Ajouté par la mise à jour.\n  server_executor: separate\n\nidentity_providers:" in text
        assert ensure_setting(config, "timetable_solver.server_executor", "separate") is None
        assert config.read_text(encoding="utf-8") == text

        config.write_text("timetable_solver:\n  server_executor: in_web\n", encoding="utf-8")
        assert ensure_setting(config, "timetable_solver.server_executor", "separate") is None
        assert yaml.safe_load(config.read_text(encoding="utf-8"))["timetable_solver"]["server_executor"] == "in_web"

        config.write_text("language: fr", encoding="utf-8")  # sans section ni fin de ligne
        ensure_setting(config, "timetable_solver.server_executor", "separate")
        assert yaml.safe_load(config.read_text(encoding="utf-8")) == {
            "language": "fr", "timetable_solver": {"server_executor": "separate"}}

        config.write_text("timetable_solver: {engine: solverforge}\n", encoding="utf-8")
        assert "à la main" in ensure_setting(config, "timetable_solver.server_executor", "separate")
        assert config.read_text(encoding="utf-8") == "timetable_solver: {engine: solverforge}\n"


class TestRelaxNotNull:
    """Colonne obligatoire devenue facultative sur une base existante (migration du lot 4)."""

    def _check(self, engine):
        from sqlalchemy import inspect, text

        from backend.app.core.models.base import sqlite_foreign_keys_suspended
        from backend.app.core.modules.schema import relax_not_null

        with engine.begin() as c:
            c.execute(text('CREATE TABLE "demo_relax" (id INTEGER PRIMARY KEY, code VARCHAR(8) NOT NULL, other VARCHAR(5) NOT NULL, UNIQUE (code))'))
            c.execute(text('CREATE INDEX ix_demo_relax_other ON demo_relax (other)'))
            c.execute(text("INSERT INTO demo_relax (id, code, other) VALUES (1, 'A', 'x')"))
        with sqlite_foreign_keys_suspended(engine) as c, c.begin():
            assert relax_not_null(c, "demo_relax", "code") is True
            assert relax_not_null(c, "demo_relax", "code") is False
        with engine.begin() as c:
            columns = {col["name"]: col for col in inspect(c).get_columns("demo_relax")}
            assert columns["code"]["nullable"] is True and columns["other"]["nullable"] is False
            assert c.execute(text("SELECT code, other FROM demo_relax")).all() == [("A", "x")]
            assert "ix_demo_relax_other" in {i["name"] for i in inspect(c).get_indexes("demo_relax")}
            c.execute(text("INSERT INTO demo_relax (id, code, other) VALUES (2, NULL, 'y')"))
            with pytest.raises(Exception):
                c.execute(text("INSERT INTO demo_relax (id, code, other) VALUES (3, 'A', 'z')"))

    def test_sqlite(self, tmp_path):
        from sqlalchemy import create_engine
        self._check(create_engine(f"sqlite:///{tmp_path / 'relax.db'}"))

    def test_postgresql(self):
        if not _postgres_available():
            pytest.skip("PostgreSQL local indisponible")
        from sqlalchemy import create_engine, text
        name = f"klepsydrix_relax_{uuid.uuid4().hex[:8]}"
        admin = create_engine("postgresql+psycopg://@/postgres?host=/var/run/postgresql", isolation_level="AUTOCOMMIT")
        with admin.connect() as c:
            c.execute(text(f'CREATE DATABASE "{name}"'))
        try:
            engine = create_engine(f"postgresql+psycopg://@/{name}?host=/var/run/postgresql")
            self._check(engine)
            engine.dispose()
        finally:
            with admin.connect() as c:
                c.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
            admin.dispose()



class TestWidenToText:
    """Texte court devenu texte long sur une base existante (timetable_base 1.10.0, commentaire d'un aménagement)."""

    def _check(self, engine, expect_change):
        from sqlalchemy import inspect, text

        from backend.app.core.modules.schema import widen_to_text

        with engine.begin() as c:
            c.execute(text('CREATE TABLE "demo_widen" (id INTEGER PRIMARY KEY, comment VARCHAR(5))'))
            c.execute(text("INSERT INTO demo_widen (id, comment) VALUES (1, 'court')"))
        with engine.begin() as c:
            assert widen_to_text(c, "demo_widen", "comment") is expect_change
            assert widen_to_text(c, "demo_widen", "comment") is False
        with engine.begin() as c:
            c.execute(text("INSERT INTO demo_widen (id, comment) VALUES (2, :long)"), {"long": "ligne 1\n" + "x" * 400})
            assert c.execute(text("SELECT comment FROM demo_widen WHERE id = 1")).scalar() == "court"
            if expect_change:
                column = {col["name"]: col for col in inspect(c).get_columns("demo_widen")}["comment"]
                assert str(column["type"]).upper() == "TEXT"

    def test_sqlite_has_nothing_to_do(self, tmp_path):
        # SQLite ne fait pas respecter la longueur d'un VARCHAR : le texte long passe déjà.
        from sqlalchemy import create_engine
        self._check(create_engine(f"sqlite:///{tmp_path / 'widen.db'}"), expect_change=False)

    def test_postgresql(self):
        if not _postgres_available():
            pytest.skip("PostgreSQL local indisponible")
        from sqlalchemy import create_engine, text
        name = f"klepsydrix_widen_{uuid.uuid4().hex[:8]}"
        admin = create_engine("postgresql+psycopg://@/postgres?host=/var/run/postgresql", isolation_level="AUTOCOMMIT")
        with admin.connect() as c:
            c.execute(text(f'CREATE DATABASE "{name}"'))
        try:
            engine = create_engine(f"postgresql+psycopg://@/{name}?host=/var/run/postgresql")
            self._check(engine, expect_change=True)
            engine.dispose()
        finally:
            with admin.connect() as c:
                c.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
            admin.dispose()


class TestHalfBoardSettingsMigration:
    """timetable_base 1.8.0 : le mode de demi-pension passe de l'établissement à un paramètre système."""

    def _check(self, engine):
        from sqlalchemy import inspect, text
        from sqlalchemy.orm import Session

        from backend.app.modules.timetable_base.migrations.v1_8_0.pre_half_board_settings import migrate

        def run(modes):
            with engine.begin() as c:
                c.execute(text('DROP TABLE IF EXISTS "schools"'))
                c.execute(text('DROP TABLE IF EXISTS "system_settings"'))
                c.execute(text('CREATE TABLE "schools" (id INTEGER PRIMARY KEY, name VARCHAR(20), half_board_evaluation_mode VARCHAR(10) NOT NULL)'))
                c.execute(text('CREATE TABLE "system_settings" (id SERIAL PRIMARY KEY, key VARCHAR(49) NOT NULL UNIQUE, value TEXT NOT NULL)'
                               if engine.dialect.name != "sqlite" else
                               'CREATE TABLE "system_settings" (id INTEGER PRIMARY KEY, key VARCHAR(49) NOT NULL UNIQUE, value TEXT NOT NULL)'))
                for i, mode in enumerate(modes, start=1):
                    c.execute(text("INSERT INTO schools (id, name, half_board_evaluation_mode) VALUES (:i, 'E', :m)"), {"i": i, "m": mode})
            with Session(engine) as db:
                migrate(db, "1.7.0")
                db.commit()
            with engine.begin() as c:
                assert "half_board_evaluation_mode" not in {col["name"] for col in inspect(c).get_columns("schools")}
                assert c.execute(text("SELECT count(*) FROM schools")).scalar() == len(modes)
                return dict(c.execute(text("SELECT key, value FROM system_settings")).all())

        # Même mode partout : recopié ; modes différents : « Automatique » ; équilibrage activé.
        assert run(["division", "division"]) == {"HALF_BOARD_EVALUATION_MODE": "division", "HALF_BOARD_BALANCE": "true"}
        assert run(["division", "students"])["HALF_BOARD_EVALUATION_MODE"] == "auto"
        assert run([])["HALF_BOARD_EVALUATION_MODE"] == "auto"

    def test_sqlite(self, tmp_path):
        from sqlalchemy import create_engine
        self._check(create_engine(f"sqlite:///{tmp_path / 'half_board.db'}"))

    def test_postgresql(self):
        if not _postgres_available():
            pytest.skip("PostgreSQL local indisponible")
        from sqlalchemy import create_engine, text
        name = f"klepsydrix_hb_{uuid.uuid4().hex[:8]}"
        admin = create_engine("postgresql+psycopg://@/postgres?host=/var/run/postgresql", isolation_level="AUTOCOMMIT")
        with admin.connect() as c:
            c.execute(text(f'CREATE DATABASE "{name}"'))
        try:
            engine = create_engine(f"postgresql+psycopg://@/{name}?host=/var/run/postgresql")
            self._check(engine)
            engine.dispose()
        finally:
            with admin.connect() as c:
                c.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
            admin.dispose()


class TestSetForeignKeyOndelete:
    """Règle ON DELETE d'une clé étrangère changée sur une base existante (élève sans classe)."""

    def test_sqlite(self, tmp_path):
        from sqlalchemy import create_engine
        self._check(create_engine(f"sqlite:///{tmp_path / 'fk.db'}"))

    def test_postgresql(self):
        if not _postgres_available():
            pytest.skip("PostgreSQL local indisponible")
        from sqlalchemy import create_engine, text
        name = f"klepsydrix_fk_{uuid.uuid4().hex[:8]}"
        admin = create_engine("postgresql+psycopg://@/postgres?host=/var/run/postgresql", isolation_level="AUTOCOMMIT")
        with admin.connect() as c:
            c.execute(text(f'CREATE DATABASE "{name}"'))
        try:
            engine = create_engine(f"postgresql+psycopg://@/{name}?host=/var/run/postgresql")
            self._check(engine)
            engine.dispose()
        finally:
            with admin.connect() as c:
                c.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
            admin.dispose()

    def _check(self, engine):
        from sqlalchemy import inspect, text

        from backend.app.core.models.base import sqlite_foreign_keys_suspended
        from backend.app.core.modules.schema import set_foreign_key_ondelete

        with engine.begin() as c:
            c.execute(text('CREATE TABLE "parents_demo" (id INTEGER PRIMARY KEY)'))
            c.execute(text(
                'CREATE TABLE "children_demo" (id INTEGER PRIMARY KEY, parent_id INTEGER, other_id INTEGER, '
                'FOREIGN KEY(parent_id) REFERENCES parents_demo (id) ON DELETE CASCADE, '
                'FOREIGN KEY(other_id) REFERENCES parents_demo (id) ON DELETE CASCADE)'
            ))
            c.execute(text("CREATE INDEX ix_children_demo_parent ON children_demo (parent_id)"))
            c.execute(text("INSERT INTO parents_demo (id) VALUES (1)"))
            c.execute(text("INSERT INTO children_demo (id, parent_id, other_id) VALUES (1, 1, 1)"))
        with sqlite_foreign_keys_suspended(engine) as c, c.begin():
            assert set_foreign_key_ondelete(c, "children_demo", "parent_id", "SET NULL") is True
            assert set_foreign_key_ondelete(c, "children_demo", "parent_id", "SET NULL") is False
        with engine.begin() as c:
            rules = {fk["constrained_columns"][0]: fk["options"].get("ondelete") for fk in inspect(c).get_foreign_keys("children_demo")}
            assert rules == {"parent_id": "SET NULL", "other_id": "CASCADE"}
            assert c.execute(text("SELECT id, parent_id FROM children_demo")).all() == [(1, 1)]
            assert "ix_children_demo_parent" in {i["name"] for i in inspect(c).get_indexes("children_demo")}
        with engine.begin() as c:  # clés étrangères appliquées à toute connexion (models/base.py)
            c.execute(text("DELETE FROM parents_demo WHERE id = 1"))
            assert c.execute(text("SELECT count(*) FROM children_demo")).scalar() == 0  # other_id : CASCADE



class TestDropForeignKeyColumn:
    """Colonne clé étrangère supprimée (`schools.academie_id`, devenue un champ lié) : SQLite refuse
    `DROP COLUMN` sur une telle colonne, la table est recréée sans elle."""

    def test_sqlite(self, tmp_path):
        from sqlalchemy import create_engine
        self._check(create_engine(f"sqlite:///{tmp_path / 'drop.db'}"))

    def test_postgresql(self):
        if not _postgres_available():
            pytest.skip("PostgreSQL local indisponible")
        from sqlalchemy import create_engine, text
        name = f"klepsydrix_drop_{uuid.uuid4().hex[:8]}"
        admin = create_engine("postgresql+psycopg://@/postgres?host=/var/run/postgresql", isolation_level="AUTOCOMMIT")
        with admin.connect() as c:
            c.execute(text(f'CREATE DATABASE "{name}"'))
        try:
            engine = create_engine(f"postgresql+psycopg://@/{name}?host=/var/run/postgresql")
            self._check(engine)
            engine.dispose()
        finally:
            with admin.connect() as c:
                c.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
            admin.dispose()

    def _check(self, engine):
        from sqlalchemy import inspect, text

        from backend.app.core.models.base import sqlite_foreign_keys_suspended
        from backend.app.core.modules.schema import drop_column

        with engine.begin() as c:
            c.execute(text('CREATE TABLE "parents_demo" (id INTEGER PRIMARY KEY)'))
            c.execute(text(
                'CREATE TABLE "children_demo" (\n\tid INTEGER NOT NULL, \n\tparent_id INTEGER, \n\tother_id INTEGER, '
                '\n\tname VARCHAR(20), \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(parent_id) REFERENCES parents_demo (id) ON DELETE RESTRICT, '
                '\n\tFOREIGN KEY(other_id) REFERENCES parents_demo (id) ON DELETE CASCADE\n)'
            ))
            c.execute(text("CREATE INDEX ix_children_demo_parent ON children_demo (parent_id)"))
            c.execute(text("CREATE INDEX ix_children_demo_name ON children_demo (name)"))
            c.execute(text("INSERT INTO parents_demo (id) VALUES (1)"))
            c.execute(text("INSERT INTO children_demo (id, parent_id, other_id, name) VALUES (1, 1, 1, 'a')"))
        with sqlite_foreign_keys_suspended(engine) as c, c.begin():
            assert drop_column(c, "children_demo", "parent_id") is True
            assert drop_column(c, "children_demo", "parent_id") is False
        with engine.begin() as c:
            assert [col["name"] for col in inspect(c).get_columns("children_demo")] == ["id", "other_id", "name"]
            assert [fk["constrained_columns"] for fk in inspect(c).get_foreign_keys("children_demo")] == [["other_id"]]
            assert {i["name"] for i in inspect(c).get_indexes("children_demo")} == {"ix_children_demo_name"}
            assert c.execute(text("SELECT id, other_id, name FROM children_demo")).all() == [(1, 1, "a")]

COMBINATION_SCRIPT = r'''
import json
from backend.app.core.init_db import init_prod_data
init_prod_data()
from backend.app.main import app
from backend.app.core.modules.ui import assembled_ui, menus_for_output
from backend.app.core.modules import loaded_modules
schema = app.openapi()
menus = menus_for_output(assembled_ui())
print("RESULT=" + json.dumps({"modules": [m.name for m in loaded_modules()], "paths": len(schema["paths"]),
                               "roots": [m["id"] for m in menus if m.get("children")]}))
'''


@pytest.mark.parametrize("modules", [
    ["base_school"],
    ["base_school_french"],
    ["timetable_base"],
    ["timetable_base", "base_school_french"],
    ["timetable_base", "timetable_preparation"],
    ["timetable_base", "base_school_french", "timetable_preparation"],
    ["timetable_solver"],
    ["timetable_french"],
    ["timetable_french", "timetable_solver"],
])
def test_every_valid_module_combination_starts(tmp_path, modules):
    """Chaque combinaison de modules dont les dépendances sont satisfaites démarre : modèles,
    extensions, écrans et schéma s'assemblent (ancres de repli comprises), base neuve installée."""
    (tmp_path / "db").mkdir()
    config = yaml.safe_load((REPO_ROOT / "instance.example.yaml").read_text(encoding="utf-8")) or {}
    config["database"] = {"backend": "sqlite", "directory": str(tmp_path / "db")}
    config["secret_key"] = "tests-only-not-a-secret"
    config["modules"] = modules
    config.pop("logging", None)
    config_path = tmp_path / "instance.yaml"
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    process = subprocess.run([sys.executable, "-c", COMBINATION_SCRIPT], cwd=REPO_ROOT, capture_output=True, text=True,
                             env={**os.environ, "SKOLASTIX_CONFIG": str(config_path)})
    lines = [line for line in process.stdout.splitlines() if line.startswith("RESULT=")]
    assert process.returncode == 0 and lines, process.stdout[-2000:] + process.stderr[-4000:]
    result = json.loads(lines[-1][len("RESULT="):])
    # Rubriques non vides, dans l'ordre du menu. « Ressources » (base_school) porte toujours ses
    # classes, groupes, enseignants… ; « Établissement » (base_school) se vide quand
    # timetable_preparation y prend ses derniers menus (MEF, élèves) ; « Import / exports »
    # (base_school_french) porte les flux STS-web et SIECLE et la configuration OMOGEN.
    loaded = set(result["modules"])
    expected = ["ressources_root"] + \
               (["timetable_root"] if "timetable_base" in loaded else []) + \
               (["prerentree_root"] if "timetable_preparation" in loaded else []) + \
               (["school_root"] if "timetable_preparation" not in loaded else []) + \
               (["imports_exports_root"] if "base_school_french" in loaded else []) + ["settings_root"]
    assert result["roots"] == expected


class TestSetServerDefault:
    def _check(self, engine):
        from sqlalchemy import inspect, text

        from backend.app.core.models.base import sqlite_foreign_keys_suspended
        from backend.app.core.modules.schema import set_server_default

        with engine.begin() as c:
            c.execute(text('CREATE TABLE "demo_default" (id INTEGER PRIMARY KEY, total INTEGER NOT NULL, label VARCHAR(10))'))
            c.execute(text('CREATE INDEX ix_demo_default_label ON demo_default (label)'))
            c.execute(text("INSERT INTO demo_default (id, total, label) VALUES (1, 5, 'a')"))
        with sqlite_foreign_keys_suspended(engine) as c, c.begin():
            assert set_server_default(c, "demo_default", "total", "'0'") is True
            assert set_server_default(c, "demo_default", "total", "'0'") is False
        with engine.begin() as c:
            c.execute(text("INSERT INTO demo_default (id, label) VALUES (2, 'b')"))
            assert c.execute(text("SELECT total FROM demo_default ORDER BY id")).scalars().all() == [5, 0]
            assert "ix_demo_default_label" in {i["name"] for i in inspect(c).get_indexes("demo_default")}

    def test_sqlite(self, tmp_path):
        from sqlalchemy import create_engine
        self._check(create_engine(f"sqlite:///{tmp_path / 'default.db'}"))

    def test_postgresql(self):
        if not _postgres_available():
            pytest.skip("PostgreSQL local indisponible")
        from sqlalchemy import create_engine, text
        name = f"klepsydrix_default_{uuid.uuid4().hex[:8]}"
        admin = create_engine("postgresql+psycopg://@/postgres?host=/var/run/postgresql", isolation_level="AUTOCOMMIT")
        with admin.connect() as c:
            c.execute(text(f'CREATE DATABASE "{name}"'))
        try:
            engine = create_engine(f"postgresql+psycopg://@/{name}?host=/var/run/postgresql")
            self._check(engine)
            engine.dispose()
        finally:
            with admin.connect() as c:
                c.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
            admin.dispose()


class TestCoreChanges:
    """
    Le socle n'a pas de numéro de version : un ajout du socle (colonne déclarée sur `Base`, groupe
    système de core/security.json) doit quand même déclencher la mise à niveau d'une base existante
    (upgrade.py::detect_core_changes).
    """

    def test_missing_system_group_and_column_are_detected_then_applied(self):
        from sqlalchemy import create_engine, text
        from sqlalchemy.orm import Session
        from sqlalchemy.pool import StaticPool

        from backend.app.core.models.base import Base
        from backend.app.core.modules.schema import add_missing_schema
        from backend.app.core.modules.security import EXPORT_GROUP, sync_rights
        from backend.app.core.modules.upgrade import detect_core_changes

        engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
        with engine.begin() as connection:
            Base.metadata.create_all(connection)
            connection.execute(text('ALTER TABLE "schools" DROP COLUMN "write_date"'))
            changes = detect_core_changes(connection)
        assert "colonne schools.write_date" in changes
        assert f"groupe {EXPORT_GROUP}" in changes

        with engine.begin() as connection:
            add_missing_schema(connection, Base.metadata)
        with Session(engine) as db:
            sync_rights(db)
            db.commit()
        with engine.connect() as connection:
            assert detect_core_changes(connection) == []
