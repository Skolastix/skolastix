"""
Registre des rapports — l'équivalent de l'ensemble des enregistrements `ir.actions.report` d'Odoo.

Le registre est **assemblé à partir des modules** (voir plan_modularite.md § 5.7, architecture.md
§ 28) : chaque module déclare, dans le `__init__.py` de son dossier `reports/` :

- `REPORTS` : ses `ReportDef` (ajouter un rapport) ;
- `HIDE` : les noms de rapports d'autres modules à masquer (retirer un rapport) ;
- `VALUE_EXTENDERS` : `{nom du rapport: fonction(db, ids, params, values) -> values}`, qui
  complètent les données passées au gabarit (modifier les données) ;
- ses gabarits (`.html`, `.css`) dans ce même dossier — un gabarit du même nom qu'un gabarit
  existant le remplace, et peut en hériter (modifier une partie, voir base.py::LayeredTemplateLoader).

Aucune route à écrire : `api/report.py` est générique et paramétré par le nom du rapport.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterator, Optional

from backend.app.reports.base import ReportDef


def _module_reports():
    """(manifeste, paquet `reports` du module) pour chaque module chargé qui en a un, dans l'ordre."""
    from backend.app.core.modules import loaded_modules

    for manifest in loaded_modules():
        package = sys.modules.get(f"backend.app.modules.{manifest.name}.reports")
        if package is not None:
            yield manifest, package


def module_template_dirs() -> list[Path]:
    dirs = []
    for _, package in _module_reports():
        directory = getattr(package, "TEMPLATES_DIR", Path(package.__file__).parent)
        if directory is not None and Path(directory).is_dir() and (
            any(Path(directory).glob("*.htm*")) or any(Path(directory).glob("*.css"))
        ):
            dirs.append(Path(directory))
    return dirs


def _assemble() -> dict[str, ReportDef]:
    from backend.app.core.modules import ModuleError

    registry: dict[str, ReportDef] = {}
    owners: dict[str, str] = {}
    for manifest, package in _module_reports():
        for report in getattr(package, "REPORTS", []):
            if report.name in registry:
                raise ModuleError(f"Module « {manifest.name} » : le rapport « {report.name} » existe déjà (module « {owners[report.name]} »).")
            registry[report.name] = report
            owners[report.name] = manifest.name
        for name in getattr(package, "HIDE", []):
            if name not in registry:
                raise ModuleError(f"Module « {manifest.name} » : rapport à masquer « {name} » introuvable.")
            del registry[name]
    _check_template_blocks()
    return registry


def _check_template_blocks() -> None:
    """
    Jinja ignore en silence un bloc mal orthographié : un gabarit de module qui hérite d'une
    version du dessous ne peut redéfinir que des blocs qui y existent (nom faisant contrat).
    """
    from jinja2 import nodes

    from backend.app.core.modules import ModuleError
    from backend.app.reports.base import LayeredTemplateLoader, _environment, template_layers

    environment = _environment()
    loader: LayeredTemplateLoader = environment.loader
    layers = template_layers()

    def blocks_of(name: str, below: Optional[int]) -> set[str]:
        source, _, _ = loader.get_source(environment, f"{name}@{below}" if below is not None else name)
        tree = environment.parse(source)
        found = {block.name for block in tree.find_all(nodes.Block)}
        for extends in tree.find_all(nodes.Extends):
            if isinstance(extends.template, nodes.Const):
                parent, _, parent_below = extends.template.value.partition("@")
                found |= blocks_of(parent, int(parent_below) if parent_below else None)
        return found

    for index, layer in enumerate(layers[1:], start=1):
        for path in sorted(layer.glob("*.htm*")):
            tree = environment.parse(loader.get_source(environment, f"{path.name}@{index + 1}")[0])
            extends = [e for e in tree.find_all(nodes.Extends) if isinstance(e.template, nodes.Const)]
            if not extends or extends[0].template.value != f"{path.name}@{index}":
                continue
            known = blocks_of(path.name, index)
            defined = {block.name for block in tree.find_all(nodes.Block)}
            unknown = defined - known
            if unknown:
                raise ModuleError(
                    f"Gabarit {path} : bloc(s) inconnu(s) dans la version héritée : {', '.join(sorted(unknown))}."
                )


class _Registry(dict):
    """Dictionnaire assemblé au premier accès, une fois les modules chargés."""

    def _ensure(self) -> None:
        if not self.__dict__.get("_ready"):
            self.__dict__["_ready"] = True
            try:
                super().update(_assemble())
            except Exception:
                self.__dict__["_ready"] = False
                raise

    def __getitem__(self, key):
        self._ensure()
        return super().__getitem__(key)

    def __contains__(self, key):
        self._ensure()
        return super().__contains__(key)

    def __iter__(self) -> Iterator:
        self._ensure()
        return super().__iter__()

    def __len__(self) -> int:
        self._ensure()
        return super().__len__()

    def get(self, key, default=None):
        self._ensure()
        return super().get(key, default)

    def items(self):
        self._ensure()
        return super().items()

    def keys(self):
        self._ensure()
        return super().keys()

    def values(self):
        self._ensure()
        return super().values()


REGISTRY: dict[str, ReportDef] = _Registry()


def get_report(name: str) -> ReportDef | None:
    return REGISTRY.get(name)


def extend_values(report: ReportDef, db, ids: list, params: dict, values: dict) -> dict:
    """Données du rapport complétées par les modules qui le demandent, dans l'ordre des dépendances."""
    for _, package in _module_reports():
        extender = getattr(package, "VALUE_EXTENDERS", {}).get(report.name)
        if extender is not None:
            values = extender(db, ids, params, values) or values
    return values
