"""
Registre des rapports — l'équivalent de l'ensemble des enregistrements `ir.actions.report` d'Odoo.

Le registre est **assemblé à partir des modules** (voir specs/archive/plan_modularite.md § 5.7, architecture.md
§ 28) : chaque module déclare, dans le `__init__.py` de son dossier `reports/` :

- `REPORTS` : ses `ReportDef` (ajouter un rapport) ;
- `HIDE` : les noms de rapports d'autres modules à masquer (retirer un rapport) ;
- `VALUE_EXTENDERS` : `{nom du rapport: fonction(db, ids, params, values) -> values}`, qui
  complètent les données passées au gabarit (modifier les données) ;
- ses gabarits (`.html`, `.css`) dans ce même dossier — un gabarit du même nom qu'un gabarit
  existant le remplace, et peut en hériter (modifier une partie, voir base.py::LayeredTemplateLoader).

Aucune route à écrire : `api/report.py` est générique et paramétré par le nom du rapport.

Un module désactivé dans une base (lot 10, voir core/modules/activation.py) n'y apporte rien : ni
ses rapports, ni ce qu'il masque ou complète, ni ses gabarits. `REGISTRY` est le registre de
l'instance (tous les modules) ; `available_reports(inactive)` celui d'une base.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterator, Optional

from backend.app.core.reports.base import ReportDef


def _module_reports(inactive: frozenset = frozenset()):
    """(manifeste, paquet `reports` du module) pour chaque module chargé et actif qui en a un, dans l'ordre."""
    from backend.app.core.modules import loaded_modules

    for manifest in loaded_modules():
        if manifest.name in inactive:
            continue
        package = sys.modules.get(f"backend.app.modules.{manifest.name}.reports")
        if package is not None:
            yield manifest, package


def module_template_dirs(inactive: frozenset = frozenset()) -> list[Path]:
    dirs = []
    for _, package in _module_reports(inactive):
        directory = getattr(package, "TEMPLATES_DIR", Path(package.__file__).parent)
        if directory is not None and Path(directory).is_dir() and (
            any(Path(directory).glob("*.htm*")) or any(Path(directory).glob("*.css"))
        ):
            dirs.append(Path(directory))
    return dirs


_OWNERS: dict[str, str] = {}


def _assemble(inactive: frozenset = frozenset()) -> dict[str, ReportDef]:
    from backend.app.core.modules import ModuleError

    registry: dict[str, ReportDef] = {}
    owners: dict[str, str] = {}
    for manifest, package in _module_reports(inactive):
        for report in getattr(package, "REPORTS", []):
            if report.name in registry:
                raise ModuleError(f"Module « {manifest.name} » : le rapport « {report.name} » existe déjà (module « {owners[report.name]} »).")
            registry[report.name] = report
            owners[report.name] = manifest.name
        for name in getattr(package, "HIDE", []):
            if name not in registry:
                raise ModuleError(f"Module « {manifest.name} » : rapport à masquer « {name} » introuvable.")
            del registry[name]
    _check_template_blocks(inactive)
    for report in registry.values():
        _check_language_field(report)
    _OWNERS.update(owners)
    return registry


def _check_template_blocks(inactive: frozenset = frozenset()) -> None:
    """
    Jinja ignore en silence un bloc mal orthographié : un gabarit de module qui hérite d'une
    version du dessous ne peut redéfinir que des blocs qui y existent (nom faisant contrat).
    """
    from jinja2 import nodes

    from backend.app.core.modules import ModuleError
    from backend.app.core.reports.base import LayeredTemplateLoader, _environment, template_layers

    environment = _environment(inactive)
    loader = environment.loader
    assert isinstance(loader, LayeredTemplateLoader)  # celui que pose `_environment`
    layers = template_layers(inactive)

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
            extends = [e.template for e in tree.find_all(nodes.Extends) if isinstance(e.template, nodes.Const)]
            if not extends or extends[0].value != f"{path.name}@{index}":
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


_AVAILABLE: dict[frozenset, dict[str, ReportDef]] = {}


def available_reports(inactive: frozenset = frozenset()) -> dict[str, ReportDef]:
    """Rapports d'une base : ceux de ses modules actifs (lot 10). Assemblé une fois par ensemble."""
    if not inactive:
        return REGISTRY
    if inactive not in _AVAILABLE:
        _AVAILABLE[inactive] = _assemble(inactive)
    return _AVAILABLE[inactive]


def report_owner(name: str) -> str | None:
    """Module qui déclare le rapport `name` (None : rapport inconnu)."""
    REGISTRY.get(name)  # assemble le registre au premier appel
    return _OWNERS.get(name)


def get_report(name: str, inactive: frozenset = frozenset()) -> ReportDef | None:
    return available_reports(inactive).get(name)


def _check_language_field(report: ReportDef) -> None:
    """
    `language_field` (lot 11) : un chemin d'attributs à partir de l'objet imprimé (`document_language`,
    `responsable.document_language`), qui désigne UN destinataire — jamais une liste. Contrôlé au
    premier accès au registre : une faute de frappe empêcherait sinon, en silence, la langue du
    destinataire de s'appliquer.
    """
    if not report.language_field:
        return
    from sqlalchemy.orm import RelationshipProperty

    from backend.app.core.modules import ModuleError

    model = report.model
    parts = report.language_field.split(".")
    for index, part in enumerate(parts):
        mapper = getattr(model, "__mapper__", None)
        prop = mapper.attrs.get(part) if mapper is not None else None
        last = index == len(parts) - 1
        if prop is None:
            raise ModuleError(f"Rapport « {report.name} » : language_field « {report.language_field} » — « {part} » inconnu sur {model.__name__}.")
        if last:
            if isinstance(prop, RelationshipProperty):
                raise ModuleError(f"Rapport « {report.name} » : language_field « {report.language_field} » doit finir sur une colonne.")
            return
        if not isinstance(prop, RelationshipProperty) or prop.uselist:
            raise ModuleError(
                f"Rapport « {report.name} » : language_field « {report.language_field} » — « {part} » doit "
                "désigner un seul enregistrement (relation vers un objet, pas une liste)."
            )
        model = prop.mapper.class_


def extend_values(report: ReportDef, db, ids: list, params: dict, values: dict, inactive: frozenset = frozenset()) -> dict:
    """Données du rapport complétées par les modules actifs qui le demandent, dans l'ordre des dépendances."""
    for _, package in _module_reports(inactive):
        extender = getattr(package, "VALUE_EXTENDERS", {}).get(report.name)
        if extender is not None:
            values = extender(db, ids, params, values) or values
    return values
