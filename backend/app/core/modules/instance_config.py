"""Réglages d'instance d'un module : sa section dans `instance.yaml` (specs/archive/plan_modularite.md § 5.12).

Un module décrit ses réglages par un modèle pydantic, et les lit avec `module_config` :

```python
class SolverConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")   # une clé mal orthographiée est refusée
    engine: str = "solverforge"

solver_config = module_config("timetable_solver", SolverConfig, legacy={"engine": "SOLVER_ENGINE"})
```

```yaml
timetable_solver:
  engine: solverforge
```

Ordre de priorité, du plus fort au plus faible — le même que pour les réglages du socle
(variables d'environnement avant `instance.yaml`) :

1. la variable d'environnement `<MODULE>__<RÉGLAGE>` (`TIMETABLE_SOLVER__ENGINE`) ;
2. la variable d'environnement de l'ancien nom, s'il en a un au premier niveau (`SOLVER_ENGINE`) ;
3. la section du module dans `instance.yaml` ;
4. l'ancien nom dans `instance.yaml` : au premier niveau (`SOLVER_ENGINE: …`) ou dans une section
   du socle (`server.shutdown_solver_timeout_seconds`) ;
5. la valeur par défaut du modèle.

Les anciens noms continuent ainsi d'être lus : une installation existante n'a rien à réécrire.
"""
from __future__ import annotations

import os
from typing import Any, Mapping, Optional, TypeVar

from pydantic import BaseModel

from backend.app.core.config import settings
from backend.app.core.i18n import _

M = TypeVar("M", bound=BaseModel)


def _environment(name: str) -> Optional[str]:
    # Insensible à la casse, comme les variables lues par Settings (pydantic-settings).
    wanted = name.lower()
    for key, value in os.environ.items():
        if key.lower() == wanted:
            return value
    return None


def _extra(container, key: str):
    extra = getattr(container, "model_extra", None) or {}
    wanted = key.lower()
    for name, value in extra.items():
        if name.lower() == wanted:
            return value
    return None


def _legacy_value(path: str):
    """Valeur d'un ancien nom dans la configuration lue par Settings (instance.yaml et, pour une
    section du socle, ses variables `SECTION__CLÉ`) : `NOM` au premier niveau, ou `section.clé`."""
    container: Any = settings  # puis une section quelconque, ou None
    *sections, key = path.split(".")
    for section in sections:
        container = getattr(container, section, None)
        if container is None:
            return None
    return _extra(container, key)


def module_config(module: str, model: type[M], legacy: Optional[Mapping[str, str]] = None) -> M:
    """Lit les réglages du module `module` (voir la docstring de ce fichier)."""
    legacy = legacy or {}
    section = _extra(settings, module)
    if section is not None and not isinstance(section, dict):
        raise ValueError(_("instance.yaml : la section « {module} » doit être un dictionnaire.", module=module))
    values = dict(section or {})
    for field in model.model_fields:
        old_name = legacy.get(field)
        from_environment = _environment(f"{module}__{field}")
        if from_environment is None and old_name and "." not in old_name:
            from_environment = _environment(old_name)
        if from_environment is not None:
            values[field] = from_environment
        elif field not in values and old_name:
            old_value = _legacy_value(old_name)
            if old_value is not None:
                values[field] = old_value
    return model.model_validate(values)
