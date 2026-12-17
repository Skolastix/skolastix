"""
Test d'architecture des modules (voir specs/plan_modularite.md § 5.11, architecture.md § 28) :
les dépendances vont toujours vers le bas.

- le socle (`backend/app/core/`) n'importe aucun module, ni aucun modèle métier ;
- le code du bloc provisoire (`models/`, `api/`, `reports/`) n'importe aucun module extrait ;
- le code des moteurs de calcul (`backend/app/solver/`) n'est importé que par le module
  `timetable_solver` ;
- un module n'importe que lui-même et les modules dont il dépend (directement ou non).

Les imports placés dans des fonctions comptent comme les autres (analyse du code, pas exécution).
"""
import ast
from pathlib import Path

from backend.app.core.modules import discover_modules

APP = Path(__file__).resolve().parents[1] / "app"
BLOCK = "timetable_base"

# Modèles du socle (plan § 6.2) : les seuls que le socle a le droit d'importer.
CORE_MODEL_FILES = {"base", "user", "access", "custom_filter", "system_setting", "password_reset_token", "classroom_closure"}

# Exceptions justifiées par écrit.
_CORE_EXEMPT = {
    # Jeu de démonstration : un script hors ligne qui remplit une base avec TOUS les modules.
    "core/init_demo.py",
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
        if relative in _CORE_EXEMPT:
            continue
        for dotted, line, names in _imports(path):
            if _module_of(dotted):
                offenders.append(f"{relative}:{line} importe {dotted}")
            if dotted.startswith("backend.app.models.") and dotted.split(".")[3] not in CORE_MODEL_FILES:
                offenders.append(f"{relative}:{line} importe le modèle métier {dotted}")
            if dotted == "backend.app.models" and names:
                offenders.append(f"{relative}:{line} importe {names} depuis backend.app.models")
            if dotted.startswith("backend.app.solver"):
                offenders.append(f"{relative}:{line} importe le solveur {dotted}")
    assert not offenders, "\n".join(offenders)


def test_block_code_imports_no_extracted_module():
    offenders = []
    for folder in ("models", "api", "reports"):
        for path in sorted((APP / folder).rglob("*.py")):
            relative = path.relative_to(APP).as_posix()
            for dotted, line, _ in _imports(path):
                module = _module_of(dotted)
                if module and module != BLOCK:
                    offenders.append(f"{relative}:{line} importe le module {module} ({dotted})")
                if dotted.startswith("backend.app.solver"):
                    offenders.append(f"{relative}:{line} importe le solveur {dotted} (réservé au module timetable_solver)")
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
                if dotted.startswith("backend.app.solver") and name != "timetable_solver" and "timetable_solver" not in allowed:
                    offenders.append(f"{relative}:{line} importe le solveur sans dépendre de timetable_solver")
    assert not offenders, "\n".join(offenders)
