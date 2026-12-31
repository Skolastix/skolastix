"""
Chargement des modules (voir specs/archive/plan_modularite.md § 5.1–5.2, architecture.md § 28).

Un module est un dossier de `backend/app/modules/` (ou d'un dossier listé dans `modules_paths`)
qui contient un `__manifest__.py` et un `__init__.py`. Les modules chargés par l'instance sont ceux
de la liste `modules` d'`instance.yaml`, avec ceux dont ils dépendent.

Le chargement suit toujours le même ordre :

1. lire les manifestes, vérifier les dépendances (absente, cycle) et les bibliothèques Python ;
2. trier selon `depends` ;
3. importer chaque module dans cet ordre — ce sont ses `__init__.py` qui disent, ligne par ligne,
   quels modèles, extensions, assistants et rapports charger ; les extensions s'appliquent à
   l'import (voir extension.py) ;
4. contrôler (places des champs ajoutés) ;
5. les écrans, droits et rapports sont assemblés ensuite, à la demande, à partir de cette liste ;
   `routes.py` et `hooks.py` sont appelés par l'application au moment voulu.

Une erreur empêche le démarrage, avec un message qui nomme le module.
"""
from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path
from typing import Iterable, Optional

from backend.app.core.modules.extension import (
    ModelExtension,
    describe_extensions,
    field_order,
    field_place,
    ordered_names,
)
from backend.app.core.modules.manifest import Manifest, ModuleError, read_manifest

__all__ = [
    "Manifest", "ModelExtension", "ModuleError", "describe_extensions", "field_order", "field_place",
    "ordered_names", "load_modules", "loaded_modules", "module_manifest", "run_hook",
    "include_module_routes", "discover_modules", "resolve_order",
]

DEFAULT_MODULES_DIR = Path(__file__).resolve().parents[2] / "modules"

_LOADED: Optional[list[Manifest]] = None
_LOADING = False


def _search_paths() -> list[Path]:
    from backend.app.core.config import REPO_ROOT, settings

    paths = [DEFAULT_MODULES_DIR]
    for raw in settings.modules_paths:
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = REPO_ROOT / path
        paths.append(path.resolve())
    return paths


def discover_modules(paths: Optional[Iterable[Path]] = None) -> dict[str, Manifest]:
    """Tous les modules présents sur le disque, chargés ou non."""
    found: dict[str, Manifest] = {}
    for base in paths if paths is not None else _search_paths():
        if not base.is_dir():
            raise ModuleError(f"Dossier de modules introuvable : {base}.")
        for child in sorted(base.iterdir()):
            if not (child / "__manifest__.py").is_file():
                continue
            if not (child / "__init__.py").is_file():
                raise ModuleError(f"Module « {child.name} » : __init__.py manquant ({child}).")
            if child.name in found:
                raise ModuleError(f"Module « {child.name} » présent deux fois : {found[child.name].path} et {child}.")
            found[child.name] = read_manifest(child)
    return found


def resolve_order(requested: Iterable[str], available: dict[str, Manifest]) -> list[Manifest]:
    """
    Modules demandés et leurs dépendances, triés : un module vient toujours après ceux dont il
    dépend. À dépendances égales, l'ordre est celui d'Odoo — par profondeur dans l'arbre des
    dépendances, puis par nom — pour qu'il ne dépende jamais de l'ordre de la liste.
    """
    selected: dict[str, Manifest] = {}

    def visit(name: str, required_by: Optional[str]) -> None:
        if name in selected:
            return
        if name not in available:
            who = f" (dépendance de « {required_by} »)" if required_by else ""
            raise ModuleError(f"Module « {name} » introuvable{who}.")
        selected[name] = available[name]
        for dependency in available[name].depends:
            visit(dependency, name)

    for name in requested:
        visit(name, None)

    depth: dict[str, int] = {}

    def compute_depth(name: str, stack: tuple[str, ...]) -> int:
        if name in stack:
            cycle = " → ".join(stack[stack.index(name):] + (name,))
            raise ModuleError(f"Dépendances circulaires entre modules : {cycle}.")
        if name not in depth:
            deps = selected[name].depends
            depth[name] = 1 + max((compute_depth(d, stack + (name,)) for d in deps), default=0)
        return depth[name]

    for name in selected:
        compute_depth(name, ())
    return sorted(selected.values(), key=lambda m: (depth[m.name], m.name))


