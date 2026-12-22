"""
Mise à niveau des bases (voir specs/archive/plan_modularite.md § 5.4, architecture.md § 28.C).

Au démarrage — et à la première requête pour une base créée ou restaurée ensuite —, chaque base est
comparée aux modules chargés grâce à sa table `ir_modules`. Une base à jour ne coûte qu'une lecture de
cette table. Une base en retard est **sauvegardée**, puis mise à niveau en quatre temps, chaque fois
dans l'ordre des dépendances :

1. pour tous les modules : `pre_install` (module nouveau) ou scripts `pre_` (module déjà présent) ;
2. ajouts automatiques en une fois : tables, colonnes, clés étrangères, index (schema.py) ;
3. données initiales (`data/`) puis `post_install`, ou données suivies (`"update": true`) puis
   scripts `post_` ;
4. droits (security.py), puis enregistrement des versions.

Tous les `pre_` passent avant les ajouts : sinon l'ajout créerait par exemple une colonne `rank_id`
vide avant que le script ait pu renommer `level_id`, et le renommage échouerait.

Si une base échoue, elle est restaurée et reste indisponible, avec un message clair et l'erreur dans
les journaux ; les autres bases fonctionnent normalement. Avec `auto_upgrade: false`, une base en
retard répond « base à mettre à niveau » jusqu'à la commande :

    python -m backend.app.core.modules sync --db <base>

**Bases d'avant les modules** (sans table `ir_modules`) : leurs objets sont déjà là. Elles sont
inscrites avec le bloc existant en version 1.0.0, sans rien jouer d'autre que les ajouts
automatiques et la reprise des droits. **Modules extraits** (`extracted_from`) : si la base
contenait le module d'origine dans une version antérieure à l'extraction, le module extrait y est
inscrit en 1.0.0, sans installation ; ses scripts de migration suivants s'appliquent normalement.
"""
from __future__ import annotations

import importlib
from contextlib import contextmanager
import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from packaging.version import Version
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from backend.app.core.modules.manifest import Manifest, ModuleError

logger = logging.getLogger(__name__)

LEGACY_BLOCK = "timetable_base"
LEGACY_VERSION = Version("1.0.0")
_MIGRATION_DIR = re.compile(r"^v(\d+)_(\d+)_(\d+)$")


@dataclass
class Plan:
    """Ce qu'une mise à niveau va faire, calculé avant toute écriture."""
    legacy: bool = False
    new: list = field(default_factory=list)                 # manifestes à installer
    upgraded: list = field(default_factory=list)            # (manifeste, version installée)
    registered_only: list = field(default_factory=list)     # modules extraits : inscrits sans installation
    removed: list = field(default_factory=list)             # noms retirés de la liste
    installed: dict = field(default_factory=dict)           # {nom: Version} avant mise à niveau

    @property
    def needed(self) -> bool:
        return bool(self.legacy or self.new or self.upgraded or self.registered_only or self.removed)


# --------------------------------------------------------------------------------------------
# Lecture de l'état et calcul du plan
# --------------------------------------------------------------------------------------------

def read_installed(connection) -> Optional[dict]:
    """{nom: (Version, state)}, ou None pour une base d'avant les modules (pas de table ir_modules)."""
    from backend.app.core.modules.state import ir_modules

    if "ir_modules" not in inspect(connection).get_table_names():
        return None
    rows = connection.execute(select(ir_modules.c.name, ir_modules.c.version, ir_modules.c.state)).all()
    # Table vide : base dont le schéma a été créé sans passer par l'installation des modules
    # (tests, scripts) — traitée comme une base d'avant les modules, jamais réinstallée. Une base
    # neuve, elle, est installée explicitement (install_new_database).
    if not rows:
        return None
    return {row.name: (Version(row.version), row.state) for row in rows}


def compute_plan(installed_rows: Optional[dict], modules: list[Manifest]) -> Plan:
    plan = Plan()
    if installed_rows is None:
        plan.legacy = True
        installed_rows = {LEGACY_BLOCK: (LEGACY_VERSION, "installed")}
    installed = {name: version for name, (version, _) in installed_rows.items()}
    plan.installed = dict(installed)
    loaded_names = {m.name for m in modules}
    for manifest in modules:
        if manifest.name in installed:
            version, state = installed_rows[manifest.name]
            if version > manifest.version:
                raise ModuleError(
                    f"Module « {manifest.name} » : la base est en version {version}, plus récente que le "
                    f"module ({manifest.version}). Retour en arrière impossible."
                )
            if version < manifest.version or state != "installed":
                plan.upgraded.append((manifest, version))
            continue
        origin = manifest.extracted_from
        if origin and origin["module"] in installed and installed[origin["module"]] < Version(str(origin["version"])):
            plan.registered_only.append(manifest)
            installed[manifest.name] = LEGACY_VERSION
            if LEGACY_VERSION < manifest.version:
                plan.upgraded.append((manifest, LEGACY_VERSION))
            continue
        plan.new.append(manifest)
    plan.removed = [
        name for name, (_, state) in installed_rows.items() if name not in loaded_names and state == "installed"
    ]
    return plan


