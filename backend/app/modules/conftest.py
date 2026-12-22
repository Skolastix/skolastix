"""
Tests des modules (`backend/app/modules/<module>/tests/`) : ceux d'un module que l'instance de test
ne charge pas sont ignorés — la suite se lance avec et sans les modules (voir architecture.md § 28.D).
"""
from pathlib import Path


def pytest_ignore_collect(collection_path, config):
    path = Path(collection_path)
    parts = path.parts
    if "tests" not in parts or "modules" not in parts:
        return None
    index = parts.index("modules")
    if index + 1 >= len(parts):
        return None
    name = parts[index + 1]
    import backend.app.core.models  # noqa: F401  (charge les modules de l'instance)
    from backend.app.core.modules import loaded_modules

    if name not in {m.name for m in loaded_modules()}:
        return True
    return None