def _check_python_depends(manifest: Manifest) -> None:
    missing = [name for name in manifest.python_depends if importlib.util.find_spec(name) is None]
    if missing:
        raise ModuleError(
            f"Module « {manifest.name} » : bibliothèque(s) Python manquante(s) : {', '.join(missing)} "
            "(jamais installées automatiquement)."
        )


def _mount_paths(paths: list[Path]) -> None:
    """Les modules de dossiers supplémentaires s'importent eux aussi comme `backend.app.modules.<nom>`."""
    import backend.app.modules as modules_package

    for path in paths:
        if str(path) not in modules_package.__path__:
            modules_package.__path__.append(str(path))


def requested_modules(available: dict[str, Manifest]) -> list[str]:
    from backend.app.core.config import settings

    if settings.modules is None:
        # Pas de liste dans instance.yaml : le serveur refuse de démarrer et affiche la ligne à
        # ajouter (voir instance_file.py — install.sh l'ajoute lors de la mise à jour).
        from backend.app.core.modules.instance_file import missing_modules_message
        raise ModuleError(missing_modules_message(settings.model_config.get("yaml_file")))
    return list(settings.modules)


def load_modules() -> list[Manifest]:
    """Charge les modules de l'instance, une seule fois par processus. Idempotent."""
    global _LOADED, _LOADING
    if _LOADED is not None or _LOADING:
        return _LOADED or []
    _LOADING = True
    try:
        paths = _search_paths()
        available = discover_modules(paths)
        ordered = resolve_order(requested_modules(available), available)
        _mount_paths(paths)
        from backend.app.core.modules import extension as _extension
        _extension.ALLOWED_MODULES = {manifest.name for manifest in ordered}
        for manifest in ordered:
            _check_python_depends(manifest)
        for manifest in ordered:
            importlib.import_module(f"backend.app.modules.{manifest.name}")
        _check_field_places()
        _LOADED = ordered
        return ordered
    finally:
        _LOADING = False


def loaded_modules() -> list[Manifest]:
    return load_modules()


def module_manifest(name: str) -> Optional[Manifest]:
    return next((m for m in loaded_modules() if m.name == name), None)


def _check_field_places() -> None:
    """Chaque `info["after"]` désigne un champ qui existe (sinon le champ irait en silence en fin d'écran)."""
    from backend.app.core.modules.extension import _FIELD_OWNERS, APPLIED, _existing_field_names

    for target in APPLIED:
        after = field_order(target)
        names = _existing_field_names(target)
        mapper = getattr(target, "__mapper__", None)
        if mapper is not None:
            # Relations désignées par leur nom publié (`…_ids`) : même règle que
            # generic.py::_collection_field_name (dupliquée pour ne pas importer l'API ici).
            pass
        names |= {_published_collection_name(key) for key in (mapper._props if mapper is not None else {})}
        groups = _field_groups(target)
        for name, anchor in after.items():
            if isinstance(anchor, dict):  # info["before"] (voir extension.field_place)
                anchor = anchor["before"]
            candidates = list(anchor) if isinstance(anchor, (list, tuple)) else [anchor]
            group = next((g for g in groups if _published(target, name) in g), None)
            if anchor is not None and group is not None and not any(candidate in group for candidate in candidates if candidate in names):
                if any(candidate in names for candidate in candidates):
                    owner = _FIELD_OWNERS.get(target, {}).get(name, "?")
                    raise ModuleError(
                        f"Module « {owner} » : le champ « {name} » de {target.__name__} se place après "
                        f"« {anchor} », qui n'est pas du même genre (colonne, champ calculé, liste) : "
                        "les champs sont ordonnés par genre."
                    )
            if anchor is not None and not any(candidate in names for candidate in candidates):
                owner = _FIELD_OWNERS.get(target, {}).get(name, "?")
                raise ModuleError(
                    f"Module « {owner} » : le champ « {name} » de {target.__name__} se place après "
                    f"« {anchor} », qui n'existe pas."
                )