# --------------------------------------------------------------------------------------------
# Scripts : hooks.py et migrations/
# --------------------------------------------------------------------------------------------

def _hook(manifest: Manifest, name: str):
    if not (manifest.path / "hooks.py").is_file():
        return None
    module = importlib.import_module(f"backend.app.modules.{manifest.name}.hooks")
    return getattr(module, name, None)


def migration_versions(manifest: Manifest) -> list[tuple[Version, Path]]:
    """Dossiers de migrations/ du module, triés comme des versions ; un dossier mal nommé est une erreur."""
    directory = manifest.path / "migrations"
    if not directory.is_dir():
        return []
    found = []
    for child in directory.iterdir():
        if child.name in ("__init__.py", "__pycache__") or not child.is_dir():
            continue
        match = _MIGRATION_DIR.match(child.name)
        if not match:
            raise ModuleError(f"Module « {manifest.name} » : dossier de migration mal nommé « {child.name} » (attendu : v1_2_0).")
        version = Version(".".join(match.groups()))
        if version > manifest.version:
            raise ModuleError(f"Module « {manifest.name} » : migration {child.name} plus récente que la version du module ({manifest.version}).")
        found.append((version, child))
    return sorted(found)


def _run_migrations(db: Session, manifest: Manifest, installed: Version, phase: str) -> None:
    for version, directory in migration_versions(manifest):
        if not (installed < version <= manifest.version):
            continue
        for script in sorted(directory.glob(f"{phase}_*.py")):
            module = importlib.import_module(
                f"backend.app.modules.{manifest.name}.migrations.{directory.name}.{script.stem}"
            )
            logger.info("Module %s : migration %s/%s", manifest.name, directory.name, script.name)
            module.migrate(db, installed)


# --------------------------------------------------------------------------------------------
# Mise à niveau
# --------------------------------------------------------------------------------------------

def apply_plan(db: Session, plan: Plan, modules: list[Manifest]) -> None:
    """Les quatre temps de la mise à niveau, dans une transaction (l'appelant valide ou annule)."""
    from backend.app.core.modules.data import load_data
    from backend.app.core.modules.schema import add_missing_schema
    from backend.app.core.modules.security import sync_rights
    from backend.app.core.modules.state import ir_modules
    from backend.app.core.models.base import Base

    upgraded = {manifest.name: version for manifest, version in plan.upgraded}
    new = {manifest.name for manifest in plan.new}

    # 1. pre_install / scripts pre_
    for manifest in modules:
        if manifest.name in new:
            hook = _hook(manifest, "pre_install")
            if hook:
                hook(db)
        elif manifest.name in upgraded:
            _run_migrations(db, manifest, upgraded[manifest.name], "pre")

    # 2. ajouts automatiques
    for change in add_missing_schema(db.connection(), Base.metadata):
        logger.info("Ajout automatique : %s", change)

    # 3. données initiales, post_install / scripts post_
    for manifest in modules:
        if manifest.name in new:
            load_data(db, manifest)
            hook = _hook(manifest, "post_install")
            if hook:
                hook(db)
        elif manifest.name in upgraded:
            load_data(db, manifest, only_updatable=True)
            _run_migrations(db, manifest, upgraded[manifest.name], "post")

    # 4. droits, puis versions
    sync_rights(db)
    present = {row.name for row in db.execute(select(ir_modules.c.name))}
    for manifest in modules:
        values = {"version": str(manifest.version), "state": "installed"}
        if manifest.name in present:
            db.execute(ir_modules.update().where(ir_modules.c.name == manifest.name).values(**values))
        else:
            db.execute(ir_modules.insert().values(name=manifest.name, **values))
    for name in plan.removed:
        db.execute(ir_modules.update().where(ir_modules.c.name == name).values(state="removed"))


def install_new_database(session_factory) -> None:
    """Base neuve, schéma déjà créé : tous les modules sont « nouveaux » (installation complète)."""
    from backend.app.core.modules import loaded_modules

    modules = loaded_modules()
    # MODE SYSTÈME assumé : installation d'une base neuve (aucun compte n'existe encore).
    db = session_factory()
    try:
        plan = compute_plan({}, modules)
        apply_plan(db, plan, modules)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


class DatabaseUnavailable(Exception):
    def __init__(self, slug: str, code: str, message: str):
        super().__init__(message)
        self.slug = slug
        self.code = code
        self.message = message


_STATUS: dict[str, tuple[str, str]] = {}      # slug -> ("ready" | "upgrade_required" | "failed", message)
# Réentrant : une mise à niveau qui échoue restaure la base, et la restauration appelle forget(),
# qui reprend ce verrou dans le même fil (sinon blocage définitif, constaté en relecture).
_LOCK = threading.RLock()


