"""
Test d'architecture des modules (voir specs/archive/plan_modularite.md § 5.11, architecture.md § 28) :
les dépendances vont toujours vers le bas.

- le socle (`backend/app/core/`, avec ses modèles, ses routes et son moteur de rapports) n'importe
  aucun module, ni aucun modèle métier ;
- le code des moteurs de calcul, rangé dans le module `timetable_solver` (`models/`), n'est donc
  importé que par lui et par les modules qui en dépendent ;
- un module n'importe que lui-même et les modules dont il dépend (directement ou non).

Les imports placés dans des fonctions comptent comme les autres (analyse du code, pas exécution).
"""
import ast
from pathlib import Path

from backend.app.core.modules import discover_modules

APP = Path(__file__).resolve().parents[1] / "app"
CORE_MODELS = APP / "core" / "models"

# Modèles du socle (plan § 6.2) : les seuls que le socle a le droit d'importer. Tout autre nom lu
# dans `backend.app.core.models` viendrait d'un module, par la compatibilité de son `__getattr__`.
CORE_MODEL_FILES = {path.stem for path in CORE_MODELS.glob("*.py") if path.stem != "__init__"}
CORE_MODEL_NAMES = {
    alias.asname or alias.name
    for node in ast.parse((CORE_MODELS / "__init__.py").read_text(encoding="utf-8")).body
    if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("backend.app.core.models.")
    for alias in node.names
}

def _imports(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            yield node.module, node.lineno, [alias.name for alias in node.names]
        elif isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, node.lineno, []


def _module_of(dotted: str):
    parts = dotted.split(".")
    return parts[3] if parts[:3] == ["backend", "app", "modules"] and len(parts) > 3 else None


def test_core_imports_no_module_and_no_business_model():
    offenders = []
    for path in sorted((APP / "core").rglob("*.py")):
        relative = path.relative_to(APP).as_posix()
        for dotted, line, names in _imports(path):
            if _module_of(dotted):
                offenders.append(f"{relative}:{line} importe {dotted}")
            if dotted.startswith("backend.app.core.models.") and dotted.split(".")[4] not in CORE_MODEL_FILES:
                offenders.append(f"{relative}:{line} importe le modèle métier {dotted}")
            if dotted == "backend.app.core.models" and set(names) - CORE_MODEL_NAMES:
                offenders.append(f"{relative}:{line} importe {sorted(set(names) - CORE_MODEL_NAMES)} depuis backend.app.core.models")
    assert not offenders, "\n".join(offenders)


def test_modules_import_only_their_dependencies():
    manifests = discover_modules([APP / "modules"])

    def closure(name, seen=None):
        seen = set() if seen is None else seen
        for dependency in manifests[name].depends:
            if dependency not in seen:
                seen.add(dependency)
                closure(dependency, seen)
        return seen

    offenders = []
    for name, manifest in manifests.items():
        allowed = closure(name) | {name}
        for path in sorted(manifest.path.rglob("*.py")):
            relative = path.relative_to(APP).as_posix()
            for dotted, line, _ in _imports(path):
                module = _module_of(dotted)
                if module and module not in allowed:
                    offenders.append(f"{relative}:{line} importe le module {module}, absent des dépendances de {name}")
    assert not offenders, "\n".join(offenders)