def all_models() -> dict:
    """
    {nom de table: classe} de toutes les ressources : modèles mappés et ressources virtuelles
    (TransientModel). Même inventaire que `api/generic.py::MODEL_MAP`, sans importer l'API — dont
    la construction des schémas lit la base par défaut, indisponible pendant une installation.
    """
    import backend.app.core.models  # noqa: F401
    from backend.app.core.models.base import Base, TransientModel

    load_modules()
    result = {
        mapper.class_.__tablename__: mapper.class_
        for mapper in Base.registry.mappers
        if getattr(mapper.class_, "__tablename__", None)
    }
    stack = list(TransientModel.__subclasses__())
    while stack:
        cls = stack.pop()
        stack.extend(cls.__subclasses__())
        if getattr(cls, "__tablename__", None):
            result.setdefault(cls.__tablename__, cls)
    return result


def _field_groups(target) -> list:
    """Les trois genres de champs, ordonnés séparément par generic.py : colonnes, dérivés, listes."""
    mapper = getattr(target, "__mapper__", None)
    columns = {c.name for c in target.__table__.columns} if hasattr(target, "__table__") and target.__table__ is not None else set()
    derived = set(getattr(target, "_fields", []) or []) | set(getattr(target, "_extra_fields", []) or [])
    lists = set()
    if mapper is not None:
        from sqlalchemy.orm import RelationshipProperty
        lists = {_published_collection_name(k) for k, p in mapper._props.items() if isinstance(p, RelationshipProperty) and p.uselist}
    return [columns, derived, lists]


def _published(target, name: str) -> str:
    mapper = getattr(target, "__mapper__", None)
    if mapper is not None and name in mapper._props:
        from sqlalchemy.orm import RelationshipProperty
        prop = mapper._props[name]
        if isinstance(prop, RelationshipProperty):
            return _published_collection_name(name)
    return name


def _published_collection_name(key: str) -> str:
    if key.endswith("ies"):
        return f"{key[:-3]}y_ids"
    if key.endswith("s"):
        return f"{key[:-1]}_ids"
    return f"{key}_ids"


def _module_attribute(manifest: Manifest, submodule: str):
    if not (manifest.path / f"{submodule}.py").is_file():
        return None
    return importlib.import_module(f"backend.app.modules.{manifest.name}.{submodule}")


def run_hook(hook: str, *args, reverse: bool = False) -> None:
    """Appelle `hooks.<hook>(*args)` de chaque module chargé qui le définit, dans l'ordre des dépendances."""
    modules = loaded_modules()
    for manifest in (reversed(modules) if reverse else modules):
        hooks = _module_attribute(manifest, "hooks")
        function = getattr(hooks, hook, None) if hooks else None
        if function is not None:
            function(*args)


def include_module_routes(app, dependencies: list) -> None:
    """
    Inclut le `router` de chaque `routes.py`, une fois tous les modèles prêts. Chaque route refuse
    l'accès dans une base où son module est désactivé (lot 10, voir activation.py).
    """
    from fastapi import Depends

    from backend.app.core.modules.activation import module_guard, register_module_routes

    for manifest in loaded_modules():
        routes = _module_attribute(manifest, "routes")
        if routes is None:
            continue
        router = getattr(routes, "router", None)
        if router is None:
            raise ModuleError(f"Module « {manifest.name} » : routes.py doit définir `router` (APIRouter).")
        register_module_routes(manifest.name, router)
        app.include_router(router, dependencies=[*dependencies, Depends(module_guard(manifest.name))])


def module_data_file(manifest: Manifest, name: str) -> Optional[Path]:
    path = manifest.path / name
    return path if path.is_file() else None


def _reset_for_tests() -> None:  # pragma: no cover - utilitaire de test
    global _LOADED
    _LOADED = None
    sys.modules.pop("backend.app.modules", None)
