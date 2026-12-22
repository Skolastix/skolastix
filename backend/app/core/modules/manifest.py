"""
Manifeste d'un module (`__manifest__.py`) — voir specs/archive/plan_modularite.md § 5.2.

Un dictionnaire littéral, lu par `ast.literal_eval` comme chez Odoo : on connaît un module (son nom,
sa version, ses dépendances) sans exécuter une ligne de son code.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from packaging.version import InvalidVersion, Version


class ModuleError(Exception):
    """Erreur de module : empêche le démarrage, avec un message qui nomme le module en cause."""


ALLOWED_KEYS = {
    "name", "label", "version", "description", "depends", "frontend_depends", "python_depends",
    "extracted_from",
}
REQUIRED_KEYS = {"name", "version"}


@dataclass(frozen=True)
class Manifest:
    name: str
    version: Version
    path: Path
    label: str = ""
    description: str = ""
    depends: tuple[str, ...] = ()
    frontend_depends: tuple[str, ...] = ()
    python_depends: tuple[str, ...] = ()
    extracted_from: Optional[dict] = None
    raw: dict = field(default_factory=dict, compare=False, repr=False)


def read_manifest(module_dir: Path) -> Manifest:
    path = module_dir / "__manifest__.py"
    try:
        data = ast.literal_eval(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, SyntaxError) as error:
        raise ModuleError(f"Module « {module_dir.name} » : manifeste illisible ({error}).") from error
    if not isinstance(data, dict):
        raise ModuleError(f"Module « {module_dir.name} » : le manifeste doit être un dictionnaire.")
    unknown = set(data) - ALLOWED_KEYS
    if unknown:
        raise ModuleError(f"Module « {module_dir.name} » : clé(s) de manifeste inconnue(s) : {', '.join(sorted(unknown))}.")
    missing = REQUIRED_KEYS - set(data)
    if missing:
        raise ModuleError(f"Module « {module_dir.name} » : clé(s) de manifeste manquante(s) : {', '.join(sorted(missing))}.")
    if data["name"] != module_dir.name:
        raise ModuleError(f"Module « {module_dir.name} » : le manifeste le nomme « {data['name']} ».")
    try:
        version = Version(str(data["version"]))
    except InvalidVersion as error:
        raise ModuleError(f"Module « {module_dir.name} » : version invalide « {data['version']} ».") from error
    extracted_from = data.get("extracted_from")
    if extracted_from is not None and not (
        isinstance(extracted_from, dict) and {"module", "version"} <= set(extracted_from)
    ):
        raise ModuleError(f"Module « {module_dir.name} » : `extracted_from` attend {{'module': …, 'version': …}}.")
    for key in ("depends", "frontend_depends", "python_depends"):
        value = data.get(key, [])
        if not isinstance(value, (list, tuple)) or not all(isinstance(item, str) for item in value):
            raise ModuleError(f"Module « {module_dir.name} » : `{key}` doit être une liste de noms.")
    return Manifest(
        name=data["name"],
        version=version,
        path=module_dir,
        label=data.get("label", ""),
        description=data.get("description", ""),
        depends=tuple(data.get("depends", [])),
        frontend_depends=tuple(data.get("frontend_depends", [])),
        python_depends=tuple(data.get("python_depends", [])),
        extracted_from=extracted_from,
        raw=data,
    )