def forget(slug: str) -> None:
    """À appeler quand une base est remplacée (restauration) : elle sera revérifiée au prochain accès."""
    with _LOCK:
        _STATUS.pop(slug, None)


def upgrade_database(slug: str, *, backup: bool = True) -> Plan:
    """Met une base à niveau si nécessaire. Sauvegarde préalable ; restauration en cas d'échec."""
    from backend.app.core import db_admin_ops, db_registry
    from backend.app.core.modules import loaded_modules

    modules = loaded_modules()
    engine = db_registry.engine_for(slug)
    with engine.connect() as connection:
        plan = compute_plan(read_installed(connection), modules)
    if not plan.needed:
        return plan

    logger.info(
        "Base %s : mise à niveau (nouveaux : %s ; mis à niveau : %s ; inscrits : %s ; retirés : %s%s)",
        slug, [m.name for m in plan.new], [f"{m.name} {v}→{m.version}" for m, v in plan.upgraded],
        [m.name for m in plan.registered_only], plan.removed, " ; base d'avant les modules" if plan.legacy else "",
    )
    backup_path = db_admin_ops.backup_database(slug) if backup else None
    restored = True
    # MODE SYSTÈME assumé : mise à niveau d'une base au démarrage ou en ligne de commande, hors de
    # toute requête — aucun utilisateur à qui rapporter ces écritures (schéma, données livrées,
    # droits), qui ne doivent de toute façon dépendre des droits de personne.
    db = db_registry.sessionmaker_for(slug)()
    try:
        apply_plan(db, plan, modules)
        db.commit()
    except Exception:
        db.rollback()
        db.close()
        if backup_path is not None:
            try:
                db_admin_ops.restore_database(slug, backup_path.read_bytes())
            except Exception:
                # Restauration impossible : la sauvegarde est la seule copie saine, on la garde.
                restored = False
                logger.exception("Base %s : restauration impossible ; sauvegarde conservée dans %s", slug, backup_path)
        raise
    finally:
        db.close()
        if backup_path is not None and restored:
            backup_path.unlink(missing_ok=True)
    return plan


def ensure_database_ready(slug: str) -> None:
    """
    Garantit qu'une base est utilisable par les modules chargés — à jour, ou mise à niveau
    automatiquement. Résultat mémorisé par processus : une base vérifiée ne l'est plus.
    Lève DatabaseUnavailable si la base est en retard sans mise à niveau automatique, ou si sa
    mise à niveau a échoué.
    """
    from backend.app.core.config import settings

    status = _STATUS.get(slug)
    if status is None:
        with _LOCK:
            status = _STATUS.get(slug)
            if status is None:
                with _instance_upgrade_lock(settings.auto_upgrade):
                    status = _check_or_upgrade(slug, settings.auto_upgrade)
                # « À mettre à niveau » n'est pas mémorisé : la commande sync, lancée dans un autre
                # processus, doit être prise en compte sans redémarrage (une lecture d'ir_modules).
                if status[0] != "upgrade_required":
                    _STATUS[slug] = status
    state, message = status
    if state != "ready":
        raise DatabaseUnavailable(slug, "DATABASE_UPGRADE_REQUIRED" if state == "upgrade_required" else "DATABASE_UPGRADE_FAILED", message)


@contextmanager
def _instance_upgrade_lock(auto_upgrade: bool):
    """Plusieurs workers web d'une même instance (`--workers N`) démarrent en même temps et
    vérifient les mêmes bases : un verrou de fichier d'instance fait qu'un seul les met à niveau,
    les autres attendent puis constatent qu'elles sont prêtes (architecture.md §9.J). Sans mise à
    niveau automatique, une simple lecture : pas de verrou."""
    if not auto_upgrade:
        yield
        return
    from backend.app.core.runtime_files import FileLock, runtime_directory
    lock = FileLock(runtime_directory() / "database_upgrade.lock")
    if not lock.acquire(timeout=600):
        logger.warning("Verrou de mise à niveau des bases toujours tenu après 10 minutes : vérification sans lui.")
    try:
        yield
    finally:
        lock.release()


def _check_or_upgrade(slug: str, auto_upgrade: bool) -> tuple[str, str]:
    from backend.app.core import db_registry
    from backend.app.core.modules import loaded_modules

    try:
        if not auto_upgrade:
            with db_registry.engine_for(slug).connect() as connection:
                plan = compute_plan(read_installed(connection), loaded_modules())
            if plan.needed:
                return ("upgrade_required", f"Base « {slug} » à mettre à niveau : python -m backend.app.core.modules sync --db {slug}")
            return ("ready", "")
        upgrade_database(slug)
        return ("ready", "")
    except Exception as error:  # noqa: BLE001 - toute erreur rend CETTE base indisponible, pas les autres
        logger.exception("Base %s : échec de la mise à niveau des modules", slug)
        return ("failed", f"Base « {slug} » indisponible : sa mise à niveau a échoué ({error}). Elle a été restaurée dans son état précédent.")
